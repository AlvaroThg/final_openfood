"""Logs estructurados: una línea JSON por evento, con el id de la solicitud en curso.

Uso:
    configurar_registros("auth_service", "INFO")
    logger.info("sesion_iniciada", extra={"usuario_id": str(usuario.id)})

Los campos de `extra` se agregan al JSON. Defensa adicional: un campo cuyo nombre parezca un
secreto (contrasena, token, secreto, authorization, cookie, privada) se reemplaza por
"[oculto]". La regla principal sigue siendo no pasarlos nunca.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# Id de la solicitud HTTP (o del trabajo del worker) que se está atendiendo.
solicitud_actual: ContextVar[str | None] = ContextVar("solicitud_actual", default=None)

_PARECE_SECRETO = re.compile(
    r"contras|pass|token|secret|authorization|cookie|privad|private", re.IGNORECASE
)
_ATRIBUTOS_ESTANDAR = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "taskName",
}


class FormatoJson(logging.Formatter):
    def __init__(self, servicio: str) -> None:
        super().__init__()
        self._servicio = servicio

    def format(self, record: logging.LogRecord) -> str:
        evento: dict[str, object] = {
            "hora": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "servicio": self._servicio,
            "origen": record.name,
            "evento": record.getMessage(),
        }
        solicitud = solicitud_actual.get()
        if solicitud is not None:
            evento["solicitud_id"] = solicitud
        for clave, valor in vars(record).items():
            if clave in _ATRIBUTOS_ESTANDAR or clave.startswith("_"):
                continue
            evento[clave] = "[oculto]" if _PARECE_SECRETO.search(clave) else valor
        if record.exc_info:
            evento["excepcion"] = self.formatException(record.exc_info)
        return json.dumps(evento, ensure_ascii=False, default=str)


def configurar_registros(servicio: str, nivel: str = "INFO") -> None:
    """Deja un único handler que escribe JSON en stdout (Docker recoge stdout)."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatoJson(servicio))
    raiz = logging.getLogger()
    raiz.handlers[:] = [handler]
    raiz.setLevel(nivel.upper())
