"""Lectura de la configuración desde variables de entorno.

Si falta una variable obligatoria o un valor está mal escrito, el servicio no arranca y el
mensaje dice cuál es. Así el error aparece al levantar el contenedor y no en la primera petición.
"""

from __future__ import annotations

import os

_VERDADERO = {"1", "true", "si", "sí", "yes", "on"}
_FALSO = {"0", "false", "no", "off"}


class ErrorDeConfiguracion(RuntimeError):
    """Configuración ausente o inválida. Impide que el servicio arranque."""


def obligatoria(nombre: str) -> str:
    valor = os.environ.get(nombre, "").strip()
    if not valor:
        raise ErrorDeConfiguracion(f"Falta la variable de entorno obligatoria {nombre}")
    return valor


def opcional(nombre: str) -> str | None:
    valor = os.environ.get(nombre, "").strip()
    return valor or None


def entero(nombre: str, por_defecto: int, *, minimo: int = 0) -> int:
    texto = opcional(nombre)
    if texto is None:
        return por_defecto
    try:
        valor = int(texto)
    except ValueError:
        raise ErrorDeConfiguracion(f"{nombre} debe ser un número entero: {texto!r}") from None
    if valor < minimo:
        raise ErrorDeConfiguracion(f"{nombre} debe ser mayor o igual a {minimo}: {valor}")
    return valor


def booleano(nombre: str, por_defecto: bool) -> bool:
    texto = opcional(nombre)
    if texto is None:
        return por_defecto
    if texto.lower() in _VERDADERO:
        return True
    if texto.lower() in _FALSO:
        return False
    raise ErrorDeConfiguracion(f"{nombre} debe ser true o false: {texto!r}")


def lista(nombre: str) -> tuple[str, ...]:
    """Lista separada por comas. Ignora espacios y elementos vacíos."""
    texto = opcional(nombre)
    if texto is None:
        return ()
    return tuple(parte.strip() for parte in texto.split(",") if parte.strip())
