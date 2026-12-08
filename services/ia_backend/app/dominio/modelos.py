"""Un modelo entrenado: su ficha en la base de datos y su versión cargada en memoria."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class EstadoModelo(StrEnum):
    """Ciclo de vida (lo hace cumplir también un trigger de la base de datos):

    candidato → evaluando → aprobado → activo ⇄ archivado
                          ↘ rechazado
    """

    CANDIDATO = "candidato"
    EVALUANDO = "evaluando"
    APROBADO = "aprobado"
    ACTIVO = "activo"
    RECHAZADO = "rechazado"
    ARCHIVADO = "archivado"


# Solo un modelo aprobado o uno archivado (que ya estuvo activo) puede pasar a activo.
ACTIVABLES = frozenset({EstadoModelo.APROBADO, EstadoModelo.ARCHIVADO})


@dataclass(frozen=True)
class FichaDeModelo:
    """Lo que la base de datos sabe de un modelo, sin el archivo (que puede pesar varios MB)."""

    id: int
    entrenamiento_id: int
    algoritmo: str
    estado: EstadoModelo
    hiperparametros: dict[str, Any]
    filas_entrenamiento: int | None
    filas_validacion: int | None
    filas_prueba: int | None
    f1_macro: float | None
    exactitud: float | None
    precision_macro: float | None
    recall_macro: float | None
    f1_macro_prueba: float | None
    archivo_sha256: str | None
    archivo_bytes: int | None
    librerias: dict[str, str] | None
    segundos_entrenamiento: float | None
    creado_en: datetime
    actualizado_en: datetime

    @property
    def version(self) -> str:
        """Nombre que ve la gente: el modelo 3 es la versión v3."""
        return f"v{self.id}"


@dataclass(frozen=True)
class ModeloEnMemoria:
    """Modelo verificado y listo para predecir."""

    ficha: FichaDeModelo
    pipeline: Any  # Pipeline de scikit-learn
    cargado_en: datetime
