"""Prueba de punta a punta contra el sistema levantado con Docker Compose, a través del proxy del
frontend (las mismas rutas que usa el navegador).

Recorre el flujo de la demo con una base VACÍA: el admin carga un CSV, entrena, el modelo se
activa, dos usuarios predicen y cada uno ve solo lo suyo; después el admin entrena un segundo
modelo, lo activa a mano y vuelve al anterior.

Escribe en la base, así que NO se corre contra el sistema de la demo: se levanta uno aparte, con
otro nombre de proyecto (volúmenes propios) y otro puerto. Ver «Prueba de punta a punta» en
LEVANTAR.md. Si E2E_URL no está definida, la prueba se omite; si la base ya tiene datos, también.
Con REQUIERE_E2E=1 (lo define scripts/probar_e2e.sh) esos casos fallan en lugar de omitirse.

    E2E_URL=http://127.0.0.1:3100  E2E_ADMIN_EMAIL=...  E2E_ADMIN_CONTRASENA=...  pytest -m e2e
"""

from __future__ import annotations

import csv
import io
import os
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

RAIZ = Path(__file__).resolve().parents[2]
CSV_INICIAL = RAIZ / "datos" / "01_carga_inicial.csv"
FILAS_INICIALES = 30_000  # con 30.000 filas reales LightGBM aprueba qp-2 (F1 macro ≈ 0,95)
ESPERA_ENTRENAMIENTO_S = 600

PRODUCTO = {
    "codigo": "7790001000016",
    "nombre": "Yogur natural",
    "energia_kj": 255,
    "grasas_g": 3.2,
    "grasas_saturadas_g": 2.1,
    "carbohidratos_g": 4.7,
    "azucares_g": 4.7,
    "proteinas_g": 3.5,
    "sal_g": 0.12,
}


# --------------------------------------------------------------------------- preparación


def _omitir(motivo: str) -> None:
    """Omite la prueba, salvo cuando el sistema lo levantó el script: ahí es un error."""
    if os.environ.get("REQUIERE_E2E") == "1":
        pytest.fail(motivo)
    pytest.skip(motivo)


@pytest.fixture(scope="module")
def url() -> str:
    url = os.environ.get("E2E_URL")
    if not url:
        _omitir("E2E_URL no definida: la prueba de punta a punta necesita un sistema aparte")
    return url.rstrip("/")


@pytest.fixture(scope="module")
def cliente(url: str) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=url, timeout=300) as cliente:
        try:
            cliente.get("/api/ia/health")
        except httpx.TransportError as error:
            _omitir(f"El sistema no responde en {url}: {error}")
        yield cliente


def _iniciar_sesion(cliente: httpx.Client, email: str, contrasena: str) -> dict[str, str]:
    respuesta = cliente.post(
        "/api/autenticacion/auth/iniciar-sesion", json={"email": email, "contrasena": contrasena}
    )
    assert respuesta.status_code == 200, respuesta.text
    return {"Authorization": f"Bearer {respuesta.json()['token_acceso']}"}


def _nuevo_usuario(cliente: httpx.Client) -> dict[str, str]:
    email = f"e2e-{uuid.uuid4().hex[:12]}@prueba.local"
    contrasena = uuid.uuid4().hex
    respuesta = cliente.post(
        "/api/autenticacion/auth/registro",
        json={"email": email, "nombre": "Prueba e2e", "contrasena": contrasena},
    )
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["rol"] == "usuario"
    return _iniciar_sesion(cliente, email, contrasena)


@pytest.fixture(scope="module")
def admin(cliente: httpx.Client) -> dict[str, str]:
    email = os.environ.get("E2E_ADMIN_EMAIL")
    contrasena = os.environ.get("E2E_ADMIN_CONTRASENA")
    if not email or not contrasena:
        _omitir("Faltan E2E_ADMIN_EMAIL y E2E_ADMIN_CONTRASENA")
    cabecera = _iniciar_sesion(cliente, email, contrasena)
    resumen = cliente.get("/api/entrenamiento/datos/resumen", headers=cabecera).json()
    if any(resumen[clave] for clave in ("cargas", "productos_csv", "predicciones", "modelos")):
        _omitir("La base ya tiene datos: esta prueba se corre sobre un sistema recién creado")
    return cabecera


