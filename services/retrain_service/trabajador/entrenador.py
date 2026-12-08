"""Los pasos de UN entrenamiento.

    1. leer de la base todas las filas con Nutri-Score real          (etapa leyendo_datos)
    2. dividir 70/15/15 por código y entrenar                        (entrenando)
    3. medir en validación y prueba; verificar que el modelo guardado
       y recargado predice igual (paridad)                           (evaluando)
    4. medir el modelo ACTIVO con el MISMO conjunto de validación    (comparando_con_el_activo)
    5. aplicar la política de calidad y guardar todo en `modelos`    (guardando)
    6. si aprobó y se pidió: pedirle a ia_backend que lo active      (activando)

El modelo nuevo nunca reemplaza al activo por sí mismo: solo ia_backend activa, y solo un
modelo aprobado. Si algo falla, el entrenamiento queda 'fallido' con un mensaje legible.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from entrenamiento_nutriscore import (
    COLUMNAS_ENTRADA,
    POLITICA_CALIDAD,
    calcular_metricas,
    cargar_modelo,
    crear_muestra_control,
    dividir_datos,
    entrenar_modelo,
    evaluar_calidad,
    huella_sha256,
    modelo_a_bytes,
    versiones_librerias,
)

from ..app.dominio.entrenamientos import Activacion, Entrenamiento, Etapa
from ..app.interfaces.repositorios import (
    ModeloGuardable,
    RepositorioDeEntrenamientos,
    RepositorioDeModelos,
)
from ..app.interfaces.servicios import ClienteDeActivacion

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Resultado:
    modelo_id: int
    aprobado: bool
    activacion: Activacion


def huella_de_datos(tabla: pd.DataFrame) -> str:
    """SHA-256 del contenido exacto con que se entrenó (para reproducir el entrenamiento)."""
    por_fila = pd.util.hash_pandas_object(tabla, index=False).to_numpy()
    return hashlib.sha256(por_fila.tobytes()).hexdigest()


class Entrenador:
    def __init__(
        self,
        *,
        entrenamientos: RepositorioDeEntrenamientos,
        modelos: RepositorioDeModelos,
        activador: ClienteDeActivacion,
    ) -> None:
        self._entrenamientos = entrenamientos
        self._modelos = modelos
        self._activador = activador

    def ejecutar(self, pedido: Entrenamiento) -> Resultado:
        """Ejecuta el pedido y lo deja 'terminado'. Si algo falla, lanza la excepción: el bucle
        la registra y marca el pedido como 'fallido'."""
        etapa = self._etapa(pedido.id)

        etapa(Etapa.LEYENDO_DATOS)
        tabla = self._modelos.leer_datos_de_entrenamiento(pedido.datos)
        logger.info("datos_leidos", extra={"entrenamiento_id": pedido.id, "filas": len(tabla)})

        etapa(Etapa.ENTRENANDO)
        resultado = entrenar_modelo(tabla, pedido.algoritmo, dict(pedido.hiperparametros))

        etapa(Etapa.EVALUANDO)
        archivo = modelo_a_bytes(resultado.pipeline)
        sha256 = huella_sha256(archivo)
        librerias = versiones_librerias()
        validacion = dividir_datos(tabla)["validacion"]
        recargado = cargar_modelo(archivo, sha256, librerias)
        entradas = validacion[list(COLUMNAS_ENTRADA)]
        paridad = bool(
            np.allclose(
                resultado.pipeline.predict_proba(entradas),
                recargado.predict_proba(entradas),
                atol=1e-9,
            )
        )

        etapa(Etapa.COMPARANDO)
        f1_activo = self._f1_del_activo(validacion)

        etapa(Etapa.GUARDANDO)
        decision = evaluar_calidad(
            resultado.metricas_validacion,
            f1_modelo_activo=f1_activo,
            tamano_bytes=len(archivo),
            paridad_ok=paridad,
        )
        modelo_id = self._modelos.guardar(
            ModeloGuardable(
                entrenamiento_id=pedido.id,
                algoritmo=resultado.algoritmo,
                hiperparametros=resultado.hiperparametros,
                aprobado=decision.aprobado,
                filas_por_conjunto=resultado.filas_por_conjunto,
                huella_datos=huella_de_datos(tabla),
                metricas={
                    "validacion": resultado.metricas_validacion,
                    "prueba": resultado.metricas_prueba,
                    "f1_modelo_activo": f1_activo,
                },
                decision_calidad=decision.a_diccionario(),
                politica_calidad=POLITICA_CALIDAD.version,
                # Un modelo rechazado nunca se puede activar: no hace falta guardar el archivo.
                archivo=archivo if decision.aprobado else None,
                archivo_sha256=sha256,
                archivo_bytes=len(archivo),
                librerias=librerias,
                muestra_control=crear_muestra_control(resultado.pipeline, validacion),
                segundos_entrenamiento=resultado.segundos_entrenamiento,
            )
        )
        logger.info(
            "modelo_evaluado",
            extra={
                "entrenamiento_id": pedido.id,
                "modelo_id": modelo_id,
                "aprobado": decision.aprobado,
                "f1_macro": resultado.metricas_validacion["f1_macro"],
            },
        )

        activacion = Activacion.OMITIDA
        if decision.aprobado and not pedido.activar_si_aprueba:
            activacion = Activacion.NO_SOLICITADA
        elif decision.aprobado:
            etapa(Etapa.ACTIVANDO)
            activado = self._activador.solicitar(modelo_id)
            activacion = Activacion.ACTIVADO if activado else Activacion.FALLIDA
        self._entrenamientos.terminar(pedido.id, activacion)
        return Resultado(modelo_id=modelo_id, aprobado=decision.aprobado, activacion=activacion)

    def _f1_del_activo(self, validacion: pd.DataFrame) -> float | None:
        """F1 macro del modelo activo con el mismo conjunto de validación (comparación justa).
        Si el activo no se puede cargar (hash o librerías distintas), falla: no se decide a
        ciegas si el modelo nuevo es mejor."""
        activo = self._modelos.modelo_activo()
        if activo is None:
            return None
        pipeline = cargar_modelo(activo.archivo, activo.archivo_sha256, activo.librerias)
        f1: float = calcular_metricas(pipeline, validacion)["f1_macro"]
        return f1

    def _etapa(self, entrenamiento_id: int) -> Callable[[Etapa], None]:
        def cambiar(etapa: Etapa) -> None:
            self._entrenamientos.cambiar_etapa(entrenamiento_id, etapa)
            logger.info("etapa", extra={"entrenamiento_id": entrenamiento_id, "etapa": str(etapa)})

        return cambiar
