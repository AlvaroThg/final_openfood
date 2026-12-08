"""Cliente JWKS: descarga y guarda en caché las claves públicas de auth_service.

Política de caché:
- claves frescas (menos de `vigencia_s`): se usan sin consultar a auth_service;
- `kid` desconocido o caché vencida: se vuelve a pedir el JWKS (así se soporta la rotación de
  claves), como máximo una vez cada `intervalo_minimo_s` para no saturar a auth_service;
- auth_service caído: se siguen usando las claves guardadas mientras no superen `maximo_viejas_s`.
  Pasado ese límite, o si nunca se obtuvieron, se lanza AutenticacionNoDisponibleError (→ 503).
  Nunca se acepta un token sin verificar su firma.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from collections.abc import Callable
from typing import Any

import jwt

from comun.tokens import ALGORITMO, TokenInvalidoError

logger = logging.getLogger(__name__)


class AutenticacionNoDisponibleError(Exception):
    """No hay claves para verificar: auth_service no responde y la caché venció."""


def _descargar(url: str, espera_s: float) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=espera_s) as respuesta:  # noqa: S310 (URL validada)
        documento: dict[str, Any] = json.loads(respuesta.read())
        return documento


def leer_jwks(documento: dict[str, Any]) -> dict[str, Any]:
    """{kid: clave pública}. Solo claves RSA de firma RS256; el resto se ignora."""
    claves: dict[str, Any] = {}
    for jwk in documento.get("keys", []):
        if jwk.get("kty") != "RSA" or jwk.get("alg", ALGORITMO) != ALGORITMO:
            continue
        if jwk.get("use", "sig") != "sig" or not jwk.get("kid"):
            continue
        claves[jwk["kid"]] = jwt.PyJWK(jwk).key
    return claves


class ClienteJwks:
    def __init__(
        self,
        url: str,
        *,
        vigencia_s: float = 300,
        maximo_viejas_s: float = 3600,
        intervalo_minimo_s: float = 10,
        espera_s: float = 3,
        descargar: Callable[[str, float], dict[str, Any]] = _descargar,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        if not url.startswith(("http://", "https://")):
            raise ValueError("La URL del JWKS debe empezar con http:// o https://")
        self._url = url
        self._vigencia_s = vigencia_s
        self._maximo_viejas_s = maximo_viejas_s
        self._intervalo_minimo_s = intervalo_minimo_s
        self._espera_s = espera_s
        self._descargar = descargar
        self._reloj = reloj
        self._claves: dict[str, Any] | None = None
        self._descargadas_en = float("-inf")
        self._ultimo_intento = float("-inf")
        self._candado = threading.Lock()

    def buscar_clave(self, kid: str | None) -> Any:
        """Clave pública para `kid`. Se pasa como `buscar_clave` a comun.tokens."""
        with self._candado:
            ahora = self._reloj()
            vencida = ahora - self._descargadas_en >= self._vigencia_s
            desconocida = self._claves is None or kid not in self._claves
            if (
                vencida or desconocida
            ) and ahora - self._ultimo_intento >= self._intervalo_minimo_s:
                self._actualizar(ahora)
            if self._claves is None or ahora - self._descargadas_en > self._maximo_viejas_s:
                raise AutenticacionNoDisponibleError("No se pudo obtener el JWKS de auth_service")
            clave = self._claves.get(kid or "")
        if clave is None:
            raise TokenInvalidoError("kid desconocido")
        return clave

    def _actualizar(self, ahora: float) -> None:
        self._ultimo_intento = ahora
        try:
            claves = leer_jwks(self._descargar(self._url, self._espera_s))
        except Exception as exc:  # red, JSON o claves mal formadas: se registra y se sigue
            logger.warning("jwks_no_disponible", extra={"tipo_error": type(exc).__name__})
            return
        self._claves = claves
        self._descargadas_en = ahora
