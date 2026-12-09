"""Utilidades para las pruebas que usan PostgreSQL real.

El servidor es el de docker-compose.test.yml, que crea los roles con el mismo script que
producción (db/initdb). Cada sesión de pytest crea una base nueva, le aplica las migraciones
con app_migraciones y la borra al final. Las pruebas se conectan con el usuario de cada
servicio, igual que en producción, para que la RLS y los permisos se apliquen de verdad.

Variables (los valores por defecto coinciden con docker-compose.test.yml):
    TEST_PG_ADMIN_URL      superusuario, solo para crear y borrar bases
    TEST_PG_CLAVE_<ROL>    contraseña de cada rol (MIGRACIONES, AUTENTICACION, IA, ...)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from uuid import UUID

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

RAIZ = Path(__file__).resolve().parents[2]
URL_ADMIN = os.environ.get(
    "TEST_PG_ADMIN_URL", "postgresql://postgres:test-superuser@127.0.0.1:55432/postgres"
)
ROLES = ("app_migraciones", "app_autenticacion", "app_ia", "app_entrenamiento", "lector")
CLAVES = {
    rol: os.environ.get(
        f"TEST_PG_CLAVE_{rol.removeprefix('app_').upper()}", f"test-{rol.removeprefix('app_')}"
    )
    for rol in ROLES
}
# Todas las tablas del sistema; TRUNCATE ... CASCADE resuelve el orden de las claves foráneas.
TABLAS = (
    "historial_modelos",
    "productos",
    "modelos",
    "entrenamientos",
    "filas_rechazadas",
    "cargas_csv",
    "sesiones",
    "usuarios",
)


def url_de(rol: str, base: str) -> str:
    partes = urlsplit(URL_ADMIN)
    servidor = partes.hostname or "127.0.0.1"
    puerto = partes.port or 5432
    return f"postgresql://{rol}:{quote(CLAVES[rol])}@{servidor}:{puerto}/{base}"


def motivo_servidor_no_disponible() -> str | None:
    try:
        with psycopg.connect(URL_ADMIN, connect_timeout=3):
            return None
    except psycopg.OperationalError as error:
        return str(error).splitlines()[0]


def crear_base(nombre: str) -> None:
    with psycopg.connect(URL_ADMIN, autocommit=True) as conexion:
        conexion.execute(
            sql.SQL("CREATE DATABASE {} OWNER app_migraciones").format(sql.Identifier(nombre))
        )


def borrar_base(nombre: str) -> None:
    with psycopg.connect(URL_ADMIN, autocommit=True) as conexion:
        conexion.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre))
        )


def configuracion_alembic(base: str) -> Config:
    config = Config(str(RAIZ / "db" / "alembic.ini"))
    config.attributes["url_base_datos"] = url_de("app_migraciones", base)
    return config


def migrar(base: str, revision: str = "head") -> None:
    command.upgrade(configuracion_alembic(base), revision)


def deshacer(base: str, revision: str = "base") -> None:
    command.downgrade(configuracion_alembic(base), revision)


def conectar(rol: str, base: str) -> psycopg.Connection[dict[str, Any]]:
    """Conexión en autocommit con filas como diccionarios."""
    return psycopg.connect(url_de(rol, base), autocommit=True, row_factory=dict_row)


def vaciar(base: str) -> None:
    """Deja la base vacía entre pruebas. Lo hace el dueño de las tablas.

    Los triggers de modelos e historial impiden borrar filas una por una; TRUNCATE no los
    dispara, y el dueño tampoco pasa por la RLS al truncar.
    """
    with conectar("app_migraciones", base) as conexion:
        conexion.execute("TRUNCATE " + ", ".join(TABLAS) + " RESTART IDENTITY CASCADE")


def con_contexto(
    conexion: psycopg.Connection[Any], usuario_id: UUID | str | None, rol: str | None
) -> None:
    """Fija el contexto que leen las políticas RLS (como lo hace comun.base_datos)."""
    conexion.execute(
        "SELECT set_config('app.usuario_id', %s, false), set_config('app.rol', %s, false)",
        (str(usuario_id) if usuario_id else "", rol or ""),
    )


# ---------------------------------------------------------------------- datos de prueba
def crear_usuario(base: str, email: str, rol: str = "usuario") -> UUID:
    with conectar("app_autenticacion", base) as conexion:
        fila = conexion.execute(
            "INSERT INTO usuarios (email, nombre, contrasena_hash, rol)"
            " VALUES (%s, 'Prueba', 'x', %s) RETURNING id",
            (email, rol),
        ).fetchone()
    assert fila is not None
    usuario_id: UUID = fila["id"]
    return usuario_id


def crear_carga(base: str, admin_id: UUID) -> int:
    with conectar("app_entrenamiento", base) as conexion:
        con_contexto(conexion, admin_id, "admin")
        fila = conexion.execute(
            "INSERT INTO cargas_csv (usuario_id, nombre_archivo, tamano_bytes, sha256_archivo,"
            " estado, filas_enviadas, filas_nuevas) VALUES (%s, 'datos.csv', 10, %s,"
            " 'completada', 1, 1) RETURNING id",
            (admin_id, "a" * 64),
        ).fetchone()
    assert fila is not None
    return int(fila["id"])


def crear_entrenamiento(
    base: str,
    admin_id: UUID,
    algoritmo: str = "lightgbm",
    hiperparametros: dict[str, Any] | None = None,
) -> int:
    with conectar("app_entrenamiento", base) as conexion:
        con_contexto(conexion, admin_id, "admin")
        fila = conexion.execute(
            "INSERT INTO entrenamientos (solicitado_por, algoritmo, hiperparametros, datos)"
            " VALUES (%s, %s, %s, 'todos') RETURNING id",
            (admin_id, algoritmo, Jsonb(hiperparametros or {})),
        ).fetchone()
    assert fila is not None
    return int(fila["id"])


def crear_modelo(
    base: str,
    entrenamiento_id: int,
    algoritmo: str = "lightgbm",
    hiperparametros: dict[str, Any] | None = None,
) -> int:
    with conectar("app_entrenamiento", base) as conexion:
        con_contexto(conexion, None, "servicio")
        fila = conexion.execute(
            "INSERT INTO modelos (entrenamiento_id, algoritmo, hiperparametros)"
            " VALUES (%s, %s, %s) RETURNING id",
            (entrenamiento_id, algoritmo, Jsonb(hiperparametros or {})),
        ).fetchone()
    assert fila is not None
    return int(fila["id"])


def aprobar_modelo(base: str, modelo_id: int) -> None:
    """Lleva un modelo de candidato a aprobado, como lo hace el worker de entrenamiento."""
    with conectar("app_entrenamiento", base) as conexion:
        con_contexto(conexion, None, "servicio")
        conexion.execute("UPDATE modelos SET estado = 'evaluando' WHERE id = %s", (modelo_id,))
        conexion.execute(
            "UPDATE modelos SET archivo = %(archivo)s, archivo_sha256 = %(sha)s, archivo_bytes = 1,"
            " metricas = '{}', decision_calidad = '{}', librerias = '{}',"
            " muestra_control = '{}', f1_macro = 0.9 WHERE id = %(id)s",
            {"archivo": b"modelo", "sha": "b" * 64, "id": modelo_id},
        )
        conexion.execute("UPDATE modelos SET estado = 'aprobado' WHERE id = %s", (modelo_id,))


def activar_modelo(base: str, modelo_id: int) -> None:
    with conectar("app_ia", base) as conexion:
        con_contexto(conexion, None, "servicio")
        conexion.execute("UPDATE modelos SET estado = 'activo' WHERE id = %s", (modelo_id,))


def modelo_activo(base: str, admin_id: UUID) -> int:
    """Crea un entrenamiento y deja su modelo activo. Devuelve el id del modelo."""
    modelo_id = crear_modelo(base, crear_entrenamiento(base, admin_id))
    aprobar_modelo(base, modelo_id)
    activar_modelo(base, modelo_id)
    return modelo_id


def crear_prediccion(base: str, usuario_id: UUID, modelo_id: int, rol: str = "usuario") -> int:
    with conectar("app_ia", base) as conexion:
        con_contexto(conexion, usuario_id, rol)
        fila = conexion.execute(
            "INSERT INTO productos (origen, usuario_id, energia_kj, grasas_g, grasas_saturadas_g,"
            " azucares_g, carbohidratos_g, proteinas_g, sal_g, nutriscore_ia, confianza_ia,"
            " probabilidades_ia, modelo_id) VALUES ('prediccion', %s, 1000, 10, 2, 5, 30, 8,"
            " 0.5, 'B', 0.8, '{}', %s) RETURNING id",
            (usuario_id, modelo_id),
        ).fetchone()
    assert fila is not None
    return int(fila["id"])
