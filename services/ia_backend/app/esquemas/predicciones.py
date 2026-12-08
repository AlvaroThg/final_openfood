"""Lo que entra y sale de los endpoints de predicción.

Los límites de cada nutriente (mínimo, máximo, si es obligatorio) NO se escriben aquí: salen de
NUTRIENTES en el script de entrenamiento, la misma fuente que valida el CSV. Una prueba
(tests/ia_backend) verifica que este esquema tenga exactamente las columnas que usa el modelo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from entrenamiento_nutriscore import (
    GRUPOS_ALIMENTO,
    LARGO_MAXIMO_CODIGO,
    LARGO_MAXIMO_NOMBRE,
    NUTRIENTE_POR_COLUMNA,
    SUBGRUPOS_ALIMENTO,
)

Grado = Literal["A", "B", "C", "D", "E"]


def _nutriente(columna: str) -> Any:
    """Field de Pydantic con los límites y la descripción del nutriente."""
    n = NUTRIENTE_POR_COLUMNA[columna]
    descripcion = f"{n.etiqueta} ({n.unidad} por 100 g){' · obligatorio' if n.obligatorio else ''}"
    if n.obligatorio:
        return Field(ge=n.minimo, le=n.maximo, description=descripcion)
    return Field(default=None, ge=n.minimo, le=n.maximo, description=descripcion)


class DatosDelProducto(BaseModel):
    """Un producto a evaluar. Solo 5 nutrientes son obligatorios; el resto mejora la predicción."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "codigo": "7790001000016",
                "nombre": "Yogur natural",
                "energia_kj": 255,
                "grasas_g": 3.2,
                "grasas_saturadas_g": 2.1,
                "carbohidratos_g": 4.7,
                "azucares_g": 4.7,
                "fibra_g": 0,
                "proteinas_g": 3.5,
                "sal_g": 0.12,
                "grupo_alimento": "lacteos",
                "subgrupo_alimento": "leche y yogur",
            }
        },
    )

    codigo: str | None = Field(
        default=None,
        pattern=rf"^\d{{1,{LARGO_MAXIMO_CODIGO}}}$",
        description="Código de barras (opcional, solo dígitos)",
    )
    nombre: str | None = Field(default=None, max_length=LARGO_MAXIMO_NOMBRE)
    energia_kj: float = _nutriente("energia_kj")
    grasas_g: float | None = _nutriente("grasas_g")
    grasas_saturadas_g: float = _nutriente("grasas_saturadas_g")
    grasas_trans_g: float | None = _nutriente("grasas_trans_g")
    colesterol_g: float | None = _nutriente("colesterol_g")
    carbohidratos_g: float | None = _nutriente("carbohidratos_g")
    azucares_g: float = _nutriente("azucares_g")
    fibra_g: float | None = _nutriente("fibra_g")
    proteinas_g: float = _nutriente("proteinas_g")
    sal_g: float = _nutriente("sal_g")
    calcio_g: float | None = _nutriente("calcio_g")
    hierro_g: float | None = _nutriente("hierro_g")
    vitamina_a_g: float | None = _nutriente("vitamina_a_g")
    vitamina_c_g: float | None = _nutriente("vitamina_c_g")
    frutas_verduras_pct: float | None = _nutriente("frutas_verduras_pct")
    aditivos: float | None = _nutriente("aditivos")
    aceite_palma: float | None = _nutriente("aceite_palma")
    posible_aceite_palma: float | None = _nutriente("posible_aceite_palma")
    grupo_alimento: str | None = Field(
        default=None, json_schema_extra={"enum": list(GRUPOS_ALIMENTO)}
    )
    subgrupo_alimento: str | None = Field(
        default=None, json_schema_extra={"enum": list(SUBGRUPOS_ALIMENTO)}
    )
    nutriscore_real: Grado | None = Field(
        default=None, description="Si ya conoces el Nutri-Score real, escríbelo aquí (opcional)"
    )


class ResultadoReal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nutriscore_real: Grado


class ModeloUsado(BaseModel):
    id: int
    version: str
    algoritmo: str


class PrediccionRespuesta(BaseModel):
    id: int
    creado_en: datetime
    codigo: str | None
    nombre: str | None
    nutriscore_ia: Grado
    confianza: float = Field(description="Probabilidad del grado elegido (0 a 1)")
    probabilidades: dict[str, float]
    nutriscore_real: Grado | None
    acierto: bool | None = Field(description="None mientras no haya resultado real")
    modelo: ModeloUsado
    tiempo_inferencia_ms: float | None
    usuario_id: UUID
    usuario_email: str | None
    entradas: dict[str, Any]


class PaginaDePredicciones(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    elementos: list[PrediccionRespuesta]


class ResumenDePredicciones(BaseModel):
    total: int
    con_resultado_real: int
    aciertos: int
    exactitud_real: float | None = Field(
        description="Aciertos / predicciones con resultado real (None si todavía no hay)"
    )
    por_grado_ia: dict[str, int]
