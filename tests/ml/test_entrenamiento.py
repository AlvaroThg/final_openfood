"""Entrenamiento de punta a punta con datos sintéticos, guardado y carga verificada."""

from __future__ import annotations

import json

import pytest

import entrenamiento_nutriscore as ml
from tests.helpers.datos import datos_sinteticos


@pytest.fixture(scope="module")
def resultado() -> ml.ResultadoEntrenamiento:
    return ml.entrenar_modelo(datos_sinteticos(), "arbol_decision")


def test_entrena_y_mide_en_validacion_y_prueba(resultado: ml.ResultadoEntrenamiento) -> None:
    assert resultado.metricas_validacion["f1_macro"] > 0.8
    assert set(resultado.metricas_prueba["por_clase"]) == set(ml.GRADOS)
    assert sum(resultado.filas_por_conjunto.values()) == 2500


def test_es_reproducible() -> None:
    datos = datos_sinteticos(1500)
    primero = ml.entrenar_modelo(datos, "arbol_decision")
    segundo = ml.entrenar_modelo(datos, "arbol_decision")
    assert primero.metricas_validacion["f1_macro"] == segundo.metricas_validacion["f1_macro"]


def test_guardar_y_cargar_predice_lo_mismo(resultado: ml.ResultadoEntrenamiento) -> None:
    datos = ml.modelo_a_bytes(resultado.pipeline)
    cargado = ml.cargar_modelo(datos, ml.huella_sha256(datos), ml.versiones_librerias())
    validacion = ml.dividir_datos(datos_sinteticos())["validacion"]
    muestra = ml.crear_muestra_control(resultado.pipeline, validacion)
    assert ml.reproduce_muestra_control(cargado, muestra)


def test_la_muestra_de_control_guarda_los_numeros_exactos(
    resultado: ml.ResultadoEntrenamiento,
) -> None:
    # Regresión: to_json redondeaba a 10 cifras y un reentrenamiento real no reproducía su
    # muestra (0.0299999999999999 se guardaba como 0.03), así que ia_backend no lo activaba.
    validacion = ml.dividir_datos(datos_sinteticos())["validacion"].copy()
    validacion["sal_g"] = 0.0299999999999999
    validacion["grupo_alimento"] = None
    muestra = json.loads(json.dumps(ml.crear_muestra_control(resultado.pipeline, validacion)))
    assert {fila["sal_g"] for fila in muestra["entradas"]} == {0.0299999999999999}
    assert {fila["grupo_alimento"] for fila in muestra["entradas"]} == {None}
    assert ml.reproduce_muestra_control(resultado.pipeline, muestra)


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
        ml.entrenar_modelo(datos_sinteticos(100), "arbol_decision")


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
