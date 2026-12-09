"""ia_backend de punta a punta contra PostgreSQL real, con un modelo entrenado de verdad.

Cubre: predicción con la versión exacta del modelo, resultado real escrito por el usuario,
historial aislado por usuario, permisos de administración y activación de modelos.
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from comun.tokens import Rol
from tests.helpers import pg
from tests.helpers.servicios import FIRMADOR, api_de_ia, cabecera, modelo_real_aprobado

pytestmark = pytest.mark.integration

PRODUCTO = {
    "nombre": "Galletas de prueba",
    "energia_kj": 2000,
    "grasas_g": 20,
    "grasas_saturadas_g": 10,
    "carbohidratos_g": 60,
    "azucares_g": 35,
    "proteinas_g": 6,
    "sal_g": 0.8,
}


@pytest.fixture
def personas(base: str) -> dict[str, UUID]:
    return {
        "admin": pg.crear_usuario(base, "docente@ejemplo.com", "admin"),
        "ana": pg.crear_usuario(base, "ana@ejemplo.com"),
        "beto": pg.crear_usuario(base, "beto@ejemplo.com"),
    }


@pytest.fixture
def modelo(base: str, personas: dict[str, UUID]) -> int:
    modelo_id = modelo_real_aprobado(base, personas["admin"])
    pg.activar_modelo(base, modelo_id)
    return modelo_id


@pytest.fixture
def cliente(base: str, modelo: int) -> Iterator[TestClient]:
    with api_de_ia(base) as cliente:
        yield cliente


def _como(personas: dict[str, UUID], quien: str) -> dict[str, str]:
    return cabecera(personas[quien], Rol.ADMIN if quien == "admin" else Rol.USUARIO)


def _predecir(cliente: TestClient, encabezado: dict[str, str]) -> dict:
    respuesta = cliente.post("/predicciones", json=PRODUCTO, headers=encabezado)
    assert respuesta.status_code == 201, respuesta.text
    return dict(respuesta.json())


def test_predice_con_la_version_exacta_del_modelo(
    cliente: TestClient, personas: dict[str, UUID], modelo: int
) -> None:
    prediccion = _predecir(cliente, _como(personas, "ana"))
    assert prediccion["nutriscore_ia"] in "ABCDE"
    assert prediccion["modelo"]["id"] == modelo
    assert prediccion["modelo"]["algoritmo"] == "arbol_decision"  # el que de verdad se entrenó
    assert sum(prediccion["probabilidades"].values()) == pytest.approx(1, abs=1e-3)
    assert prediccion["nutriscore_real"] is None and prediccion["acierto"] is None


def test_datos_imposibles_se_rechazan_en_espanol(
    cliente: TestClient, personas: dict[str, UUID]
) -> None:
    respuesta = cliente.post(
        "/predicciones",
        json={**PRODUCTO, "grasas_saturadas_g": 50},
        headers=_como(personas, "ana"),
    )
    assert respuesta.status_code == 422
    assert "Las grasas saturadas superan a las grasas totales" in respuesta.text


def test_el_codigo_de_barras_solo_admite_digitos_0_a_9(
    cliente: TestClient, personas: dict[str, UUID]
) -> None:
    # Con \d pasaba la validación, la base lo rechazaba y la API respondía 500.
    respuesta = cliente.post(
        "/predicciones", json={**PRODUCTO, "codigo": "١٢٣"}, headers=_como(personas, "ana")
    )
    assert respuesta.status_code == 422, respuesta.text
    assert respuesta.json()["error"]["detalles"][0]["campo"][-1] == "codigo"


def test_el_usuario_registra_el_resultado_real_una_vez(
    cliente: TestClient, personas: dict[str, UUID]
) -> None:
    encabezado = _como(personas, "ana")
    prediccion = _predecir(cliente, encabezado)
    ruta = f"/predicciones/{prediccion['id']}/resultado-real"
    primera = cliente.put(
        ruta, json={"nutriscore_real": prediccion["nutriscore_ia"]}, headers=encabezado
    )
    assert primera.status_code == 200, primera.text
    assert primera.json()["acierto"] is True
    segunda = cliente.put(ruta, json={"nutriscore_real": "A"}, headers=encabezado)
    assert segunda.status_code == 409


def test_cada_usuario_ve_solo_su_historial(cliente: TestClient, personas: dict[str, UUID]) -> None:
    de_ana = _predecir(cliente, _como(personas, "ana"))
    _predecir(cliente, _como(personas, "beto"))

    historial = cliente.get("/predicciones", headers=_como(personas, "ana")).json()
    assert [p["id"] for p in historial["elementos"]] == [de_ana["id"]]
    ajena = cliente.get(f"/predicciones/{de_ana['id']}", headers=_como(personas, "beto"))
    assert ajena.status_code == 404  # ni siquiera revela que existe
    real_ajeno = cliente.put(
        f"/predicciones/{de_ana['id']}/resultado-real",
        json={"nutriscore_real": "A"},
        headers=_como(personas, "beto"),
    )
    assert real_ajeno.status_code == 404


def test_el_admin_ve_todas_las_predicciones(cliente: TestClient, personas: dict[str, UUID]) -> None:
    _predecir(cliente, _como(personas, "ana"))
    _predecir(cliente, _como(personas, "beto"))
    todas = cliente.get("/predicciones", params={"todas": True}, headers=_como(personas, "admin"))
    assert todas.json()["total"] == 2


def test_un_usuario_no_entra_a_la_administracion(
    cliente: TestClient, personas: dict[str, UUID], modelo: int
) -> None:
    assert cliente.get("/admin/modelos", headers=_como(personas, "ana")).status_code == 403
    respuesta = cliente.get("/admin/modelos", headers=_como(personas, "admin"))
    assert respuesta.status_code == 200
    assert [(m["id"], m["estado"]) for m in respuesta.json()] == [(modelo, "activo")]


def test_activar_otro_modelo_y_volver_atras(
    cliente: TestClient, base: str, personas: dict[str, UUID], modelo: int
) -> None:
    nuevo = modelo_real_aprobado(base, personas["admin"])
    admin = _como(personas, "admin")
    assert cliente.post(f"/admin/modelos/{nuevo}/activar", headers=admin).status_code == 200
    assert cliente.get("/modelo/activo", headers=admin).json()["id"] == nuevo
    assert _predecir(cliente, _como(personas, "ana"))["modelo"]["id"] == nuevo
    # Volver al anterior (archivado → activo) también se permite.
    assert cliente.post(f"/admin/modelos/{modelo}/activar", headers=admin).status_code == 200
    assert cliente.get("/modelo/activo", headers=admin).json()["id"] == modelo


def test_la_activacion_interna_exige_token_de_servicio(
    cliente: TestClient, base: str, personas: dict[str, UUID]
) -> None:
    nuevo = modelo_real_aprobado(base, personas["admin"])
    ruta = f"/interno/modelos/{nuevo}/activar"
    assert cliente.post(ruta, headers=_como(personas, "admin")).status_code == 401
    servicio = {"Authorization": f"Bearer {FIRMADOR.token_de_servicio('retrain_service')}"}
    respuesta = cliente.post(ruta, headers=servicio)
    assert respuesta.status_code == 200
    assert respuesta.json()["modelo_id"] == nuevo
    assert respuesta.json()["hubo_cambio"] is True
    assert cliente.get("/modelo/activo", headers=_como(personas, "admin")).json()["id"] == nuevo


def test_sin_modelo_activo_no_se_predice(base: str, personas: dict[str, UUID]) -> None:
    with api_de_ia(base) as cliente:
        respuesta = cliente.post("/predicciones", json=PRODUCTO, headers=_como(personas, "ana"))
    assert respuesta.status_code == 503
