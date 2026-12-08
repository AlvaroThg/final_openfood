"""Datos de entrenamiento y registro de modelos sobre PostgreSQL (lo usa el trabajador)."""

from __future__ import annotations

import io
from typing import Any

import pandas as pd
from psycopg.types.json import Jsonb

from comun.base_datos import Pool, transaccion
from comun.tokens import Rol
from entrenamiento_nutriscore import (
    COLUMNA_CODIGO,
    COLUMNA_OBJETIVO,
    COLUMNAS_CATEGORICAS,
    COLUMNAS_ENTRADA,
    COLUMNAS_NUMERICAS,
)

from ..dominio.entrenamientos import OrigenDeDatos
from ..interfaces.repositorios import ModeloActivoGuardado, ModeloGuardable, RepositorioDeModelos

_ENTRADAS = ", ".join(COLUMNAS_ENTRADA)


class RepositorioDeModelosPostgres(RepositorioDeModelos):
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def leer_datos_de_entrenamiento(self, datos: OrigenDeDatos) -> pd.DataFrame:
        """Todas las filas con Nutri-Score real: las de los CSV y, si se pidió, las predicciones
        a las que alguien les escribió el resultado real.

        La clave para dividir en entrenamiento/validación/prueba es el código de barras; una
        predicción sin código usa "p<id>", así también cae siempre en el mismo conjunto.
        Se lee con COPY ... TO STDOUT en formato CSV: con cientos de miles de filas usa mucha
        menos memoria que traerlas una por una (y respeta la seguridad por filas).
        """
        filtro = " AND origen = 'carga_csv'" if datos is OrigenDeDatos.SOLO_CSV else ""
        consulta = (
            f"SELECT coalesce(codigo, 'p' || id) AS {COLUMNA_CODIGO},"  # noqa: S608 (constantes)
            f" nutriscore_real AS {COLUMNA_OBJETIVO}, {_ENTRADAS} FROM productos"
            f" WHERE nutriscore_real IS NOT NULL{filtro} ORDER BY id"
        )
        contenido = io.BytesIO()
        with (
            transaccion(self._pool, rol=Rol.SERVICIO) as db,
            db.cursor() as cursor,
            cursor.copy(f"COPY ({consulta}) TO STDOUT WITH (FORMAT csv, HEADER true)") as copia,
        ):
            for bloque in copia:
                contenido.write(bloque)
        contenido.seek(0)
        tipos: dict[str, Any] = {COLUMNA_CODIGO: str, COLUMNA_OBJETIVO: str}
        tipos |= {columna: "float64" for columna in COLUMNAS_NUMERICAS}
        tipos |= {columna: object for columna in COLUMNAS_CATEGORICAS}
        return pd.read_csv(contenido, dtype=tipos)

    def modelo_activo(self) -> ModeloActivoGuardado | None:
        with transaccion(self._pool, rol=Rol.SERVICIO) as db:
            fila = db.execute(
                "SELECT id, archivo, archivo_sha256, librerias FROM modelos WHERE estado = 'activo'"
            ).fetchone()
        if fila is None:
            return None
        return ModeloActivoGuardado(
            id=fila["id"],
            archivo=bytes(fila["archivo"]),
            archivo_sha256=fila["archivo_sha256"],
            librerias=fila["librerias"],
        )

    def guardar(self, modelo: ModeloGuardable) -> int:
        validacion: dict[str, Any] = modelo.metricas["validacion"]
        prueba: dict[str, Any] = modelo.metricas["prueba"]
        with transaccion(self._pool, rol=Rol.SERVICIO) as db:
            fila = db.execute(
                "INSERT INTO modelos (entrenamiento_id, algoritmo, hiperparametros)"
                " VALUES (%s, %s, %s) RETURNING id",
                (modelo.entrenamiento_id, modelo.algoritmo, Jsonb(modelo.hiperparametros)),
            ).fetchone()
            if fila is None:
                raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
            modelo_id: int = fila["id"]
            # candidato → evaluando: se guardan los resultados (la base exige este orden)
            db.execute(
                "UPDATE modelos SET estado = 'evaluando', filas_entrenamiento = %s,"
                " filas_validacion = %s, filas_prueba = %s, huella_datos = %s, f1_macro = %s,"
                " exactitud = %s, precision_macro = %s, recall_macro = %s,"
                " f1_macro_prueba = %s, metricas = %s, decision_calidad = %s,"
                " politica_calidad = %s, archivo = %s, archivo_sha256 = %s, archivo_bytes = %s,"
                " librerias = %s, muestra_control = %s, segundos_entrenamiento = %s"
                " WHERE id = %s",
                (
                    modelo.filas_por_conjunto["entrenamiento"],
                    modelo.filas_por_conjunto["validacion"],
                    modelo.filas_por_conjunto["prueba"],
                    modelo.huella_datos,
                    validacion["f1_macro"],
                    validacion["exactitud"],
                    validacion["precision_macro"],
                    validacion["recall_macro"],
                    prueba["f1_macro"],
                    Jsonb(modelo.metricas),
                    Jsonb(modelo.decision_calidad),
                    modelo.politica_calidad,
                    modelo.archivo,
                    modelo.archivo_sha256,
                    modelo.archivo_bytes,
                    Jsonb(modelo.librerias),
                    Jsonb(modelo.muestra_control),
                    modelo.segundos_entrenamiento,
                    modelo_id,
                ),
            )
            # evaluando → aprobado o rechazado, según la política de calidad
            db.execute(
                "UPDATE modelos SET estado = %s WHERE id = %s",
                ("aprobado" if modelo.aprobado else "rechazado", modelo_id),
            )
        return modelo_id
