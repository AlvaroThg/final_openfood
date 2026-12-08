"""Contrato del JWT de la plataforma y su verificación.

Quién hace qué:
- auth_service FIRMA con la clave privada RSA (solo él la tiene).
- Todos los servicios VERIFICAN con `verificar_token` y la clave pública (JWKS).

Reglas de verificación (todas obligatorias):
- algoritmo exactamente RS256. Se rechaza "none" y se rechaza HS256 firmado con la clave
  pública como secreto (ataque de confusión de algoritmo);
- firma válida con la clave del `kid` de la cabecera;
- `iss`, `aud`, `exp`, `iat`, `sub` y `jti` presentes; `iss` y `aud` con el valor esperado;
- el rol debe corresponder a la audiencia: los tokens de personas (usuario, admin) solo sirven
  para la API pública y los de servicio solo para los endpoints internos.

    Token de acceso:   {"iss","aud":"nutriscore-api","sub":<uuid>,"rol":"usuario|admin",...}
    Token de servicio: {"iss","aud":"nutriscore-interno","sub":<cliente>,"rol":"servicio",...}

Los nombres iss, aud, sub, iat, exp y jti son los del estándar JWT (RFC 7519) y no se traducen.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import jwt

ALGORITMO = "RS256"
EMISOR = "nutriscore-autenticacion"
AUDIENCIA_API = "nutriscore-api"
AUDIENCIA_INTERNA = "nutriscore-interno"
CAMPOS_OBLIGATORIOS = ("iss", "aud", "sub", "iat", "exp", "jti")


class Rol(StrEnum):
    USUARIO = "usuario"
    ADMIN = "admin"
    SERVICIO = "servicio"


ROLES_POR_AUDIENCIA: Mapping[str, frozenset[Rol]] = {
    AUDIENCIA_API: frozenset({Rol.USUARIO, Rol.ADMIN}),
    AUDIENCIA_INTERNA: frozenset({Rol.SERVICIO}),
}


class TokenInvalidoError(Exception):
    """Token inválido. El mensaje es para los logs; al cliente solo se le da el código."""

    codigo = "TOKEN_INVALIDO"


class TokenExpiradoError(TokenInvalidoError):
    codigo = "TOKEN_EXPIRADO"


@dataclass(frozen=True)
class DatosDelToken:
    sujeto: str
    rol: Rol
    audiencia: str
    token_id: str
    emitido_en: int
    expira_en: int


# Recibe el `kid` de la cabecera y devuelve la clave pública con que verificar.
# Debe lanzar TokenInvalidoError si el kid no se conoce.
BuscadorDeClave = Callable[[str | None], Any]


def verificar_token(
    token: str,
    *,
    buscar_clave: BuscadorDeClave,
    audiencia: str,
    emisor: str = EMISOR,
    tolerancia_s: int = 0,
) -> DatosDelToken:
    """Verifica el token y devuelve sus datos. Lanza TokenExpiradoError o TokenInvalidoError."""
    if audiencia not in ROLES_POR_AUDIENCIA:
        raise ValueError(f"Audiencia desconocida: {audiencia}")
    try:
        cabecera = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise TokenInvalidoError("cabecera ilegible") from exc
    if cabecera.get("alg") != ALGORITMO:
        raise TokenInvalidoError(f"algoritmo no permitido: {cabecera.get('alg')!r}")

    clave = buscar_clave(cabecera.get("kid"))
    try:
        datos = jwt.decode(
            token,
            clave,
            algorithms=[ALGORITMO],
            audience=audiencia,
            issuer=emisor,
            leeway=tolerancia_s,
            options={"require": list(CAMPOS_OBLIGATORIOS)},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiradoError("token expirado") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenInvalidoError(str(exc)) from exc

    try:
        rol = Rol(str(datos.get("rol")))
    except ValueError:
        raise TokenInvalidoError("rol desconocido") from None
    if rol not in ROLES_POR_AUDIENCIA[audiencia]:
        raise TokenInvalidoError(f"el rol {rol} no vale para la audiencia {audiencia}")

    return DatosDelToken(
        sujeto=str(datos["sub"]),
        rol=rol,
        audiencia=audiencia,
        token_id=str(datos["jti"]),
        emitido_en=int(datos["iat"]),
        expira_en=int(datos["exp"]),
    )


def huella_de_clave(jwk: Mapping[str, Any]) -> str:
    """Huella RFC 7638 de una clave RSA pública; se usa como `kid`.

    Depende solo de la clave (e, kty, n): cambia si y solo si cambia la clave.
    """
    canonica = json.dumps(
        {"e": jwk["e"], "kty": jwk["kty"], "n": jwk["n"]}, separators=(",", ":"), sort_keys=True
    )
    resumen = hashlib.sha256(canonica.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(resumen).rstrip(b"=").decode("ascii")
