"""Un entrenamiento: el pedido de un admin y su recorrido por la cola.

    en_cola → entrenando → terminado
                         ↘ fallido

`terminado` no significa aprobado: el modelo resultante puede quedar aprobado o rechazado según
la política de calidad (ver modelos.decision_calidad).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class EstadoEntrenamiento(StrEnum):
    EN_COLA = "en_cola"
    ENTRENANDO = "entrenando"
    TERMINADO = "terminado"
    FALLIDO = "fallido"


class Activacion(StrEnum):
    NO_SOLICITADA = "no_solicitada"  # el admin no pidió activarlo
    ACTIVADO = "activado"  # aprobado y ya responde las predicciones
    FALLIDA = "fallida"  # aprobado, pero ia_backend no lo pudo activar (se puede reintentar)
    OMITIDA = "omitida"  # rechazado por la política de calidad: no se activa


class OrigenDeDatos(StrEnum):
    TODOS = "todos"  # filas de los CSV + predicciones con resultado real
    SOLO_CSV = "solo_csv"


class Etapa(StrEnum):
    """Etapa visible en la interfaz mientras el entrenamiento avanza."""

    LEYENDO_DATOS = "leyendo_datos"
    ENTRENANDO = "entrenando"
    EVALUANDO = "evaluando"
    COMPARANDO = "comparando_con_el_activo"
    GUARDANDO = "guardando"
    ACTIVANDO = "activando"


@dataclass(frozen=True)
class PedidoDeEntrenamiento:
    algoritmo: str
    hiperparametros: dict[str, float]
    datos: OrigenDeDatos
    activar_si_aprueba: bool


@dataclass(frozen=True)
class ModeloResultante:
    id: int
    estado: str
    f1_macro: float | None


@dataclass(frozen=True)
class Entrenamiento:
    id: int
    solicitado_por: UUID
    solicitado_por_email: str | None
    algoritmo: str
    hiperparametros: dict[str, Any]
    datos: OrigenDeDatos
    activar_si_aprueba: bool
    estado: EstadoEntrenamiento
    etapa: str | None
    activacion: Activacion
    error: str | None
    intentos: int
    creado_en: datetime
    iniciado_en: datetime | None
    terminado_en: datetime | None
    modelo: ModeloResultante | None

    @property
    def segundos(self) -> float | None:
        if self.iniciado_en is None or self.terminado_en is None:
            return None
        return round((self.terminado_en - self.iniciado_en).total_seconds(), 1)
