"""Endpoints de predicción e historial.

POST /predicciones                         predecir un producto (y guardarlo)      201
GET  /predicciones                         historial (paginado)                    200
GET  /predicciones/resumen                 aciertos según los resultados reales    200
GET  /predicciones/{id}                    una predicción                          200
PUT  /predicciones/{id}/resultado-real     escribir el Nutri-Score real (una vez)  200
"""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query

from comun.autorizacion import Identidad, exigir_rol
from comun.http import ErrorHttp
from comun.tokens import Rol

from ..dominio.predicciones import Prediccion
from ..esquemas.predicciones import (
    DatosDelProducto,
    Grado,
    ModeloUsado,
    PaginaDePredicciones,
    PrediccionRespuesta,
    ResultadoReal,
    ResumenDePredicciones,
)
from . import ContenedorDep

router = APIRouter(tags=["Predicciones"])
Persona = Annotated[Identidad, Depends(exigir_rol(Rol.USUARIO, Rol.ADMIN))]
IdPrediccion = Annotated[int, Path(ge=1)]


def respuesta(p: Prediccion) -> PrediccionRespuesta:
    return PrediccionRespuesta(
        id=p.id,
        creado_en=p.creado_en,
        codigo=p.codigo,
        nombre=p.nombre,
        nutriscore_ia=cast(Grado, p.nutriscore_ia),  # la base garantiza A-E (CHECK)
        confianza=p.confianza,
        probabilidades=p.probabilidades,
        nutriscore_real=cast(Grado | None, p.nutriscore_real),
        acierto=p.acierto,
        modelo=ModeloUsado(id=p.modelo_id, version=f"v{p.modelo_id}", algoritmo=p.modelo_algoritmo),
        tiempo_inferencia_ms=p.tiempo_inferencia_ms,
        usuario_id=p.usuario_id,
        usuario_email=p.usuario_email,
        entradas=p.entradas,
    )


@router.post(
    "/predicciones",
    status_code=201,
    response_model=PrediccionRespuesta,
    summary="Predecir el Nutri-Score de un producto",
    description=(
        "Valida los datos con las mismas reglas que el CSV (rangos y coherencia entre "
        "nutrientes), predice con el modelo activo y guarda la fila. Si los datos no son "
        "válidos responde 422 con la lista de motivos y no guarda nada."
    ),
)
def predecir(datos: DatosDelProducto, quien: Persona, c: ContenedorDep) -> PrediccionRespuesta:
    decision = c.limite_predicciones.registrar(quien.sujeto)
    if not decision.permitido:
        raise ErrorHttp(
            429,
            "DEMASIADAS_PETICIONES",
            "Demasiadas predicciones seguidas. Espera un momento.",
            cabeceras={"Retry-After": str(decision.reintentar_en_s)},
        )
    entradas: dict[str, Any] = datos.model_dump(exclude={"codigo", "nombre", "nutriscore_real"})
    prediccion = c.predicciones.predecir(
        quien,
        entradas,
        codigo=datos.codigo,
        nombre=datos.nombre,
        nutriscore_real=datos.nutriscore_real,
    )
    return respuesta(prediccion)


@router.get(
    "/predicciones",
    response_model=PaginaDePredicciones,
    summary="Historial de predicciones",
    description="Las tuyas. Un admin puede pedir las de todos con `todas=true`.",
)
def listar(
    quien: Persona,
    c: ContenedorDep,
    pagina: Annotated[int, Query(ge=1)] = 1,
    por_pagina: Annotated[int, Query(ge=1, le=100)] = 20,
    todas: bool = False,
    pendientes: Annotated[bool, Query(description="Solo las que no tienen resultado real")] = False,
) -> PaginaDePredicciones:
    pagina_ = c.predicciones.listar(
        quien, todas=todas, pendientes=pendientes, pagina=pagina, por_pagina=por_pagina
    )
    return PaginaDePredicciones(
        total=pagina_.total,
        pagina=pagina_.pagina,
        por_pagina=pagina_.por_pagina,
        elementos=[respuesta(p) for p in pagina_.elementos],
    )


@router.get(
    "/predicciones/resumen",
    response_model=ResumenDePredicciones,
    summary="Cuántas acertó la IA según los resultados reales",
)
def resumen(quien: Persona, c: ContenedorDep, todas: bool = False) -> ResumenDePredicciones:
    r = c.predicciones.resumen(quien, todas=todas)
    return ResumenDePredicciones(
        total=r.total,
        con_resultado_real=r.con_resultado_real,
        aciertos=r.aciertos,
        exactitud_real=r.exactitud_real,
        por_grado_ia=r.por_grado_ia,
    )


@router.get(
    "/predicciones/{prediccion_id}",
    response_model=PrediccionRespuesta,
    summary="Una predicción",
)
def buscar(prediccion_id: IdPrediccion, quien: Persona, c: ContenedorDep) -> PrediccionRespuesta:
    return respuesta(c.predicciones.buscar(quien, prediccion_id))


@router.put(
    "/predicciones/{prediccion_id}/resultado-real",
    response_model=PrediccionRespuesta,
    summary="Escribir el Nutri-Score real de una predicción",
    description=(
        "Solo quien hizo la predicción, y una sola vez. Desde ese momento la fila también se "
        "usa para reentrenar el modelo."
    ),
)
def registrar_real(
    prediccion_id: IdPrediccion, datos: ResultadoReal, quien: Persona, c: ContenedorDep
) -> PrediccionRespuesta:
    return respuesta(c.predicciones.registrar_real(quien, prediccion_id, datos.nutriscore_real))
