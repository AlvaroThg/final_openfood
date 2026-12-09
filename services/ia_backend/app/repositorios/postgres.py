"""Repositorios de modelos y predicciones sobre PostgreSQL.

ia_backend se conecta como app_ia. Sobre `productos` hay seguridad por filas: cada transacción
fija el usuario y el rol de quien pide, y la base solo deja ver y crear SUS predicciones (un
admin ve todas). Las consultas además filtran por usuario: son dos capas independientes.
"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from comun.autorizacion import Identidad
from comun.base_datos import Pool, transaccion
from comun.registros import solicitud_actual
from comun.tokens import Rol
from entrenamiento_nutriscore import COLUMNAS_ENTRADA

from ..dominio.errores import (
    ModeloNoEncontradoError,
    PrediccionNoEncontradaError,
    ResultadoRealYaRegistradoError,
)
from ..dominio.modelos import EstadoModelo, FichaDeModelo
from ..dominio.predicciones import (
    PaginaDePredicciones,
    Prediccion,
    PrediccionNueva,
    ResumenDePredicciones,
)
from ..interfaces.repositorios import RepositorioDeModelos, RepositorioDePredicciones

# Columnas fijas (constantes del código, nunca entrada del usuario): seguras en un f-string.
_COLUMNAS_FICHA = (
    "id, entrenamiento_id, algoritmo, estado, hiperparametros, filas_entrenamiento,"
    " filas_validacion, filas_prueba, f1_macro, exactitud, precision_macro, recall_macro,"
    " f1_macro_prueba, archivo_sha256, archivo_bytes, librerias, segundos_entrenamiento,"
    " creado_en, actualizado_en"
)
_ENTRADAS = ", ".join(COLUMNAS_ENTRADA)
_ENTRADAS_P = ", ".join(f"p.{columna}" for columna in COLUMNAS_ENTRADA)
_COLUMNAS_PREDICCION = (
    "p.id, p.creado_en, p.usuario_id, u.email AS usuario_email, p.codigo, p.nombre,"
    f" {_ENTRADAS_P}, p.nutriscore_ia, p.confianza_ia, p.probabilidades_ia, p.modelo_id,"
    " m.algoritmo AS modelo_algoritmo, p.tiempo_inferencia_ms, p.nutriscore_real,"
    " p.real_registrado_en"
)
_DESDE_PREDICCIONES = (
    "FROM productos p JOIN modelos m ON m.id = p.modelo_id"
    " LEFT JOIN usuarios u ON u.id = p.usuario_id WHERE p.origen = 'prediccion'"
)


def _a_ficha(fila: dict[str, Any]) -> FichaDeModelo:
    return FichaDeModelo(
        id=fila["id"],
        entrenamiento_id=fila["entrenamiento_id"],
        algoritmo=fila["algoritmo"],
        estado=EstadoModelo(fila["estado"]),
        hiperparametros=fila["hiperparametros"],
        filas_entrenamiento=fila["filas_entrenamiento"],
        filas_validacion=fila["filas_validacion"],
        filas_prueba=fila["filas_prueba"],
        f1_macro=fila["f1_macro"],
        exactitud=fila["exactitud"],
        precision_macro=fila["precision_macro"],
        recall_macro=fila["recall_macro"],
        f1_macro_prueba=fila["f1_macro_prueba"],
        archivo_sha256=fila["archivo_sha256"],
        archivo_bytes=fila["archivo_bytes"],
        librerias=fila["librerias"],
        segundos_entrenamiento=fila["segundos_entrenamiento"],
        creado_en=fila["creado_en"],
        actualizado_en=fila["actualizado_en"],
    )


def _a_prediccion(fila: dict[str, Any]) -> Prediccion:
    return Prediccion(
        id=fila["id"],
        creado_en=fila["creado_en"],
        usuario_id=fila["usuario_id"],
        usuario_email=fila["usuario_email"],
        codigo=fila["codigo"],
        nombre=fila["nombre"],
        entradas={columna: fila[columna] for columna in COLUMNAS_ENTRADA},
        nutriscore_ia=fila["nutriscore_ia"],
        confianza=fila["confianza_ia"],
        probabilidades=fila["probabilidades_ia"],
        modelo_id=fila["modelo_id"],
        modelo_algoritmo=fila["modelo_algoritmo"],
        tiempo_inferencia_ms=fila["tiempo_inferencia_ms"],
        nutriscore_real=fila["nutriscore_real"],
        real_registrado_en=fila["real_registrado_en"],
    )


class RepositorioDeModelosPostgres(RepositorioDeModelos):
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def activo(self) -> FichaDeModelo | None:
        with transaccion(self._pool) as db:
            fila = db.execute(
                f"SELECT {_COLUMNAS_FICHA} FROM modelos WHERE estado = 'activo'"  # noqa: S608
            ).fetchone()
        return _a_ficha(fila) if fila else None

    def buscar(self, modelo_id: int) -> FichaDeModelo | None:
        with transaccion(self._pool) as db:
            fila = db.execute(
                f"SELECT {_COLUMNAS_FICHA} FROM modelos WHERE id = %s",  # noqa: S608
                (modelo_id,),
            ).fetchone()
        return _a_ficha(fila) if fila else None

    def archivo_y_control(self, modelo_id: int) -> tuple[bytes, dict[str, Any]]:
        with transaccion(self._pool) as db:
            fila = db.execute(
                "SELECT archivo, muestra_control FROM modelos WHERE id = %s", (modelo_id,)
            ).fetchone()
        if fila is None or fila["archivo"] is None:
            raise LookupError(f"El modelo {modelo_id} no tiene archivo")
        return bytes(fila["archivo"]), fila["muestra_control"]

    def listar(self) -> list[FichaDeModelo]:
        with transaccion(self._pool) as db:
            filas = db.execute(
                f"SELECT {_COLUMNAS_FICHA} FROM modelos ORDER BY id DESC"  # noqa: S608
            ).fetchall()
        return [_a_ficha(fila) for fila in filas]

    def detalle(self, modelo_id: int) -> dict[str, Any] | None:
        with transaccion(self._pool) as db:
            fila = db.execute(
                "SELECT metricas, decision_calidad, politica_calidad, huella_datos"
                " FROM modelos WHERE id = %s",
                (modelo_id,),
            ).fetchone()
            if fila is None:
                return None
            historial = db.execute(
                "SELECT h.estado_anterior, h.estado_nuevo, h.usuario_bd, u.email AS usuario_email,"
                " h.creado_en FROM historial_modelos h LEFT JOIN usuarios u ON u.id = h.usuario_id"
                " WHERE h.modelo_id = %s ORDER BY h.creado_en, h.id",
                (modelo_id,),
            ).fetchall()
        return {**fila, "historial": historial}

    def activar(self, modelo_id: int, quien: Identidad) -> tuple[int | None, FichaDeModelo]:
        usuario_id = None if quien.rol is Rol.SERVICIO else quien.usuario_id
        with transaccion(self._pool, usuario_id=usuario_id, rol=quien.rol) as db:
            # Un candado de transacción evita dos activaciones simultáneas (p. ej. el worker y
            # un admin a la vez). El índice único de la base impide dos modelos activos.
            db.execute("SELECT pg_advisory_xact_lock(hashtext('activar_modelo'))")
            anterior = db.execute(
                "SELECT id FROM modelos WHERE estado = 'activo' FOR UPDATE"
            ).fetchone()
            if anterior is not None:
                db.execute(
                    "UPDATE modelos SET estado = 'archivado' WHERE id = %s", (anterior["id"],)
                )
            activo = db.execute(
                f"UPDATE modelos SET estado = 'activo' WHERE id = %s"  # noqa: S608
                f" RETURNING {_COLUMNAS_FICHA}",
                (modelo_id,),
            ).fetchone()
            if activo is None:  # se revisó antes de cargar; aquí se deshace todo
                raise ModeloNoEncontradoError(str(modelo_id))
        return (anterior["id"] if anterior else None), _a_ficha(activo)


class RepositorioDePrediccionesPostgres(RepositorioDePredicciones):
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def _transaccion(self, quien: Identidad) -> Any:
        return transaccion(self._pool, usuario_id=quien.usuario_id, rol=quien.rol)

    def guardar(self, nueva: PrediccionNueva, quien: Identidad) -> Prediccion:
        valores = [nueva.entradas.get(columna) for columna in COLUMNAS_ENTRADA]
        marcadores = ", ".join(["%s"] * len(COLUMNAS_ENTRADA))
        with self._transaccion(quien) as db:
            fila = db.execute(
                "INSERT INTO productos (origen, usuario_id, codigo, nombre,"  # noqa: S608
                f" {_ENTRADAS}, nutriscore_ia, confianza_ia, probabilidades_ia, modelo_id,"
                " tiempo_inferencia_ms, nutriscore_real, real_registrado_en, solicitud_id)"
                f" VALUES ('prediccion', %s, %s, %s, {marcadores}, %s, %s, %s, %s, %s, %s,"
                " CASE WHEN %s::text IS NULL THEN NULL ELSE now() END, %s) RETURNING id",
                (
                    quien.usuario_id,
                    nueva.codigo,
                    nueva.nombre,
                    *valores,
                    nueva.nutriscore_ia,
                    nueva.confianza,
                    Jsonb(nueva.probabilidades),
                    nueva.modelo_id,
                    nueva.tiempo_inferencia_ms,
                    nueva.nutriscore_real,
                    nueva.nutriscore_real,
                    solicitud_actual.get(),
                ),
            ).fetchone()
            if fila is None:
                raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
            guardada = db.execute(
                f"SELECT {_COLUMNAS_PREDICCION} {_DESDE_PREDICCIONES} AND p.id = %s",  # noqa: S608
                (fila["id"],),
            ).fetchone()
        if guardada is None:
            raise RuntimeError("La predicción recién guardada no es visible")
        return _a_prediccion(guardada)

    def listar(
        self, quien: Identidad, *, todas: bool, pendientes: bool, pagina: int, por_pagina: int
    ) -> PaginaDePredicciones:
        condiciones = ""
        parametros: list[Any] = []
        if not todas:
            condiciones += " AND p.usuario_id = %s"
            parametros.append(quien.usuario_id)
        if pendientes:
            condiciones += " AND p.nutriscore_real IS NULL"
        with self._transaccion(quien) as db:
            total = db.execute(
                f"SELECT count(*) AS n {_DESDE_PREDICCIONES}{condiciones}",  # noqa: S608
                parametros,
            ).fetchone()
            filas = db.execute(
                f"SELECT {_COLUMNAS_PREDICCION} {_DESDE_PREDICCIONES}{condiciones}"  # noqa: S608
                " ORDER BY p.creado_en DESC, p.id DESC LIMIT %s OFFSET %s",
                [*parametros, por_pagina, (pagina - 1) * por_pagina],
            ).fetchall()
        return PaginaDePredicciones(
            total=int(total["n"]) if total else 0,
            pagina=pagina,
            por_pagina=por_pagina,
            elementos=[_a_prediccion(fila) for fila in filas],
        )

    def buscar(self, quien: Identidad, prediccion_id: int) -> Prediccion | None:
        filtro = "" if quien.es_admin else " AND p.usuario_id = %s"
        parametros: list[Any] = [prediccion_id] + ([] if quien.es_admin else [quien.usuario_id])
        with self._transaccion(quien) as db:
            fila = db.execute(
                f"SELECT {_COLUMNAS_PREDICCION} {_DESDE_PREDICCIONES} AND p.id = %s{filtro}",  # noqa: S608
                parametros,
            ).fetchone()
        return _a_prediccion(fila) if fila else None

    def registrar_real(self, quien: Identidad, prediccion_id: int, grado: str) -> Prediccion:
        with self._transaccion(quien) as db:
            actualizada = db.execute(
                "UPDATE productos SET nutriscore_real = %s, real_registrado_en = now()"
                " WHERE id = %s AND origen = 'prediccion' AND usuario_id = %s"
                " AND nutriscore_real IS NULL RETURNING id",
                (grado, prediccion_id, quien.usuario_id),
            ).fetchone()
            if actualizada is None:
                existente = db.execute(
                    "SELECT 1 FROM productos WHERE id = %s AND origen = 'prediccion'"
                    " AND usuario_id = %s",
                    (prediccion_id, quien.usuario_id),
                ).fetchone()
                if existente is None:
                    raise PrediccionNoEncontradaError(str(prediccion_id))
                raise ResultadoRealYaRegistradoError(str(prediccion_id))
            fila = db.execute(
                f"SELECT {_COLUMNAS_PREDICCION} {_DESDE_PREDICCIONES} AND p.id = %s",  # noqa: S608
                (prediccion_id,),
            ).fetchone()
        if fila is None:
            raise PrediccionNoEncontradaError(str(prediccion_id))
        return _a_prediccion(fila)

    def resumen(self, quien: Identidad, *, todas: bool) -> ResumenDePredicciones:
        filtro = "" if todas else " AND usuario_id = %s"
        parametros: list[Any] = [] if todas else [quien.usuario_id]
        with self._transaccion(quien) as db:
            totales = db.execute(
                "SELECT count(*) AS total, count(nutriscore_real) AS con_real,"  # noqa: S608
                " count(*) FILTER (WHERE nutriscore_real = nutriscore_ia) AS aciertos"
                f" FROM productos WHERE origen = 'prediccion'{filtro}",
                parametros,
            ).fetchone()
            por_grado = db.execute(
                "SELECT nutriscore_ia AS grado, count(*) AS n FROM productos"  # noqa: S608
                f" WHERE origen = 'prediccion'{filtro} GROUP BY nutriscore_ia",
                parametros,
            ).fetchall()
        return ResumenDePredicciones(
            total=int(totales["total"]) if totales else 0,
            con_resultado_real=int(totales["con_real"]) if totales else 0,
            aciertos=int(totales["aciertos"]) if totales else 0,
            por_grado_ia={fila["grado"]: int(fila["n"]) for fila in por_grado},
        )
