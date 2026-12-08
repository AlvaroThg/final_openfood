"""Una carga de CSV: el archivo que subió un admin y qué pasó con cada fila.

Cada fila termina en uno de tres estados (la regla vive en el script de entrenamiento,
`validar_filas`, para que el CSV y la predicción usen exactamente las mismas validaciones):

    inválida   → no se carga; se cuenta y se guarda el motivo
    duplicada  → no se carga; el código ya estaba en la base o se repite en el mismo archivo
    nueva      → se inserta en la tabla productos
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from entrenamiento_nutriscore import mensaje_de_carga


class EstadoCarga(StrEnum):
    COMPLETADA = "completada"  # se procesó; puede tener filas rechazadas
    RECHAZADA = "rechazada"  # el archivo completo no se pudo leer


@dataclass(frozen=True)
class Carga:
    id: int
    usuario_id: UUID
    usuario_email: str | None
    nombre_archivo: str
    tamano_bytes: int
    sha256_archivo: str
    estado: EstadoCarga
    error: str | None
    filas_enviadas: int
    filas_nuevas: int
    filas_duplicadas: int
    filas_invalidas: int
    segundos: float | None
    creada_en: datetime

    def mensaje(self) -> str:
        """El texto que pide el enunciado (lo arma el script de ML: una sola fuente)."""
        if self.estado is EstadoCarga.RECHAZADA:
            return f"No se pudo leer el archivo: {self.error}"
        return mensaje_de_carga(
            self.filas_enviadas, self.filas_nuevas, self.filas_duplicadas, self.filas_invalidas
        )


@dataclass(frozen=True)
class FilaRechazada:
    numero_fila: int  # línea del archivo; la 1 es el encabezado
    codigo: str | None
    tipo: str  # "duplicada" o "invalida"
    motivo: str


@dataclass(frozen=True)
class Pagina[T]:
    total: int
    pagina: int
    por_pagina: int
    elementos: list[T]


@dataclass(frozen=True)
class ResumenDeDatos:
    """Qué hay en la base para entrenar."""

    productos_csv: int
    predicciones: int
    predicciones_con_real: int
    por_grado: dict[str, int]  # solo filas con Nutri-Score real
    cargas: int
    modelos: int

    @property
    def filas_para_entrenar(self) -> int:
        return self.productos_csv + self.predicciones_con_real
