"""comun.base_datos.transaccion: el contexto de RLS vive solo dentro de la transacción."""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
import pytest

from comun.base_datos import Pool, crear_pool, transaccion
from comun.registros import solicitud_actual
from tests.helpers import pg

pytestmark = pytest.mark.integration

LEER_CONTEXTO = "SELECT usuario_actual() AS usuario, rol_actual() AS rol, solicitud_actual() AS sol"


@pytest.fixture
def pool(base: str) -> Iterator[Pool]:
    # Una sola conexión: así la segunda transacción reutiliza la misma, como en producción.
    pool = crear_pool(pg.url_de("app_ia", base), nombre="prueba_transacciones", maximo=1)
    pool.open(wait=True, timeout=10)
    try:
        yield pool
    finally:
        pool.close()


def test_fija_el_contexto_de_la_solicitud(pool: Pool) -> None:
    usuario = "11111111-1111-1111-1111-111111111111"
    marca = solicitud_actual.set("abc-123")
    try:
        with transaccion(pool, usuario_id=usuario, rol="usuario") as conexion:
            fila = conexion.execute(LEER_CONTEXTO).fetchone()
    finally:
        solicitud_actual.reset(marca)
    assert fila is not None
    assert (str(fila["usuario"]), fila["rol"], fila["sol"]) == (usuario, "usuario", "abc-123")


def test_una_conexion_reutilizada_no_hereda_el_usuario_anterior(pool: Pool) -> None:
    with transaccion(pool, usuario_id="11111111-1111-1111-1111-111111111111", rol="admin"):
        pass
    with transaccion(pool) as conexion:
        fila = conexion.execute(LEER_CONTEXTO).fetchone()
    assert fila == {"usuario": None, "rol": None, "sol": None}


def test_un_error_deshace_todo(pool: Pool, base: str) -> None:
    admin = pg.crear_usuario(base, "docente@ejemplo.com", "admin")
    modelo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    with (
        pytest.raises(psycopg.errors.CheckViolation),
        transaccion(pool, rol="servicio") as conexion,
    ):
        conexion.execute("SELECT 1")
        # app_ia no puede saltarse la evaluación: el trigger lo rechaza y nada queda a medias.
        conexion.execute("UPDATE modelos SET estado = 'activo' WHERE id = %s", (modelo,))
    with pg.conectar("lector", base) as conexion:
        fila = conexion.execute("SELECT estado FROM modelos WHERE id = %s", (modelo,)).fetchone()
    assert fila == {"estado": "candidato"}


def test_una_excepcion_deshace_una_escritura_valida(pool: Pool, base: str) -> None:
    admin = pg.crear_usuario(base, "docente@ejemplo.com", "admin")
    modelo = pg.crear_modelo(base, pg.crear_entrenamiento(base, admin))
    pg.aprobar_modelo(base, modelo)
    with pytest.raises(RuntimeError), transaccion(pool, rol="servicio") as conexion:
        # Esta activación es válida (aprobado → activo) y se ejecuta; la excepción de Python
        # que viene después debe deshacerla.
        conexion.execute("UPDATE modelos SET estado = 'activo' WHERE id = %s", (modelo,))
        raise RuntimeError("falla después de escribir")
    with pg.conectar("lector", base) as conexion:
        fila = conexion.execute("SELECT estado FROM modelos WHERE id = %s", (modelo,)).fetchone()
    assert fila == {"estado": "aprobado"}
