"""Las migraciones crean el esquema completo y se pueden deshacer y volver a aplicar."""

from __future__ import annotations

import uuid

import pytest

from tests.helpers import pg

pytestmark = pytest.mark.integration


def _tablas(base: str) -> set[str]:
    with pg.conectar("app_migraciones", base) as conexion:
        filas = conexion.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    return {fila["tablename"] for fila in filas}


def test_el_esquema_tiene_las_tablas_del_sistema(base_migrada: str) -> None:
    assert set(pg.TABLAS) <= _tablas(base_migrada)


def test_deshacer_y_volver_a_migrar_deja_el_mismo_esquema(servidor_pg: None) -> None:
    nombre = f"nutriscore_ida_vuelta_{uuid.uuid4().hex[:8]}"
    pg.crear_base(nombre)
    try:
        pg.migrar(nombre)
        antes = _tablas(nombre)
        pg.deshacer(nombre)
        assert not set(pg.TABLAS) & _tablas(nombre)
        pg.migrar(nombre)
        assert _tablas(nombre) == antes
    finally:
        pg.borrar_base(nombre)


def test_las_tablas_son_del_usuario_de_migraciones(base_migrada: str) -> None:
    with pg.conectar("app_migraciones", base_migrada) as conexion:
        duenos = conexion.execute(
            "SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    assert {fila["tableowner"] for fila in duenos} == {"app_migraciones"}
