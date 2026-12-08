"""Forma exacta de lo que entra y sale por HTTP.

`extra="forbid"`: un campo desconocido es un error 422, no se ignora en silencio (por ejemplo,
un "rol": "admin" en el registro no pasa desapercibido).
Los límites de longitud vienen del dominio, para tener una sola fuente.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..dominio.cuentas import (
    LARGO_MAXIMO_CONTRASENA,
    LARGO_MAXIMO_EMAIL,
    LARGO_MAXIMO_NOMBRE,
    LARGO_MINIMO_CONTRASENA,
)


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Registro(_Estricto):
    email: str = Field(min_length=3, max_length=LARGO_MAXIMO_EMAIL, examples=["ana@ejemplo.com"])
    nombre: str = Field(min_length=1, max_length=LARGO_MAXIMO_NOMBRE, examples=["Ana Pérez"])
    contrasena: str = Field(min_length=LARGO_MINIMO_CONTRASENA, max_length=LARGO_MAXIMO_CONTRASENA)


class InicioDeSesion(_Estricto):
    email: str = Field(min_length=1, max_length=LARGO_MAXIMO_EMAIL, examples=["ana@ejemplo.com"])
    contrasena: str = Field(min_length=1, max_length=LARGO_MAXIMO_CONTRASENA)


class CredencialesDeServicio(_Estricto):
    cliente_id: str = Field(min_length=3, max_length=64, pattern=r"^[a-z][a-z0-9_]+$")
    secreto: str = Field(min_length=1, max_length=256)


class Token(BaseModel):
    token_acceso: str
    tipo: Literal["bearer"] = "bearer"
    expira_en_s: int = Field(description="Segundos de validez del token de acceso")


class UsuarioPublico(BaseModel):
    id: UUID
    email: str
    nombre: str
    rol: Literal["usuario", "admin"]


class ClavePublica(BaseModel):
    """Una clave del JWKS. Los nombres de campo son los del estándar (RFC 7517)."""

    kty: Literal["RSA"]
    kid: str
    alg: Literal["RS256"]
    use: Literal["sig"]
    n: str
    e: str


class Jwks(BaseModel):
    keys: list[ClavePublica]


class Salud(BaseModel):
    estado: Literal["ok"]
    servicio: Literal["auth_service"] = "auth_service"
    base_de_datos: Literal["ok"] = "ok"


class DetalleDeError(BaseModel):
    codigo: str
    mensaje: str
    solicitud_id: str | None


class RespuestaDeError(BaseModel):
    error: DetalleDeError
