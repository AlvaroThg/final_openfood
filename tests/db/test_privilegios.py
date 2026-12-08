"""Cada servicio tiene solo los permisos que necesita (mínimo privilegio)."""

from __future__ import annotations

import psycopg
import pytest

from tests.helpers import pg

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("rol", pg.ROLES)
def test_ningun_rol_es_superusuario_ni_salta_la_rls(base: str, rol: str) -> None:
    with pg.conectar(rol, base) as conexion:
        fila = conexion.execute(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb"
            " FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
    assert fila == {
        "rolsuper": False,
        "rolbypassrls": False,
        "rolcreaterole": False,
        "rolcreatedb": rol == "app_migraciones" and fila["rolcreatedb"],
    }


@pytest.mark.parametrize(
    ("rol", "consulta"),
    [
        ("app_ia", "SELECT contrasena_hash FROM usuarios"),
        ("app_ia", "SELECT * FROM sesiones"),
        ("app_ia", "SELECT * FROM cargas_csv"),
        ("app_entrenamiento", "SELECT contrasena_hash FROM usuarios"),
        ("app_entrenamiento", "SELECT * FROM sesiones"),
        ("app_autenticacion", "SELECT * FROM productos"),
        ("app_autenticacion", "SELECT * FROM modelos"),
        ("lector", "SELECT contrasena_hash FROM usuarios"),
        ("lector", "SELECT * FROM sesiones"),
    ],
)
def test_un_servicio_no_lee_lo_que_no_le_corresponde(base: str, rol: str, consulta: str) -> None:
    with pg.conectar(rol, base) as conexion, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion.execute(consulta)


@pytest.mark.parametrize("rol", ["app_ia", "app_entrenamiento", "lector"])
def test_nadie_escribe_la_auditoria_a_mano(base: str, rol: str) -> None:
    with pg.conectar(rol, base) as conexion, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion.execute(
            "INSERT INTO historial_modelos (modelo_id, estado_nuevo, usuario_bd)"
            " VALUES (1, 'activo', 'yo')"
        )


@pytest.mark.parametrize("rol", ["app_ia", "app_entrenamiento"])
def test_los_servicios_no_borran_productos(base: str, rol: str) -> None:
    with pg.conectar(rol, base) as conexion, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion.execute("DELETE FROM productos")


def test_el_lector_no_puede_escribir(base: str) -> None:
    with (
        pg.conectar("lector", base) as conexion,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conexion.execute("UPDATE modelos SET estado = 'activo'")
