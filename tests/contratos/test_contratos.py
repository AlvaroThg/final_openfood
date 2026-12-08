"""Contratos entre las piezas: ML ↔ ia_backend ↔ documentación publicada.

No necesitan base de datos: comparan esquemas y rutas declaradas.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import entrenamiento_nutriscore as ml
from services.ia_backend.app.esquemas.predicciones import DatosDelProducto

RAIZ = Path(__file__).resolve().parents[2]


def test_la_api_de_prediccion_acepta_exactamente_las_entradas_del_modelo() -> None:
    """Si el modelo gana o pierde una columna, el esquema HTTP debe cambiar con él."""
    campos = set(DatosDelProducto.model_fields) - {"codigo", "nombre", "nutriscore_real"}
    assert campos == set(ml.COLUMNAS_ENTRADA)


def test_los_obligatorios_de_la_api_son_los_del_modelo() -> None:
    obligatorios = {
        nombre for nombre, campo in DatosDelProducto.model_fields.items() if campo.is_required()
    }
    assert obligatorios == set(ml.COLUMNAS_OBLIGATORIAS)


@pytest.mark.parametrize("columna", ml.COLUMNAS_NUMERICAS)
def test_los_rangos_de_la_api_son_los_del_modelo(columna: str) -> None:
    propiedad = DatosDelProducto.model_json_schema()["properties"][columna]
    variantes = propiedad.get("anyOf", [propiedad])
    numero = next(v for v in variantes if v.get("type") == "number")
    nutriente = ml.NUTRIENTE_POR_COLUMNA[columna]
    assert (numero["minimum"], numero["maximum"]) == (nutriente.minimo, nutriente.maximo)


@pytest.mark.parametrize(
    ("servicio", "rutas"),
    [
        ("auth_service", {"/health", "/auth/registro", "/auth/iniciar-sesion"}),
        (
            "ia_backend",
            {"/health", "/predicciones", "/predicciones/{prediccion_id}/resultado-real"},
        ),
        ("retrain_service", {"/health", "/cargas", "/entrenamientos"}),
    ],
)
def test_la_documentacion_publicada_tiene_las_rutas_principales(
    servicio: str, rutas: set[str]
) -> None:
    documento = json.loads(
        (RAIZ / "docs" / "swagger" / f"{servicio}.openapi.json").read_text(encoding="utf-8")
    )
    assert rutas <= set(documento["paths"])


def test_la_documentacion_de_ia_coincide_con_el_codigo() -> None:
    """docs/swagger se regenera con scripts/export_openapi.py; esta prueba avisa si quedó vieja."""
    from services.ia_backend.app.rutas.modelos import router as modelos
    from services.ia_backend.app.rutas.predicciones import router as predicciones

    en_codigo = {ruta.path for ruta in [*modelos.routes, *predicciones.routes]}  # type: ignore[attr-defined]
    documento = json.loads(
        (RAIZ / "docs" / "swagger" / "ia_backend.openapi.json").read_text(encoding="utf-8")
    )
    publicadas = {ruta for ruta in documento["paths"] if not ruta.startswith("/interno")}
    assert publicadas <= en_codigo
