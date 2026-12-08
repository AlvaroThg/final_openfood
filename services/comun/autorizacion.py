"""Autorización en FastAPI para los servicios que VERIFICAN tokens (ia_backend, retrain_service).

Uso:
    app.state.buscar_clave = ClienteJwks(url).buscar_clave
    instalar_manejadores_de_autorizacion(app)

    @router.post("/predicciones")
    def predecir(quien: Annotated[Identidad, Depends(exigir_rol(Rol.USUARIO, Rol.ADMIN))]): ...

El rol sale SIEMPRE del token verificado; nunca de un dato que envíe el cliente.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, cast
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from comun.http import ErrorHttp, respuesta_de_error
from comun.jwks import AutenticacionNoDisponibleError
from comun.tokens import (
    AUDIENCIA_API,
    BuscadorDeClave,
    Rol,
    TokenExpiradoError,
    TokenInvalidoError,
    verificar_token,
)

DESAFIO_BEARER = {"WWW-Authenticate": 'Bearer error="invalid_token"'}


@dataclass(frozen=True)
class Identidad:
    """Quién hace la petición, según el token verificado."""

    sujeto: str
    rol: Rol

    @property
    def usuario_id(self) -> UUID:
        """UUID del usuario. Solo existe en tokens de personas (usuario o admin)."""
        if self.rol is Rol.SERVICIO:
            raise ValueError("Un token de servicio no corresponde a un usuario")
        return UUID(self.sujeto)

    @property
    def es_admin(self) -> bool:
        return self.rol is Rol.ADMIN


# Declarado como esquema de seguridad: Swagger muestra el botón "Authorize" para pegar el token.
esquema_bearer = HTTPBearer(
    auto_error=False,
    scheme_name="Token de acceso",
    description="Pega el token_acceso que devuelve /auth/iniciar-sesion",
)
CredencialesBearer = Annotated[HTTPAuthorizationCredentials | None, Depends(esquema_bearer)]


def token_bearer(credenciales: HTTPAuthorizationCredentials | None) -> str:
    if credenciales is None or not credenciales.credentials.strip():
        raise ErrorHttp(
            401,
            "FALTA_TOKEN",
            "Inicia sesión para continuar.",
            cabeceras={"WWW-Authenticate": "Bearer"},
        )
    return credenciales.credentials.strip()


def exigir_rol(*roles: Rol, audiencia: str = AUDIENCIA_API) -> Callable[..., Identidad]:
    """Dependencia: verifica el token con la audiencia indicada y exige uno de los roles.

    401 si falta o no es válido; 403 si es válido pero el rol no alcanza.
    """
    permitidos = frozenset(roles)

    def dependencia(request: Request, credenciales: CredencialesBearer) -> Identidad:
        buscar_clave = cast(BuscadorDeClave, request.app.state.buscar_clave)
        datos = verificar_token(
            token_bearer(credenciales), buscar_clave=buscar_clave, audiencia=audiencia
        )
        if datos.rol not in permitidos:
            raise ErrorHttp(403, "SIN_PERMISO", "No tienes permiso para esta operación.")
        return Identidad(sujeto=datos.sujeto, rol=datos.rol)

    return dependencia


def instalar_manejadores_de_autorizacion(app: FastAPI) -> None:
    async def token_invalido(_: Request, crudo: Exception) -> JSONResponse:
        exc = cast(TokenInvalidoError, crudo)
        expirado = isinstance(exc, TokenExpiradoError)
        mensaje = "La sesión expiró." if expirado else "La sesión no es válida."
        return respuesta_de_error(401, exc.codigo, mensaje, cabeceras=DESAFIO_BEARER)

    async def autenticacion_caida(_: Request, __: Exception) -> JSONResponse:
        return respuesta_de_error(
            503,
            "AUTENTICACION_NO_DISPONIBLE",
            "No se pudo verificar la sesión. Intenta en unos segundos.",
        )

    app.add_exception_handler(TokenInvalidoError, token_invalido)
    app.add_exception_handler(AutenticacionNoDisponibleError, autenticacion_caida)
