"""Traducción de errores de negocio a respuestas HTTP con el formato común."""

from __future__ import annotations

from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from comun.autorizacion import instalar_manejadores_de_autorizacion
from comun.http import respuesta_de_error

from ..dominio.errores import (
    ArchivoDemasiadoGrandeError,
    ArchivoRechazadoError,
    CargaNoEncontradaError,
    DatosInsuficientesParaEntrenarError,
    EntrenamientoEnCursoError,
    EntrenamientoNoEncontradoError,
    ErrorDeEntrenamiento,
    NombreDeArchivoInvalidoError,
    OpcionesInvalidasError,
    SubidaInterrumpidaError,
)

ERRORES: dict[type[ErrorDeEntrenamiento], tuple[int, str, str]] = {
    NombreDeArchivoInvalidoError: (
        422,
        "NOMBRE_DE_ARCHIVO_INVALIDO",
        "El archivo debe tener extensión .csv.",
    ),
    SubidaInterrumpidaError: (
        400,
        "SUBIDA_INTERRUMPIDA",
        "La subida se cortó antes de terminar. Vuelve a intentarlo.",
    ),
    CargaNoEncontradaError: (404, "CARGA_NO_ENCONTRADA", "No existe esa carga."),
    EntrenamientoNoEncontradoError: (
        404,
        "ENTRENAMIENTO_NO_ENCONTRADO",
        "No existe ese entrenamiento.",
    ),
    EntrenamientoEnCursoError: (
        409,
        "ENTRENAMIENTO_EN_CURSO",
        "Ya hay un entrenamiento en curso. Espera a que termine.",
    ),
}


def instalar_manejadores(app: FastAPI) -> None:
    async def error_de_entrenamiento(_: Request, crudo: Exception) -> JSONResponse:
        exc = cast(ErrorDeEntrenamiento, crudo)
        if isinstance(exc, ArchivoRechazadoError):
            return respuesta_de_error(
                422,
                "ARCHIVO_RECHAZADO",
                f"No se pudo leer el archivo: {exc.motivo}",
                detalles=[{"carga_id": exc.carga_id}],
            )
        if isinstance(exc, ArchivoDemasiadoGrandeError):
            return respuesta_de_error(
                413, "ARCHIVO_DEMASIADO_GRANDE", f"El archivo supera {exc.maximo_mb} MB."
            )
        if isinstance(exc, OpcionesInvalidasError | DatosInsuficientesParaEntrenarError):
            codigo = (
                "OPCIONES_INVALIDAS"
                if isinstance(exc, OpcionesInvalidasError)
                else "DATOS_INSUFICIENTES"
            )
            return respuesta_de_error(422, codigo, str(exc))
        estado, codigo, mensaje = ERRORES.get(
            type(exc), (500, "ERROR_INTERNO", "Error interno del servidor.")
        )
        return respuesta_de_error(estado, codigo, mensaje)

    app.add_exception_handler(ErrorDeEntrenamiento, error_de_entrenamiento)
    instalar_manejadores_de_autorizacion(app)
