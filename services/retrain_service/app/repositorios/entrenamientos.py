"""Cola de entrenamientos sobre PostgreSQL."""

from __future__ import annotations

import logging
from contextlib import AbstractContextManager
from typing import Any

from psycopg.types.json import Jsonb

from comun.autorizacion import Identidad
from comun.base_datos import Conexion, Pool, transaccion
from comun.tokens import Rol

from ..dominio.entrenamientos import (
    Activacion,
    Entrenamiento,
    EstadoEntrenamiento,
    Etapa,
    ModeloResultante,
    OrigenDeDatos,
    PedidoDeEntrenamiento,
)
from ..interfaces.repositorios import RepositorioDeEntrenamientos

logger = logging.getLogger(__name__)

_COLUMNAS = (
    "e.id, e.solicitado_por, u.email AS solicitado_por_email, e.algoritmo, e.hiperparametros,"
    " e.datos, e.activar_si_aprueba, e.estado, e.etapa, e.activacion, e.error, e.intentos,"
    " e.creado_en, e.iniciado_en, e.terminado_en, m.id AS modelo_id,"
    " m.estado AS modelo_estado, m.f1_macro AS modelo_f1_macro"
)
_DESDE = (
    "FROM entrenamientos e LEFT JOIN usuarios u ON u.id = e.solicitado_por"
    " LEFT JOIN modelos m ON m.entrenamiento_id = e.id"
)


def _a_entrenamiento(fila: dict[str, Any]) -> Entrenamiento:
    modelo = None
    if fila["modelo_id"] is not None:
        modelo = ModeloResultante(
            id=fila["modelo_id"], estado=fila["modelo_estado"], f1_macro=fila["modelo_f1_macro"]
        )
    return Entrenamiento(
        id=fila["id"],
        solicitado_por=fila["solicitado_por"],
        solicitado_por_email=fila["solicitado_por_email"],
        algoritmo=fila["algoritmo"],
        hiperparametros=fila["hiperparametros"],
        datos=OrigenDeDatos(fila["datos"]),
        activar_si_aprueba=fila["activar_si_aprueba"],
        estado=EstadoEntrenamiento(fila["estado"]),
        etapa=fila["etapa"],
        activacion=Activacion(fila["activacion"]),
        error=fila["error"],
        intentos=fila["intentos"],
        creado_en=fila["creado_en"],
        iniciado_en=fila["iniciado_en"],
        terminado_en=fila["terminado_en"],
        modelo=modelo,
    )


