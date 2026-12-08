"""Cargar un CSV desde la interfaz, revisándolo fila por fila contra la base de datos.

    1. huella SHA-256 y tamaño del archivo (el archivo NO se guarda; solo sus filas)
    2. leerlo; si el archivo completo no sirve → carga 'rechazada' con el motivo
    3. en UNA transacción, con candado para que no corran dos cargas a la vez:
         códigos ya cargados → validar cada fila (inválida / duplicada / nueva)
         → registrar la carga con sus contadores → insertar las nuevas en productos
         → guardar cada fila rechazada con su motivo
    4. devolver el resumen con el mensaje que ve el admin

Si algo falla en el paso 3, no queda nada a medias: ni la carga ni sus filas.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time

from comun.autorizacion import Identidad
from entrenamiento_nutriscore import ArchivoInvalidoError, leer_csv, validar_filas

from ..dominio.cargas import Carga, FilaRechazada, Pagina, ResumenDeDatos
from ..dominio.errores import (
    ArchivoRechazadoError,
    CargaNoEncontradaError,
    NombreDeArchivoInvalidoError,
)
from ..interfaces.repositorios import NuevaCarga, RepositorioDeCargas

logger = logging.getLogger(__name__)

_NOMBRE_VALIDO = re.compile(r"^[^/\\]{1,255}\.csv$", re.IGNORECASE)


class ServicioDeCargas:
    def __init__(self, *, cargas: RepositorioDeCargas) -> None:
        self._cargas = cargas

    def cargar(self, quien: Identidad, nombre_archivo: str, contenido: bytes) -> Carga:
        nombre_archivo = nombre_archivo.strip()
        if not _NOMBRE_VALIDO.fullmatch(nombre_archivo):
            raise NombreDeArchivoInvalidoError(nombre_archivo)
        inicio = time.perf_counter()
        sha256 = hashlib.sha256(contenido).hexdigest()

        try:
            tabla = leer_csv(contenido)
        except ArchivoInvalidoError as exc:
            carga_id = self._cargas.registrar_archivo_rechazado(
                quien,
                nombre_archivo=nombre_archivo,
                tamano_bytes=len(contenido),
                sha256=sha256,
                motivo=str(exc),
            )
            logger.warning("csv_rechazado", extra={"carga_id": carga_id, "motivo": str(exc)})
            raise ArchivoRechazadoError(carga_id, str(exc)) from exc

        with self._cargas.abrir_carga(quien) as carga:
            resultado = validar_filas(tabla, carga.codigos_cargados())
            carga_id = carga.crear_carga(
                NuevaCarga(
                    usuario_id=quien.usuario_id,
                    nombre_archivo=nombre_archivo,
                    tamano_bytes=len(contenido),
                    sha256_archivo=sha256,
                    filas_enviadas=resultado.filas_enviadas,
                    filas_nuevas=resultado.cantidad_nuevas,
                    filas_duplicadas=resultado.cantidad_duplicadas,
                    filas_invalidas=resultado.cantidad_invalidas,
                    segundos=round(time.perf_counter() - inicio, 2),
                )
            )
            carga.insertar_productos(carga_id, quien.usuario_id, resultado.filas_nuevas)
            carga.guardar_rechazadas(carga_id, resultado.rechazadas)

        logger.info(
            "csv_cargado",
            extra={
                "carga_id": carga_id,
                "filas_enviadas": resultado.filas_enviadas,
                "filas_nuevas": resultado.cantidad_nuevas,
                "filas_duplicadas": resultado.cantidad_duplicadas,
                "filas_invalidas": resultado.cantidad_invalidas,
            },
        )
        return self.buscar(quien, carga_id)

    def buscar(self, quien: Identidad, carga_id: int) -> Carga:
        carga = self._cargas.buscar(quien, carga_id)
        if carga is None:
            raise CargaNoEncontradaError(str(carga_id))
        return carga

    def listar(self, quien: Identidad, *, pagina: int, por_pagina: int) -> Pagina[Carga]:
        return self._cargas.listar(quien, pagina=pagina, por_pagina=por_pagina)

    def rechazadas(
        self, quien: Identidad, carga_id: int, *, tipo: str | None, pagina: int, por_pagina: int
    ) -> Pagina[FilaRechazada]:
        self.buscar(quien, carga_id)  # 404 si no existe
        return self._cargas.rechazadas(
            quien, carga_id, tipo=tipo, pagina=pagina, por_pagina=por_pagina
        )

    def resumen_de_datos(self, quien: Identidad) -> ResumenDeDatos:
        return self._cargas.resumen_de_datos(quien)
