"""Ciclo de vida de un modelo en la base: estados válidos, quién cambia cada uno y auditoría."""

from __future__ import annotations

from uuid import UUID

import psycopg
import pytest

from tests.helpers import pg

pytestmark = pytest.mark.integration


@pytest.fixture
def admin(base: str) -> UUID:
    return pg.crear_usuario(base, "admin@ejemplo.com", "admin")


def _cambiar_estado(base: str, rol: str, modelo_id: int, estado: str) -> None:
    with pg.conectar(rol, base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        conexion.execute("UPDATE modelos SET estado = %s WHERE id = %s", (estado, modelo_id))


def _historial(base: str, modelo_id: int) -> list[tuple[str | None, str, str]]:
    with pg.conectar("lector", base) as conexion:
        filas = conexion.execute(
            "SELECT estado_anterior, estado_nuevo, usuario_bd FROM historial_modelos"
            " WHERE modelo_id = %s ORDER BY id",
            (modelo_id,),
        ).fetchall()
    return [(f["estado_anterior"], f["estado_nuevo"], f["usuario_bd"]) for f in filas]


def test_un_modelo_nuevo_empieza_como_candidato(base: str, admin: UUID) -> None:
    entrenamiento = pg.crear_entrenamiento(base, admin)
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        with pytest.raises(psycopg.errors.CheckViolation):
            conexion.execute(
                "INSERT INTO modelos (entrenamiento_id, algoritmo, hiperparametros, estado)"
                " VALUES (%s, 'lightgbm', '{}', 'activo')",
                (entrenamiento,),
            )


def test_no_se_salta_la_evaluacion(base: str, admin: UUID) -> None:
    modelo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    with pytest.raises(psycopg.errors.CheckViolation):
        _cambiar_estado(base, "app_entrenamiento", modelo, "aprobado")


def test_no_se_aprueba_sin_archivo_ni_metricas(base: str, admin: UUID) -> None:
    modelo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    _cambiar_estado(base, "app_entrenamiento", modelo, "evaluando")
    with pytest.raises(psycopg.errors.CheckViolation):
        _cambiar_estado(base, "app_entrenamiento", modelo, "aprobado")


def test_solo_ia_backend_activa_modelos(base: str, admin: UUID) -> None:
    modelo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    pg.aprobar_modelo(base, modelo)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _cambiar_estado(base, "app_entrenamiento", modelo, "activo")
    _cambiar_estado(base, "app_ia", modelo, "activo")


def test_solo_puede_haber_un_modelo_activo(base: str, admin: UUID) -> None:
    pg.modelo_activo(base, admin)
    segundo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    pg.aprobar_modelo(base, segundo)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _cambiar_estado(base, "app_ia", segundo, "activo")


def test_un_modelo_evaluado_no_se_modifica(base: str, admin: UUID) -> None:
    modelo = pg.modelo_activo(base, admin)
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        with pytest.raises(psycopg.errors.CheckViolation):
            conexion.execute("UPDATE modelos SET f1_macro = 0.99 WHERE id = %s", (modelo,))


def test_cada_cambio_de_estado_queda_en_el_historial(base: str, admin: UUID) -> None:
    modelo = pg.modelo_activo(base, admin)
    _cambiar_estado(base, "app_ia", modelo, "archivado")
    assert _historial(base, modelo) == [
        (None, "candidato", "app_entrenamiento"),
        ("candidato", "evaluando", "app_entrenamiento"),
        ("evaluando", "aprobado", "app_entrenamiento"),
        ("aprobado", "activo", "app_ia"),
        ("activo", "archivado", "app_ia"),
    ]
