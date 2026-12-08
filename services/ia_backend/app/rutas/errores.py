"""Traducción de errores de negocio a respuestas HTTP con el formato común."""

from __future__ import annotations

from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from comun.autorizacion import instalar_manejadores_de_autorizacion
from comun.http import respuesta_de_error
from entrenamiento_nutriscore import ModeloNoConfiableError

from ..dominio.errores import (
    EntradaInvalidaError,
    ErrorDeIa,
    ModeloNoActivableError,
    ModeloNoEncontradoError,
    PrediccionNoEncontradaError,
    ResultadoRealYaRegistradoError,
    SinModeloActivoError,
)

ERRORES: dict[type[ErrorDeIa], tuple[int, str, str]] = {
    SinModeloActivoError: (
        503,
        "SIN_MODELO_ACTIVO",
        "Todavía no hay un modelo activo: un administrador debe cargar datos y entrenar.",
    ),
    EntradaInvalidaError: (422, "ENTRADA_INVALIDA", "Los datos del producto no son válidos."),
    PrediccionNoEncontradaError: (404, "PREDICCION_NO_ENCONTRADA", "No existe esa predicción."),
    ResultadoRealYaRegistradoError: (
        409,
        "RESULTADO_REAL_YA_REGISTRADO",
        "El resultado real de esta predicción ya fue registrado.",
    ),
    ModeloNoEncontradoError: (404, "MODELO_NO_ENCONTRADO", "No existe ese modelo."),
    ModeloNoActivableError: (
        409,
        "MODELO_NO_ACTIVABLE",
        "Solo se puede activar un modelo aprobado o uno que ya estuvo activo.",
    ),
}


def instalar_manejadores(app: FastAPI) -> None:
    async def error_de_ia(_: Request, crudo: Exception) -> JSONResponse:
        exc = cast(ErrorDeIa, crudo)
        estado, codigo, mensaje = ERRORES.get(
            type(exc), (500, "ERROR_INTERNO", "Error interno del servidor.")
        )
        detalles = None
        if isinstance(exc, EntradaInvalidaError):
            detalles = [{"mensaje": motivo} for motivo in exc.motivos]
        return respuesta_de_error(estado, codigo, mensaje, detalles=detalles)

    async def modelo_no_confiable(_: Request, crudo: Exception) -> JSONResponse:
        return respuesta_de_error(
            422,
            "MODELO_NO_CONFIABLE",
            "El modelo no pasó la verificación (hash, librerías o muestra de control).",
            detalles=[{"mensaje": str(crudo)}],
        )

    app.add_exception_handler(ErrorDeIa, error_de_ia)
    app.add_exception_handler(ModeloNoConfiableError, modelo_no_confiable)
    instalar_manejadores_de_autorizacion(app)
