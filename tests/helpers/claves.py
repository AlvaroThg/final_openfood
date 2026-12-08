"""Claves RSA de prueba. Se generan en memoria una vez por sesión; nunca se guardan."""

from __future__ import annotations

from functools import cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


@cache
def clave_privada_pem(semilla: int = 0) -> bytes:
    """Una clave distinta por `semilla` (la semilla solo sirve para pedir otra clave)."""
    del semilla
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return clave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
