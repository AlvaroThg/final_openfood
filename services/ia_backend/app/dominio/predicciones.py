"""Una predicción: los datos del producto, lo que dijo la IA y, cuando se conoce, el resultado real.

Cada predicción es una fila de la tabla `productos` (origen = 'prediccion'). Cuando la persona
escribe el resultado real, esa fila pasa a servir también para entrenar.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class PrediccionNueva:
    """Lo necesario para guardar una predicción recién hecha."""

    codigo: str | None
    nombre: str | None
    entradas: dict[str, Any]  # nutrientes y grupo de alimento
    nutriscore_ia: str
    confianza: float
    probabilidades: dict[str, float]
    modelo_id: int
    tiempo_inferencia_ms: float
    nutriscore_real: str | None


@dataclass(frozen=True)
class Prediccion:
    id: int
    creado_en: datetime
    usuario_id: UUID
    usuario_email: str | None
    codigo: str | None
    nombre: str | None
    entradas: dict[str, Any]
    nutriscore_ia: str
    confianza: float
    probabilidades: dict[str, float]
    modelo_id: int
    modelo_algoritmo: str
    tiempo_inferencia_ms: float | None
    nutriscore_real: str | None
    real_registrado_en: datetime | None

    @property
    def acierto(self) -> bool | None:
        """None mientras no se conozca el resultado real."""
        if self.nutriscore_real is None:
            return None
        return self.nutriscore_real == self.nutriscore_ia


@dataclass(frozen=True)
class PaginaDePredicciones:
    total: int
    pagina: int
    por_pagina: int
    elementos: list[Prediccion]


@dataclass(frozen=True)
class ResumenDePredicciones:
    """Cómo le va al modelo en el mundo real, según los resultados reales escritos."""

    total: int
    con_resultado_real: int
    aciertos: int
    por_grado_ia: dict[str, int]

    @property
    def exactitud_real(self) -> float | None:
        if self.con_resultado_real == 0:
            return None
        return round(self.aciertos / self.con_resultado_real, 4)
