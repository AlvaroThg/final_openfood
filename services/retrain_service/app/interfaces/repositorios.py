"""Interfaces de acceso a datos de retrain_service.

Los métodos que atienden a la API reciben la Identidad del admin: la implementación la usa para
fijar el contexto de seguridad por filas. Los del trabajador usan el rol 'servicio'.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import pandas as pd

from comun.autorizacion import Identidad

from ..dominio.cargas import Carga, FilaRechazada, Pagina, ResumenDeDatos
from ..dominio.entrenamientos import (
    Activacion,
    Entrenamiento,
    Etapa,
    OrigenDeDatos,
    PedidoDeEntrenamiento,
)


@dataclass(frozen=True)
class NuevaCarga:
    usuario_id: UUID
    nombre_archivo: str
    tamano_bytes: int
    sha256_archivo: str
    filas_enviadas: int
    filas_nuevas: int
    filas_duplicadas: int
    filas_invalidas: int
    segundos: float


class UnidadDeCarga(ABC):
    """Una transacción para cargar un CSV. Mientras está abierta, ninguna otra carga puede
    avanzar (candado), así dos archivos simultáneos no pueden colar el mismo código."""

    @abstractmethod
    def codigos_cargados(self) -> set[str]:
        """Códigos de barras que ya entraron por un CSV anterior."""

    @abstractmethod
    def crear_carga(self, nueva: NuevaCarga) -> int: ...

    @abstractmethod
    def insertar_productos(self, carga_id: int, usuario_id: UUID, filas: pd.DataFrame) -> int:
        """Inserta las filas nuevas en `productos`. Devuelve cuántas insertó."""

    @abstractmethod
    def guardar_rechazadas(self, carga_id: int, rechazadas: pd.DataFrame) -> None: ...

    @abstractmethod
    def __enter__(self) -> Self: ...

    @abstractmethod
    def __exit__(
        self,
        tipo: type[BaseException] | None,
        exc: BaseException | None,
        traza: TracebackType | None,
    ) -> None: ...


class RepositorioDeCargas(ABC):
    @abstractmethod
    def abrir_carga(self, quien: Identidad) -> UnidadDeCarga: ...

    @abstractmethod
    def registrar_archivo_rechazado(
        self, quien: Identidad, *, nombre_archivo: str, tamano_bytes: int, sha256: str, motivo: str
    ) -> int:
        """Guarda la carga con estado 'rechazada' y su motivo. Devuelve su id."""

    @abstractmethod
    def buscar(self, quien: Identidad, carga_id: int) -> Carga | None: ...

    @abstractmethod
    def listar(self, quien: Identidad, *, pagina: int, por_pagina: int) -> Pagina[Carga]: ...

    @abstractmethod
    def rechazadas(
        self,
        quien: Identidad,
        carga_id: int,
        *,
        tipo: str | None,
        pagina: int,
        por_pagina: int,
    ) -> Pagina[FilaRechazada]: ...

    @abstractmethod
    def resumen_de_datos(self, quien: Identidad) -> ResumenDeDatos: ...


class RepositorioDeEntrenamientos(ABC):
    # ---------------------------------------------------------------- lo usa la API
    @abstractmethod
    def crear(self, quien: Identidad, pedido: PedidoDeEntrenamiento) -> Entrenamiento: ...

    @abstractmethod
    def hay_pendiente(self, quien: Identidad) -> bool:
        """¿Hay alguno en cola o entrenando?"""

    @abstractmethod
    def buscar(self, quien: Identidad, entrenamiento_id: int) -> Entrenamiento | None: ...

    @abstractmethod
    def listar(self, quien: Identidad, *, limite: int) -> list[Entrenamiento]: ...

    @abstractmethod
    def filas_con_real(self, quien: Identidad, datos: OrigenDeDatos) -> int:
        """Cuántas filas con Nutri-Score real hay para ese origen de datos."""

    # ---------------------------------------------------------------- lo usa el trabajador
    @abstractmethod
    def tomar_siguiente(self) -> Entrenamiento | None:
        """Pasa el más antiguo 'en_cola' a 'entrenando' y lo devuelve (o None)."""

    @abstractmethod
    def latido(self, entrenamiento_id: int) -> None:
        """Marca que el trabajador sigue vivo trabajando en él."""

    @abstractmethod
    def cambiar_etapa(self, entrenamiento_id: int, etapa: Etapa) -> None: ...

    @abstractmethod
    def terminar(self, entrenamiento_id: int, activacion: Activacion) -> None: ...

    @abstractmethod
    def fallar(self, entrenamiento_id: int, error: str) -> None: ...

    @abstractmethod
    def fallar_abandonados(self, sin_latido_s: int) -> int:
        """Marca como fallidos los que llevan demasiado sin latido (trabajador caído)."""


@dataclass(frozen=True)
class ModeloGuardable:
    """Todo lo que se guarda de un modelo recién entrenado y evaluado."""

    entrenamiento_id: int
    algoritmo: str
    hiperparametros: dict[str, float]
    aprobado: bool
    filas_por_conjunto: dict[str, int]
    huella_datos: str
    metricas: dict[str, Any]  # {"validacion": {...}, "prueba": {...}}
    decision_calidad: dict[str, Any]
    politica_calidad: str
    archivo: bytes | None  # None si fue rechazado: no se puede activar, no hace falta
    archivo_sha256: str
    archivo_bytes: int
    librerias: dict[str, str]
    muestra_control: dict[str, Any]
    segundos_entrenamiento: float


@dataclass(frozen=True)
class ModeloActivoGuardado:
    id: int
    archivo: bytes
    archivo_sha256: str
    librerias: dict[str, str]


class RepositorioDeModelos(ABC):
    @abstractmethod
    def leer_datos_de_entrenamiento(self, datos: OrigenDeDatos) -> pd.DataFrame:
        """Filas con Nutri-Score real, con las columnas que espera `entrenar_modelo`."""

    @abstractmethod
    def modelo_activo(self) -> ModeloActivoGuardado | None: ...

    @abstractmethod
    def guardar(self, modelo: ModeloGuardable) -> int:
        """Registra el modelo (candidato → evaluando → aprobado/rechazado) en una sola
        transacción. Devuelve su id (= su número de versión)."""
