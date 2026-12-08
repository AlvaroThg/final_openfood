"""Crea el archivo .env con claves aleatorias (una sola vez, solo biblioteca estándar).

    python scripts/init_env.py [--admin-email docente@nutriscore.local] [--admin-nombre Docente]

Sin Python en el equipo:
    docker run --rm -v "${PWD}:/w" -w /w python:3.12.13-slim-bookworm python scripts/init_env.py

- Nunca sobrescribe un .env existente (perderías el acceso a la base de datos ya creada).
- Cada servicio recibe su propia contraseña de base de datos; `lector` es la de TablePlus.
- El secreto del cliente de servicio (retrain_service) va en claro solo para el trabajador;
  auth_service recibe únicamente su SHA-256.
- La contraseña del docente (admin) y la del lector se muestran UNA vez en la consola.
- La clave privada del JWT no está aquí: la crea el contenedor `generar_clave` en un volumen.
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def clave(bytes_aleatorios: int = 24) -> str:
    return secrets.token_urlsafe(bytes_aleatorios)


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--admin-email", default="docente@nutriscore.local")
    parser.add_argument("--admin-nombre", default="Docente")
    parser.add_argument("--salida", type=Path, default=RAIZ / ".env")
    args = parser.parse_args(argumentos)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    if args.salida.exists():
        print(
            f"{args.salida} ya existe; no se sobrescribe. Bórralo a mano solo si también vas a "
            "borrar los volúmenes (docker compose down -v).",
            file=sys.stderr,
        )
        return 1

    secreto_cliente = clave(32)
    contrasena_admin = clave(12)
    clave_lector = clave(12)
    valores = {
        "CLAVE_POSTGRES": clave(),
        "CLAVE_BD_MIGRACIONES": clave(),
        "CLAVE_BD_AUTENTICACION": clave(),
        "CLAVE_BD_IA": clave(),
        "CLAVE_BD_ENTRENAMIENTO": clave(),
        "CLAVE_BD_LECTOR": clave_lector,
        "SECRETO_CLIENTE_ENTRENAMIENTO": secreto_cliente,
        "SECRETO_CLIENTE_ENTRENAMIENTO_SHA256": hashlib.sha256(
            secreto_cliente.encode()
        ).hexdigest(),
        "ADMIN_EMAIL": args.admin_email,
        "ADMIN_NOMBRE": args.admin_nombre,
        "ADMIN_CONTRASENA": contrasena_admin,
        "COOKIE_SEGURA": "true",
        "PUERTO_FRONTEND": "3000",
        "PUERTO_VISOR_BD": "5433",
        "NIVEL_LOG": "INFO",
    }
    lineas = ["# Creado por scripts/init_env.py. NO subir a git (está en .gitignore)."]
    lineas += [f"{nombre}={valor}" for nombre, valor in valores.items()]
    args.salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    print(f"Creado {args.salida}")
    print()
    print("Cuenta del docente (admin) para http://localhost:3000")
    print(f"  email:       {args.admin_email}")
    print(f"  contraseña:  {contrasena_admin}")
    print()
    print("TablePlus (solo lectura): host 127.0.0.1, puerto 5433, base nutriscore")
    print("  usuario:     lector")
    print(f"  contraseña:  {clave_lector}")
    print()
    print("Guárdalas: también quedan en el archivo .env.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