class RepositorioDeEntrenamientosPostgres(RepositorioDeEntrenamientos):
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def _como(self, quien: Identidad) -> AbstractContextManager[Conexion]:
        return transaccion(self._pool, usuario_id=quien.usuario_id, rol=quien.rol)

    def _como_trabajador(self) -> AbstractContextManager[Conexion]:
        return transaccion(self._pool, rol=Rol.SERVICIO)

    def _buscar(self, db: Conexion, entrenamiento_id: int) -> Entrenamiento | None:
        fila = db.execute(
            f"SELECT {_COLUMNAS} {_DESDE} WHERE e.id = %s",  # noqa: S608 (columnas fijas)
            (entrenamiento_id,),
        ).fetchone()
        return _a_entrenamiento(fila) if fila else None

    # ---------------------------------------------------------------- API
    def crear(self, quien: Identidad, pedido: PedidoDeEntrenamiento) -> Entrenamiento:
        with self._como(quien) as db:
            fila = db.execute(
                "INSERT INTO entrenamientos (solicitado_por, algoritmo, hiperparametros, datos,"
                " activar_si_aprueba) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (
                    quien.usuario_id,
                    pedido.algoritmo,
                    Jsonb(pedido.hiperparametros),
                    str(pedido.datos),
                    pedido.activar_si_aprueba,
                ),
            ).fetchone()
            if fila is None:
                raise RuntimeError("INSERT ... RETURNING no devolvió ninguna fila")
            creado = self._buscar(db, fila["id"])
        if creado is None:
            raise RuntimeError("El entrenamiento recién creado no es visible")
        return creado

    def hay_pendiente(self, quien: Identidad) -> bool:
        with self._como(quien) as db:
            fila = db.execute(
                "SELECT EXISTS (SELECT 1 FROM entrenamientos"
                " WHERE estado IN ('en_cola', 'entrenando')) AS hay"
            ).fetchone()
        return bool(fila and fila["hay"])

    def buscar(self, quien: Identidad, entrenamiento_id: int) -> Entrenamiento | None:
        with self._como(quien) as db:
            return self._buscar(db, entrenamiento_id)

    def listar(self, quien: Identidad, *, limite: int) -> list[Entrenamiento]:
        with self._como(quien) as db:
            filas = db.execute(
                f"SELECT {_COLUMNAS} {_DESDE} ORDER BY e.id DESC LIMIT %s",  # noqa: S608
                (limite,),
            ).fetchall()
        return [_a_entrenamiento(fila) for fila in filas]

    def filas_con_real(self, quien: Identidad, datos: OrigenDeDatos) -> int:
        filtro = " AND origen = 'carga_csv'" if datos is OrigenDeDatos.SOLO_CSV else ""
        with self._como(quien) as db:
            fila = db.execute(
                f"SELECT count(*) AS n FROM productos WHERE nutriscore_real IS NOT NULL{filtro}"  # noqa: S608
            ).fetchone()
        return int(fila["n"]) if fila else 0

    # ---------------------------------------------------------------- trabajador
    # Las escrituras del trabajador solo valen mientras el pedido sigue 'entrenando': si otro
    # proceso ya lo marcó abandonado (fallido), una escritura tardía no puede revivirlo.
    def tomar_siguiente(self) -> Entrenamiento | None:
        with self._como_trabajador() as db:
            # SKIP LOCKED: si hubiera dos trabajadores, nunca tomarían el mismo pedido.
            fila = db.execute(
                "UPDATE entrenamientos SET estado = 'entrenando', etapa = %s,"
                " iniciado_en = now(), latido_en = now(), intentos = intentos + 1"
                " WHERE id = (SELECT id FROM entrenamientos WHERE estado = 'en_cola'"
                " ORDER BY creado_en, id FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id",
                (str(Etapa.LEYENDO_DATOS),),
            ).fetchone()
            return self._buscar(db, fila["id"]) if fila else None

    def latido(self, entrenamiento_id: int) -> None:
        with self._como_trabajador() as db:
            db.execute(
                "UPDATE entrenamientos SET latido_en = now()"
                " WHERE id = %s AND estado = 'entrenando'",
                (entrenamiento_id,),
            )

    def cambiar_etapa(self, entrenamiento_id: int, etapa: Etapa) -> None:
        with self._como_trabajador() as db:
            db.execute(
                "UPDATE entrenamientos SET etapa = %s, latido_en = now()"
                " WHERE id = %s AND estado = 'entrenando'",
                (str(etapa), entrenamiento_id),
            )

    def terminar(self, entrenamiento_id: int, activacion: Activacion) -> None:
        with self._como_trabajador() as db:
            cursor = db.execute(
                "UPDATE entrenamientos SET estado = 'terminado', etapa = NULL, activacion = %s,"
                " terminado_en = now() WHERE id = %s AND estado = 'entrenando'",
                (str(activacion), entrenamiento_id),
            )
            if cursor.rowcount == 0:
                # Otro proceso ya lo marcó abandonado, pero el trabajador terminó: el modelo
                # quedó guardado y quizá activo. Se deja constancia en el pedido para que el
                # admin revise Modelos antes de volver a pedirlo.
                db.execute(
                    "UPDATE entrenamientos SET error = error || %s"
                    " WHERE id = %s AND estado = 'fallido'",
                    (
                        " Después de eso el trabajador terminó igual: el modelo se guardó"
                        f" (activación: {activacion}). Revisa Modelos antes de volver a pedirlo.",
                        entrenamiento_id,
                    ),
                )
            _avisar_si_ya_no_entrenaba(cursor.rowcount, entrenamiento_id, "terminar")

    def fallar(self, entrenamiento_id: int, error: str) -> None:
        with self._como_trabajador() as db:
            cursor = db.execute(
                "UPDATE entrenamientos SET estado = 'fallido', error = %s,"
                " terminado_en = now() WHERE id = %s AND estado = 'entrenando'",
                (error[:2000], entrenamiento_id),
            )
            _avisar_si_ya_no_entrenaba(cursor.rowcount, entrenamiento_id, "fallar")

    def fallar_abandonados(self, sin_latido_s: int) -> int:
        with self._como_trabajador() as db:
            cursor = db.execute(
                "UPDATE entrenamientos SET estado = 'fallido', terminado_en = now(),"
                " error = 'El trabajador se detuvo durante el entrenamiento. Vuelve a pedirlo.'"
                " WHERE estado = 'entrenando' AND latido_en < now() - make_interval(secs => %s)",
                (sin_latido_s,),
            )
            return cursor.rowcount


def _avisar_si_ya_no_entrenaba(filas: int, entrenamiento_id: int, accion: str) -> None:
    if filas == 0:
        logger.warning(
            "entrenamiento_ya_no_estaba_en_curso",
            extra={"entrenamiento_id": entrenamiento_id, "accion": accion},
        )
