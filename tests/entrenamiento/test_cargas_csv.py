"""Carga de CSV desde la interfaz (corrección del docente), contra PostgreSQL real.

Cada fila se valida contra la base: las nuevas se guardan en `productos`, las duplicadas
(mismo código de barras, en la base o en el mismo archivo) y las inválidas se cuentan y se
guardan con su motivo en `filas_rechazadas`. El archivo en sí no se guarda.
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from comun.tokens import Rol
from tests.helpers import pg
from tests.helpers.servicios import api_de_entrenamiento, cabecera

pytestmark = pytest.mark.integration

ENCABEZADO = (
    "codigo,nombre,nutriscore,energia_kj,grasas_g,grasas_saturadas_g,azucares_g,proteinas_g,sal_g"
)


@pytest.fixture
def admin(base: str) -> UUID:
    return pg.crear_usuario(base, "docente@ejemplo.com", "admin")


@pytest.fixture
def cliente(base: str) -> Iterator[TestClient]:
    with api_de_entrenamiento(base) as cliente:
        yield cliente


def _subir(cliente: TestClient, admin: UUID, *filas: str, nombre: str = "datos.csv") -> dict:
    respuesta = cliente.post(
        "/cargas",
        params={"nombre_archivo": nombre},
        content="\n".join([ENCABEZADO, *filas]).encode(),
        headers={**cabecera(admin, Rol.ADMIN), "Content-Type": "text/csv"},
    )
    assert respuesta.status_code == 201, respuesta.text
    return dict(respuesta.json())


def _productos(base: str) -> list[str]:
    # productos tiene FORCE ROW LEVEL SECURITY: ni el dueño la ve sin contexto; el lector sí.
    with pg.conectar("lector", base) as conexion:
        filas = conexion.execute("SELECT codigo FROM productos ORDER BY codigo").fetchall()
    return [fila["codigo"] for fila in filas]


def test_la_primera_carga_guarda_las_filas_validas(
    cliente: TestClient, admin: UUID, base: str
) -> None:
    carga = _subir(cliente, admin, "111,Yogur,B,400,3,2,5,4,0.1", "222,Pan,C,1000,3,1,2,8,1.2")
    assert (carga["filas_enviadas"], carga["filas_nuevas"]) == (2, 2)
    assert _productos(base) == ["111", "222"]


def test_la_segunda_carga_informa_duplicados_e_invalidos(
    cliente: TestClient, admin: UUID, base: str
) -> None:
    _subir(cliente, admin, "111,Yogur,B,400,3,2,5,4,0.1")
    carga = _subir(
        cliente,
        admin,
        "111,Yogur otra vez,B,400,3,2,5,4,0.1",  # ya estaba en la base
        "333,Nuevo,A,300,1,0.5,2,3,0.1",
        "333,Repetido,A,300,1,0.5,2,3,0.1",  # repetido en el archivo
        "444,Imposible,A,300,1,9,2,3,0.1",  # saturadas > grasas
    )
    assert carga["mensaje"] == (
        "Se enviaron 4 filas para carga: se cargaron 1 filas exitosamente, "
        "2 filas no fueron cargadas por duplicidad y 1 eran inválidas."
    )
    assert _productos(base) == ["111", "333"]

    rechazadas = cliente.get(
        f"/cargas/{carga['id']}/rechazadas", headers=cabecera(admin, Rol.ADMIN)
    ).json()["elementos"]
    assert [(f["numero_fila"], f["tipo"]) for f in rechazadas] == [
        (2, "duplicada"),
        (4, "duplicada"),
        (5, "invalida"),
    ]


def test_un_usuario_comun_no_puede_cargar_datos(cliente: TestClient, base: str) -> None:
    usuario = pg.crear_usuario(base, "ana@ejemplo.com")
    respuesta = cliente.post(
        "/cargas",
        params={"nombre_archivo": "datos.csv"},
        content=ENCABEZADO.encode(),
        headers={**cabecera(usuario, Rol.USUARIO), "Content-Type": "text/csv"},
    )
    assert respuesta.status_code == 403


def test_sin_token_no_se_puede_cargar(cliente: TestClient) -> None:
    respuesta = cliente.post("/cargas", params={"nombre_archivo": "datos.csv"}, content=b"x")
    assert respuesta.json()["error"]["codigo"] == "FALTA_TOKEN"


def test_un_archivo_ilegible_queda_registrado_como_rechazado(
    cliente: TestClient, admin: UUID, base: str
) -> None:
    respuesta = cliente.post(
        "/cargas",
        params={"nombre_archivo": "planilla.csv"},
        content=b"columna_rara\n1",
        headers={**cabecera(admin, Rol.ADMIN), "Content-Type": "text/csv"},
    )
    assert respuesta.status_code == 422
    assert "Faltan columnas obligatorias" in respuesta.json()["error"]["mensaje"]
    assert _productos(base) == []


def test_el_resumen_cuenta_lo_que_hay_para_entrenar(cliente: TestClient, admin: UUID) -> None:
    _subir(cliente, admin, "111,Yogur,B,400,3,2,5,4,0.1", "222,Pan,C,1000,3,1,2,8,1.2")
    resumen = cliente.get("/datos/resumen", headers=cabecera(admin, Rol.ADMIN)).json()
    assert resumen["productos_csv"] == 2
    assert resumen["filas_para_entrenar"] == 2
    assert resumen["por_grado"]["B"] == 1


def test_no_se_entrena_sin_datos(cliente: TestClient, admin: UUID) -> None:
    respuesta = cliente.post(
        "/entrenamientos", json={"algoritmo": "arbol_decision"}, headers=cabecera(admin, Rol.ADMIN)
    )
    assert respuesta.json()["error"]["codigo"] == "DATOS_INSUFICIENTES"


def test_pedir_un_entrenamiento_lo_deja_en_cola(cliente: TestClient, admin: UUID) -> None:
    grados = "ABCDE"
    filas = [f"{1000 + i},P{i},{grados[i % 5]},400,3,2,5,4,0.1" for i in range(600)]
    _subir(cliente, admin, *filas)
    respuesta = cliente.post(
        "/entrenamientos",
        json={"algoritmo": "arbol_decision", "datos": "todos", "activar_si_aprueba": False},
        headers=cabecera(admin, Rol.ADMIN),
    )
    assert respuesta.status_code == 202, respuesta.text
    assert respuesta.json()["estado"] == "en_cola"


def test_un_hiperparametro_fuera_de_rango_se_rechaza(cliente: TestClient, admin: UUID) -> None:
    respuesta = cliente.post(
        "/entrenamientos",
        json={"algoritmo": "lightgbm", "hiperparametros": {"n_arboles": 5}, "datos": "todos"},
        headers=cabecera(admin, Rol.ADMIN),
    )
    assert respuesta.status_code == 422
    # La base está vacía: DATOS_INSUFICIENTES también sería 422; el código distingue los dos.
    assert respuesta.json()["error"]["codigo"] == "OPCIONES_INVALIDAS"
