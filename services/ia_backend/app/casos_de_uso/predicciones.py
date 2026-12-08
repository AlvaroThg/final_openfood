"""Casos de uso de las predicciones: predecir, ver el historial y escribir el resultado real."""

from __future__ import annotations

import logging
import time
from typing import Any

from comun.autorizacion import Identidad
from entrenamiento_nutriscore import predecir, validar_entrada

from ..dominio.errores import (
    EntradaInvalidaError,
    PrediccionNoEncontradaError,
    SinModeloActivoError,
)
from ..dominio.predicciones import (
    PaginaDePredicciones,
    Prediccion,
    PrediccionNueva,
    ResumenDePredicciones,
)
from ..interfaces.repositorios import RepositorioDePredicciones
from .modelo_activo import GestorDelModeloActivo

logger = logging.getLogger(__name__)


class ServicioDePredicciones:
    def __init__(
        self, *, gestor: GestorDelModeloActivo, predicciones: RepositorioDePredicciones
    ) -> None:
        self._gestor = gestor
        self._predicciones = predicciones

    def predecir(
        self,
        quien: Identidad,
        entradas: dict[str, Any],
        *,
        codigo: str | None = None,
        nombre: str | None = None,
        nutriscore_real: str | None = None,
    ) -> Prediccion:
        """validar (mismas reglas que el CSV) → predecir con el modelo activo → guardar la fila
        con el grado de la IA, el modelo exacto y, si vino, el resultado real."""
        motivos = validar_entrada(entradas)
        if motivos:
            raise EntradaInvalidaError(motivos)
        modelo = self._gestor.actual  # se toma una vez: si cambia a mitad, no afecta
        if modelo is None:
            raise SinModeloActivoError

        inicio = time.perf_counter()
        grado, probabilidades = predecir(modelo.pipeline, entradas)
        milisegundos = round((time.perf_counter() - inicio) * 1000, 2)

        prediccion = self._predicciones.guardar(
            PrediccionNueva(
                codigo=codigo,
                nombre=nombre,
                entradas=entradas,
                nutriscore_ia=grado,
                confianza=probabilidades[grado],
                probabilidades=probabilidades,
                modelo_id=modelo.ficha.id,
                tiempo_inferencia_ms=milisegundos,
                nutriscore_real=nutriscore_real,
            ),
            quien,
        )
        logger.info(
            "prediccion_hecha",
            extra={
                "prediccion_id": prediccion.id,
                "modelo_id": modelo.ficha.id,
                "tiempo_inferencia_ms": milisegundos,
            },
        )
        return prediccion

    def listar(
        self, quien: Identidad, *, todas: bool, pendientes: bool, pagina: int, por_pagina: int
    ) -> PaginaDePredicciones:
        return self._predicciones.listar(
            quien,
            todas=todas and quien.es_admin,
            pendientes=pendientes,
            pagina=pagina,
            por_pagina=por_pagina,
        )

    def buscar(self, quien: Identidad, prediccion_id: int) -> Prediccion:
        prediccion = self._predicciones.buscar(quien, prediccion_id)
        if prediccion is None:
            raise PrediccionNoEncontradaError(str(prediccion_id))
        return prediccion

    def registrar_real(self, quien: Identidad, prediccion_id: int, grado: str) -> Prediccion:
        """El resultado real se escribe una sola vez y solo lo escribe quien hizo la
        predicción. Desde ese momento la fila también sirve para entrenar."""
        prediccion = self._predicciones.registrar_real(quien, prediccion_id, grado)
        logger.info(
            "resultado_real_registrado",
            extra={"prediccion_id": prediccion_id, "acierto": prediccion.acierto},
        )
        return prediccion

    def resumen(self, quien: Identidad, *, todas: bool) -> ResumenDePredicciones:
        return self._predicciones.resumen(quien, todas=todas and quien.es_admin)
