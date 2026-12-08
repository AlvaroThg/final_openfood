"""Hash de contraseñas con argon2id (librería pwdlib).

Parámetros: time_cost=3, memory_cost=64 MiB, parallelism=4 (perfil de RFC 9106). Si algún día se
suben, `verificar` devuelve un hash nuevo y el inicio de sesión lo reemplaza sin pedir nada.
"""

from __future__ import annotations

import secrets

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from ..interfaces.servicios import CifradorDeContrasenas


class CifradorArgon2(CifradorDeContrasenas):
    def __init__(self, *, tiempo: int = 3, memoria_kib: int = 65_536, paralelismo: int = 4):
        self._argon2 = PasswordHash(
            (Argon2Hasher(time_cost=tiempo, memory_cost=memoria_kib, parallelism=paralelismo),)
        )
        # Hash de una contraseña al azar, con los mismos parámetros, para verificar_ficticio.
        self._hash_ficticio = self._argon2.hash(secrets.token_urlsafe(16))

    def cifrar(self, contrasena: str) -> str:
        return self._argon2.hash(contrasena)

    def verificar(self, contrasena: str, contrasena_hash: str) -> tuple[bool, str | None]:
        return self._argon2.verify_and_update(contrasena, contrasena_hash)

    def verificar_ficticio(self, contrasena: str) -> None:
        self._argon2.verify(contrasena, self._hash_ficticio)
