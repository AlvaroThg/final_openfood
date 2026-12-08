"""Configuración de ia_backend, leída del entorno al arrancar.

URL_BASE_DATOS            obligatoria. postgresql://app_ia:<clave>@postgres/nutriscore
URL_JWKS                  obligatoria. http://auth_service:8000/.well-known/jwks.json
CLIENTES_INTERNOS         (retrain_service) servicios que pueden pedir una activación
PREDICCIONES_POR_MINUTO   (60) por persona
ORIGENES_CORS             vacío = sin CORS (el frontend hace de proxy)
NIVEL_LOG                 (INFO)
PREFIJO_PUBLICO           ruta con que el navegador ve el servicio (/api/ia)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from comun import configuracion as entorno


@dataclass(frozen=True)
class Configuracion:
    url_base_datos: str = field(repr=False)
    url_jwks: str
    clientes_internos: frozenset[str] = frozenset({"retrain_service"})
    predicciones_por_minuto: int = 60
    origenes_cors: tuple[str, ...] = ()
    nivel_log: str = "INFO"
    # Prefijo con que el navegador ve este servicio a través del proxy del frontend.
    prefijo_publico: str = ""

    @classmethod
    def desde_entorno(cls) -> Configuracion:
        return cls(
            url_base_datos=entorno.obligatoria("URL_BASE_DATOS"),
            url_jwks=entorno.obligatoria("URL_JWKS"),
            clientes_internos=frozenset(entorno.lista("CLIENTES_INTERNOS") or ("retrain_service",)),
            predicciones_por_minuto=entorno.entero("PREDICCIONES_POR_MINUTO", 60, minimo=1),
            origenes_cors=entorno.lista("ORIGENES_CORS"),
            nivel_log=entorno.opcional("NIVEL_LOG") or "INFO",
            prefijo_publico=(entorno.opcional("PREFIJO_PUBLICO") or "").rstrip("/"),
        )
