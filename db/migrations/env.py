"""Entorno de Alembic: aplica las migraciones con el usuario app_migraciones.

URL de conexión, en este orden:
1. config.attributes["url_base_datos"] (lo usan las pruebas);
2. variable de entorno URL_BD_MIGRACIONES (contenedor `migrate`).
Si no hay ninguna, falla de inmediato.

Cada migración corre en su propia transacción: si una falla, no deja cambios a medias
(en PostgreSQL el DDL es transaccional).
"""

from __future__ import annotations

import logging
import os

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


def url_base_datos() -> str:
    url = config.attributes.get("url_base_datos") or os.environ.get("URL_BD_MIGRACIONES", "")
    if not url:
        raise RuntimeError("Falta URL_BD_MIGRACIONES (conexión con el usuario app_migraciones)")
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def migrar() -> None:
    motor = create_engine(url_base_datos(), poolclass=pool.NullPool)
    with motor.connect() as conexion:
        context.configure(connection=conexion, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("El modo offline no está soportado: las migraciones se aplican en línea.")
migrar()
