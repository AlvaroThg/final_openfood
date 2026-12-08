"""Configuración de retrain_service (la API y el trabajador comparten la misma).

URL_BASE_DATOS           obligatoria. postgresql://app_entrenamiento:<clave>@postgres/nutriscore
URL_JWKS                 obligatoria para la API (verifica el token del admin)
TAMANO_MAXIMO_CSV_MB     (64)
URL_AUTENTICACION        (http://auth_service:8000) ─┐ solo el trabajador: pedir un token
URL_IA                   (http://ia_backend:8000)    │ de servicio y solicitar la
CLIENTE_ID               (retrain_service)           │ activación de un modelo aprobado
CLIENTE_SECRETO                                     ─┘
REVISAR_COLA_CADA_S (5) · LATIDO_CADA_S (15) · ABANDONADO_TRAS_S (900) · NIVEL_LOG (INFO)
PREFIJO_PUBLICO          ruta con que el navegador ve el servicio (/api/entrenamiento)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from comun import configuracion as entorno


@dataclass(frozen=True)
class Configuracion:
    url_base_datos: str = field(repr=False)
    url_jwks: str | None = None
    tamano_maximo_csv_mb: int = 64
    url_autenticacion: str = "http://auth_service:8000"
    url_ia: str = "http://ia_backend:8000"
    cliente_id: str = "retrain_service"
    cliente_secreto: str | None = field(default=None, repr=False)
    revisar_cola_cada_s: int = 5
    latido_cada_s: int = 15
    abandonado_tras_s: int = 900
    nivel_log: str = "INFO"
    # Prefijo con que el navegador ve este servicio a través del proxy del frontend.
    prefijo_publico: str = ""

    @classmethod
    def desde_entorno(cls) -> Configuracion:
        return cls(
            url_base_datos=entorno.obligatoria("URL_BASE_DATOS"),
            url_jwks=entorno.opcional("URL_JWKS"),
            tamano_maximo_csv_mb=entorno.entero("TAMANO_MAXIMO_CSV_MB", 64, minimo=1),
            url_autenticacion=entorno.opcional("URL_AUTENTICACION") or "http://auth_service:8000",
            url_ia=entorno.opcional("URL_IA") or "http://ia_backend:8000",
            cliente_id=entorno.opcional("CLIENTE_ID") or "retrain_service",
            cliente_secreto=entorno.opcional("CLIENTE_SECRETO"),
            revisar_cola_cada_s=entorno.entero("REVISAR_COLA_CADA_S", 5, minimo=1),
            latido_cada_s=entorno.entero("LATIDO_CADA_S", 15, minimo=1),
            abandonado_tras_s=entorno.entero("ABANDONADO_TRAS_S", 900, minimo=60),
            nivel_log=entorno.opcional("NIVEL_LOG") or "INFO",
            prefijo_publico=(entorno.opcional("PREFIJO_PUBLICO") or "").rstrip("/"),
        )
