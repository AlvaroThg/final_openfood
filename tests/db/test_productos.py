"""Reglas de la tabla productos: duplicados por código, coherencia y resultado real."""

from __future__ import annotations

from uuid import UUID

import psycopg
import pytest

from tests.helpers import pg

pytestmark = pytest.mark.integration

INSERTAR_FILA_CSV = (
    "INSERT INTO productos (origen, carga_id, usuario_id, codigo, energia_kj, grasas_g,"
    " grasas_saturadas_g, azucares_g, proteinas_g, sal_g, nutriscore_real)"
    " VALUES ('carga_csv', %(carga)s, %(usuario)s, %(codigo)s, 500, %(grasas)s, %(saturadas)s,"
    " 3, 4, 0.2, 'B')"
)


@pytest.fixture
def admin(base: str) -> UUID:
    return pg.crear_usuario(base, "admin@ejemplo.com", "admin")


def _cargar(base: str, admin: UUID, codigo: str, grasas: float = 5, saturadas: float = 1) -> None:
    carga = pg.crear_carga(base, admin)
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, admin, "admin")
        conexion.execute(
            INSERTAR_FILA_CSV,
            {
                "carga": carga,
                "usuario": admin,
                "codigo": codigo,
                "grasas": grasas,
                "saturadas": saturadas,
            },
        )


def test_un_codigo_se_carga_por_csv_una_sola_vez(base: str, admin: UUID) -> None:
    _cargar(base, admin, "7790001")
    with pytest.raises(psycopg.errors.UniqueViolation):
        _cargar(base, admin, "7790001")


def test_la_base_rechaza_datos_incoherentes(base: str, admin: UUID) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        _cargar(base, admin, "7790002", grasas=1, saturadas=9)


def test_el_codigo_solo_tiene_digitos(base: str, admin: UUID) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        _cargar(base, admin, "ABC-123")


def test_el_resultado_real_se_registra_una_sola_vez(base: str, admin: UUID) -> None:
    usuario = pg.crear_usuario(base, "ana@ejemplo.com")
    prediccion = pg.crear_prediccion(base, usuario, pg.modelo_activo(base, admin))
    registrar = (
        "UPDATE productos SET nutriscore_real = %s, real_registrado_en = now() WHERE id = %s"
    )
    with pg.conectar("app_ia", base) as conexion:
        pg.con_contexto(conexion, usuario, "usuario")
        conexion.execute(registrar, ("C", prediccion))
        with pytest.raises(psycopg.errors.CheckViolation):
            conexion.execute(registrar, ("A", prediccion))


def test_una_prediccion_no_cambia_sus_nutrientes(base: str, admin: UUID) -> None:
    usuario = pg.crear_usuario(base, "ana@ejemplo.com")
    prediccion = pg.crear_prediccion(base, usuario, pg.modelo_activo(base, admin))
    with pg.conectar("app_ia", base) as conexion:
        pg.con_contexto(conexion, usuario, "usuario")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conexion.execute("UPDATE productos SET sal_g = 9 WHERE id = %s", (prediccion,))
