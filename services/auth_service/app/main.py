"""Punto de entrada de auth_service.

En el contenedor:  uvicorn app.main:crear_aplicacion --factory --host 0.0.0.0 --port 8000
En las pruebas:    crear_aplicacion(contenedor) con piezas en memoria o con Postgres de prueba.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from comun.http import (
    CABECERA_SOLICITUD,
    MiddlewareDeSolicitud,
    instalar_documentacion,
    instalar_manejadores_de_errores,
)
from comun.registros import configurar_registros

from .configuracion import Configuracion
from .contenedor import Contenedor, armar_contenedor
from .rutas.cuentas import router
from .rutas.errores import instalar_manejadores

VERSION = "2.0.0"
DESCRIPCION = """
Cuentas de usuario, inicio de sesión y emisión de tokens JWT firmados con **RS256**.

* El token de acceso dura 15 minutos y viaja en `Authorization: Bearer ...`.
* La sesión se renueva con una cookie `httpOnly`; cada renovación entrega un token nuevo y,
  si alguien reutiliza uno viejo, se cierra la sesión completa.
* Los demás servicios verifican los tokens con la clave pública de `/.well-known/jwks.json`.
"""


def crear_aplicacion(contenedor: Contenedor | None = None) -> FastAPI:
    if contenedor is None:
        config = Configuracion.desde_entorno()
        configurar_registros("auth_service", config.nivel_log)
        contenedor = armar_contenedor(config)
    c = contenedor

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        c.al_arrancar()
        try:
            yield
        finally:
            c.al_detener()

    app = FastAPI(
        title="OpenFood NutriScore · Autenticación",
        version=VERSION,
        description=DESCRIPCION,
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_tags=[
            {"name": "Cuentas", "description": "Registro, inicio y cierre de sesión."},
            {"name": "Interno", "description": "Solo para otros servicios de la plataforma."},
            {"name": "Salud", "description": "Estado del servicio."},
        ],
    )
    app.state.contenedor = c
    instalar_documentacion(app, c.config.prefijo_publico)
    instalar_manejadores_de_errores(app)
    instalar_manejadores(app)
    app.include_router(router)

    if c.config.origenes_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(c.config.origenes_cors),
            allow_credentials=True,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type", CABECERA_SOLICITUD],
            expose_headers=[CABECERA_SOLICITUD],
        )
    # El último middleware agregado es el más externo: el id de solicitud envuelve todo.
    app.add_middleware(MiddlewareDeSolicitud)
    return app
