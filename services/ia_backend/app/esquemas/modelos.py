"""Lo que entra y sale de los endpoints de modelos y de salud."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class Nutriente(BaseModel):
    columna: str
    etiqueta: str
    unidad: str
    minimo: float
    maximo: float
    obligatorio: bool


class EsquemaDeEntrada(BaseModel):
    """Qué datos acepta el modelo. El formulario de la interfaz se arma con esto."""

    nutrientes: list[Nutriente]
    grupos_alimento: dict[str, list[str]]
    grados: list[str]


class FichaDeModelo(BaseModel):
    id: int
    version: str = Field(description="v1, v2, ... (el número del modelo)")
    entrenamiento_id: int
    algoritmo: str
    estado: str
    hiperparametros: dict[str, Any]
    filas_entrenamiento: int | None
    filas_validacion: int | None
    filas_prueba: int | None
    f1_macro: float | None = Field(description="F1 macro en validación: la métrica principal")
    exactitud: float | None
    precision_macro: float | None
    recall_macro: float | None
    f1_macro_prueba: float | None
    archivo_bytes: int | None
    archivo_sha256: str | None
    segundos_entrenamiento: float | None
    creado_en: datetime
    actualizado_en: datetime


class CambioDeEstado(BaseModel):
    estado_anterior: str | None
    estado_nuevo: str
    usuario_bd: str
    usuario_email: str | None
    creado_en: datetime


class DetalleDeModelo(FichaDeModelo):
    metricas: dict[str, Any] | None
    decision_calidad: dict[str, Any] | None
    politica_calidad: str | None
    huella_datos: str | None
    librerias: dict[str, str] | None
    historial: list[CambioDeEstado]


class ResultadoDeActivacion(BaseModel):
    modelo_id: int
    version: str
    hubo_cambio: bool
    anterior_id: int | None


class ModeloActivoBreve(BaseModel):
    id: int
    version: str
    algoritmo: str
    f1_macro: float | None
    cargado_en: datetime


class Salud(BaseModel):
    estado: Literal["ok", "sin_modelo"] = Field(
        description="ok = listo para predecir · sin_modelo = falta entrenar el primero"
    )
    servicio: Literal["ia_backend"] = "ia_backend"
    base_de_datos: Literal["ok"] = "ok"
    modelo_activo: ModeloActivoBreve | None
