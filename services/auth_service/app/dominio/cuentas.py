"""Usuario, sesión y las reglas de una cuenta."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from comun.tokens import Rol

from .errores import ContrasenaDebilError, EmailInvalidoError, NombreInvalidoError

LARGO_MAXIMO_EMAIL = 254
LARGO_MAXIMO_NOMBRE = 80
LARGO_MINIMO_CONTRASENA = 12
LARGO_MAXIMO_CONTRASENA = 128  # acota el costo de argon2 frente a entradas gigantes
BYTES_TOKEN_OPACO = 32

_FORMATO_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class Usuario:
    id: UUID
    email: str
    nombre: str
    contrasena_hash: str = field(repr=False)
    rol: Rol
    activo: bool


class MotivoDeCierre(StrEnum):
    ROTADA = "rotada"  # se cambió por un token nuevo al renovar
    CIERRE_SESION = "cierre_sesion"  # el usuario cerró la sesión
    REUSO_DETECTADO = "reuso_detectado"  # alguien presentó un token ya usado


@dataclass(frozen=True)
class Sesion:
    """Fila de la tabla sesiones. Nunca tiene el token en claro, solo su hash."""

    id: UUID
    usuario_id: UUID
    familia_id: UUID
    expira_en: datetime
    revocada_en: datetime | None
    motivo: MotivoDeCierre | None

    def vencida(self, ahora: datetime) -> bool:
        return ahora >= self.expira_en


def normalizar_email(texto: str) -> str:
    """Quita espacios, pasa a minúsculas y exige un formato mínimo (algo@dominio.tld).

    No se verifica que el buzón exista: exigiría enviar un correo (fuera de alcance).
    """
    email = texto.strip().lower()
    if len(email) > LARGO_MAXIMO_EMAIL or not _FORMATO_EMAIL.fullmatch(email):
        raise EmailInvalidoError("email inválido")
    return email


def normalizar_nombre(texto: str) -> str:
    nombre = " ".join(texto.split())
    if not 1 <= len(nombre) <= LARGO_MAXIMO_NOMBRE:
        raise NombreInvalidoError(
            f"el nombre debe tener entre 1 y {LARGO_MAXIMO_NOMBRE} caracteres"
        )
    return nombre


def validar_contrasena(contrasena: str) -> None:
    """Política: entre 12 y 128 caracteres (NIST SP 800-63B prioriza la longitud)."""
    if not LARGO_MINIMO_CONTRASENA <= len(contrasena) <= LARGO_MAXIMO_CONTRASENA:
        raise ContrasenaDebilError(
            f"la contraseña debe tener entre {LARGO_MINIMO_CONTRASENA} y"
            f" {LARGO_MAXIMO_CONTRASENA} caracteres"
        )


def generar_token_opaco() -> str:
    """Token aleatorio de 32 bytes (256 bits) en base64url. Se entrega una sola vez."""
    return secrets.token_urlsafe(BYTES_TOKEN_OPACO)


def hash_de_token(token: str) -> str:
    """SHA-256 en hexadecimal. Alcanza (sin sal ni hash lento) porque el token tiene 256 bits
    al azar: no se puede adivinar por fuerza bruta, a diferencia de una contraseña."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def secreto_coincide(secreto: str, sha256_esperado: str) -> bool:
    """Compara en tiempo constante el hash de `secreto` con el esperado."""
    return hmac.compare_digest(hash_de_token(secreto), sha256_esperado)
