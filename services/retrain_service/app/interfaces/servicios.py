"""Interfaz del servicio externo que usa el trabajador: pedir a ia_backend que active un modelo."""

from __future__ import annotations

from abc import ABC, abstractmethod


class ClienteDeActivacion(ABC):
    @abstractmethod
    def solicitar(self, modelo_id: int) -> bool:
        """Pide la activación. True si ia_backend confirmó; False si no pudo (queda aprobado
        y un admin puede activarlo a mano)."""
