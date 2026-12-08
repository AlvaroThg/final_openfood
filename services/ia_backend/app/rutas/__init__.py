"""Endpoints HTTP de ia_backend."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from ..contenedor import Contenedor


def contenedor(request: Request) -> Contenedor:
    c: Contenedor = request.app.state.contenedor
    return c


ContenedorDep = Annotated[Contenedor, Depends(contenedor)]
