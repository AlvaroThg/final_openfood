"""Firma de JWT con RS256 y publicación de la clave pública (JWKS).

- La clave privada se carga una vez al arrancar desde un archivo PEM que solo monta este
  contenedor. Si falta, no es válida o tiene menos de 2048 bits, el servicio no arranca.
- `kid` = huella RFC 7638 de la clave pública: los verificadores eligen la clave por `kid`, lo
  que permite rotar claves publicando la nueva junto a la anterior.
- La verificación usa el mismo código que el resto de los servicios (comun.tokens).
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from comun.configuracion import ErrorDeConfiguracion
from comun.tokens import (
    ALGORITMO,
    AUDIENCIA_API,
    AUDIENCIA_INTERNA,
    EMISOR,
    DatosDelToken,
    Rol,
    TokenInvalidoError,
    huella_de_clave,
    verificar_token,
)

from ..dominio.cuentas import Usuario
from ..interfaces.servicios import EmisorDeTokens

BITS_MINIMOS_RSA = 2048


class FirmadorRs256(EmisorDeTokens):
    def __init__(
        self,
        clave_privada_pem: bytes,
        *,
        duracion_acceso_s: int,
        duracion_servicio_s: int,
        ahora: Callable[[], float] = time.time,
    ) -> None:
        try:
            clave = serialization.load_pem_private_key(clave_privada_pem, password=None)
        except (ValueError, TypeError) as exc:
            raise ErrorDeConfiguracion("La clave privada del JWT no es un PEM válido") from exc
        if not isinstance(clave, rsa.RSAPrivateKey) or clave.key_size < BITS_MINIMOS_RSA:
            raise ErrorDeConfiguracion(
                f"La clave del JWT debe ser RSA de {BITS_MINIMOS_RSA} bits o más"
            )

        self._clave_privada = clave
        self._clave_publica = clave.public_key()
        self.duracion_acceso_s = duracion_acceso_s
        self.duracion_servicio_s = duracion_servicio_s
        self._ahora = ahora

        jwk: dict[str, Any] = json.loads(RSAAlgorithm.to_jwk(self._clave_publica))
        self.kid = huella_de_clave(jwk)
        # Solo la parte pública, con campos explícitos.
        self._jwk = {
            "kty": jwk["kty"],
            "n": jwk["n"],
            "e": jwk["e"],
            "kid": self.kid,
            "alg": ALGORITMO,
            "use": "sig",
        }

    def jwks(self) -> dict[str, list[dict[str, Any]]]:
        return {"keys": [dict(self._jwk)]}

    def token_de_acceso(self, usuario: Usuario) -> str:
        return self._firmar(str(usuario.id), usuario.rol, AUDIENCIA_API, self.duracion_acceso_s)

    def token_de_servicio(self, cliente_id: str) -> str:
        return self._firmar(cliente_id, Rol.SERVICIO, AUDIENCIA_INTERNA, self.duracion_servicio_s)

    def verificar_acceso(self, token: str) -> DatosDelToken:
        return verificar_token(token, buscar_clave=self._buscar_clave, audiencia=AUDIENCIA_API)

    def _buscar_clave(self, kid: str | None) -> rsa.RSAPublicKey:
        if kid != self.kid:
            raise TokenInvalidoError("kid desconocido")
        return self._clave_publica

    def _firmar(self, sujeto: str, rol: Rol, audiencia: str, duracion_s: int) -> str:
        emitido = int(self._ahora())
        contenido = {
            "iss": EMISOR,
            "aud": audiencia,
            "sub": sujeto,
            "rol": str(rol),
            "iat": emitido,
            "exp": emitido + duracion_s,
            "jti": uuid.uuid4().hex,
        }
        return jwt.encode(
            contenido, self._clave_privada, algorithm=ALGORITMO, headers={"kid": self.kid}
        )
