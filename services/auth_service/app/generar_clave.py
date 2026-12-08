"""Genera la clave privada RSA del JWT dentro del volumen `claves_jwt` (contenedor generar_clave).

    python -m app.generar_clave [/claves/jwt_privada.pem]

- Si la clave ya existe, no hace nada: regenerarla cerraría todas las sesiones.
- RSA de 3072 bits, permisos 0600 y escritura atómica (archivo temporal + renombrar).
- La clave nunca sale del volumen: solo la monta auth_service (en solo lectura).
Para rotarla: detener todo, borrar el volumen claves_jwt y volver a levantar.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

BITS = 3072


def asegurar_clave(ruta: Path) -> bool:
    """Crea la clave si no existe. Devuelve True si la creó."""
    if ruta.exists():
        return False
    clave = rsa.generate_private_key(public_exponent=65537, key_size=BITS)
    pem = clave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    temporal = ruta.with_suffix(".tmp")
    descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as archivo:
        archivo.write(pem)
    temporal.replace(ruta)
    return True


def main(argumentos: list[str] | None = None) -> int:
    args = argumentos if argumentos is not None else sys.argv[1:]
    ruta = Path(args[0] if args else os.environ.get("RUTA_CLAVE_JWT", "/claves/jwt_privada.pem"))
    creada = asegurar_clave(ruta)
    print(
        f"[generar_clave] {'clave creada' if creada else 'la clave ya existía'}: {ruta}", flush=True
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
