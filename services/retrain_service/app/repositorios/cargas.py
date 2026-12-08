"""Cargas de CSV sobre PostgreSQL.

Inserción masiva: COPY es lo más rápido para cientos de miles de filas, pero PostgreSQL no
permite COPY directo a una tabla con seguridad por filas. Por eso las filas se copian a una
tabla temporal (sin RLS, se borra sola al terminar la transacción) y desde ahí se insertan con
INSERT ... SELECT, que sí pasa por las políticas.
"""

from __future__ import annotations

import math
from contextlib import AbstractContextManager
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import pandas as pd

from comun.autorizacion import Identidad
from comun.base_datos import Conexion, Pool, transaccion
from entrenamiento_nutriscore import (
    COLUMNA_CODIGO,
    COLUMNA_NOMBRE,
    COLUMNA_OBJETIVO,
    COLUMNAS_CATEGORICAS,
    COLUMNAS_ENTRADA,
    COLUMNAS_NUMERICAS,
    GRADOS,
)

from ..dominio.cargas import Carga, EstadoCarga, FilaRechazada, Pagina, ResumenDeDatos
from ..interfaces.repositorios import NuevaCarga, RepositorioDeCargas, UnidadDeCarga

# Columnas fijas (constantes del código, nunca entrada del usuario): seguras en un f-string.
_ENTRADAS = ", ".join(COLUMNAS_ENTRADA)
_TABLA_TEMPORAL = (
    "CREATE TEMP TABLE filas_nuevas (codigo text, nombre text, nutriscore_real char(1), "
    + ", ".join(f"{c} double precision" for c in COLUMNAS_NUMERICAS)
    + ", "
    + ", ".join(f"{c} text" for c in COLUMNAS_CATEGORICAS)
    + ") ON COMMIT DROP"
)
_COLUMNAS_CARGA = (
    "c.id, c.usuario_id, u.email AS usuario_email, c.nombre_archivo, c.tamano_bytes,"
    " c.sha256_archivo, c.estado, c.error, c.filas_enviadas, c.filas_nuevas,"
    " c.filas_duplicadas, c.filas_invalidas, c.segundos, c.creada_en"
)
_DESDE_CARGAS = "FROM cargas_csv c LEFT JOIN usuarios u ON u.id = c.usuario_id"


def _a_carga(fila: dict[str, Any]) -> Carga:
    return Carga(
        id=fila["id"],
        usuario_id=fila["usuario_id"],
        usuario_email=fila["usuario_email"],
        nombre_archivo=fila["nombre_archivo"],
        tamano_bytes=fila["tamano_bytes"],
        sha256_archivo=fila["sha256_archivo"],
        estado=EstadoCarga(fila["estado"]),
        error=fila["error"],
        filas_enviadas=fila["filas_enviadas"],
        filas_nuevas=fila["filas_nuevas"],
        filas_duplicadas=fila["filas_duplicadas"],
        filas_invalidas=fila["filas_invalidas"],
        segundos=fila["segundos"],
        creada_en=fila["creada_en"],
    )


def _celda(valor: Any) -> Any:
    """NaN y None de pandas → None (NULL en la base)."""
    if valor is None:
        return None
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor


class UnidadDeCargaPostgres(UnidadDeCarga):
    def __init__(self, pool: Pool, quien: Identidad) -> None:
        self._contexto: AbstractContextManager[Conexion] = transaccion(
            pool, usuario_id=quien.usuario_id, rol=quien.rol
        )

    def __enter__(self) -> Self:
        self._db = self._contexto.__enter__()
        # Una carga a la vez: el candado se libera solo al terminar la transacción.
        self._db.execute("SELECT pg_advisory_xact_lock(hashtext('carga_csv'))")
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        exc: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        self._contexto.__exit__(tipo, exc, traza)

    def codigos_cargados(self) -> set[str]:
        with self._db.cursor() as cursor:
            cursor.execute("SELECT codigo FROM productos WHERE origen = 'carga_csv'")
            return {fila["codigo"] for fila in cursor}

    def crear_carga(self, nueva: NuevaCarga) -> int:
        fila = self._db.execute(
            "INSERT INTO cargas_csv (usuario_id, nombre_archivo, tamano_bytes, sha256_archivo,"
            " estado, filas_enviadas, filas_nuevas, filas_duplicadas, filas_invalidas, segundos)"
            " VALUES (%s, %s, %s, %s, 'completada', %s, %s, %s, %s, %s) RETURNING id",
            (
                nueva.usuario_id,
                nueva.nombre_archivo,
                nueva.tamano_bytes,
                nueva.sha256_archivo,
                nueva.filas_enviadas,
                nueva.filas_nuevas,
                nueva.filas_duplicadas,
                nueva.filas_invalidas,
                nueva.segundos,
            ),
        ).fetchone()
        if fila is None:
            raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
        carga_id: int = fila["id"]
        return carga_id

    def insertar_productos(self, carga_id: int, usuario_id: UUID, filas: pd.DataFrame) -> int:
        if filas.empty:
            return 0
        columnas = [COLUMNA_CODIGO, COLUMNA_NOMBRE, COLUMNA_OBJETIVO, *COLUMNAS_ENTRADA]
        self._db.execute(_TABLA_TEMPORAL)
        with self._db.cursor() as cursor:
            destino = f"codigo, nombre, nutriscore_real, {_ENTRADAS}"
            with cursor.copy(f"COPY filas_nuevas ({destino}) FROM STDIN") as copia:
                for fila in filas[columnas].itertuples(index=False, name=None):
                    copia.write_row([_celda(valor) for valor in fila])
        insertadas = self._db.execute(
            "INSERT INTO productos (origen, carga_id, usuario_id, codigo, nombre,"  # noqa: S608
            f" nutriscore_real, {_ENTRADAS}) SELECT 'carga_csv', %s, %s, codigo, nombre,"
            f" nutriscore_real, {_ENTRADAS} FROM filas_nuevas",
            (carga_id, usuario_id),
        )
        return insertadas.rowcount

    def guardar_rechazadas(self, carga_id: int, rechazadas: pd.DataFrame) -> None:
        if rechazadas.empty:
            return
        with (
            self._db.cursor() as cursor,
            cursor.copy(
                "COPY filas_rechazadas (carga_id, numero_fila, codigo, tipo, motivo) FROM STDIN"
            ) as copia,
        ):
            for numero_fila, codigo, tipo, motivo in rechazadas[
                ["numero_fila", "codigo", "tipo", "motivo"]
            ].itertuples(index=False, name=None):
                copia.write_row([carga_id, int(numero_fila), _celda(codigo), tipo, motivo])


