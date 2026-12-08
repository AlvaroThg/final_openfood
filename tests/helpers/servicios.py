"""Arma las APIs de ia_backend y retrain_service contra la base de prueba.

En lugar de descargar el JWKS de auth_service, verifican con la clave del firmador de prueba:
el resto (rutas, casos de uso, repositorios, RLS) es el código real de producción.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient

from comun.base_datos import crear_pool, transaccion
from comun.tokens import Rol
from services.auth_service.app.adaptadores.firmador_jwt import FirmadorRs256
from services.auth_service.app.dominio.cuentas import Usuario
from tests.helpers import pg
from tests.helpers.claves import clave_privada_pem

FIRMADOR = FirmadorRs256(clave_privada_pem(), duracion_acceso_s=900, duracion_servicio_s=300)


def cabecera(usuario_id: uuid.UUID, rol: Rol) -> dict[str, str]:
    usuario = Usuario(usuario_id, "x@ejemplo.com", "X", "hash", rol, True)
    return {"Authorization": f"Bearer {FIRMADOR.token_de_acceso(usuario)}"}


@contextmanager
def api_de_entrenamiento(base: str) -> Iterator[TestClient]:
    from services.retrain_service.app.configuracion import Configuracion
    from services.retrain_service.app.contenedor import Contenedor
    from services.retrain_service.app.main import crear_aplicacion
    from services.retrain_service.app.repositorios.cargas import RepositorioDeCargasPostgres
    from services.retrain_service.app.repositorios.entrenamientos import (
        RepositorioDeEntrenamientosPostgres,
    )

    pool = crear_pool(pg.url_de("app_entrenamiento", base), nombre="prueba_entrenamiento")

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    contenedor = Contenedor.crear(
        Configuracion(url_base_datos=pg.url_de("app_entrenamiento", base)),
        cargas=RepositorioDeCargasPostgres(pool),
        entrenamientos=RepositorioDeEntrenamientosPostgres(pool),
        buscar_clave=FIRMADOR._buscar_clave,
        comprobar_base=comprobar_base,
        al_arrancar=lambda: pool.open(wait=True, timeout=10),
        al_detener=pool.close,
    )
    with TestClient(crear_aplicacion(contenedor)) as cliente:
        yield cliente
