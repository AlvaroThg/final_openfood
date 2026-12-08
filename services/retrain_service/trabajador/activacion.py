"""Pedirle a ia_backend que active un modelo aprobado, con un token de servicio.

    token = POST {URL_AUTENTICACION}/auth/token-servicio   (credenciales de retrain_service)
    POST {URL_IA}/interno/modelos/{id}/activar             Authorization: Bearer <token>

- Espera máxima de 60 s por intento (cargar y verificar el modelo lleva unos segundos) y como
  máximo 3 intentos, esperando 2 y 4 s entre ellos.
- Solo se reintenta lo transitorio (red caída, 5xx, 429). Un 4xx es definitivo: reintentar no
  lo arregla (por ejemplo, el modelo no pasó la verificación).
- La activación es idempotente en ia_backend, así que reintentar es seguro.
- Si todo falla, el modelo queda 'aprobado' y un admin puede activarlo desde la interfaz.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from comun.registros import solicitud_actual

from ..app.interfaces.servicios import ClienteDeActivacion

logger = logging.getLogger(__name__)


class ClienteDeActivacionHttp(ClienteDeActivacion):
    def __init__(
        self,
        *,
        url_autenticacion: str,
        url_ia: str,
        cliente_id: str,
        cliente_secreto: str,
        espera_s: float = 60,
        intentos: int = 3,
        pausa_s: float = 2,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        for url in (url_autenticacion, url_ia):
            if not url.startswith(("http://", "https://")):
                raise ValueError("Las URL internas deben empezar con http:// o https://")
        self._url_autenticacion = url_autenticacion.rstrip("/")
        self._url_ia = url_ia.rstrip("/")
        self._cliente_id = cliente_id
        self._cliente_secreto = cliente_secreto
        self._espera_s = espera_s
        self._intentos = intentos
        self._pausa_s = pausa_s
        self._dormir = dormir

    def solicitar(self, modelo_id: int) -> bool:
        for intento in range(1, self._intentos + 1):
            try:
                token = self._token_de_servicio()
                estado, cuerpo = self._post(
                    f"{self._url_ia}/interno/modelos/{modelo_id}/activar", None, token
                )
            except OSError as exc:  # red caída, tiempo agotado, DNS
                estado, cuerpo = 0, {"error": type(exc).__name__}
            if estado == 200:
                logger.info("activacion_confirmada", extra={"modelo_id": modelo_id})
                return True
            transitorio = estado == 0 or estado == 429 or estado >= 500
            logger.warning(
                "activacion_fallida",
                extra={
                    "modelo_id": modelo_id,
                    "intento": intento,
                    "estado_http": estado,
                    "respuesta": cuerpo,
                },
            )
            if not transitorio or intento == self._intentos:
                return False
            self._dormir(self._pausa_s * intento)
        return False

    def _token_de_servicio(self) -> str:
        estado, cuerpo = self._post(
            f"{self._url_autenticacion}/auth/token-servicio",
            {"cliente_id": self._cliente_id, "secreto": self._cliente_secreto},
            None,
        )
        if estado != 200:
            raise OSError(f"No se obtuvo el token de servicio (HTTP {estado})")
        token: str = cuerpo["token_acceso"]
        return token

    def _post(
        self, url: str, datos: dict[str, Any] | None, token: str | None
    ) -> tuple[int, dict[str, Any]]:
        cabeceras = {"Content-Type": "application/json"}
        if token:
            cabeceras["Authorization"] = f"Bearer {token}"
        solicitud = solicitud_actual.get()
        if solicitud:
            cabeceras["X-Request-ID"] = solicitud  # para seguir la operación entre servicios
        cuerpo = json.dumps(datos).encode() if datos is not None else b""
        pedido = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method="POST")  # noqa: S310
        try:
            with urllib.request.urlopen(pedido, timeout=self._espera_s) as respuesta:  # noqa: S310
                return respuesta.status, json.loads(respuesta.read() or b"{}")
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read() or b"{}")
            except ValueError:
                return exc.code, {}