def _filas_del_csv(desde: int, hasta: int) -> tuple[list[str], list[list[str]]]:
    with CSV_INICIAL.open(encoding="utf-8", newline="") as archivo:
        lector = csv.reader(archivo)
        encabezado = next(lector)
        filas = [fila for i, fila in enumerate(lector) if desde <= i < hasta]
    return encabezado, filas


def _como_csv(encabezado: list[str], filas: list[list[str]]) -> bytes:
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\n")
    escritor.writerow(encabezado)
    escritor.writerows(filas)
    return salida.getvalue().encode()


def _subir(cliente: httpx.Client, admin: dict[str, str], nombre: str, csv: bytes) -> Any:
    respuesta = cliente.post(
        "/api/entrenamiento/cargas",
        params={"nombre_archivo": nombre},
        content=csv,
        headers={**admin, "Content-Type": "text/csv"},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


# --------------------------------------------------------------------------- el flujo


def test_flujo_de_la_demo(cliente: httpx.Client, admin: dict[str, str]) -> None:
    # 1. Base vacía: los tres servicios responden y todavía no hay modelo para predecir.
    for prefijo in ("/api/autenticacion", "/api/ia", "/api/entrenamiento"):
        assert cliente.get(f"{prefijo}/health").status_code == 200
    assert cliente.get("/api/ia/health").json()["estado"] == "sin_modelo"
    ana = _nuevo_usuario(cliente)
    sin_modelo = cliente.post("/api/ia/predicciones", json=PRODUCTO, headers=ana)
    assert sin_modelo.status_code == 503
    assert sin_modelo.json()["error"]["codigo"] == "SIN_MODELO_ACTIVO"

    # 2. Primera carga: todas las filas son nuevas.
    encabezado, filas = _filas_del_csv(0, FILAS_INICIALES)
    carga = _subir(cliente, admin, "inicial.csv", _como_csv(encabezado, filas))
    assert (carga["filas_enviadas"], carga["filas_nuevas"]) == (FILAS_INICIALES, FILAS_INICIALES)
    assert (carga["filas_duplicadas"], carga["filas_invalidas"]) == (0, 0)

    # 3. Segunda carga: 200 ya cargadas, 100 nuevas y 50 con sal negativa.
    _, nuevas = _filas_del_csv(FILAS_INICIALES, FILAS_INICIALES + 150)
    columna_sal = encabezado.index("sal_g")
    invalidas = [fila.copy() for fila in nuevas[100:]]
    for fila in invalidas:
        fila[columna_sal] = "-1"
    segunda = _subir(
        cliente, admin, "segunda.csv", _como_csv(encabezado, filas[:200] + nuevas[:100] + invalidas)
    )
    assert segunda["mensaje"] == (
        "Se enviaron 350 filas para carga: se cargaron 100 filas exitosamente, "
        "200 filas no fueron cargadas por duplicidad y 50 eran inválidas."
    )
    rechazadas = cliente.get(
        f"/api/entrenamiento/cargas/{segunda['id']}/rechazadas",
        params={"tipo": "invalida", "por_pagina": 100},
        headers=admin,
    ).json()
    assert rechazadas["total"] == 50
    assert all(fila["motivo"] for fila in rechazadas["elementos"])

    # 4. Entrenamiento: queda en cola, lo toma el trabajador y el modelo aprobado se activa.
    pedido = cliente.post(
        "/api/entrenamiento/entrenamientos",
        json={"algoritmo": "lightgbm", "datos": "todos", "activar_si_aprueba": True},
        headers=admin,
    )
    assert pedido.status_code == 202, pedido.text
    entrenamiento = _esperar_entrenamiento(cliente, admin, pedido.json()["id"])
    assert entrenamiento["estado"] == "terminado", entrenamiento["error"]
    assert entrenamiento["activacion"] == "activado"
    modelo_id = entrenamiento["modelo"]["id"]
    assert cliente.get("/api/ia/health").json()["estado"] == "ok"
    assert cliente.get("/api/ia/modelo/activo", headers=ana).json()["id"] == modelo_id

    # 5. Predicción válida: guarda el modelo exacto que respondió.
    prediccion = cliente.post("/api/ia/predicciones", json=PRODUCTO, headers=ana)
    assert prediccion.status_code == 201, prediccion.text
    prediccion = prediccion.json()
    assert prediccion["modelo"]["id"] == modelo_id
    assert prediccion["nutriscore_ia"] in "ABCDE"
    assert sum(prediccion["probabilidades"].values()) == pytest.approx(1, abs=1e-6)
    assert prediccion["acierto"] is None

    # 6. Predicción inválida: falta un obligatorio y otro está fuera de rango. El X-Request-ID
    #    que manda el navegador vuelve en la respuesta y en el error, para buscarlo en los logs.
    solicitud = f"e2e-{uuid.uuid4().hex[:8]}"
    invalida = cliente.post(
        "/api/ia/predicciones",
        json={**{k: v for k, v in PRODUCTO.items() if k != "sal_g"}, "azucares_g": 150},
        headers={**ana, "X-Request-ID": solicitud},
    )
    assert invalida.status_code == 422
    campos = {detalle["campo"][-1] for detalle in invalida.json()["error"]["detalles"]}
    assert {"sal_g", "azucares_g"} <= campos
    assert invalida.headers["X-Request-ID"] == solicitud
    assert invalida.json()["error"]["solicitud_id"] == solicitud

    # 7. Resultado real: se escribe una sola vez y define el acierto.
    ruta = f"/api/ia/predicciones/{prediccion['id']}/resultado-real"
    real = cliente.put(ruta, json={"nutriscore_real": prediccion["nutriscore_ia"]}, headers=ana)
    assert real.status_code == 200, real.text
    assert real.json()["acierto"] is True
    repetido = cliente.put(ruta, json={"nutriscore_real": "E"}, headers=ana)
    assert repetido.status_code == 409
    assert repetido.json()["error"]["codigo"] == "RESULTADO_REAL_YA_REGISTRADO"

    # 8. Historial: cada usuario ve solo lo suyo; el admin ve todo.
    beto = _nuevo_usuario(cliente)
    ajena = cliente.get(f"/api/ia/predicciones/{prediccion['id']}", headers=beto)
    assert ajena.status_code == 404
    assert cliente.get("/api/ia/predicciones", headers=beto).json()["total"] == 0
    assert cliente.get("/api/ia/predicciones", headers=ana).json()["total"] == 1
    todas = cliente.get("/api/ia/predicciones", params={"todas": "true"}, headers=admin).json()
    assert prediccion["id"] in {p["id"] for p in todas["elementos"]}
    # Para quien no es admin, `todas` se ignora: sigue viendo solo lo suyo.
    curioso = cliente.get("/api/ia/predicciones", params={"todas": "true"}, headers=beto)
    assert curioso.json()["total"] == 0

    # 9. La predicción con resultado real ya cuenta para el próximo entrenamiento.
    resumen = cliente.get("/api/entrenamiento/datos/resumen", headers=admin).json()
    assert resumen["productos_csv"] == FILAS_INICIALES + 100
    assert resumen["predicciones_con_real"] == 1
    assert resumen["filas_para_entrenar"] == FILAS_INICIALES + 101

    # 10. Un usuario común no administra, aunque conozca las rutas.
    for metodo, ruta in (
        ("POST", "/api/entrenamiento/cargas?nombre_archivo=x.csv"),
        ("POST", "/api/entrenamiento/entrenamientos"),
        ("GET", "/api/entrenamiento/datos/resumen"),
        ("GET", "/api/ia/admin/modelos"),
        ("POST", f"/api/ia/admin/modelos/{modelo_id}/activar"),
    ):
        respuesta = cliente.request(metodo, ruta, headers=ana)
        assert respuesta.status_code == 403, ruta
        assert respuesta.json()["error"]["codigo"] == "SIN_PERMISO"

    # 11. Opciones de entrenamiento fuera de rango: se rechazan antes de encolar.
    fuera_de_rango = cliente.post(
        "/api/entrenamiento/entrenamientos",
        json={"algoritmo": "arbol_decision", "hiperparametros": {"profundidad_maxima": 500}},
        headers=admin,
    )
    assert fuera_de_rango.status_code == 422
    assert fuera_de_rango.json()["error"]["codigo"] == "OPCIONES_INVALIDAS"
    entrenamientos = cliente.get("/api/entrenamiento/entrenamientos", headers=admin).json()
    assert len(entrenamientos) == 1

    # 12. Segundo modelo sin activar. Mientras entrena, no se acepta otro pedido.
    pedido = cliente.post(
        "/api/entrenamiento/entrenamientos",
        json={
            "algoritmo": "lightgbm",
            "hiperparametros": {"n_arboles": 200},
            "datos": "solo_csv",
            "activar_si_aprueba": False,
        },
        headers=admin,
    )
    assert pedido.status_code == 202, pedido.text
    otro = cliente.post("/api/entrenamiento/entrenamientos", json={}, headers=admin)
    assert otro.status_code == 409
    assert otro.json()["error"]["codigo"] == "ENTRENAMIENTO_EN_CURSO"
    segundo = _esperar_entrenamiento(cliente, admin, pedido.json()["id"])
    assert segundo["estado"] == "terminado", segundo["error"]
    assert segundo["activacion"] == "no_solicitada"
    assert segundo["modelo"]["estado"] == "aprobado"
    nuevo_id = segundo["modelo"]["id"]
    assert cliente.get("/api/ia/modelo/activo", headers=ana).json()["id"] == modelo_id

    # 13. El admin lo activa a mano: el anterior queda archivado y las predicciones lo usan.
    _activar(cliente, admin, nuevo_id, anterior=modelo_id)
    estados = {m["id"]: m["estado"] for m in _modelos(cliente, admin)}
    assert estados == {modelo_id: "archivado", nuevo_id: "activo"}
    respuesta = cliente.post("/api/ia/predicciones", json=PRODUCTO, headers=ana).json()
    assert respuesta["modelo"]["id"] == nuevo_id

    # 14. Volver al modelo anterior. Activar el que ya está activo no cambia nada.
    _activar(cliente, admin, modelo_id, anterior=nuevo_id)
    repetida = cliente.post(f"/api/ia/admin/modelos/{modelo_id}/activar", headers=admin).json()
    assert repetida["hubo_cambio"] is False
    estados = {m["id"]: m["estado"] for m in _modelos(cliente, admin)}
    assert estados == {modelo_id: "activo", nuevo_id: "archivado"}

    # 15. Cada cambio de estado queda en el historial del modelo, con quién lo hizo.
    detalle = cliente.get(f"/api/ia/admin/modelos/{modelo_id}", headers=admin).json()
    transiciones = [(c["estado_anterior"], c["estado_nuevo"]) for c in detalle["historial"]]
    assert transiciones[-3:] == [
        ("aprobado", "activo"),
        ("activo", "archivado"),
        ("archivado", "activo"),
    ]
    assert detalle["historial"][-1]["usuario_email"] == os.environ["E2E_ADMIN_EMAIL"]


def _activar(cliente: httpx.Client, admin: dict[str, str], id_: int, *, anterior: int) -> None:
    respuesta = cliente.post(f"/api/ia/admin/modelos/{id_}/activar", headers=admin)
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["hubo_cambio"] is True
    assert respuesta.json()["anterior_id"] == anterior


def _modelos(cliente: httpx.Client, admin: dict[str, str]) -> Any:
    return cliente.get("/api/ia/admin/modelos", headers=admin).json()


def _esperar_entrenamiento(cliente: httpx.Client, admin: dict[str, str], id_: int) -> Any:
    limite = time.monotonic() + ESPERA_ENTRENAMIENTO_S
    while time.monotonic() < limite:
        respuesta = cliente.get(f"/api/entrenamiento/entrenamientos/{id_}", headers=admin)
        if respuesta.status_code != 200:
            # Por ejemplo 401 TOKEN_EXPIRADO si los entrenamientos tardan más que el token de
            # acceso (15 min): mejor un fallo que lo diga que un KeyError en "estado".
            pytest.fail(f"Consultar el entrenamiento {id_} respondió {respuesta.text}")
        entrenamiento = respuesta.json()
        if entrenamiento["estado"] in ("terminado", "fallido"):
            return entrenamiento
        time.sleep(2)
    pytest.fail(f"El entrenamiento {id_} no terminó en {ESPERA_ENTRENAMIENTO_S} s")


# --------------------------------------------------------------------------- lo que no se expone


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/autenticacion/.well-known/jwks.json",
        "/api/autenticacion/auth/token-servicio",
        "/api/ia/interno/modelos/1/activar",
    ],
)
def test_las_rutas_internas_no_pasan_por_el_proxy(cliente: httpx.Client, ruta: str) -> None:
    assert cliente.post(ruta).status_code == 404
    assert cliente.get(ruta).status_code == 404
