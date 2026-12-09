"""Interfaces de acceso a datos de ia_backend.

Cada método recibe la Identidad de quien pide: la implementación la usa para fijar el contexto
de seguridad por filas, además de filtrar en la consulta (dos capas de defensa).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from comun.autorizacion import Identidad

from ..dominio.modelos import FichaDeModelo
from ..dominio.predicciones import (
    PaginaDePredicciones,
    Prediccion,
    PrediccionNueva,
    ResumenDePredicciones,
)


class RepositorioDeModelos(ABC):
    @abstractmethod
    def activo(self) -> FichaDeModelo | None:
        """El modelo marcado como activo, o None si todavía no hay ninguno."""

    @abstractmethod
    def buscar(self, modelo_id: int) -> FichaDeModelo | None: ...

    @abstractmethod
    def archivo_y_control(self, modelo_id: int) -> tuple[bytes, dict[str, Any]]:
        """El modelo en bytes y su muestra de control (para verificarlo al cargarlo)."""

    @abstractmethod
    def listar(self) -> list[FichaDeModelo]: ...

    @abstractmethod
    def detalle(self, modelo_id: int) -> dict[str, Any] | None:
        """Métricas completas, decisión de calidad e historial de estados."""

    @abstractmethod
    def activar(self, modelo_id: int, quien: Identidad) -> tuple[int | None, FichaDeModelo]:
        """En una transacción: archiva el activo actual y activa este.

        Devuelve el id del anterior y la ficha ya activa, leída en la misma transacción: si
        hubiera que releerla después del commit y esa lectura fallara, la base tendría el
        modelo nuevo activo y la memoria seguiría con el anterior."""


class RepositorioDePredicciones(ABC):
    @abstractmethod
    def guardar(self, nueva: PrediccionNueva, quien: Identidad) -> Prediccion: ...

    @abstractmethod
    def listar(
        self, quien: Identidad, *, todas: bool, pendientes: bool, pagina: int, por_pagina: int
    ) -> PaginaDePredicciones:
        """`todas` solo tiene efecto para un admin. `pendientes` = sin resultado real."""

    @abstractmethod
    def buscar(self, quien: Identidad, prediccion_id: int) -> Prediccion | None: ...

    @abstractmethod
    def registrar_real(self, quien: Identidad, prediccion_id: int, grado: str) -> Prediccion:
        """Lanza PrediccionNoEncontradaError o ResultadoRealYaRegistradoError."""

    @abstractmethod
    def resumen(self, quien: Identidad, *, todas: bool) -> ResumenDePredicciones: ...
