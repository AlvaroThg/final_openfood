"""auth_service de punta a punta contra PostgreSQL real.

Registro, inicio de sesión, renovación con rotación de la cookie, detección de reuso,
cierre de sesión, cuenta del docente y token de servicio.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator

import pytest
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient

from comun.tokens import AUDIENCIA_INTERNA, Rol, verificar_token
from services.auth_service.app.configuracion import Configuracion
from services.auth_service.app.contenedor import armar_contenedor
from services.auth_service.app.main import crear_aplicacion
from tests.helpers import pg
from tests.helpers.claves import clave_privada_pem

pytestmark = pytest.mark.integration

ADMIN = {"email": "docente@ejemplo.com", "contrasena": "clave-del-docente-123"}
SECRETO_SERVICIO = "secreto-del-servicio-de-entrenamiento"


@pytest.fixture
def cliente(base: str) -> Iterator[TestClient]:
    config = Configuracion(
        url_base_datos=pg.url_de("app_autenticacion", base),
        clave_privada_pem=clave_privada_pem(),
        clientes_de_servicio={
            "retrain_service": hashlib.sha256(SECRETO_SERVICIO.encode()).hexdigest()
        },
        admin_email=ADMIN["email"],
        admin_nombre="Docente",
        admin_contrasena=ADMIN["contrasena"],
        cookie_segura=False,  # el TestClient habla http://
    )
    with TestClient(crear_aplicacion(armar_contenedor(config))) as cliente:
        yield cliente


def _registrar(cliente: TestClient, email: str = "ana@ejemplo.com") -> None:
    respuesta = cliente.post(
        "/auth/registro", json={"email": email, "nombre": "Ana", "contrasena": "una-clave-larga"}
    )
    assert respuesta.status_code == 201, respuesta.text


def _presentar_cookie(cliente: TestClient, valor: str) -> int:
    """Renueva la sesión presentando exactamente esta cookie (y ninguna otra)."""
    cliente.cookies.clear()
    cliente.cookies.set("sesion", valor)
    return cliente.post("/auth/renovar-sesion").status_code


def _ingresar(cliente: TestClient, email: str, contrasena: str) -> str:
    respuesta = cliente.post(
        "/auth/iniciar-sesion", json={"email": email, "contrasena": contrasena}
    )
    assert respuesta.status_code == 200, respuesta.text
    return str(respuesta.json()["token_acceso"])


def test_registro_e_inicio_de_sesion(cliente: TestClient) -> None:
    _registrar(cliente, "  Ana@Ejemplo.com ")
    token = _ingresar(cliente, "ana@ejemplo.com", "una-clave-larga")
    yo = cliente.get("/auth/usuario-actual", headers={"Authorization": f"Bearer {token}"}).json()
    assert (yo["email"], yo["rol"]) == ("ana@ejemplo.com", "usuario")
    assert "sesion" in cliente.cookies


def test_no_se_registra_dos_veces_el_mismo_email(cliente: TestClient) -> None:
    _registrar(cliente)
    respuesta = cliente.post(
        "/auth/registro",
        json={"email": "ana@ejemplo.com", "nombre": "Otra", "contrasena": "otra-clave-larga"},
    )
    assert respuesta.json()["error"]["codigo"] == "EMAIL_YA_REGISTRADO"


def test_el_registro_no_acepta_elegir_rol(cliente: TestClient) -> None:
    respuesta = cliente.post(
        "/auth/registro",
        json={
            "email": "x@ejemplo.com",
            "nombre": "X",
            "contrasena": "una-clave-larga",
            "rol": "admin",
        },
    )
    assert respuesta.status_code == 422


def test_una_contrasena_incorrecta_no_dice_si_el_email_existe(cliente: TestClient) -> None:
    _registrar(cliente)
    mala = cliente.post(
        "/auth/iniciar-sesion", json={"email": "ana@ejemplo.com", "contrasena": "x"}
    )
    nadie = cliente.post(
        "/auth/iniciar-sesion", json={"email": "no@ejemplo.com", "contrasena": "x"}
    )
    assert mala.status_code == nadie.status_code == 401
    assert mala.json()["error"]["mensaje"] == nadie.json()["error"]["mensaje"]


def test_la_cuenta_del_docente_se_crea_como_admin(cliente: TestClient) -> None:
    token = _ingresar(cliente, ADMIN["email"], ADMIN["contrasena"])
    yo = cliente.get("/auth/usuario-actual", headers={"Authorization": f"Bearer {token}"}).json()
    assert yo["rol"] == "admin"


def test_renovar_rota_la_cookie_y_el_reuso_cierra_la_sesion(cliente: TestClient) -> None:
    _registrar(cliente)
    _ingresar(cliente, "ana@ejemplo.com", "una-clave-larga")
    primera = cliente.cookies["sesion"]

    assert cliente.post("/auth/renovar-sesion").status_code == 200
    segunda = cliente.cookies["sesion"]
    assert segunda != primera

    # Alguien presenta la cookie vieja: se detecta el reuso y se revoca toda la familia.
    cliente.cookies.clear()
    cliente.cookies.set("sesion", primera)
    robo = cliente.post("/auth/renovar-sesion")
    assert robo.status_code == 401
    assert robo.json()["error"]["codigo"] == "SESION_REUTILIZADA"
    assert _presentar_cookie(cliente, segunda) == 401


def test_cerrar_sesion_invalida_la_cookie(cliente: TestClient) -> None:
    _registrar(cliente)
    _ingresar(cliente, "ana@ejemplo.com", "una-clave-larga")
    cookie = cliente.cookies["sesion"]
    assert cliente.post("/auth/cerrar-sesion").status_code == 204
    assert _presentar_cookie(cliente, cookie) == 401


def test_la_base_guarda_solo_el_hash_de_la_sesion(cliente: TestClient, base: str) -> None:
    _registrar(cliente)
    _ingresar(cliente, "ana@ejemplo.com", "una-clave-larga")
    cookie = cliente.cookies["sesion"]
    with pg.conectar("app_migraciones", base) as conexion:
        fila = conexion.execute("SELECT token_hash FROM sesiones").fetchone()
        usuario = conexion.execute(
            "SELECT contrasena_hash FROM usuarios WHERE email = 'ana@ejemplo.com'"
        ).fetchone()
    assert fila is not None and usuario is not None
    assert fila["token_hash"] == hashlib.sha256(cookie.encode()).hexdigest()
    assert usuario["contrasena_hash"].startswith("$argon2id$")


def test_token_de_servicio_solo_con_el_secreto_correcto(cliente: TestClient) -> None:
    bueno = cliente.post(
        "/auth/token-servicio", json={"cliente_id": "retrain_service", "secreto": SECRETO_SERVICIO}
    )
    malo = cliente.post(
        "/auth/token-servicio", json={"cliente_id": "retrain_service", "secreto": "adivinado"}
    )
    assert bueno.status_code == 200
    assert malo.json()["error"]["codigo"] == "CLIENTE_INVALIDO"
    cuerpo = bueno.json()
    assert cuerpo["expira_en_s"] == 300
    publica = serialization.load_pem_private_key(clave_privada_pem(), None).public_key()
    datos = verificar_token(
        cuerpo["token_acceso"], buscar_clave=lambda _kid: publica, audiencia=AUDIENCIA_INTERNA
    )
    assert (datos.sujeto, datos.rol) == ("retrain_service", Rol.SERVICIO)
    assert datos.expira_en - datos.emitido_en == 300


def test_salud_y_jwks(cliente: TestClient) -> None:
    assert cliente.get("/health").json()["estado"] == "ok"
    claves = cliente.get("/.well-known/jwks.json").json()["keys"]
    assert len(claves) == 1 and "d" not in claves[0]  # nunca la parte privada
