"""Contrato frontend ↔ backend: los tipos de frontend/src/lib/tipos.ts están escritos a mano como
copia de los esquemas Pydantic. Esta prueba avisa si uno cambia y el otro no.

Compara los NOMBRES de los campos de primer nivel (los tipos los revisa TypeScript en el build).
La tabla de abajo dice qué interfaz corresponde a qué esquema; una interfaz que no aparece en
ella es solo del frontend.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import BaseModel

from services.auth_service.app.esquemas import cuentas as auth
from services.ia_backend.app.esquemas import modelos as ia_modelos
from services.ia_backend.app.esquemas import predicciones as ia_predicciones
from services.retrain_service.app import esquemas as entrenamiento

TIPOS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "tipos.ts"

INTERFAZ_A_ESQUEMA: dict[str, type[BaseModel]] = {
    "Token": auth.Token,
    "Usuario": auth.UsuarioPublico,
    "Nutriente": ia_modelos.Nutriente,
    "EsquemaDeEntrada": ia_modelos.EsquemaDeEntrada,
    "ModeloUsado": ia_predicciones.ModeloUsado,
    "Prediccion": ia_predicciones.PrediccionRespuesta,
    "ResumenDePredicciones": ia_predicciones.ResumenDePredicciones,
    "FichaDeModelo": ia_modelos.FichaDeModelo,
    "CambioDeEstado": ia_modelos.CambioDeEstado,
    "DetalleDeModelo": ia_modelos.DetalleDeModelo,
    "ResultadoDeActivacion": ia_modelos.ResultadoDeActivacion,
    "SaludIa": ia_modelos.Salud,
    "Carga": entrenamiento.CargaRespuesta,
    "FilaRechazada": entrenamiento.FilaRechazadaRespuesta,
    "ResumenDeDatos": entrenamiento.ResumenDeDatos,
    "PedidoDeEntrenamiento": entrenamiento.PedidoDeEntrenamiento,
    "Entrenamiento": entrenamiento.EntrenamientoRespuesta,
}

_INTERFAZ = re.compile(r"^export interface (\w+)(?:<\w+>)?(?: extends (\w+))? \{$")
_CAMPO = re.compile(r"^  (\w+)\??:")


def campos_de_interfaces(texto: str) -> dict[str, set[str]]:
    """Campos de primer nivel de cada `export interface`, sumando los de la interfaz que extiende.

    Lee el archivo tal como lo deja el formateador: dos espacios para los campos de primer nivel
    y más para los de objetos anidados, que no se cuentan.
    """
    campos: dict[str, set[str]] = {}
    padres: dict[str, str] = {}
    actual: str | None = None
    for linea in texto.splitlines():
        if inicio := _INTERFAZ.match(linea):
            actual = inicio.group(1)
            campos[actual] = set()
            if inicio.group(2):
                padres[actual] = inicio.group(2)
        elif actual and linea == "}":
            actual = None
        elif actual and (campo := _CAMPO.match(linea)):
            campos[actual].add(campo.group(1))
    for hija, padre in padres.items():
        campos[hija] |= campos[padre]
    return campos


@pytest.fixture(scope="module")
def interfaces() -> dict[str, set[str]]:
    return campos_de_interfaces(TIPOS.read_text(encoding="utf-8"))


@pytest.mark.parametrize("interfaz", sorted(INTERFAZ_A_ESQUEMA))
def test_la_interfaz_tiene_los_mismos_campos_que_el_esquema(
    interfaces: dict[str, set[str]], interfaz: str
) -> None:
    esquema = INTERFAZ_A_ESQUEMA[interfaz]
    assert interfaz in interfaces, f"{interfaz} ya no está en tipos.ts"
    en_frontend = interfaces[interfaz]
    en_backend = set(esquema.model_fields)
    assert en_frontend == en_backend, (
        f"{interfaz} (tipos.ts) frente a {esquema.__name__}: "
        f"solo en el frontend {sorted(en_frontend - en_backend)}, "
        f"solo en el backend {sorted(en_backend - en_frontend)}"
    )


def test_el_lector_de_interfaces_entiende_herencia_y_objetos_anidados() -> None:
    texto = """export interface Base {
  id: number;
}

export interface Hija extends Base {
  nombre?: string | null;
  anidado: {
    oculto: number;
  } | null;
}
"""
    assert campos_de_interfaces(texto) == {"Base": {"id"}, "Hija": {"id", "nombre", "anidado"}}
