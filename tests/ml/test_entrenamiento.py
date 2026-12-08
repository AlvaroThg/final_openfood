"""Entrenamiento de punta a punta con datos sintéticos, guardado y carga verificada."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import entrenamiento_nutriscore as ml


def _datos_sinteticos(filas: int = 2500) -> pd.DataFrame:
    """Productos cuyo grado depende del azúcar y la sal, para que el modelo tenga qué aprender."""
    azar = np.random.default_rng(ml.SEMILLA)
    azucares = azar.uniform(0, 50, filas)
    sal = azar.uniform(0, 3, filas)
    puntaje = azucares / 10 + sal
    grado = np.array(ml.GRADOS)[np.digitize(puntaje, [1.5, 3, 4.5, 6])]
    saturadas = azar.uniform(0, 10, filas)
    tabla = pd.DataFrame(
        {
            "codigo": [str(7790000000 + i) for i in range(filas)],
            "nutriscore": grado,
            "energia_kj": azar.uniform(100, 2500, filas),
            "grasas_g": saturadas + azar.uniform(0, 5, filas),
            "grasas_saturadas_g": saturadas,
            "carbohidratos_g": azucares + azar.uniform(0, 10, filas),
            "azucares_g": azucares,
            "proteinas_g": azar.uniform(0, 20, filas),
            "sal_g": sal,
            "grupo_alimento": azar.choice(list(ml.GRUPOS_ALIMENTO), filas),
            "subgrupo_alimento": azar.choice(ml.SUBGRUPOS_ALIMENTO, filas),
        }
    )
    # El resto de las columnas con valores chicos y válidos: el modelo ve todas las entradas.
    for nutriente in ml.NUTRIENTES:
        if nutriente.columna not in tabla:
            tabla[nutriente.columna] = azar.uniform(0, min(nutriente.maximo, 1), filas)
    return tabla


@pytest.fixture(scope="module")
def resultado() -> ml.ResultadoEntrenamiento:
    return ml.entrenar_modelo(_datos_sinteticos(), "arbol_decision")


def test_entrena_y_mide_en_validacion_y_prueba(resultado: ml.ResultadoEntrenamiento) -> None:
    assert resultado.metricas_validacion["f1_macro"] > 0.8
    assert set(resultado.metricas_prueba["por_clase"]) == set(ml.GRADOS)
    assert sum(resultado.filas_por_conjunto.values()) == 2500


def test_es_reproducible() -> None:
    datos = _datos_sinteticos(1500)
    primero = ml.entrenar_modelo(datos, "arbol_decision")
    segundo = ml.entrenar_modelo(datos, "arbol_decision")
    assert primero.metricas_validacion["f1_macro"] == segundo.metricas_validacion["f1_macro"]


def test_guardar_y_cargar_predice_lo_mismo(resultado: ml.ResultadoEntrenamiento) -> None:
    datos = ml.modelo_a_bytes(resultado.pipeline)
    cargado = ml.cargar_modelo(datos, ml.huella_sha256(datos), ml.versiones_librerias())
    validacion = ml.dividir_datos(_datos_sinteticos())["validacion"]
    muestra = ml.crear_muestra_control(resultado.pipeline, validacion)
    assert ml.reproduce_muestra_control(cargado, muestra)


def test_no_carga_un_modelo_alterado(resultado: ml.ResultadoEntrenamiento) -> None:
    datos = ml.modelo_a_bytes(resultado.pipeline)
    with pytest.raises(ml.ModeloNoConfiableError, match="hash"):
        ml.cargar_modelo(datos + b"x", ml.huella_sha256(datos), ml.versiones_librerias())


def test_no_carga_con_otras_versiones_de_librerias(resultado: ml.ResultadoEntrenamiento) -> None:
    datos = ml.modelo_a_bytes(resultado.pipeline)
    otras = {**ml.versiones_librerias(), "scikit-learn": "0.0.1"}
    with pytest.raises(ml.ModeloNoConfiableError, match="Versiones"):
        ml.cargar_modelo(datos, ml.huella_sha256(datos), otras)


def test_predice_un_grado_con_probabilidades(resultado: ml.ResultadoEntrenamiento) -> None:
    grado, probabilidades = ml.predecir(
        resultado.pipeline,
        {
            "energia_kj": 500,
            "grasas_saturadas_g": 1,
            "azucares_g": 2,
            "proteinas_g": 5,
            "sal_g": 0.1,
        },
    )
    assert grado in ml.GRADOS
    assert set(probabilidades) == set(ml.GRADOS)
    assert sum(probabilidades.values()) == pytest.approx(1, abs=1e-4)


def test_pide_un_minimo_de_filas() -> None:
    with pytest.raises(ml.DatosInsuficientesError, match="al menos"):
        ml.entrenar_modelo(_datos_sinteticos(100), "arbol_decision")


@pytest.mark.parametrize(
    ("algoritmo", "hiperparametros", "mensaje"),
    [
        ("svm", None, "desconocido"),
        ("lightgbm", {"n_arboles": 5}, "entre"),
        ("lightgbm", {"profundidad_maxima": 3}, "no permitidos"),
    ],
)
def test_rechaza_configuraciones_invalidas(
    algoritmo: str, hiperparametros: dict[str, float] | None, mensaje: str
) -> None:
    with pytest.raises(ml.ConfiguracionInvalidaError, match=mensaje):
        ml.resolver_hiperparametros(algoritmo, hiperparametros)
