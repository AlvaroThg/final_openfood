"""Interfaces de servicios técnicos: hash de contraseñas y emisión de tokens."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from comun.tokens import DatosDelToken

from ..dominio.cuentas import Usuario


class CifradorDeContrasenas(ABC):
    @abstractmethod
    def cifrar(self, contrasena: str) -> str: ...

    @abstractmethod
    def verificar(self, contrasena: str, contrasena_hash: str) -> tuple[bool, str | None]:
        """Devuelve (coincide, hash_nuevo). hash_nuevo no es None cuando el hash guardado usa
        parámetros viejos y conviene reemplazarlo."""

    @abstractmethod
    def verificar_ficticio(self, contrasena: str) -> None:
        """Hace el mismo trabajo que verificar() contra un hash inventado. Se usa cuando el
        email no existe, para que el tiempo de respuesta no revele qué emails hay."""


class EmisorDeTokens(ABC):
    duracion_acceso_s: int
    duracion_servicio_s: int

    @abstractmethod
    def token_de_acceso(self, usuario: Usuario) -> str: ...

    @abstractmethod
    def token_de_servicio(self, cliente_id: str) -> str: ...

    @abstractmethod
    def verificar_acceso(self, token: str) -> DatosDelToken:
        """Lanza TokenInvalidoError (o TokenExpiradoError) si no es válido."""

    @abstractmethod
    def jwks(self) -> dict[str, list[dict[str, Any]]]:
        """Documento JWKS con la parte pública de la clave."""
