"""Endpoints HTTP de retrain_service. Todos, salvo /health, son solo para admin."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from comun.autorizacion import Identidad, exigir_rol
from comun.tokens import Rol

from ..contenedor import Contenedor


def contenedor(request: Request) -> Contenedor:
    c: Contenedor = request.app.state.contenedor
    return c


ContenedorDep = Annotated[Contenedor, Depends(contenedor)]
Admin = Annotated[Identidad, Depends(exigir_rol(Rol.ADMIN))]
