"""Endpoints del modelo y de salud.

GET  /health                           vivo, base de datos y modelo activo     200 | 503
GET  /modelo/esquema                   qué datos acepta el modelo (público)    200
GET  /modelo/activo                    ficha del modelo en uso                 200 | 404
GET  /admin/modelos                    todos los modelos (admin)               200
GET  /admin/modelos/{id}               métricas, decisión e historial (admin)  200
POST /admin/modelos/{id}/activar       activar o volver a uno anterior (admin) 200
POST /interno/modelos/{id}/activar     lo llama retrain_service al aprobar     200
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from comun.autorizacion import Identidad, exigir_rol
from comun.http import ErrorHttp
from comun.tokens import AUDIENCIA_INTERNA, Rol
from entrenamiento_nutriscore import GRADOS, GRUPOS_ALIMENTO, NUTRIENTES

from ..casos_de_uso.modelo_activo import ResultadoDeActivacion
from ..dominio.errores import ModeloNoEncontradoError
from ..dominio.modelos import FichaDeModelo
from ..esquemas.modelos import (
    CambioDeEstado,
    DetalleDeModelo,
    EsquemaDeEntrada,
    ModeloActivoBreve,
    Nutriente,
    Salud,
)
from ..esquemas.modelos import FichaDeModelo as FichaRespuesta
from ..esquemas.modelos import ResultadoDeActivacion as ActivacionRespuesta
from . import ContenedorDep

router = APIRouter()
Persona = Annotated[Identidad, Depends(exigir_rol(Rol.USUARIO, Rol.ADMIN))]
Admin = Annotated[Identidad, Depends(exigir_rol(Rol.ADMIN))]
Servicio = Annotated[Identidad, Depends(exigir_rol(Rol.SERVICIO, audiencia=AUDIENCIA_INTERNA))]
IdModelo = Annotated[int, Path(ge=1)]


def ficha(f: FichaDeModelo) -> FichaRespuesta:
    return FichaRespuesta(
        id=f.id,
        version=f.version,
        entrenamiento_id=f.entrenamiento_id,
        algoritmo=f.algoritmo,
        estado=f.estado.value,
        hiperparametros=f.hiperparametros,
        filas_entrenamiento=f.filas_entrenamiento,
        filas_validacion=f.filas_validacion,
        filas_prueba=f.filas_prueba,
        f1_macro=f.f1_macro,
        exactitud=f.exactitud,
        precision_macro=f.precision_macro,
        recall_macro=f.recall_macro,
        f1_macro_prueba=f.f1_macro_prueba,
        archivo_bytes=f.archivo_bytes,
        archivo_sha256=f.archivo_sha256,
        segundos_entrenamiento=f.segundos_entrenamiento,
        creado_en=f.creado_en,
        actualizado_en=f.actualizado_en,
    )


def activacion(r: ResultadoDeActivacion) -> ActivacionRespuesta:
    return ActivacionRespuesta(
        modelo_id=r.modelo_id,
        version=f"v{r.modelo_id}",
        hubo_cambio=r.hubo_cambio,
        anterior_id=r.anterior_id,
    )


@router.get(
    "/health",
    response_model=Salud,
    tags=["Salud"],
    summary="¿Está vivo, llega a la base y tiene modelo?",
    description=(
        "200 con `estado=sin_modelo` cuando la base está recién creada (todavía no se entrenó). "
        "503 si la base no responde o si el modelo activo no pasó la verificación."
    ),
)
def salud(c: ContenedorDep) -> Salud:
    c.comprobar_base()
    if c.gestor.error_de_carga is not None:
        raise ErrorHttp(
            503, "MODELO_NO_CARGADO", "El modelo activo no pasó la verificación al cargarse."
        )
    actual = c.gestor.actual
    if actual is None:
        return Salud(estado="sin_modelo", modelo_activo=None)
    return Salud(
        estado="ok",
        modelo_activo=ModeloActivoBreve(
            id=actual.ficha.id,
            version=actual.ficha.version,
            algoritmo=actual.ficha.algoritmo,
            f1_macro=actual.ficha.f1_macro,
            cargado_en=actual.cargado_en,
        ),
    )


@router.get(
    "/modelo/esquema",
    response_model=EsquemaDeEntrada,
    tags=["Modelo"],
    summary="Qué datos acepta el modelo",
)
def esquema() -> EsquemaDeEntrada:
    return EsquemaDeEntrada(
        nutrientes=[
            Nutriente(
                columna=n.columna,
                etiqueta=n.etiqueta,
                unidad=n.unidad,
                minimo=n.minimo,
                maximo=n.maximo,
                obligatorio=n.obligatorio,
            )
            for n in NUTRIENTES
        ],
        grupos_alimento={grupo: list(subgrupos) for grupo, subgrupos in GRUPOS_ALIMENTO.items()},
        grados=list(GRADOS),
    )


@router.get(
    "/modelo/activo",
    response_model=FichaRespuesta,
    tags=["Modelo"],
    summary="El modelo que responde las predicciones",
)
def modelo_activo(_: Persona, c: ContenedorDep) -> FichaRespuesta:
    actual = c.gestor.actual
    if actual is None:
        raise ErrorHttp(404, "SIN_MODELO_ACTIVO", "Todavía no hay un modelo activo.")
    return ficha(actual.ficha)


@router.get(
    "/admin/modelos",
    response_model=list[FichaRespuesta],
    tags=["Administración"],
    summary="Todos los modelos entrenados",
)
def listar_modelos(_: Admin, c: ContenedorDep) -> list[FichaRespuesta]:
    return [ficha(f) for f in c.modelos.listar()]


@router.get(
    "/admin/modelos/{modelo_id}",
    response_model=DetalleDeModelo,
    tags=["Administración"],
    summary="Métricas completas, decisión de calidad e historial de un modelo",
)
def detalle_modelo(modelo_id: IdModelo, _: Admin, c: ContenedorDep) -> DetalleDeModelo:
    f = c.modelos.buscar(modelo_id)
    extra = c.modelos.detalle(modelo_id)
    if f is None or extra is None:
        raise ModeloNoEncontradoError(str(modelo_id))
    return DetalleDeModelo(
        **ficha(f).model_dump(),
        metricas=extra["metricas"],
        decision_calidad=extra["decision_calidad"],
        politica_calidad=extra["politica_calidad"],
        huella_datos=extra["huella_datos"],
        librerias=f.librerias,
        historial=[CambioDeEstado(**fila) for fila in extra["historial"]],
    )


@router.post(
    "/admin/modelos/{modelo_id}/activar",
    response_model=ActivacionRespuesta,
    tags=["Administración"],
    summary="Activar un modelo (o volver a uno anterior)",
)
def activar_como_admin(modelo_id: IdModelo, quien: Admin, c: ContenedorDep) -> ActivacionRespuesta:
    return activacion(c.gestor.activar(modelo_id, quien))


@router.post(
    "/interno/modelos/{modelo_id}/activar",
    response_model=ActivacionRespuesta,
    tags=["Interno"],
    summary="Activación pedida por retrain_service (token de servicio)",
)
def activar_como_servicio(
    modelo_id: IdModelo, quien: Servicio, c: ContenedorDep
) -> ActivacionRespuesta:
    if quien.sujeto not in c.config.clientes_internos:
        raise ErrorHttp(403, "SIN_PERMISO", "Este servicio no puede activar modelos.")
    return activacion(c.gestor.activar(modelo_id, quien))
