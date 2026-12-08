"""Limitador de peticiones en memoria, por clave, con ventana deslizante.

Alcance consciente: vive en la memoria del proceso; se pierde al reiniciar y no se comparte
entre réplicas. Alcanza porque cada servicio corre en una sola réplica.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    permitido: bool
    reintentar_en_s: int  # 0 si está permitido


class LimitadorDeVentana:
    """Permite como máximo `limite` eventos por clave en los últimos `ventana_s` segundos.

    registrar(clave):
        descartar los eventos de la clave más viejos que la ventana
        si quedan `limite` o más → rechazar y decir cuándo vence el más viejo
        si no → anotar el evento y permitir

    Es seguro entre hilos (FastAPI ejecuta los endpoints síncronos en un pool de hilos).
    """

    def __init__(
        self,
        limite: int,
        ventana_s: float,
        *,
        reloj: Callable[[], float] = time.monotonic,
        maximo_claves: int = 10_000,
    ) -> None:
        if limite < 1 or ventana_s <= 0:
            raise ValueError("limite debe ser >= 1 y ventana_s > 0")
        self.limite = limite
        self.ventana_s = ventana_s
        self._reloj = reloj
        self._maximo_claves = maximo_claves
        self._eventos: dict[str, deque[float]] = {}
        self._candado = threading.Lock()

    def registrar(self, clave: str) -> Decision:
        ahora = self._reloj()
        with self._candado:
            eventos = self._eventos.setdefault(clave, deque())
            self._descartar_viejos(eventos, ahora)
            if len(eventos) >= self.limite:
                espera = math.ceil(eventos[0] + self.ventana_s - ahora)
                return Decision(permitido=False, reintentar_en_s=max(espera, 1))
            eventos.append(ahora)
            if len(self._eventos) > self._maximo_claves:
                self._podar(ahora)
            return Decision(permitido=True, reintentar_en_s=0)

    def _descartar_viejos(self, eventos: deque[float], ahora: float) -> None:
        while eventos and eventos[0] <= ahora - self.ventana_s:
            eventos.popleft()

    def _podar(self, ahora: float) -> None:
        """Acota la memoria: borra las claves que ya no tienen eventos en la ventana."""
        for clave in list(self._eventos):
            self._descartar_viejos(self._eventos[clave], ahora)
            if not self._eventos[clave]:
                del self._eventos[clave]
