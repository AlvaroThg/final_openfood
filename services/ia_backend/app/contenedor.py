"""Raíz de composición de ia_backend: arma las piezas concretas a partir de la configuración."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from comun.base_datos import crear_pool, transaccion
from comun.jwks import ClienteJwks
from comun.limite_peticiones import LimitadorDeVentana
from comun.tokens import BuscadorDeClave

from .casos_de_uso.modelo_activo import GestorDelModeloActivo
from .casos_de_uso.predicciones import ServicioDePredicciones
from .configuracion import Configuracion
from .interfaces.repositorios import RepositorioDeModelos, RepositorioDePredicciones
from .repositorios.postgres import RepositorioDeModelosPostgres, RepositorioDePrediccionesPostgres


def _nada() -> None:
    return None


def ahora_utc() -> datetime:
    return datetime.now(UTC)


@dataclass
class Contenedor:
    config: Configuracion
    gestor: GestorDelModeloActivo
    predicciones: ServicioDePredicciones
    modelos: RepositorioDeModelos
    buscar_clave: BuscadorDeClave
    comprobar_base: Callable[[], None]
    limite_predicciones: LimitadorDeVentana
    al_arrancar: Callable[[], None] = _nada
    al_detener: Callable[[], None] = _nada

    @classmethod
    def crear(
        cls,
        config: Configuracion,
        *,
        modelos: RepositorioDeModelos,
        predicciones: RepositorioDePredicciones,
        buscar_clave: BuscadorDeClave,
        comprobar_base: Callable[[], None],
        al_detener: Callable[[], None] = _nada,
    ) -> Contenedor:
        gestor = GestorDelModeloActivo(modelos=modelos, reloj=ahora_utc)

        def cargar_modelo_activo() -> None:
            gestor.cargar_activo()

        return cls(
            config=config,
            gestor=gestor,
            predicciones=ServicioDePredicciones(gestor=gestor, predicciones=predicciones),
            modelos=modelos,
            buscar_clave=buscar_clave,
            comprobar_base=comprobar_base,
            limite_predicciones=LimitadorDeVentana(config.predicciones_por_minuto, 60),
            al_arrancar=cargar_modelo_activo,
            al_detener=al_detener,
        )


def armar_contenedor(config: Configuracion) -> Contenedor:
    pool = crear_pool(config.url_base_datos, nombre="ia_backend")
    jwks = ClienteJwks(config.url_jwks)

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    contenedor = Contenedor.crear(
        config,
        modelos=RepositorioDeModelosPostgres(pool),
        predicciones=RepositorioDePrediccionesPostgres(pool),
        buscar_clave=jwks.buscar_clave,
        comprobar_base=comprobar_base,
        al_detener=pool.close,
    )

    def al_arrancar() -> None:
        pool.open(wait=True, timeout=30)
        contenedor.gestor.cargar_activo()

    contenedor.al_arrancar = al_arrancar
    return contenedor
