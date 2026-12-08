"""Repositorios de usuarios y sesiones sobre PostgreSQL (psycopg 3).

auth_service se conecta como app_autenticacion: solo puede leer, insertar y actualizar
usuarios y sesiones. Esas tablas no tienen RLS porque solo este servicio las toca; por eso la
transacción no fija usuario ni rol.
"""

from __future__ import annotations

from datetime import datetime
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import psycopg

from comun.base_datos import Conexion, Pool, transaccion
from comun.tokens import Rol

from ..dominio.cuentas import MotivoDeCierre, Sesion, Usuario
from ..dominio.errores import EmailYaRegistradoError
from ..interfaces.repositorios import RepositorioDeSesiones, RepositorioDeUsuarios, UnidadDeTrabajo

_COLUMNAS_USUARIO = "id, email, nombre, contrasena_hash, rol, activo"


def _a_usuario(fila: dict[str, Any]) -> Usuario:
    return Usuario(
        id=fila["id"],
        email=fila["email"],
        nombre=fila["nombre"],
        contrasena_hash=fila["contrasena_hash"],
        rol=Rol(fila["rol"]),
        activo=fila["activo"],
    )


def _fila_devuelta(fila: dict[str, Any] | None) -> dict[str, Any]:
    """INSERT ... RETURNING siempre devuelve una fila; si no, es un error de programación."""
    if fila is None:
        raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
    return fila


class RepositorioDeUsuariosPostgres(RepositorioDeUsuarios):
    def __init__(self, conexion: Conexion) -> None:
        self._db = conexion

    def buscar_por_email(self, email: str) -> Usuario | None:
        fila = self._db.execute(
            f"SELECT {_COLUMNAS_USUARIO} FROM usuarios WHERE email = %s",  # noqa: S608 (columnas fijas)
            (email,),
        ).fetchone()
        return _a_usuario(fila) if fila else None

    def buscar_por_id(self, usuario_id: UUID) -> Usuario | None:
        fila = self._db.execute(
            f"SELECT {_COLUMNAS_USUARIO} FROM usuarios WHERE id = %s",  # noqa: S608 (columnas fijas)
            (usuario_id,),
        ).fetchone()
        return _a_usuario(fila) if fila else None

    def crear(self, *, email: str, nombre: str, contrasena_hash: str, rol: Rol) -> Usuario:
        try:
            # Punto de guardado: si el email ya existe, solo se deshace este INSERT.
            with self._db.transaction():
                fila = self._db.execute(
                    "INSERT INTO usuarios (email, nombre, contrasena_hash, rol)"  # noqa: S608
                    f" VALUES (%s, %s, %s, %s) RETURNING {_COLUMNAS_USUARIO}",
                    (email, nombre, contrasena_hash, str(rol)),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise EmailYaRegistradoError from None
        return _a_usuario(_fila_devuelta(fila))

    def cambiar_hash(self, usuario_id: UUID, contrasena_hash: str) -> None:
        self._db.execute(
            "UPDATE usuarios SET contrasena_hash = %s, actualizado_en = now() WHERE id = %s",
            (contrasena_hash, usuario_id),
        )

    def hay_admin(self) -> bool:
        fila = self._db.execute(
            "SELECT EXISTS (SELECT 1 FROM usuarios WHERE rol = 'admin') AS hay"
        ).fetchone()
        return bool(fila and fila["hay"])


class RepositorioDeSesionesPostgres(RepositorioDeSesiones):
    def __init__(self, conexion: Conexion) -> None:
        self._db = conexion

    def crear(
        self, *, usuario_id: UUID, familia_id: UUID, token_hash: str, expira_en: datetime
    ) -> UUID:
        fila = self._db.execute(
            "INSERT INTO sesiones (usuario_id, familia_id, token_hash, expira_en)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (usuario_id, familia_id, token_hash, expira_en),
        ).fetchone()
        sesion_id: UUID = _fila_devuelta(fila)["id"]
        return sesion_id

    def buscar_y_bloquear(self, token_hash: str) -> Sesion | None:
        fila = self._db.execute(
            "SELECT id, usuario_id, familia_id, expira_en, revocada_en, motivo_revocacion"
            " FROM sesiones WHERE token_hash = %s FOR UPDATE",
            (token_hash,),
        ).fetchone()
        if fila is None:
            return None
        motivo = fila["motivo_revocacion"]
        return Sesion(
            id=fila["id"],
            usuario_id=fila["usuario_id"],
            familia_id=fila["familia_id"],
            expira_en=fila["expira_en"],
            revocada_en=fila["revocada_en"],
            motivo=MotivoDeCierre(motivo) if motivo else None,
        )

    def revocar(
        self,
        sesion_id: UUID,
        *,
        motivo: MotivoDeCierre,
        en: datetime,
        reemplazada_por: UUID | None = None,
    ) -> None:
        self._db.execute(
            "UPDATE sesiones SET revocada_en = %s, motivo_revocacion = %s, reemplazada_por = %s"
            " WHERE id = %s AND revocada_en IS NULL",
            (en, str(motivo), reemplazada_por, sesion_id),
        )

    def revocar_familia(self, familia_id: UUID, *, motivo: MotivoDeCierre, en: datetime) -> int:
        cursor = self._db.execute(
            "UPDATE sesiones SET revocada_en = %s, motivo_revocacion = %s"
            " WHERE familia_id = %s AND revocada_en IS NULL",
            (en, str(motivo), familia_id),
        )
        return cursor.rowcount


class UnidadDeTrabajoPostgres(UnidadDeTrabajo):
    """Una transacción de PostgreSQL con los repositorios ligados a esa conexión."""

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def __enter__(self) -> Self:
        self._contexto = transaccion(self._pool)
        conexion = self._contexto.__enter__()
        self.usuarios = RepositorioDeUsuariosPostgres(conexion)
        self.sesiones = RepositorioDeSesionesPostgres(conexion)
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        exc: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        self._contexto.__exit__(tipo, exc, traza)
