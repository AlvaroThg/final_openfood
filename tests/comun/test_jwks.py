"""Cliente JWKS: caché, rotación de claves y comportamiento con auth_service caído."""

from __future__ import annotations

from typing import Any

import pytest

from comun.jwks import AutenticacionNoDisponibleError, ClienteJwks, leer_jwks
from comun.tokens import TokenInvalidoError
from services.auth_service.app.adaptadores.firmador_jwt import FirmadorRs256
from tests.helpers.claves import clave_privada_pem

URL = "http://auth_service:8000/.well-known/jwks.json"


def _firmador(semilla: int) -> FirmadorRs256:
    return FirmadorRs256(clave_privada_pem(semilla), duracion_acceso_s=900, duracion_servicio_s=300)


class AuthDePrueba:
    """Simula a auth_service: cuenta las descargas y puede caerse."""

    def __init__(self, documento: dict[str, Any]) -> None:
        self.documento = documento
        self.descargas = 0
        self.caido = False

    def __call__(self, url: str, espera_s: float) -> dict[str, Any]:
        assert url == URL
        self.descargas += 1
        if self.caido:
            raise OSError("conexión rechazada")
        return self.documento


class Reloj:
    def __init__(self) -> None:
        self.ahora = 0.0

    def __call__(self) -> float:
        return self.ahora


@pytest.fixture
def firmador() -> FirmadorRs256:
    return _firmador(0)


def _cliente(auth: AuthDePrueba, reloj: Reloj) -> ClienteJwks:
    return ClienteJwks(URL, descargar=auth, reloj=reloj)


def test_usa_la_cache_mientras_esta_fresca(firmador: FirmadorRs256) -> None:
    auth, reloj = AuthDePrueba(firmador.jwks()), Reloj()
    cliente = _cliente(auth, reloj)
    for _ in range(5):
        cliente.buscar_clave(firmador.kid)
        reloj.ahora += 10
    assert auth.descargas == 1


def test_un_kid_nuevo_vuelve_a_pedir_el_jwks(firmador: FirmadorRs256) -> None:
    """Rotación de claves: auth_service publica una clave nueva y los servicios la aprenden."""
    auth, reloj = AuthDePrueba(firmador.jwks()), Reloj()
    cliente = _cliente(auth, reloj)
    cliente.buscar_clave(firmador.kid)
    nuevo = _firmador(1)
    auth.documento = {"keys": firmador.jwks()["keys"] + nuevo.jwks()["keys"]}
    reloj.ahora += 11
    assert cliente.buscar_clave(nuevo.kid) is not None
    assert auth.descargas == 2


def test_un_kid_desconocido_no_satura_a_auth_service(firmador: FirmadorRs256) -> None:
    auth, reloj = AuthDePrueba(firmador.jwks()), Reloj()
    cliente = _cliente(auth, reloj)
    cliente.buscar_clave(firmador.kid)
    for _ in range(20):
        with pytest.raises(TokenInvalidoError):
            cliente.buscar_clave("kid-inventado")
    assert auth.descargas == 1  # como máximo una descarga cada 10 s


def test_con_auth_caido_sigue_con_las_claves_guardadas_hasta_una_hora(
    firmador: FirmadorRs256,
) -> None:
    auth, reloj = AuthDePrueba(firmador.jwks()), Reloj()
    cliente = _cliente(auth, reloj)
    cliente.buscar_clave(firmador.kid)
    auth.caido = True
    reloj.ahora += 1800
    assert cliente.buscar_clave(firmador.kid) is not None
    reloj.ahora += 1801
    with pytest.raises(AutenticacionNoDisponibleError):
        cliente.buscar_clave(firmador.kid)


def test_sin_haber_obtenido_nunca_las_claves_responde_no_disponible() -> None:
    auth = AuthDePrueba({"keys": []})
    auth.caido = True
    with pytest.raises(AutenticacionNoDisponibleError):
        _cliente(auth, Reloj()).buscar_clave("x")


def test_solo_acepta_claves_rsa_de_firma_rs256(firmador: FirmadorRs256) -> None:
    (clave,) = firmador.jwks()["keys"]
    documento = {
        "keys": [
            clave,
            {**clave, "kid": "hs", "alg": "HS256"},
            {**clave, "kid": "cifrado", "use": "enc"},
            {"kty": "oct", "kid": "simetrica", "k": "c2VjcmV0bw"},
        ]
    }
    assert set(leer_jwks(documento)) == {firmador.kid}


def test_la_url_debe_ser_http() -> None:
    with pytest.raises(ValueError, match="http"):
        ClienteJwks("file:///etc/passwd")
