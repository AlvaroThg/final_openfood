"""Contrato HTTP de retrain_service (Pydantic). Swagger se genera a partir de estos esquemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CargaRespuesta(BaseModel):
    id: int
    nombre_archivo: str
    tamano_bytes: int
    sha256_archivo: str
    estado: Literal["completada", "rechazada"]
    error: str | None
    filas_enviadas: int
    filas_nuevas: int = Field(description="Se cargaron a la base")
    filas_duplicadas: int = Field(description="No se cargaron: el código ya existía")
    filas_invalidas: int = Field(description="No se cargaron: datos imposibles o faltantes")
    mensaje: str = Field(description="El resumen que se muestra en la interfaz")
    segundos: float | None
    usuario_id: UUID
    usuario_email: str | None
    creada_en: datetime


class PaginaDeCargas(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    elementos: list[CargaRespuesta]


class FilaRechazadaRespuesta(BaseModel):
    numero_fila: int = Field(description="Línea del archivo (la 1 es el encabezado)")
    codigo: str | None
    tipo: Literal["duplicada", "invalida"]
    motivo: str


class PaginaDeRechazadas(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    elementos: list[FilaRechazadaRespuesta]


class ResumenDeDatos(BaseModel):
    productos_csv: int = Field(description="Filas cargadas desde CSV")
    predicciones: int
    predicciones_con_real: int = Field(description="Predicciones a las que se les escribió el real")
    filas_para_entrenar: int = Field(description="productos_csv + predicciones_con_real")
    por_grado: dict[str, int]
    cargas: int
    modelos: int


class PedidoDeEntrenamiento(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "algoritmo": "lightgbm",
                "hiperparametros": {"n_arboles": 400, "tasa_aprendizaje": 0.05},
                "datos": "todos",
                "activar_si_aprueba": True,
            }
        },
    )

    algoritmo: Literal["lightgbm", "random_forest", "arbol_decision"] = "lightgbm"
    hiperparametros: dict[str, float] = Field(
        default_factory=dict,
        description="Los que no se envíen usan su valor por defecto (ver /entrenamientos/opciones)",
    )
    datos: Literal["todos", "solo_csv"] = "todos"
    activar_si_aprueba: bool = Field(
        default=True, description="Si aprueba la política de calidad, pasa a responder predicciones"
    )


class ModeloResultante(BaseModel):
    id: int
    version: str
    estado: str
    f1_macro: float | None


class EntrenamientoRespuesta(BaseModel):
    id: int
    algoritmo: str
    hiperparametros: dict[str, Any]
    datos: str
    activar_si_aprueba: bool
    estado: Literal["en_cola", "entrenando", "terminado", "fallido"]
    etapa: str | None
    activacion: Literal["no_solicitada", "activado", "fallida", "omitida"]
    error: str | None
    intentos: int
    creado_en: datetime
    iniciado_en: datetime | None
    terminado_en: datetime | None
    segundos: float | None
    solicitado_por_email: str | None
    modelo: ModeloResultante | None


class Salud(BaseModel):
    estado: Literal["ok"]
    servicio: Literal["retrain_service"] = "retrain_service"
    base_de_datos: Literal["ok"] = "ok"
