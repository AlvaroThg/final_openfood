"""Punto de entrada de ia_backend.

En el contenedor:  uvicorn app.main:crear_aplicacion --factory --host 0.0.0.0 --port 8000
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
from .rutas.errores import instalar_manejadores
from .rutas.modelos import router as rutas_modelos
from .rutas.predicciones import router as rutas_predicciones

VERSION = "2.0.0"
DESCRIPCION = """
Predice el **Nutri-Score (A–E)** de un producto a partir de su información nutricional.

1. Inicia sesión en `/auth/iniciar-sesion` (auth_service) y copia el `token_acceso`.
2. Pulsa **Authorize** y pégalo.
3. Prueba `POST /predicciones` con el ejemplo.

Cada predicción se guarda con el modelo exacto que la hizo. Si luego escribes el resultado
real (`PUT /predicciones/{id}/resultado-real`), esa fila también sirve para reentrenar.
"""


def crear_aplicacion(contenedor: Contenedor | None = None) -> FastAPI:
    if contenedor is None:
        config = Configuracion.desde_entorno()
        configurar_registros("ia_backend", config.nivel_log)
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
        title="OpenFood NutriScore · Predicciones",
        version=VERSION,
        description=DESCRIPCION,
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_tags=[
            {"name": "Predicciones", "description": "Predecir, historial y resultado real."},
            {"name": "Modelo", "description": "Qué datos acepta y qué modelo responde."},
            {"name": "Administración", "description": "Solo admin: ver y activar modelos."},
            {"name": "Interno", "description": "Solo para retrain_service."},
            {"name": "Salud", "description": "Estado del servicio."},
        ],
    )
    app.state.contenedor = c
    instalar_documentacion(app, c.config.prefijo_publico)
    app.state.buscar_clave = c.buscar_clave
    instalar_manejadores_de_errores(app)
    instalar_manejadores(app)
    app.include_router(rutas_predicciones)
    app.include_router(rutas_modelos)

    if c.config.origenes_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(c.config.origenes_cors),
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type", CABECERA_SOLICITUD],
            expose_headers=[CABECERA_SOLICITUD],
        )
    app.add_middleware(MiddlewareDeSolicitud)
    return app
