"""División estable por código de barras y política de calidad para aprobar un modelo."""

from __future__ import annotations

from typing import Any

import pandas as pd

import entrenamiento_nutriscore as ml


def test_un_producto_cae_siempre_en_el_mismo_conjunto() -> None:
    codigos = [str(7790000000 + i) for i in range(2000)]
    primera = [ml.conjunto_de(c) for c in codigos]
    assert primera == [ml.conjunto_de(c) for c in codigos]


def test_la_division_respeta_70_15_15() -> None:
    tabla = pd.DataFrame({"codigo": [str(i) for i in range(20000)]})
    tamanos = {nombre: len(parte) for nombre, parte in ml.dividir_datos(tabla).items()}
    assert sum(tamanos.values()) == 20000
    assert abs(tamanos["entrenamiento"] / 20000 - 0.70) < 0.02
    assert abs(tamanos["validacion"] / 20000 - 0.15) < 0.02
    assert abs(tamanos["prueba"] / 20000 - 0.15) < 0.02


def test_los_conjuntos_no_comparten_productos() -> None:
    tabla = pd.DataFrame({"codigo": [str(i) for i in range(5000)]})
    partes = ml.dividir_datos(tabla)
    vistos = [set(parte["codigo"]) for parte in partes.values()]
    assert not (vistos[0] & vistos[1] or vistos[0] & vistos[2] or vistos[1] & vistos[2])


def _metricas(f1: float, minimo_por_clase: float = 0.95) -> dict[str, Any]:
    clase = {"precision": minimo_por_clase, "recall": minimo_por_clase}
    return {"f1_macro": f1, "por_clase": {g: clase for g in ml.GRADOS}, "por_grupo": {}}


def _decidir(metricas: dict[str, Any], **otros: Any) -> ml.DecisionCalidad:
    parametros = {"f1_modelo_activo": None, "tamano_bytes": 1000, "paridad_ok": True, **otros}
    return ml.evaluar_calidad(metricas, **parametros)


def _fallidos(decision: ml.DecisionCalidad) -> set[str]:
    return {c.nombre for c in decision.criterios if c.bloqueante and not c.cumple}


def test_aprueba_un_modelo_que_cumple_todo() -> None:
    decision = _decidir(_metricas(0.95))
    assert decision.aprobado
    assert decision.version_politica == "qp-2"


def test_rechaza_si_el_f1_macro_es_bajo() -> None:
    assert _fallidos(_decidir(_metricas(0.85))) == {"f1_macro_minimo"}


def test_no_aprueba_por_una_sola_metrica_global() -> None:
    """Un F1 alto no alcanza si una clase queda abandonada."""
    metricas = _metricas(0.96)
    metricas["por_clase"]["B"] = {"precision": 0.70, "recall": 0.95}
    assert _fallidos(_decidir(metricas)) == {"precision_B"}


def test_rechaza_si_empeora_frente_al_modelo_activo() -> None:
    assert "sin_retroceso" in _fallidos(_decidir(_metricas(0.92), f1_modelo_activo=0.978))
    assert _decidir(_metricas(0.975), f1_modelo_activo=0.978).aprobado  # dentro de la tolerancia


def test_rechaza_un_modelo_demasiado_grande_o_sin_paridad() -> None:
    decision = _decidir(_metricas(0.95), tamano_bytes=50 * 1024 * 1024, paridad_ok=False)
    assert _fallidos(decision) == {"tamano", "paridad"}


def test_un_grupo_debil_solo_advierte() -> None:
    metricas = _metricas(0.95)
    metricas["por_grupo"] = {"bebidas": {"f1_macro": 0.5}}
    decision = _decidir(metricas)
    assert decision.aprobado
    grupo = next(c for c in decision.criterios if c.nombre == "grupo_bebidas")
    assert not grupo.cumple and not grupo.bloqueante
