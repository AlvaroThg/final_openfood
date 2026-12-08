"""Punto de entrada de la API de retrain_service.

En el contenedor:
    uvicorn retrain_service.app.main:crear_aplicacion --factory --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from comun.http import (
    MiddlewareDeSolicitud,
    instalar_documentacion,
    instalar_manejadores_de_errores,
)
from comun.registros import configurar_registros

from .configuracion import Configuracion
from .contenedor import Contenedor, armar_contenedor
from .rutas.cargas import router as rutas_cargas
from .rutas.entrenamientos import router as rutas_entrenamientos
from .rutas.errores import instalar_manejadores

VERSION = "2.0.0"
DESCRIPCION = """
Datos y entrenamiento (solo **admin**).

1. `POST /cargas` sube un CSV: cada fila se revisa contra la base y queda nueva, duplicada o
   inválida. El primer entrenamiento necesita al menos una carga.
2. `POST /entrenamientos` deja un pedido en la cola; un proceso aparte (el trabajador) lo
   ejecuta y guarda el modelo con sus métricas en la base de datos.
3. `GET /entrenamientos/{id}` muestra en qué etapa va.
"""


def crear_aplicacion(contenedor: Contenedor | None = None) -> FastAPI:
    if contenedor is None:
        config = Configuracion.desde_entorno()
        configurar_registros("retrain_api", config.nivel_log)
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
        title="OpenFood NutriScore · Datos y entrenamiento",
        version=VERSION,
        description=DESCRIPCION,
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_tags=[
            {"name": "Datos", "description": "Cargas de CSV y resumen de la base."},
            {"name": "Entrenamiento", "description": "Pedir y seguir entrenamientos."},
            {"name": "Salud", "description": "Estado del servicio."},
        ],
    )
    app.state.contenedor = c
    instalar_documentacion(app, c.config.prefijo_publico)
    app.state.buscar_clave = c.buscar_clave
    instalar_manejadores_de_errores(app)
    instalar_manejadores(app)
    app.include_router(rutas_cargas)
    app.include_router(rutas_entrenamientos)
    app.add_middleware(MiddlewareDeSolicitud)
    return app
