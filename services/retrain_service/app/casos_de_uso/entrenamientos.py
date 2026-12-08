"""Pedir y consultar entrenamientos. La API solo deja el pedido en la cola; lo ejecuta el
trabajador (retrain_service/trabajador)."""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from comun.autorizacion import Identidad
from entrenamiento_nutriscore import (
    ALGORITMOS,
    MINIMO_FILAS_PARA_ENTRENAR,
    POLITICA_CALIDAD,
    ConfiguracionInvalidaError,
    resolver_hiperparametros,
)

from ..dominio.entrenamientos import Entrenamiento, OrigenDeDatos, PedidoDeEntrenamiento
from ..dominio.errores import (
    DatosInsuficientesParaEntrenarError,
    EntrenamientoEnCursoError,
    EntrenamientoNoEncontradoError,
    OpcionesInvalidasError,
)
from ..interfaces.repositorios import RepositorioDeEntrenamientos

logger = logging.getLogger(__name__)


def opciones_de_entrenamiento() -> dict[str, Any]:
    """Lo que el admin puede elegir: algoritmo, hiperparámetros (con sus límites) y datos.
    Sale de ALGORITMOS en el script de entrenamiento: una sola fuente."""
    return {
        "algoritmos": [
            {
                "nombre": nombre,
                "titulo": algoritmo.nombre,
                "descripcion": algoritmo.descripcion,
                "hiperparametros": [
                    {"nombre": h_nombre, **asdict(h)}
                    for h_nombre, h in algoritmo.ajustables.items()
                ],
                "fijos": {clave: str(valor) for clave, valor in algoritmo.fijos.items()},
            }
            for nombre, algoritmo in ALGORITMOS.items()
        ],
        "datos": [
            {
                "valor": OrigenDeDatos.TODOS,
                "descripcion": "CSV cargados + predicciones con resultado real",
            },
            {"valor": OrigenDeDatos.SOLO_CSV, "descripcion": "Solo las filas de los CSV cargados"},
        ],
        "minimo_filas": MINIMO_FILAS_PARA_ENTRENAR,
        "politica_calidad": asdict(POLITICA_CALIDAD),
    }


class ServicioDeEntrenamientos:
    def __init__(self, *, entrenamientos: RepositorioDeEntrenamientos) -> None:
        self._entrenamientos = entrenamientos

    def solicitar(self, quien: Identidad, pedido: PedidoDeEntrenamiento) -> Entrenamiento:
        """Valida las opciones, revisa que haya datos y que no haya otro en curso, y encola."""
        try:
            hiperparametros = resolver_hiperparametros(pedido.algoritmo, pedido.hiperparametros)
        except ConfiguracionInvalidaError as exc:
            raise OpcionesInvalidasError(str(exc)) from exc
        if self._entrenamientos.hay_pendiente(quien):
            raise EntrenamientoEnCursoError
        filas = self._entrenamientos.filas_con_real(quien, pedido.datos)
        if filas < MINIMO_FILAS_PARA_ENTRENAR:
            raise DatosInsuficientesParaEntrenarError(
                f"Hay {filas} filas con Nutri-Score real y se necesitan al menos"
                f" {MINIMO_FILAS_PARA_ENTRENAR}. Carga un CSV primero."
            )
        entrenamiento = self._entrenamientos.crear(
            quien,
            PedidoDeEntrenamiento(
                algoritmo=pedido.algoritmo,
                hiperparametros=hiperparametros,
                datos=pedido.datos,
                activar_si_aprueba=pedido.activar_si_aprueba,
            ),
        )
        logger.info(
            "entrenamiento_encolado",
            extra={"entrenamiento_id": entrenamiento.id, "algoritmo": pedido.algoritmo},
        )
        return entrenamiento

    def buscar(self, quien: Identidad, entrenamiento_id: int) -> Entrenamiento:
        entrenamiento = self._entrenamientos.buscar(quien, entrenamiento_id)
        if entrenamiento is None:
            raise EntrenamientoNoEncontradoError(str(entrenamiento_id))
        return entrenamiento

    def listar(self, quien: Identidad, *, limite: int = 50) -> list[Entrenamiento]:
        return self._entrenamientos.listar(quien, limite=limite)
