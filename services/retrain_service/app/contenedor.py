"""Raíz de composición de la API de retrain_service."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from comun.base_datos import crear_pool, transaccion
from comun.configuracion import ErrorDeConfiguracion
from comun.jwks import ClienteJwks
from comun.tokens import BuscadorDeClave

from .casos_de_uso.cargas import ServicioDeCargas
from .casos_de_uso.entrenamientos import ServicioDeEntrenamientos
from .configuracion import Configuracion
from .interfaces.repositorios import RepositorioDeCargas, RepositorioDeEntrenamientos
from .repositorios.cargas import RepositorioDeCargasPostgres
from .repositorios.entrenamientos import RepositorioDeEntrenamientosPostgres


def _nada() -> None:
    return None


@dataclass
class Contenedor:
    config: Configuracion
    cargas: ServicioDeCargas
    entrenamientos: ServicioDeEntrenamientos
    buscar_clave: BuscadorDeClave
    comprobar_base: Callable[[], None]
    al_arrancar: Callable[[], None] = _nada
    al_detener: Callable[[], None] = _nada

    @classmethod
    def crear(
        cls,
        config: Configuracion,
        *,
        cargas: RepositorioDeCargas,
        entrenamientos: RepositorioDeEntrenamientos,
        buscar_clave: BuscadorDeClave,
        comprobar_base: Callable[[], None],
        al_arrancar: Callable[[], None] = _nada,
        al_detener: Callable[[], None] = _nada,
    ) -> Contenedor:
        return cls(
            config=config,
            cargas=ServicioDeCargas(cargas=cargas),
            entrenamientos=ServicioDeEntrenamientos(entrenamientos=entrenamientos),
            buscar_clave=buscar_clave,
            comprobar_base=comprobar_base,
            al_arrancar=al_arrancar,
            al_detener=al_detener,
        )


def armar_contenedor(config: Configuracion) -> Contenedor:
    if config.url_jwks is None:
        raise ErrorDeConfiguracion("La API de retrain_service necesita URL_JWKS")
    pool = crear_pool(config.url_base_datos, nombre="retrain_api")
    jwks = ClienteJwks(config.url_jwks)

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    def al_arrancar() -> None:
        pool.open(wait=True, timeout=30)

    return Contenedor.crear(
        config,
        cargas=RepositorioDeCargasPostgres(pool),
        entrenamientos=RepositorioDeEntrenamientosPostgres(pool),
        buscar_clave=jwks.buscar_clave,
        comprobar_base=comprobar_base,
        al_arrancar=al_arrancar,
        al_detener=pool.close,
    )
