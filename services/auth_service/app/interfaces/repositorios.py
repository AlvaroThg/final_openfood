"""Interfaces de acceso a datos: usuarios, sesiones y la unidad de trabajo (transacción)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from types import TracebackType
from typing import Self
from uuid import UUID

from comun.tokens import Rol

from ..dominio.cuentas import MotivoDeCierre, Sesion, Usuario


class RepositorioDeUsuarios(ABC):
    @abstractmethod
    def buscar_por_email(self, email: str) -> Usuario | None: ...

    @abstractmethod
    def buscar_por_id(self, usuario_id: UUID) -> Usuario | None: ...

    @abstractmethod
    def crear(self, *, email: str, nombre: str, contrasena_hash: str, rol: Rol) -> Usuario:
        """Crea el usuario. Lanza EmailYaRegistradoError si el email ya existe."""

    @abstractmethod
    def cambiar_hash(self, usuario_id: UUID, contrasena_hash: str) -> None: ...

    @abstractmethod
    def hay_admin(self) -> bool: ...


class RepositorioDeSesiones(ABC):
    @abstractmethod
    def crear(
        self, *, usuario_id: UUID, familia_id: UUID, token_hash: str, expira_en: datetime
    ) -> UUID: ...

    @abstractmethod
    def buscar_y_bloquear(self, token_hash: str) -> Sesion | None:
        """Busca por hash y BLOQUEA la fila hasta el fin de la transacción, para que dos
        renovaciones simultáneas con el mismo token no puedan usarlo dos veces."""

    @abstractmethod
    def revocar(
        self,
        sesion_id: UUID,
        *,
        motivo: MotivoDeCierre,
        en: datetime,
        reemplazada_por: UUID | None = None,
    ) -> None: ...

    @abstractmethod
    def revocar_familia(self, familia_id: UUID, *, motivo: MotivoDeCierre, en: datetime) -> int:
        """Revoca todos los tokens aún vigentes de la familia; devuelve cuántos."""


class UnidadDeTrabajo(ABC):
    """Una transacción. Al salir sin excepción confirma; con excepción, deshace."""

    usuarios: RepositorioDeUsuarios
    sesiones: RepositorioDeSesiones

    @abstractmethod
    def __enter__(self) -> Self: ...

    @abstractmethod
    def __exit__(
        self,
        tipo: type[BaseException] | None,
        exc: BaseException | None,
        traza: TracebackType | None,
    ) -> None: ...
