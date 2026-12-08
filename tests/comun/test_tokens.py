"""Contrato del JWT: lo que firma auth_service y lo que aceptan los demás servicios."""

from __future__ import annotations

import time
import uuid

import jwt
import pytest

from comun.tokens import (
    AUDIENCIA_API,
    AUDIENCIA_INTERNA,
    EMISOR,
    Rol,
    TokenExpiradoError,
    TokenInvalidoError,
    huella_de_clave,
    verificar_token,
)
from services.auth_service.app.adaptadores.firmador_jwt import FirmadorRs256
from services.auth_service.app.dominio.cuentas import Usuario
from tests.helpers.claves import clave_privada_pem


@pytest.fixture(scope="module")
def firmador() -> FirmadorRs256:
    return FirmadorRs256(clave_privada_pem(), duracion_acceso_s=900, duracion_servicio_s=300)


def _usuario(rol: Rol = Rol.USUARIO) -> Usuario:
    return Usuario(uuid.uuid4(), "ana@ejemplo.com", "Ana", "hash", rol, True)


def _firmar_a_mano(firmador: FirmadorRs256, **cambios: object) -> str:
    ahora = int(time.time())
    contenido = {
        "iss": EMISOR,
        "aud": AUDIENCIA_API,
        "sub": str(uuid.uuid4()),
        "rol": "usuario",
        "iat": ahora,
        "exp": ahora + 60,
        "jti": uuid.uuid4().hex,
        **cambios,
    }
    contenido = {k: v for k, v in contenido.items() if v is not None}
    return jwt.encode(
        contenido, clave_privada_pem(), algorithm="RS256", headers={"kid": firmador.kid}
    )


def _verificar(firmador: FirmadorRs256, token: str, audiencia: str = AUDIENCIA_API) -> object:
    return verificar_token(token, buscar_clave=firmador._buscar_clave, audiencia=audiencia)


def test_un_token_de_acceso_valido_se_acepta(firmador: FirmadorRs256) -> None:
    usuario = _usuario(Rol.ADMIN)
    datos = firmador.verificar_acceso(firmador.token_de_acceso(usuario))
    assert (datos.sujeto, datos.rol, datos.audiencia) == (str(usuario.id), Rol.ADMIN, AUDIENCIA_API)
    assert datos.expira_en - datos.emitido_en == 900


def test_un_token_vencido_se_rechaza_como_expirado(firmador: FirmadorRs256) -> None:
    pasado = int(time.time()) - 120
    token = _firmar_a_mano(firmador, iat=pasado, exp=pasado + 60)
    with pytest.raises(TokenExpiradoError):
        _verificar(firmador, token)


def test_el_token_de_servicio_no_sirve_para_la_api_publica(firmador: FirmadorRs256) -> None:
    token = firmador.token_de_servicio("retrain_service")
    assert _verificar(firmador, token, AUDIENCIA_INTERNA)
    with pytest.raises(TokenInvalidoError):
        _verificar(firmador, token, AUDIENCIA_API)


def test_un_token_de_persona_no_sirve_para_los_endpoints_internos(firmador: FirmadorRs256) -> None:
    token = _firmar_a_mano(firmador, aud=AUDIENCIA_INTERNA, rol="admin")
    with pytest.raises(TokenInvalidoError, match="no vale para la audiencia"):
        _verificar(firmador, token, AUDIENCIA_INTERNA)


@pytest.mark.parametrize(
    "cambios",
    [
        {"iss": "otro-emisor"},
        {"aud": "otra-audiencia"},
        {"rol": "superusuario"},
        {"jti": None},
        {"sub": None},
    ],
)
def test_rechaza_tokens_con_datos_incorrectos(firmador: FirmadorRs256, cambios: dict) -> None:
    with pytest.raises(TokenInvalidoError):
        _verificar(firmador, _firmar_a_mano(firmador, **cambios))


def test_rechaza_un_token_firmado_con_otra_clave(firmador: FirmadorRs256) -> None:
    ajeno = FirmadorRs256(clave_privada_pem(1), duracion_acceso_s=900, duracion_servicio_s=300)
    with pytest.raises(TokenInvalidoError, match="kid"):
        firmador.verificar_acceso(ajeno.token_de_acceso(_usuario()))


def test_rechaza_el_algoritmo_none_y_hs256(firmador: FirmadorRs256) -> None:
    sin_firma = jwt.encode({"sub": "x"}, None, algorithm="none")
    confundido = jwt.encode(
        {"sub": "x"}, "s" * 32, algorithm="HS256", headers={"kid": firmador.kid}
    )
    for token in (sin_firma, confundido):
        with pytest.raises(TokenInvalidoError, match="algoritmo"):
            _verificar(firmador, token)


def test_rechaza_un_token_alterado(firmador: FirmadorRs256) -> None:
    cabecera, contenido, firma = firmador.token_de_acceso(_usuario()).split(".")
    otra_letra = "A" if firma[10] != "A" else "B"
    with pytest.raises(TokenInvalidoError):
        firmador.verificar_acceso(f"{cabecera}.{contenido}.{firma[:10]}{otra_letra}{firma[11:]}")


def test_el_jwks_publica_solo_la_parte_publica(firmador: FirmadorRs256) -> None:
    (clave,) = firmador.jwks()["keys"]
    assert set(clave) == {"kty", "n", "e", "kid", "alg", "use"}
    assert clave["kid"] == huella_de_clave(clave) == firmador.kid
