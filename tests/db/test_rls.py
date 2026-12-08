"""Seguridad por filas: un usuario solo ve y modifica sus propias predicciones.

La autorización principal está en el código de cada servicio; estas pruebas comprueban la
segunda capa (las políticas de PostgreSQL) conectándose con el usuario real de cada servicio.
"""

from __future__ import annotations

from uuid import UUID

import psycopg
import pytest

from tests.helpers import pg

pytestmark = pytest.mark.integration


@pytest.fixture
def escenario(base: str) -> dict[str, UUID | int]:
    admin = pg.crear_usuario(base, "admin@ejemplo.com", "admin")
    ana = pg.crear_usuario(base, "ana@ejemplo.com")
    beto = pg.crear_usuario(base, "beto@ejemplo.com")
    modelo = pg.modelo_activo(base, admin)
    return {
        "admin": admin,
        "ana": ana,
        "beto": beto,
        "modelo": modelo,
        "prediccion_ana": pg.crear_prediccion(base, ana, modelo),
        "prediccion_beto": pg.crear_prediccion(base, beto, modelo),
    }


def _ids_visibles(base: str, usuario: UUID | None, rol: str | None) -> set[int]:
    with pg.conectar("app_ia", base) as conexion:
        pg.con_contexto(conexion, usuario, rol)
        filas = conexion.execute("SELECT id FROM productos").fetchall()
    return {fila["id"] for fila in filas}


def test_cada_usuario_ve_solo_sus_predicciones(base: str, escenario: dict) -> None:
    assert _ids_visibles(base, escenario["ana"], "usuario") == {escenario["prediccion_ana"]}
    assert _ids_visibles(base, escenario["beto"], "usuario") == {escenario["prediccion_beto"]}


def test_el_admin_ve_todas_las_predicciones(base: str, escenario: dict) -> None:
    assert _ids_visibles(base, escenario["admin"], "admin") == {
        escenario["prediccion_ana"],
        escenario["prediccion_beto"],
    }


def test_sin_contexto_no_se_ve_nada(base: str, escenario: dict) -> None:
    assert _ids_visibles(base, None, None) == set()


def test_un_usuario_no_registra_el_resultado_real_de_otro(base: str, escenario: dict) -> None:
    with pg.conectar("app_ia", base) as conexion:
        pg.con_contexto(conexion, escenario["ana"], "usuario")
        cambiadas = conexion.execute(
            "UPDATE productos SET nutriscore_real = 'A', real_registrado_en = now() WHERE id = %s",
            (escenario["prediccion_beto"],),
        ).rowcount
    assert cambiadas == 0


def test_un_usuario_no_puede_predecir_a_nombre_de_otro(base: str, escenario: dict) -> None:
    with pg.conectar("app_ia", base) as conexion:
        pg.con_contexto(conexion, escenario["ana"], "usuario")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conexion.execute(
                "INSERT INTO productos (origen, usuario_id, energia_kj, grasas_saturadas_g,"
                " azucares_g, proteinas_g, sal_g, nutriscore_ia, confianza_ia,"
                " probabilidades_ia, modelo_id) VALUES ('prediccion', %s, 1, 1, 1, 1, 0.1,"
                " 'A', 0.9, '{}', %s)",
                (escenario["beto"], escenario["modelo"]),
            )


def test_solo_el_admin_carga_filas_de_csv(base: str, escenario: dict) -> None:
    carga = pg.crear_carga(base, escenario["admin"])
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, escenario["ana"], "usuario")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conexion.execute(
                "INSERT INTO productos (origen, carga_id, usuario_id, codigo, energia_kj,"
                " grasas_saturadas_g, azucares_g, proteinas_g, sal_g, nutriscore_real)"
                " VALUES ('carga_csv', %s, %s, '123', 1, 1, 1, 1, 0.1, 'A')",
                (carga, escenario["ana"]),
            )


def test_el_worker_lee_todos_los_productos_para_entrenar(base: str, escenario: dict) -> None:
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        total = conexion.execute("SELECT count(*) AS n FROM productos").fetchone()
    assert total is not None and total["n"] == 2


def test_un_usuario_comun_no_ve_la_cola_de_entrenamiento(base: str, escenario: dict) -> None:
    pg.crear_entrenamiento(base, escenario["admin"])
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, escenario["ana"], "usuario")
        filas = conexion.execute("SELECT id FROM entrenamientos").fetchall()
    assert filas == []
