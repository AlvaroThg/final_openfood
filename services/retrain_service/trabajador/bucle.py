"""El proceso del trabajador.

    python -m retrain_service.trabajador.bucle

mientras no se pida detenerse:
    marcar como fallidos los pedidos 'entrenando' sin latido reciente (trabajador caído)
    tomar el siguiente pedido en cola; si no hay, esperar REVISAR_COLA_CADA_S
    ejecutarlo mientras un hilo aparte marca el latido cada LATIDO_CADA_S

Ante SIGTERM termina el pedido en curso si alcanza el tiempo; si Docker lo corta antes, el
pedido queda marcado como fallido al volver a arrancar. El archivo /tmp/trabajador.vivo lo
revisa el HEALTHCHECK de Docker.
"""

from __future__ import annotations

import contextlib
import logging
import signal
import threading
from pathlib import Path
from types import FrameType

from comun.base_datos import crear_pool
from comun.configuracion import ErrorDeConfiguracion
from comun.registros import configurar_registros, solicitud_actual
from entrenamiento_nutriscore import (
    ConfiguracionInvalidaError,
    DatosInsuficientesError,
    ModeloNoConfiableError,
)

from ..app.configuracion import Configuracion
from ..app.dominio.entrenamientos import Entrenamiento
from ..app.interfaces.repositorios import RepositorioDeEntrenamientos
from ..app.repositorios.entrenamientos import RepositorioDeEntrenamientosPostgres
from ..app.repositorios.modelos import RepositorioDeModelosPostgres
from .activacion import ClienteDeActivacionHttp
from .entrenador import Entrenador

logger = logging.getLogger(__name__)
ARCHIVO_VIVO = Path("/tmp/trabajador.vivo")  # noqa: S108 (marca de vida, sin datos)

# Errores esperables y su explicación para la interfaz. Cualquier otro error se informa como
# "error inesperado" y el detalle queda en el log.
ERRORES_CONOCIDOS = (DatosInsuficientesError, ConfiguracionInvalidaError, ModeloNoConfiableError)


def marcar_vivo() -> None:
    # Fuera del contenedor puede no haber /tmp escribible: no es un error del entrenamiento.
    with contextlib.suppress(OSError):
        ARCHIVO_VIVO.touch()


class Latido:
    """Hilo que marca el latido del pedido mientras dura el entrenamiento."""

    def __init__(
        self, entrenamientos: RepositorioDeEntrenamientos, entrenamiento_id: int, cada_s: float
    ) -> None:
        self._entrenamientos = entrenamientos
        self._id = entrenamiento_id
        self._cada_s = cada_s
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._latir, name="latido", daemon=True)

    def __enter__(self) -> Latido:
        self._hilo.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._parar.set()
        self._hilo.join(timeout=5)

    def _latir(self) -> None:
        while not self._parar.wait(self._cada_s):
            try:
                self._entrenamientos.latido(self._id)
                marcar_vivo()
            except Exception:
                logger.exception("latido_fallido", extra={"entrenamiento_id": self._id})


def una_vuelta(
    entrenador: Entrenador, entrenamientos: RepositorioDeEntrenamientos, config: Configuracion
) -> bool:
    """Una vuelta del bucle. Devuelve True si ejecutó un pedido."""
    marcar_vivo()
    abandonados = entrenamientos.fallar_abandonados(config.abandonado_tras_s)
    if abandonados:
        logger.warning("pedidos_abandonados", extra={"cantidad": abandonados})
    pedido = entrenamientos.tomar_siguiente()
    if pedido is None:
        return False
    marca = solicitud_actual.set(f"entrenamiento-{pedido.id}")
    try:
        ejecutar(entrenador, entrenamientos, pedido, config)
    finally:
        solicitud_actual.reset(marca)
    return True


def ejecutar(
    entrenador: Entrenador,
    entrenamientos: RepositorioDeEntrenamientos,
    pedido: Entrenamiento,
    config: Configuracion,
) -> None:
    logger.info("entrenamiento_iniciado", extra={"entrenamiento_id": pedido.id})
    try:
        with Latido(entrenamientos, pedido.id, config.latido_cada_s):
            resultado = entrenador.ejecutar(pedido)
    except ERRORES_CONOCIDOS as exc:
        logger.warning("entrenamiento_fallido", extra={"entrenamiento_id": pedido.id})
        entrenamientos.fallar(pedido.id, str(exc))
        return
    except Exception:
        logger.exception("entrenamiento_error_inesperado", extra={"entrenamiento_id": pedido.id})
        entrenamientos.fallar(pedido.id, "Error inesperado durante el entrenamiento (ver logs).")
        return
    logger.info(
        "entrenamiento_terminado",
        extra={
            "entrenamiento_id": pedido.id,
            "modelo_id": resultado.modelo_id,
            "aprobado": resultado.aprobado,
            "activacion": str(resultado.activacion),
        },
    )


def main() -> None:
    config = Configuracion.desde_entorno()
    configurar_registros("retrain_trabajador", config.nivel_log)
    if not config.cliente_secreto:
        raise ErrorDeConfiguracion(
            "Falta CLIENTE_SECRETO: el trabajador lo usa para pedir la activación"
        )

    pool = crear_pool(config.url_base_datos, nombre="retrain_trabajador", maximo=3)
    pool.open(wait=True, timeout=30)
    entrenamientos = RepositorioDeEntrenamientosPostgres(pool)
    entrenador = Entrenador(
        entrenamientos=entrenamientos,
        modelos=RepositorioDeModelosPostgres(pool),
        activador=ClienteDeActivacionHttp(
            url_autenticacion=config.url_autenticacion,
            url_ia=config.url_ia,
            cliente_id=config.cliente_id,
            cliente_secreto=config.cliente_secreto,
        ),
    )

    detener = threading.Event()

    def pedir_detencion(senal: int, _: FrameType | None) -> None:
        logger.info("trabajador_deteniendose", extra={"senal": senal})
        detener.set()

    signal.signal(signal.SIGTERM, pedir_detencion)
    signal.signal(signal.SIGINT, pedir_detencion)

    logger.info("trabajador_iniciado")
    try:
        while not detener.is_set():
            if not una_vuelta(entrenador, entrenamientos, config):
                detener.wait(config.revisar_cola_cada_s)
    finally:
        pool.close()


if __name__ == "__main__":
    main()
