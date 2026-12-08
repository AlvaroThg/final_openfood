"""Acceso a PostgreSQL: pool de conexiones y transacción con el contexto de seguridad por filas.

Las políticas de seguridad por filas (RLS) leen tres variables: app.usuario_id, app.rol y
app.solicitud_id. `transaccion()` las fija SIEMPRE al empezar, con set_config(..., true):

- `true` = solo para esta transacción: al terminar desaparecen, así que una conexión que vuelve
  al pool nunca arrastra el usuario de la petición anterior;
- se fijan aunque estén vacías, para que el contexto sea siempre explícito.

Modelo de amenazas: estas variables las fija el código del servicio. La RLS protege contra
errores de ese código (una consulta sin filtro), no contra un servicio comprometido, que podría
fijar otro usuario. Contra eso protegen los permisos mínimos de cada usuario de la base
(docs/seguridad.md).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from comun.registros import solicitud_actual

Conexion = Connection[dict[str, Any]]
Pool = ConnectionPool[Conexion]

_FIJAR_CONTEXTO = (
    "SELECT set_config('app.usuario_id', %s, true),"
    " set_config('app.rol', %s, true),"
    " set_config('app.solicitud_id', %s, true)"
)


def crear_pool(
    url: str, *, nombre: str, minimo: int = 1, maximo: int = 5, espera_s: float = 5.0
) -> Pool:
    """Crea el pool SIN abrirlo (se abre al arrancar el servicio).

    - autocommit: las transacciones son siempre explícitas, con `transaccion()`;
    - check_connection: descarta conexiones rotas (por ejemplo, si Postgres se reinició);
    - si no hay conexión libre en `espera_s`, se lanza PoolTimeout (→ 503).
    """
    return ConnectionPool(
        url,
        name=nombre,
        min_size=minimo,
        max_size=maximo,
        timeout=espera_s,
        open=False,
        check=ConnectionPool.check_connection,
        kwargs={"autocommit": True, "row_factory": dict_row, "application_name": nombre},
    )


@contextmanager
def transaccion(
    pool: Pool, *, usuario_id: UUID | str | None = None, rol: str | None = None
) -> Iterator[Conexion]:
    """Abre una transacción, fija el contexto de RLS y confirma al salir sin errores.

    Si el bloque lanza una excepción, deshace todo (ROLLBACK) y la deja pasar.
    """
    with pool.connection() as conexion, conexion.transaction():
        conexion.execute(
            _FIJAR_CONTEXTO,
            (str(usuario_id) if usuario_id else "", rol or "", solicitud_actual.get() or ""),
        )
        yield conexion