class RepositorioDeCargasPostgres(RepositorioDeCargas):
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def _transaccion(self, quien: Identidad) -> AbstractContextManager[Conexion]:
        return transaccion(self._pool, usuario_id=quien.usuario_id, rol=quien.rol)

    def abrir_carga(self, quien: Identidad) -> UnidadDeCarga:
        return UnidadDeCargaPostgres(self._pool, quien)

    def registrar_archivo_rechazado(
        self, quien: Identidad, *, nombre_archivo: str, tamano_bytes: int, sha256: str, motivo: str
    ) -> int:
        with self._transaccion(quien) as db:
            fila = db.execute(
                "INSERT INTO cargas_csv (usuario_id, nombre_archivo, tamano_bytes,"
                " sha256_archivo, estado, error) VALUES (%s, %s, %s, %s, 'rechazada', %s)"
                " RETURNING id",
                (quien.usuario_id, nombre_archivo, tamano_bytes, sha256, motivo),
            ).fetchone()
        if fila is None:
            raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
        carga_id: int = fila["id"]
        return carga_id

    def buscar(self, quien: Identidad, carga_id: int) -> Carga | None:
        with self._transaccion(quien) as db:
            fila = db.execute(
                f"SELECT {_COLUMNAS_CARGA} {_DESDE_CARGAS} WHERE c.id = %s",  # noqa: S608
                (carga_id,),
            ).fetchone()
        return _a_carga(fila) if fila else None

    def listar(self, quien: Identidad, *, pagina: int, por_pagina: int) -> Pagina[Carga]:
        with self._transaccion(quien) as db:
            total = db.execute("SELECT count(*) AS n FROM cargas_csv").fetchone()
            filas = db.execute(
                f"SELECT {_COLUMNAS_CARGA} {_DESDE_CARGAS}"  # noqa: S608
                " ORDER BY c.id DESC LIMIT %s OFFSET %s",
                (por_pagina, (pagina - 1) * por_pagina),
            ).fetchall()
        return Pagina(
            total=int(total["n"]) if total else 0,
            pagina=pagina,
            por_pagina=por_pagina,
            elementos=[_a_carga(fila) for fila in filas],
        )

    def rechazadas(
        self,
        quien: Identidad,
        carga_id: int,
        *,
        tipo: str | None,
        pagina: int,
        por_pagina: int,
    ) -> Pagina[FilaRechazada]:
        filtro = " AND tipo = %s" if tipo else ""
        parametros: list[Any] = [carga_id] + ([tipo] if tipo else [])
        with self._transaccion(quien) as db:
            total = db.execute(
                f"SELECT count(*) AS n FROM filas_rechazadas WHERE carga_id = %s{filtro}",  # noqa: S608
                parametros,
            ).fetchone()
            filas = db.execute(
                "SELECT numero_fila, codigo, tipo, motivo FROM filas_rechazadas"  # noqa: S608
                f" WHERE carga_id = %s{filtro} ORDER BY numero_fila LIMIT %s OFFSET %s",
                [*parametros, por_pagina, (pagina - 1) * por_pagina],
            ).fetchall()
        return Pagina(
            total=int(total["n"]) if total else 0,
            pagina=pagina,
            por_pagina=por_pagina,
            elementos=[FilaRechazada(**fila) for fila in filas],
        )

    def resumen_de_datos(self, quien: Identidad) -> ResumenDeDatos:
        with self._transaccion(quien) as db:
            conteo = db.execute(
                "SELECT count(*) FILTER (WHERE origen = 'carga_csv') AS productos_csv,"
                " count(*) FILTER (WHERE origen = 'prediccion') AS predicciones,"
                " count(*) FILTER (WHERE origen = 'prediccion' AND nutriscore_real IS NOT NULL)"
                " AS predicciones_con_real,"
                " (SELECT count(*) FROM cargas_csv) AS cargas,"
                " (SELECT count(*) FROM modelos) AS modelos"
                " FROM productos"
            ).fetchone()
            por_grado = db.execute(
                "SELECT nutriscore_real AS grado, count(*) AS n FROM productos"
                " WHERE nutriscore_real IS NOT NULL GROUP BY nutriscore_real"
            ).fetchall()
        if conteo is None:
            raise RuntimeError("La consulta de resumen no devolvió filas")
        cantidades = {fila["grado"]: int(fila["n"]) for fila in por_grado}
        return ResumenDeDatos(
            productos_csv=int(conteo["productos_csv"]),
            predicciones=int(conteo["predicciones"]),
            predicciones_con_real=int(conteo["predicciones_con_real"]),
            por_grado={grado: cantidades.get(grado, 0) for grado in GRADOS},
            cargas=int(conteo["cargas"]),
            modelos=int(conteo["modelos"]),
        )
