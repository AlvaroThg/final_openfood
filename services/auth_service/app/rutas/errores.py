"""Traducción de errores de negocio a respuestas HTTP con el formato común.

`codigo` es el contrato con el frontend (estable). Los mensajes no revelan detalles internos:
un inicio de sesión fallido nunca dice si el email existe.
"""

from __future__ import annotations

from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from comun.autorizacion import instalar_manejadores_de_autorizacion
from comun.http import respuesta_de_error

from ..dominio.cuentas import LARGO_MAXIMO_CONTRASENA, LARGO_MINIMO_CONTRASENA
from ..dominio.errores import (
    ClienteInvalidoError,
    ConflictoAdminInicialError,
    ContrasenaDebilError,
    CredencialesInvalidasError,
    EmailInvalidoError,
    EmailYaRegistradoError,
    ErrorDeCuenta,
    NombreInvalidoError,
    SesionInvalidaError,
    SesionReutilizadaError,
    UsuarioNoEncontradoError,
)

ERRORES: dict[type[ErrorDeCuenta], tuple[int, str, str]] = {
    EmailInvalidoError: (422, "EMAIL_INVALIDO", "El email no tiene un formato válido."),
    NombreInvalidoError: (422, "NOMBRE_INVALIDO", "Escribe tu nombre (hasta 80 caracteres)."),
    ContrasenaDebilError: (
        422,
        "CONTRASENA_DEBIL",
        f"La contraseña debe tener entre {LARGO_MINIMO_CONTRASENA} y {LARGO_MAXIMO_CONTRASENA}"
        " caracteres.",
    ),
    EmailYaRegistradoError: (409, "EMAIL_YA_REGISTRADO", "Ya existe una cuenta con ese email."),
    CredencialesInvalidasError: (401, "CREDENCIALES_INVALIDAS", "Email o contraseña incorrectos."),
    SesionInvalidaError: (401, "SESION_INVALIDA", "La sesión expiró. Inicia sesión de nuevo."),
    SesionReutilizadaError: (
        401,
        "SESION_REUTILIZADA",
        "La sesión se cerró por seguridad. Inicia sesión de nuevo.",
    ),
    ClienteInvalidoError: (401, "CLIENTE_INVALIDO", "Credenciales de servicio inválidas."),
    UsuarioNoEncontradoError: (401, "TOKEN_INVALIDO", "La sesión no es válida."),
    ConflictoAdminInicialError: (500, "ERROR_INTERNO", "Error interno del servidor."),
}


def respuesta_para(exc: ErrorDeCuenta) -> JSONResponse:
    estado, codigo, mensaje = ERRORES.get(
        type(exc), (500, "ERROR_INTERNO", "Error interno del servidor.")
    )
    return respuesta_de_error(estado, codigo, mensaje)


def instalar_manejadores(app: FastAPI) -> None:
    async def error_de_cuenta(_: Request, exc: Exception) -> JSONResponse:
        return respuesta_para(cast(ErrorDeCuenta, exc))

    app.add_exception_handler(ErrorDeCuenta, error_de_cuenta)
    instalar_manejadores_de_autorizacion(app)
