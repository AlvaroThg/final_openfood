"""Fixtures compartidas por las pruebas que usan PostgreSQL (tests/db, tests/entrenamiento...).

Si el PostgreSQL de prueba no está levantado, esas pruebas se OMITEN y el motivo se ve en el
resumen (-ra). En CI se define REQUIERE_INTEGRACION=1 para que fallen en lugar de omitirse.
"""

from __future__ import annotations

import logging
import os
import uuid
from collections.abc import Iterator

import pytest

from tests.helpers import pg


@pytest.fixture(autouse=True)
def _registros_en_info(caplog: pytest.LogCaptureFixture) -> None:
    """Los servicios registran en INFO; las pruebas también, para que un error al armar un
    registro (por ejemplo, un atributo reservado en `extra`) no pase inadvertido."""
    caplog.set_level(logging.INFO)


@pytest.fixture(scope="session")
def servidor_pg() -> None:
    motivo = pg.motivo_servidor_no_disponible()
    if motivo is None:
        return
    mensaje = (
        f"PostgreSQL de prueba no disponible ({motivo}). "
        "Levántalo con: docker compose -f docker-compose.test.yml up -d --wait"
    )
    if os.environ.get("REQUIERE_INTEGRACION") == "1":
        pytest.fail(mensaje)
    pytest.skip(mensaje)


@pytest.fixture(scope="session")
def base_migrada(servidor_pg: None) -> Iterator[str]:
    """Base nueva con todas las migraciones aplicadas; se borra al terminar la sesión."""
    nombre = f"nutriscore_prueba_{uuid.uuid4().hex[:8]}"
    pg.crear_base(nombre)
    try:
        pg.migrar(nombre)
        yield nombre
    finally:
        pg.borrar_base(nombre)


@pytest.fixture
def base(base_migrada: str) -> str:
    """La base de la sesión, vacía al empezar cada prueba."""
    pg.vaciar(base_migrada)
    return base_migrada
