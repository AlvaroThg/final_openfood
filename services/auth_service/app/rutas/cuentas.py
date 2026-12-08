"""Endpoints de auth_service.

    POST /auth/registro             crea una cuenta con rol usuario                     201
    POST /auth/iniciar-sesion       token de acceso en el cuerpo + sesión en una cookie 200
    POST /auth/renovar-sesion       rota la sesión (cookie) y entrega un token nuevo    200
    POST /auth/cerrar-sesion        cierra la sesión y borra la cookie                  204
    GET  /auth/usuario-actual       datos del usuario del token                         200
    POST /auth/token-servicio       token para otro servicio (interno)                  200
    GET  /.well-known/jwks.json     clave pública para verificar los tokens             200
    GET  /health                    vivo y con base de datos                            200 | 503

Cookie de la sesión: httpOnly (JavaScript no la lee), SameSite=Strict (no viaja en peticiones
de otros sitios: evita CSRF), Path=/auth (solo viaja a estos endpoints) y Secure.
Las respuestas con tokens llevan Cache-Control: no-store.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import JSONResponse

from comun.autorizacion import CredencialesBearer, token_bearer
from comun.http import ErrorHttp
from comun.limite_peticiones import LimitadorDeVentana

from ..casos_de_uso.cuentas import SesionEmitida
from ..configuracion import Configuracion
from ..contenedor import Contenedor
from ..dominio.errores import SesionInvalidaError, SesionReutilizadaError
from ..esquemas.cuentas import (
    CredencialesDeServicio,
    InicioDeSesion,
    Jwks,
    Registro,
    RespuestaDeError,
    Salud,
    Token,
    UsuarioPublico,
)
from .errores import respuesta_para

COOKIE_SESION = "sesion"
RUTA_COOKIE = "/auth"  # se antepone el prefijo público (config.prefijo_publico)
SIN_CACHE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

router = APIRouter()
_ERRORES: dict[int | str, dict[str, Any]] = {
    401: {"model": RespuestaDeError},
    422: {"model": RespuestaDeError},
    429: {"model": RespuestaDeError},
}


def contenedor(request: Request) -> Contenedor:
    c: Contenedor = request.app.state.contenedor
    return c


ContenedorDep = Annotated[Contenedor, Depends(contenedor)]
CookieSesion = Annotated[str | None, Cookie(alias=COOKIE_SESION)]


def ip_del_cliente(request: Request, proxies_de_confianza: int) -> str:
    """IP del cliente. Sin proxies de confianza, la del par TCP. Con N proxies, cada uno agrega
    a X-Forwarded-For la IP de quien le habló: el cliente real es el N-ésimo desde el final
    (lo anterior pudo escribirlo el propio cliente)."""
    directa = request.client.host if request.client else "desconocida"
    if proxies_de_confianza <= 0:
        return directa
    cadena = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    return cadena[-proxies_de_confianza] if len(cadena) >= proxies_de_confianza else directa


def limitar(limitador: LimitadorDeVentana, clave: str) -> None:
    decision = limitador.registrar(clave)
    if not decision.permitido:
        raise ErrorHttp(
            429,
            "DEMASIADAS_PETICIONES",
            "Demasiados intentos. Espera un momento antes de volver a intentar.",
            cabeceras={"Retry-After": str(decision.reintentar_en_s)},
        )


def guardar_cookie(respuesta: Response, sesion: SesionEmitida, config: Configuracion) -> None:
    respuesta.set_cookie(
        COOKIE_SESION,
        sesion.token_renovacion,
        max_age=config.duracion_sesion_s,
        path=config.prefijo_publico + RUTA_COOKIE,
        secure=config.cookie_segura,
        httponly=True,
        samesite="strict",
    )


def borrar_cookie(respuesta: Response, config: Configuracion) -> None:
    respuesta.delete_cookie(
        COOKIE_SESION,
        path=config.prefijo_publico + RUTA_COOKIE,
        secure=config.cookie_segura,
        httponly=True,
        samesite="strict",
    )


def _publico(usuario: Any) -> UsuarioPublico:
    return UsuarioPublico(
        id=usuario.id, email=usuario.email, nombre=usuario.nombre, rol=usuario.rol.value
    )


@router.post(
    "/auth/registro",
    status_code=201,
    response_model=UsuarioPublico,
    responses={409: {"model": RespuestaDeError}, **_ERRORES},
    tags=["Cuentas"],
    summary="Crear una cuenta (rol usuario)",
)
def registrar(datos: Registro, request: Request, c: ContenedorDep) -> UsuarioPublico:
    limitar(c.registros_por_ip, ip_del_cliente(request, c.config.proxies_de_confianza))
    return _publico(c.cuentas.registrar(datos.email, datos.nombre, datos.contrasena))


@router.post(
    "/auth/iniciar-sesion",
    response_model=Token,
    responses=_ERRORES,
    tags=["Cuentas"],
    summary="Iniciar sesión",
)
def iniciar_sesion(
    datos: InicioDeSesion, request: Request, respuesta: Response, c: ContenedorDep
) -> Token:
    limitar(c.inicios_por_ip, ip_del_cliente(request, c.config.proxies_de_confianza))
    limitar(c.inicios_por_email, datos.email.strip().lower())
    sesion = c.cuentas.iniciar_sesion(datos.email, datos.contrasena)
    guardar_cookie(respuesta, sesion, c.config)
    respuesta.headers.update(SIN_CACHE)
    return Token(token_acceso=sesion.token_acceso, expira_en_s=sesion.expira_en_s)


@router.post(
    "/auth/renovar-sesion",
    response_model=Token,
    responses=_ERRORES,
    tags=["Cuentas"],
    summary="Renovar el token de acceso (usa la cookie de sesión)",
)
def renovar_sesion(
    respuesta: Response, c: ContenedorDep, sesion: CookieSesion = None
) -> Token | JSONResponse:
    try:
        emitida = c.cuentas.renovar_sesion(sesion)
    except (SesionInvalidaError, SesionReutilizadaError) as exc:
        # La cookie ya no sirve: se borra para que el navegador deje de enviarla.
        error = respuesta_para(exc)
        borrar_cookie(error, c.config)
        return error
    guardar_cookie(respuesta, emitida, c.config)
    respuesta.headers.update(SIN_CACHE)
    return Token(token_acceso=emitida.token_acceso, expira_en_s=emitida.expira_en_s)


@router.post(
    "/auth/cerrar-sesion",
    status_code=204,
    response_class=Response,
    tags=["Cuentas"],
    summary="Cerrar sesión",
)
def cerrar_sesion(c: ContenedorDep, sesion: CookieSesion = None) -> Response:
    c.cuentas.cerrar_sesion(sesion)
    respuesta = Response(status_code=204)
    borrar_cookie(respuesta, c.config)
    return respuesta


@router.get(
    "/auth/usuario-actual",
    response_model=UsuarioPublico,
    responses=_ERRORES,
    tags=["Cuentas"],
    summary="Quién soy (según el token)",
)
def usuario_actual(c: ContenedorDep, credenciales: CredencialesBearer) -> UsuarioPublico:
    return _publico(c.cuentas.usuario_actual(token_bearer(credenciales)))


@router.post(
    "/auth/token-servicio",
    response_model=Token,
    responses=_ERRORES,
    tags=["Interno"],
    summary="Token para que un servicio hable con otro",
)
def token_de_servicio(
    datos: CredencialesDeServicio, respuesta: Response, c: ContenedorDep
) -> Token:
    emitido = c.cuentas.emitir_token_de_servicio(datos.cliente_id, datos.secreto)
    respuesta.headers.update(SIN_CACHE)
    return Token(token_acceso=emitido.token_acceso, expira_en_s=emitido.expira_en_s)


@router.get(
    "/.well-known/jwks.json",
    response_model=Jwks,
    tags=["Interno"],
    summary="Clave pública para verificar los tokens",
)
def jwks(respuesta: Response, c: ContenedorDep) -> Jwks:
    respuesta.headers["Cache-Control"] = "public, max-age=300"  # los verificadores la guardan 5 min
    return Jwks.model_validate(c.emisor.jwks())


@router.get(
    "/health",
    response_model=Salud,
    responses={503: {"model": RespuestaDeError}},
    tags=["Salud"],
    summary="¿Está vivo el servicio y llega a la base de datos?",
)
def salud(c: ContenedorDep) -> Salud:
    c.comprobar_base()
    return Salud(estado="ok")
