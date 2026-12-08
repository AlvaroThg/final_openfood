"""HTTP común: id de solicitud, log de acceso y formato único de errores.

Formato de TODO error que sale de un servicio:

    {"error": {"codigo": "TOKEN_EXPIRADO", "mensaje": "texto para personas", "solicitud_id": "..."}}

- `codigo` es estable y es lo que interpreta el frontend; `mensaje` puede cambiar.
- Los errores de validación (422) traen `detalles` con dónde y por qué, pero NUNCA el valor
  recibido: FastAPI lo devuelve por defecto y podría mostrar una contraseña.
- Un error inesperado responde 500 genérico; el detalle queda en el log, no en la respuesta.
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Mapping
from typing import Any, cast

import psycopg
import psycopg_pool
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from comun.registros import solicitud_actual

CABECERA_SOLICITUD = "X-Request-ID"  # nombre de cabecera estándar de facto; no se traduce
_SOLICITUD_VALIDA = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_CODIGOS_HTTP = {
    400: "SOLICITUD_INVALIDA",
    401: "NO_AUTENTICADO",
    403: "SIN_PERMISO",
    404: "NO_ENCONTRADO",
    405: "METODO_NO_PERMITIDO",
    409: "CONFLICTO",
    413: "ARCHIVO_DEMASIADO_GRANDE",
    415: "TIPO_NO_SOPORTADO",
    429: "DEMASIADAS_PETICIONES",
}

# Los errores que genera el propio framework (ruta inexistente, JSON mal formado...) vienen en
# inglés; se reemplazan por estos mensajes para que toda la API responda en español.
_MENSAJES_HTTP = {
    400: "No se pudo leer la solicitud. Revisa que el cuerpo sea un JSON válido.",
    401: "Inicia sesión para continuar.",
    403: "No tienes permiso para hacer esto.",
    404: "No existe esa ruta.",
    405: "Ese método no está permitido en esta ruta.",
    413: "El cuerpo de la solicitud es demasiado grande.",
    415: "Tipo de contenido no soportado.",
    429: "Demasiadas peticiones. Espera un momento.",
}

# Mensajes de validación de Pydantic en español, por tipo de error. Las llaves {ge}, {le}...
# se completan con el contexto que entrega Pydantic.
_MENSAJES_VALIDACION = {
    "missing": "Falta este dato.",
    "extra_forbidden": "Este campo no está permitido.",
    "greater_than_equal": "Debe ser mayor o igual a {ge}.",
    "greater_than": "Debe ser mayor que {gt}.",
    "less_than_equal": "Debe ser menor o igual a {le}.",
    "less_than": "Debe ser menor que {lt}.",
    "float_parsing": "Debe ser un número.",
    "float_type": "Debe ser un número.",
    "int_parsing": "Debe ser un número entero.",
    "int_type": "Debe ser un número entero.",
    "bool_parsing": "Debe ser verdadero o falso.",
    "string_type": "Debe ser texto.",
    "string_too_short": "Debe tener al menos {min_length} caracteres.",
    "string_too_long": "Debe tener como máximo {max_length} caracteres.",
    "string_pattern_mismatch": "El formato no es válido.",
    "literal_error": "Debe ser uno de: {expected}.",
    "enum": "Debe ser uno de: {expected}.",
    "json_invalid": "El cuerpo no es un JSON válido.",
    "dict_type": "Debe ser un objeto JSON.",
    "uuid_parsing": "Debe ser un identificador válido.",
    "finite_number": "Debe ser un número finito.",
}


def mensaje_de_validacion(error: Mapping[str, object]) -> str:
    """Traduce un error de Pydantic; si el tipo no está en la tabla, deja el original."""
    plantilla = _MENSAJES_VALIDACION.get(str(error.get("type", "")))
    if plantilla is None:
        return str(error.get("msg", ""))
    contexto = error.get("ctx")
    valores = {
        clave: int(valor) if isinstance(valor, float) and valor.is_integer() else valor
        for clave, valor in (contexto.items() if isinstance(contexto, dict) else ())
    }
    try:
        return plantilla.format(**valores)
    except (KeyError, IndexError):
        return str(error.get("msg", ""))


log_accesos = logging.getLogger("http.accesos")
log_errores = logging.getLogger("http.errores")


class ErrorHttp(Exception):
    """Error que se convierte tal cual en una respuesta HTTP con el formato común."""

    def __init__(
        self,
        estado: int,
        codigo: str,
        mensaje: str,
        *,
        cabeceras: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(mensaje)
        self.estado = estado
        self.codigo = codigo
        self.mensaje = mensaje
        self.cabeceras = dict(cabeceras or {})


def respuesta_de_error(
    estado: int,
    codigo: str,
    mensaje: str,
    *,
    cabeceras: Mapping[str, str] | None = None,
    detalles: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    cuerpo: dict[str, Any] = {
        "codigo": codigo,
        "mensaje": mensaje,
        "solicitud_id": solicitud_actual.get(),
    }
    if detalles is not None:
        cuerpo["detalles"] = detalles
    return JSONResponse({"error": cuerpo}, status_code=estado, headers=dict(cabeceras or {}))


class MiddlewareDeSolicitud:
    """Middleware ASGI: asigna el id de solicitud, lo devuelve y registra el acceso.

    - Reutiliza el X-Request-ID que llega si es válido (así se sigue una operación de un
      servicio a otro); si no, genera uno nuevo.
    - Si una excepción escapa de la aplicación, responde 500 con el formato común y la
      registra con su traza.
    - Registra método, ruta, estado y duración. Nunca la query string ni las cabeceras.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        recibido = _cabecera(scope, CABECERA_SOLICITUD)
        valido = recibido is not None and _SOLICITUD_VALIDA.fullmatch(recibido) is not None
        solicitud_id = recibido if valido and recibido else uuid.uuid4().hex
        marca = solicitud_actual.set(solicitud_id)
        inicio = time.perf_counter()
        estado = 500
        respuesta_iniciada = False

        async def enviar(mensaje: Message) -> None:
            nonlocal estado, respuesta_iniciada
            if mensaje["type"] == "http.response.start":
                respuesta_iniciada = True
                estado = mensaje["status"]
                MutableHeaders(scope=mensaje).append(CABECERA_SOLICITUD, solicitud_id)
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        except Exception:
            log_errores.exception("error_no_controlado")
            if not respuesta_iniciada:
                respuesta = respuesta_de_error(500, "ERROR_INTERNO", "Error interno del servidor.")
                await respuesta(scope, receive, enviar)
        finally:
            log_accesos.info(
                "solicitud",
                extra={
                    "metodo": scope["method"],
                    "ruta": scope["path"],
                    "estado": estado,
                    "duracion_ms": round((time.perf_counter() - inicio) * 1000, 1),
                },
            )
            solicitud_actual.reset(marca)


