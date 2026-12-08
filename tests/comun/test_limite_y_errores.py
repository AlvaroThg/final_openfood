"""Limitador de peticiones y formato común de errores (en español)."""

from __future__ import annotations

from typing import Annotated

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from comun.http import (
    CABECERA_SOLICITUD,
    MiddlewareDeSolicitud,
    instalar_manejadores_de_errores,
    mensaje_de_validacion,
)
from comun.limite_peticiones import LimitadorDeVentana


class Reloj:
    def __init__(self) -> None:
        self.ahora = 1000.0

    def __call__(self) -> float:
        return self.ahora


def test_el_limitador_corta_al_pasar_el_limite_y_dice_cuando_reintentar() -> None:
    reloj = Reloj()
    limitador = LimitadorDeVentana(3, 60, reloj=reloj)
    assert [limitador.registrar("ip").permitido for _ in range(3)] == [True, True, True]
    reloj.ahora += 20
    decision = limitador.registrar("ip")
    assert (decision.permitido, decision.reintentar_en_s) == (False, 40)
    assert limitador.registrar("otra-ip").permitido  # cada clave tiene su propio conteo


def test_la_ventana_se_desliza() -> None:
    reloj = Reloj()
    limitador = LimitadorDeVentana(1, 10, reloj=reloj)
    assert limitador.registrar("ip").permitido
    reloj.ahora += 10
    assert limitador.registrar("ip").permitido


def test_el_limitador_no_crece_sin_fin() -> None:
    reloj = Reloj()
    limitador = LimitadorDeVentana(1, 1, reloj=reloj, maximo_claves=10)
    for numero in range(50):
        limitador.registrar(f"ip-{numero}")
        reloj.ahora += 2
    assert len(limitador._eventos) <= 11


@pytest.mark.parametrize(
    ("error", "esperado"),
    [
        ({"type": "missing"}, "Falta este dato."),
        ({"type": "greater_than_equal", "ctx": {"ge": 0.0}}, "Debe ser mayor o igual a 0."),
        ({"type": "less_than_equal", "ctx": {"le": 3800.0}}, "Debe ser menor o igual a 3800."),
        ({"type": "less_than_equal", "ctx": {"le": 0.5}}, "Debe ser menor o igual a 0.5."),
        ({"type": "tipo_raro", "msg": "original"}, "original"),
    ],
)
def test_traduce_los_errores_de_validacion(error: dict, esperado: str) -> None:
    assert mensaje_de_validacion(error) == esperado


class Producto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sal_g: float = Field(ge=0, le=100)


@pytest.fixture
def cliente() -> TestClient:
    app = FastAPI()
    instalar_manejadores_de_errores(app)

    @app.post("/productos")
    def crear(producto: Producto) -> dict[str, float]:
        return {"sal_g": producto.sal_g}

    @app.get("/falla")
    def falla(motivo: Annotated[str, Query()] = "x") -> None:
        raise RuntimeError(motivo)

    app.add_middleware(MiddlewareDeSolicitud)
    return TestClient(app, raise_server_exceptions=False)


def test_un_error_de_validacion_sale_en_espanol_con_el_campo(cliente: TestClient) -> None:
    respuesta = cliente.post("/productos", json={"sal_g": -1, "color": "rojo"})
    assert respuesta.status_code == 422
    error = respuesta.json()["error"]
    assert error["codigo"] == "DATOS_INVALIDOS"
    mensajes = {tuple(d["campo"]): d["mensaje"] for d in error["detalles"]}
    assert mensajes == {
        ("body", "sal_g"): "Debe ser mayor o igual a 0.",
        ("body", "color"): "Este campo no está permitido.",
    }


def test_una_ruta_inexistente_responde_en_espanol(cliente: TestClient) -> None:
    error = cliente.get("/no-existe").json()["error"]
    assert (error["codigo"], error["mensaje"]) == ("NO_ENCONTRADO", "No existe esa ruta.")


def test_un_json_mal_formado_responde_en_espanol(cliente: TestClient) -> None:
    respuesta = cliente.post(
        "/productos", content=b"{no es json", headers={"content-type": "application/json"}
    )
    detalles = respuesta.json()["error"]["detalles"]
    assert detalles[0]["mensaje"] == "El cuerpo no es un JSON válido."


def test_un_error_inesperado_no_filtra_detalles(cliente: TestClient) -> None:
    respuesta = cliente.get("/falla", params={"motivo": "clave-secreta"})
    assert respuesta.status_code == 500
    assert "clave-secreta" not in respuesta.text
    assert respuesta.json()["error"]["codigo"] == "ERROR_INTERNO"


def test_cada_respuesta_lleva_su_id_de_solicitud(cliente: TestClient) -> None:
    propio = cliente.get("/no-existe", headers={CABECERA_SOLICITUD: "abc-123"})
    assert propio.headers[CABECERA_SOLICITUD] == "abc-123"
    assert propio.json()["error"]["solicitud_id"] == "abc-123"
    invalido = cliente.get("/no-existe", headers={CABECERA_SOLICITUD: "con espacios <script>"})
    assert invalido.headers[CABECERA_SOLICITUD] != "con espacios <script>"
