"""Reglas del dominio de cuentas: sin base de datos ni HTTP."""

from __future__ import annotations

import pytest

from services.auth_service.app.adaptadores.contrasenas_argon2 import CifradorArgon2
from services.auth_service.app.dominio.cuentas import (
    LARGO_MAXIMO_CONTRASENA,
    LARGO_MINIMO_CONTRASENA,
    generar_token_opaco,
    hash_de_token,
    normalizar_email,
    normalizar_nombre,
    secreto_coincide,
    validar_contrasena,
)
from services.auth_service.app.dominio.errores import (
    ContrasenaDebilError,
    EmailInvalidoError,
    NombreInvalidoError,
)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("  Ana@Ejemplo.COM ", "ana@ejemplo.com"),
        ("docente@nutriscore.local", "docente@nutriscore.local"),
    ],
)
def test_el_email_se_normaliza(entrada: str, esperado: str) -> None:
    assert normalizar_email(entrada) == esperado


@pytest.mark.parametrize(
    "entrada", ["", "sin-arroba", "@ejemplo.com", "ana@", "a" * 250 + "@x.com"]
)
def test_un_email_invalido_se_rechaza(entrada: str) -> None:
    with pytest.raises(EmailInvalidoError):
        normalizar_email(entrada)


def test_el_nombre_colapsa_espacios_y_tiene_largo_maximo() -> None:
    assert normalizar_nombre("  Ana   María  ") == "Ana María"
    with pytest.raises(NombreInvalidoError):
        normalizar_nombre("   ")
    with pytest.raises(NombreInvalidoError):
        normalizar_nombre("x" * 81)


def test_la_contrasena_se_mide_por_largo() -> None:
    validar_contrasena("a" * LARGO_MINIMO_CONTRASENA)
    validar_contrasena("a" * LARGO_MAXIMO_CONTRASENA)
    for largo in (LARGO_MINIMO_CONTRASENA - 1, LARGO_MAXIMO_CONTRASENA + 1):
        with pytest.raises(ContrasenaDebilError):
            validar_contrasena("a" * largo)


def test_los_tokens_opacos_son_unicos_y_se_guardan_como_hash() -> None:
    tokens = {generar_token_opaco() for _ in range(100)}
    assert len(tokens) == 100
    token = tokens.pop()
    assert len(hash_de_token(token)) == 64 and token not in hash_de_token(token)
    assert secreto_coincide(token, hash_de_token(token))
    assert not secreto_coincide(token + "x", hash_de_token(token))


def test_argon2_verifica_y_no_guarda_la_contrasena() -> None:
    cifrador = CifradorArgon2()
    guardado = cifrador.cifrar("una-clave-bastante-larga")
    assert guardado.startswith("$argon2id$")
    assert "una-clave-bastante-larga" not in guardado
    assert cifrador.verificar("una-clave-bastante-larga", guardado)[0] is True
    assert cifrador.verificar("otra-clave-bastante-larga", guardado)[0] is False
