"""El modelo activo en memoria: cargarlo al arrancar y cambiarlo de forma segura.

Reglas:
- Solo se sirve un modelo verificado: hash SHA-256 y versiones de librerías ANTES de
  deserializar, y después la muestra de control (debe predecir exactamente lo mismo que al
  entrenarlo).
- La referencia al modelo en uso se cambia de una sola vez, DESPUÉS de que la base de datos
  confirmó la activación. Si la carga o la transacción fallan, sigue el modelo anterior.
- Las activaciones se hacen de a una (candado); las predicciones no esperan.
- Activar el modelo que ya está activo y cargado no hace nada (idempotente).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from comun.autorizacion import Identidad
from entrenamiento_nutriscore import (
    ModeloNoConfiableError,
    cargar_modelo,
    reproduce_muestra_control,
)

from ..dominio.errores import ModeloNoActivableError, ModeloNoEncontradoError
from ..dominio.modelos import ACTIVABLES, EstadoModelo, FichaDeModelo, ModeloEnMemoria
from ..interfaces.repositorios import RepositorioDeModelos

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoDeActivacion:
    modelo_id: int
    hubo_cambio: bool
    anterior_id: int | None


class GestorDelModeloActivo:
    def __init__(self, *, modelos: RepositorioDeModelos, reloj: Callable[[], datetime]) -> None:
        self._modelos = modelos
        self._reloj = reloj
        self._actual: ModeloEnMemoria | None = None
        self._error_de_carga: str | None = None
        self._candado = threading.Lock()

    @property
    def actual(self) -> ModeloEnMemoria | None:
        return self._actual

    @property
    def error_de_carga(self) -> str | None:
        """Por qué no se pudo cargar el modelo activo de la base (lo muestra /health)."""
        return self._error_de_carga

    def cargar_activo(self) -> ModeloEnMemoria | None:
        """Al arrancar: carga el modelo marcado como activo, si hay uno.

        Sin modelo activo (base recién creada) → None, sin error: /predicciones responde 503
        hasta que se entrene el primero. Con un modelo activo que no pasa la verificación → se
        anota el motivo y /health responde 503; un admin puede activar otro (volver atrás).
        """
        with self._candado:
            ficha = self._modelos.activo()
            if ficha is None:
                logger.info("sin_modelo_activo")
                return None
            try:
                self._actual = self._verificar_y_cargar(ficha)
                self._error_de_carga = None
            except ModeloNoConfiableError as exc:
                self._error_de_carga = str(exc)
                logger.error("modelo_activo_no_confiable", extra={"modelo_id": ficha.id})
                return None
            logger.info("modelo_cargado", extra={"modelo_id": ficha.id})
            return self._actual

    def activar(self, modelo_id: int, quien: Identidad) -> ResultadoDeActivacion:
        """verificar estado → cargar y verificar el archivo → transacción en la base →
        cambiar la referencia. Cualquier fallo deja todo como estaba."""
        with self._candado:
            ficha = self._modelos.buscar(modelo_id)
            if ficha is None:
                raise ModeloNoEncontradoError(str(modelo_id))
            cargado_id = self._actual.ficha.id if self._actual else None

            if ficha.estado is EstadoModelo.ACTIVO and cargado_id == modelo_id:
                return ResultadoDeActivacion(modelo_id, hubo_cambio=False, anterior_id=modelo_id)
            if ficha.estado is not EstadoModelo.ACTIVO and ficha.estado not in ACTIVABLES:
                raise ModeloNoActivableError(f"el modelo {modelo_id} está {ficha.estado}")

            nuevo = self._verificar_y_cargar(ficha)
            anterior_id = cargado_id
            if ficha.estado is not EstadoModelo.ACTIVO:
                anterior_id = self._modelos.activar(modelo_id, quien)
                nuevo = ModeloEnMemoria(
                    ficha=self._modelos.buscar(modelo_id) or ficha,
                    pipeline=nuevo.pipeline,
                    cargado_en=nuevo.cargado_en,
                )
            self._actual = nuevo
            self._error_de_carga = None

        logger.info(
            "modelo_activado",
            extra={"modelo_id": modelo_id, "anterior_id": anterior_id, "por_rol": str(quien.rol)},
        )
        return ResultadoDeActivacion(modelo_id, hubo_cambio=True, anterior_id=anterior_id)

    def _verificar_y_cargar(self, ficha: FichaDeModelo) -> ModeloEnMemoria:
        if ficha.archivo_sha256 is None or ficha.librerias is None:
            raise ModeloNoConfiableError(f"El modelo {ficha.id} no tiene archivo registrado.")
        archivo, muestra_control = self._modelos.archivo_y_control(ficha.id)
        pipeline = cargar_modelo(archivo, ficha.archivo_sha256, ficha.librerias)
        if not reproduce_muestra_control(pipeline, muestra_control):
            raise ModeloNoConfiableError(
                f"El modelo {ficha.id} no reproduce su muestra de control."
            )
        return ModeloEnMemoria(ficha=ficha, pipeline=pipeline, cargado_en=self._reloj())
