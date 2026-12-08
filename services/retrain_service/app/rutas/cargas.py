"""Endpoints de datos: subir un CSV y ver qué pasó con cada carga.

    POST /cargas?nombre_archivo=x.csv   el cuerpo es el CSV tal cual (text/csv)   201 | 422
    GET  /cargas                        historial de cargas                         200
    GET  /cargas/{id}                   una carga                                   200
    GET  /cargas/{id}/rechazadas        filas no cargadas y su motivo               200
    GET  /datos/resumen                 qué hay en la base para entrenar            200

El CSV viaja como cuerpo crudo y no como formulario multipart: es un solo archivo y así no hace
falta otra dependencia. El tamaño se controla mientras se recibe, sin esperar al final.
"""

from __future__ import annotations

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Path, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..dominio.cargas import Carga, ResumenDeDatos
from ..dominio.errores import ArchivoDemasiadoGrandeError, SubidaInterrumpidaError
from ..esquemas import (
    CargaRespuesta,
    FilaRechazadaRespuesta,
    PaginaDeCargas,
    PaginaDeRechazadas,
)
from ..esquemas import ResumenDeDatos as ResumenRespuesta
from . import Admin, ContenedorDep

router = APIRouter(tags=["Datos"])
IdCarga = Annotated[int, Path(ge=1)]


def respuesta(c: Carga) -> CargaRespuesta:
    return CargaRespuesta(
        id=c.id,
        nombre_archivo=c.nombre_archivo,
        tamano_bytes=c.tamano_bytes,
        sha256_archivo=c.sha256_archivo,
        estado=c.estado.value,
        error=c.error,
        filas_enviadas=c.filas_enviadas,
        filas_nuevas=c.filas_nuevas,
        filas_duplicadas=c.filas_duplicadas,
        filas_invalidas=c.filas_invalidas,
        mensaje=c.mensaje(),
        segundos=c.segundos,
        usuario_id=c.usuario_id,
        usuario_email=c.usuario_email,
        creada_en=c.creada_en,
    )


def resumen_respuesta(r: ResumenDeDatos) -> ResumenRespuesta:
    return ResumenRespuesta(
        productos_csv=r.productos_csv,
        predicciones=r.predicciones,
        predicciones_con_real=r.predicciones_con_real,
        filas_para_entrenar=r.filas_para_entrenar,
        por_grado=r.por_grado,
        cargas=r.cargas,
        modelos=r.modelos,
    )


async def leer_cuerpo(request: Request, maximo_mb: int) -> bytes:
    maximo = maximo_mb * 1024 * 1024
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > maximo:
        raise ArchivoDemasiadoGrandeError(maximo_mb)
    partes: list[bytes] = []
    recibidos = 0
    try:
        async for parte in request.stream():
            recibidos += len(parte)
            if recibidos > maximo:
                raise ArchivoDemasiadoGrandeError(maximo_mb)
            partes.append(parte)
    except ClientDisconnect as exc:
        raise SubidaInterrumpidaError from exc
    return b"".join(partes)


@router.post(
    "/cargas",
    status_code=201,
    response_model=CargaRespuesta,
    summary="Subir un CSV de productos",
    description=(
        "Revisa el archivo fila por fila contra la base de datos. Cada fila queda **nueva** "
        "(se carga), **duplicada** (el código ya existía o se repite en el archivo) o "
        "**inválida** (datos faltantes o imposibles). Las rechazadas se guardan con su motivo. "
        "El archivo no se guarda: solo sus filas.\n\n"
        "Columnas obligatorias: `codigo`, `nutriscore`, `energia_kj`, `grasas_saturadas_g`, "
        "`azucares_g`, `proteinas_g`, `sal_g`. Separador coma o punto y coma, UTF-8."
    ),
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def subir_csv(
    request: Request,
    quien: Admin,
    c: ContenedorDep,
    nombre_archivo: Annotated[str, Query(min_length=5, max_length=255, examples=["datos.csv"])],
) -> CargaRespuesta:
    contenido = await leer_cuerpo(request, c.config.tamano_maximo_csv_mb)
    carga = await run_in_threadpool(c.cargas.cargar, quien, nombre_archivo, contenido)
    return respuesta(carga)


@router.get("/cargas", response_model=PaginaDeCargas, summary="Historial de cargas de CSV")
def listar(
    quien: Admin,
    c: ContenedorDep,
    pagina: Annotated[int, Query(ge=1)] = 1,
    por_pagina: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginaDeCargas:
    p = c.cargas.listar(quien, pagina=pagina, por_pagina=por_pagina)
    return PaginaDeCargas(
        total=p.total,
        pagina=p.pagina,
        por_pagina=p.por_pagina,
        elementos=[respuesta(carga) for carga in p.elementos],
    )


@router.get("/cargas/{carga_id}", response_model=CargaRespuesta, summary="Una carga")
def buscar(carga_id: IdCarga, quien: Admin, c: ContenedorDep) -> CargaRespuesta:
    return respuesta(c.cargas.buscar(quien, carga_id))


@router.get(
    "/cargas/{carga_id}/rechazadas",
    response_model=PaginaDeRechazadas,
    summary="Filas de una carga que no se cargaron, con su motivo",
)
def rechazadas(
    carga_id: IdCarga,
    quien: Admin,
    c: ContenedorDep,
    tipo: Literal["duplicada", "invalida"] | None = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    por_pagina: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PaginaDeRechazadas:
    p = c.cargas.rechazadas(quien, carga_id, tipo=tipo, pagina=pagina, por_pagina=por_pagina)
    return PaginaDeRechazadas(
        total=p.total,
        pagina=p.pagina,
        por_pagina=p.por_pagina,
        elementos=[
            FilaRechazadaRespuesta(
                numero_fila=f.numero_fila,
                codigo=f.codigo,
                tipo=cast(Literal["duplicada", "invalida"], f.tipo),
                motivo=f.motivo,
            )
            for f in p.elementos
        ],
    )


@router.get(
    "/datos/resumen",
    response_model=ResumenRespuesta,
    summary="Qué hay en la base de datos para entrenar",
)
def resumen(quien: Admin, c: ContenedorDep) -> ResumenRespuesta:
    return resumen_respuesta(c.cargas.resumen_de_datos(quien))