def instalar_manejadores_de_errores(app: FastAPI) -> None:
    """Registra los manejadores que producen el formato común de errores."""

    # Cada manejador se registra solo para su clase, por eso el cast es seguro.
    async def error_http(_: Request, exc: Exception) -> JSONResponse:
        error = cast(ErrorHttp, exc)
        return respuesta_de_error(
            error.estado, error.codigo, error.mensaje, cabeceras=error.cabeceras
        )

    async def error_de_validacion(_: Request, exc: Exception) -> JSONResponse:
        detalles = [
            {
                "campo": [str(parte) for parte in err.get("loc", ())],
                "mensaje": mensaje_de_validacion(err),
                "tipo": err.get("type", ""),
            }
            for err in cast(RequestValidationError, exc).errors()
        ]
        return respuesta_de_error(
            422, "DATOS_INVALIDOS", "Los datos enviados no son válidos.", detalles=detalles
        )

    async def error_de_starlette(_: Request, crudo: Exception) -> JSONResponse:
        exc = cast(StarletteHTTPException, crudo)
        codigo = _CODIGOS_HTTP.get(exc.status_code, "ERROR_HTTP")
        mensaje = _MENSAJES_HTTP.get(exc.status_code, "La solicitud no se pudo completar.")
        return respuesta_de_error(exc.status_code, codigo, mensaje, cabeceras=exc.headers)

    async def base_no_disponible(_: Request, exc: Exception) -> JSONResponse:
        log_errores.warning("base_de_datos_no_disponible", extra={"tipo_error": type(exc).__name__})
        return respuesta_de_error(
            503, "BASE_NO_DISPONIBLE", "La base de datos no está disponible. Intenta de nuevo."
        )

    app.add_exception_handler(ErrorHttp, error_http)
    app.add_exception_handler(RequestValidationError, error_de_validacion)
    app.add_exception_handler(StarletteHTTPException, error_de_starlette)
    app.add_exception_handler(psycopg.OperationalError, base_no_disponible)
    app.add_exception_handler(psycopg_pool.PoolTimeout, base_no_disponible)


def _cabecera(scope: Scope, nombre: str) -> str | None:
    buscada = nombre.lower().encode("latin-1")
    for clave, valor in scope.get("headers", ()):
        if clave == buscada:
            texto: str = valor.decode("latin-1")
            return texto
    return None


def instalar_documentacion(app: FastAPI, prefijo_publico: str) -> None:
    """Swagger en /docs, pensado para verse a través del proxy del frontend.

    El navegador ve cada servicio bajo un prefijo (por ejemplo /api/ia); el servicio recibe las
    rutas sin él. Por eso el documento OpenAPI declara ese prefijo como servidor y la página de
    Swagger pide el OpenAPI con el prefijo: así "Try it out" llega al servicio correcto.
    La app debe crearse con docs_url=None y redoc_url=None.
    """
    app.servers = [{"url": prefijo_publico or "/"}]

    @app.get("/docs", include_in_schema=False)
    def documentacion() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=f"{prefijo_publico}/openapi.json",
            title=f"{app.title} · Swagger",
            swagger_ui_parameters={"persistAuthorization": True, "displayRequestDuration": True},
        )
