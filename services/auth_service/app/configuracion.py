"""Configuración de auth_service, leída del entorno una sola vez al arrancar.

Variables:
    URL_BASE_DATOS           obligatoria. postgresql://app_autenticacion:<clave>@postgres/nutriscore
    RUTA_CLAVE_JWT           obligatoria. PEM RSA de 2048 bits o más (lo crea generar_clave)
    CLIENTES_DE_SERVICIO     "cliente:sha256hex[,otro:sha256hex]"; sha256 del secreto del cliente
    ADMIN_EMAIL / ADMIN_NOMBRE / ADMIN_CONTRASENA   cuenta del docente (las tres o ninguna)
    DURACION_ACCESO_S (900) · DURACION_SESION_S (604800) · DURACION_SERVICIO_S (300)
    COOKIE_SEGURA (true)     false solo si el navegador rechaza cookies Secure en http://localhost
    ORIGENES_CORS            separados por comas; vacío = sin CORS (el frontend hace de proxy)
    PROXIES_DE_CONFIANZA (0) cuántos proxies hay delante (para leer la IP de X-Forwarded-For)
    NIVEL_LOG (INFO)
    PREFIJO_PUBLICO          ruta con que el navegador ve el servicio (/api/autenticacion)
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from comun import configuracion as entorno
from comun.configuracion import ErrorDeConfiguracion

_CLIENTE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Configuracion:
    url_base_datos: str = field(repr=False)
    clave_privada_pem: bytes = field(repr=False)
    clientes_de_servicio: Mapping[str, str] = field(default_factory=dict, repr=False)
    admin_email: str | None = None
    admin_nombre: str | None = None
    admin_contrasena: str | None = field(default=None, repr=False)
    duracion_acceso_s: int = 900
    duracion_sesion_s: int = 7 * 24 * 3600
    duracion_servicio_s: int = 300
    cookie_segura: bool = True
    origenes_cors: tuple[str, ...] = ()
    proxies_de_confianza: int = 0
    nivel_log: str = "INFO"
    # Prefijo con que el navegador ve este servicio a través del proxy del frontend.
    prefijo_publico: str = ""
    # Límites de peticiones (docs/seguridad.md): inicio de sesión por email y por IP;
    # registro por IP.
    inicios_por_email_por_minuto: int = 5
    inicios_por_ip_por_minuto: int = 20
    registros_por_ip_por_hora: int = 10

    @classmethod
    def desde_entorno(cls) -> Configuracion:
        ruta_clave = Path(entorno.obligatoria("RUTA_CLAVE_JWT"))
        try:
            clave_privada_pem = ruta_clave.read_bytes()
        except OSError as exc:
            raise ErrorDeConfiguracion(f"No se pudo leer RUTA_CLAVE_JWT ({ruta_clave})") from exc

        admin = (
            entorno.opcional("ADMIN_EMAIL"),
            entorno.opcional("ADMIN_NOMBRE"),
            entorno.opcional("ADMIN_CONTRASENA"),
        )
        if any(admin) and not all(admin):
            raise ErrorDeConfiguracion(
                "ADMIN_EMAIL, ADMIN_NOMBRE y ADMIN_CONTRASENA van juntas: define las tres o ninguna"
            )

        return cls(
            url_base_datos=entorno.obligatoria("URL_BASE_DATOS"),
            clave_privada_pem=clave_privada_pem,
            clientes_de_servicio=leer_clientes(entorno.opcional("CLIENTES_DE_SERVICIO") or ""),
            admin_email=admin[0],
            admin_nombre=admin[1],
            admin_contrasena=admin[2],
            duracion_acceso_s=entorno.entero("DURACION_ACCESO_S", 900, minimo=60),
            duracion_sesion_s=entorno.entero("DURACION_SESION_S", 7 * 24 * 3600, minimo=300),
            duracion_servicio_s=entorno.entero("DURACION_SERVICIO_S", 300, minimo=30),
            cookie_segura=entorno.booleano("COOKIE_SEGURA", True),
            origenes_cors=entorno.lista("ORIGENES_CORS"),
            proxies_de_confianza=entorno.entero("PROXIES_DE_CONFIANZA", 0),
            nivel_log=entorno.opcional("NIVEL_LOG") or "INFO",
            prefijo_publico=(entorno.opcional("PREFIJO_PUBLICO") or "").rstrip("/"),
        )


def leer_clientes(texto: str) -> dict[str, str]:
    """'retrain_service:<sha256 hex>,otro:<hex>' → {cliente: sha256}. Formato estricto."""
    clientes: dict[str, str] = {}
    for parte in (p.strip() for p in texto.split(",")):
        if not parte:
            continue
        cliente, separador, resumen = parte.partition(":")
        if not separador or not _CLIENTE.fullmatch(cliente) or not _SHA256.fullmatch(resumen):
            raise ErrorDeConfiguracion(
                "CLIENTES_DE_SERVICIO debe tener el formato cliente:sha256hex (sha256 del secreto)"
            )
        if cliente in clientes:
            raise ErrorDeConfiguracion(f"CLIENTES_DE_SERVICIO repite el cliente {cliente}")
        clientes[cliente] = resumen
    return clientes
