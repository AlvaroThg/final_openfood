"""Endpoints de entrenamiento.

GET  /entrenamientos/opciones     algoritmos, hiperparámetros y política de calidad   200
POST /entrenamientos              dejar un pedido en la cola                           202
GET  /entrenamientos              últimos pedidos y su resultado                       200
GET  /entrenamientos/{id}         un pedido (la interfaz lo consulta para ver la etapa)  200
GET  /health                      vivo y con base de datos                         200 | 503
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path

from ..casos_de_uso.entrenamientos import opciones_de_entrenamiento
from ..dominio.entrenamientos import Entrenamiento, OrigenDeDatos
from ..dominio.entrenamientos import PedidoDeEntrenamiento as Pedido
from ..esquemas import (
    EntrenamientoRespuesta,
    ModeloResultante,
    PedidoDeEntrenamiento,
    Salud,
)
from . import Admin, ContenedorDep

router = APIRouter()
IdEntrenamiento = Annotated[int, Path(ge=1)]


def respuesta(e: Entrenamiento) -> EntrenamientoRespuesta:
    modelo = None
    if e.modelo is not None:
        modelo = ModeloResultante(
            id=e.modelo.id,
            version=f"v{e.modelo.id}",
            estado=e.modelo.estado,
            f1_macro=e.modelo.f1_macro,
        )
    return EntrenamientoRespuesta(
        id=e.id,
        algoritmo=e.algoritmo,
        hiperparametros=e.hiperparametros,
        datos=e.datos.value,
        activar_si_aprueba=e.activar_si_aprueba,
        estado=e.estado.value,
        etapa=e.etapa,
        activacion=e.activacion.value,
        error=e.error,
        intentos=e.intentos,
        creado_en=e.creado_en,
        iniciado_en=e.iniciado_en,
        terminado_en=e.terminado_en,
        segundos=e.segundos,
        solicitado_por_email=e.solicitado_por_email,
        modelo=modelo,
    )


@router.get(
    "/entrenamientos/opciones",
    tags=["Entrenamiento"],
    summary="Qué se puede elegir al entrenar",
)
def opciones(_: Admin) -> dict[str, Any]:
    return opciones_de_entrenamiento()


@router.post(
    "/entrenamientos",
    status_code=202,
    response_model=EntrenamientoRespuesta,
    tags=["Entrenamiento"],
    summary="Pedir un entrenamiento",
    description=(
        "Deja el pedido en la cola y responde enseguida (202). El trabajador lo ejecuta: lee de "
        "la base todas las filas con Nutri-Score real, entrena, evalúa con la política de "
        "calidad y, si aprueba y se pidió, le pide a ia_backend que lo active."
    ),
)
def solicitar(
    pedido: PedidoDeEntrenamiento, quien: Admin, c: ContenedorDep
) -> EntrenamientoRespuesta:
    entrenamiento = c.entrenamientos.solicitar(
        quien,
        Pedido(
            algoritmo=pedido.algoritmo,
            hiperparametros=pedido.hiperparametros,
            datos=OrigenDeDatos(pedido.datos),
            activar_si_aprueba=pedido.activar_si_aprueba,
        ),
    )
    return respuesta(entrenamiento)


@router.get(
    "/entrenamientos",
    response_model=list[EntrenamientoRespuesta],
    tags=["Entrenamiento"],
    summary="Últimos entrenamientos",
)
def listar(quien: Admin, c: ContenedorDep) -> list[EntrenamientoRespuesta]:
    return [respuesta(e) for e in c.entrenamientos.listar(quien)]


@router.get(
    "/entrenamientos/{entrenamiento_id}",
    response_model=EntrenamientoRespuesta,
    tags=["Entrenamiento"],
    summary="Un entrenamiento",
)
def buscar(
    entrenamiento_id: IdEntrenamiento, quien: Admin, c: ContenedorDep
) -> EntrenamientoRespuesta:
    return respuesta(c.entrenamientos.buscar(quien, entrenamiento_id))


@router.get(
    "/health",
    response_model=Salud,
    tags=["Salud"],
    summary="¿Está vivo el servicio y llega a la base de datos?",
)
def salud(c: ContenedorDep) -> Salud:
    c.comprobar_base()
    return Salud(estado="ok")
