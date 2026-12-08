"""Raíz de composición: arma las piezas concretas a partir de la configuración.

Es el único archivo que conoce a la vez casos_de_uso/, repositorios/ y adaptadores/. Las pruebas
arman un Contenedor con piezas en memoria (Contenedor.crear) y reutilizan todo lo demás.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from comun.base_datos import crear_pool, transaccion
from comun.limite_peticiones import LimitadorDeVentana

from .adaptadores.contrasenas_argon2 import CifradorArgon2
from .adaptadores.firmador_jwt import FirmadorRs256
from .casos_de_uso.cuentas import ServicioDeCuentas
from .configuracion import Configuracion
from .interfaces.servicios import CifradorDeContrasenas, EmisorDeTokens
from .repositorios.postgres import UnidadDeTrabajoPostgres

logger = logging.getLogger(__name__)


def _nada() -> None:
    return None


@dataclass
class Contenedor:
    config: Configuracion
    cuentas: ServicioDeCuentas
    emisor: EmisorDeTokens
    comprobar_base: Callable[[], None]
    inicios_por_email: LimitadorDeVentana
    inicios_por_ip: LimitadorDeVentana
    registros_por_ip: LimitadorDeVentana
    al_arrancar: Callable[[], None] = _nada
    al_detener: Callable[[], None] = _nada

    @classmethod
    def crear(
        cls,
        config: Configuracion,
        *,
        cuentas: ServicioDeCuentas,
        emisor: EmisorDeTokens,
        comprobar_base: Callable[[], None],
        al_arrancar: Callable[[], None] = _nada,
        al_detener: Callable[[], None] = _nada,
    ) -> Contenedor:
        return cls(
            config=config,
            cuentas=cuentas,
            emisor=emisor,
            comprobar_base=comprobar_base,
            inicios_por_email=LimitadorDeVentana(config.inicios_por_email_por_minuto, 60),
            inicios_por_ip=LimitadorDeVentana(config.inicios_por_ip_por_minuto, 60),
            registros_por_ip=LimitadorDeVentana(config.registros_por_ip_por_hora, 3600),
            al_arrancar=al_arrancar,
            al_detener=al_detener,
        )


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def armar_contenedor(
    config: Configuracion, *, cifrador: CifradorDeContrasenas | None = None
) -> Contenedor:
    """Arma el servicio real: pool de Postgres (sin abrir), firmador RS256 y argon2id."""
    pool = crear_pool(config.url_base_datos, nombre="auth_service")
    emisor = FirmadorRs256(
        config.clave_privada_pem,
        duracion_acceso_s=config.duracion_acceso_s,
        duracion_servicio_s=config.duracion_servicio_s,
    )
    cuentas = ServicioDeCuentas(
        abrir_transaccion=lambda: UnidadDeTrabajoPostgres(pool),
        cifrador=cifrador or CifradorArgon2(),
        emisor=emisor,
        reloj=ahora_utc,
        duracion_sesion=timedelta(seconds=config.duracion_sesion_s),
        clientes_de_servicio=config.clientes_de_servicio,
    )

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    def al_arrancar() -> None:
        # Si Postgres no responde en 30 s, el arranque falla y Docker reinicia el contenedor.
        pool.open(wait=True, timeout=30)
        if config.admin_email and config.admin_nombre and config.admin_contrasena:
            creado = cuentas.asegurar_admin_inicial(
                config.admin_email, config.admin_nombre, config.admin_contrasena
            )
            # "created" es un atributo reservado de LogRecord: no usar ese nombre en extra.
            logger.info("admin_inicial_revisado", extra={"admin_creado": creado})
        else:
            logger.info("admin_inicial_no_configurado")

    return Contenedor.crear(
        config,
        cuentas=cuentas,
        emisor=emisor,
        comprobar_base=comprobar_base,
        al_arrancar=al_arrancar,
        al_detener=pool.close,
    )
