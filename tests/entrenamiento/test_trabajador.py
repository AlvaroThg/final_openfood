"""El trabajador de entrenamiento contra PostgreSQL real.

Toma un pedido de la cola, lee de la base las filas con Nutri-Score real, entrena, evalúa con
la política de calidad, guarda el modelo en la base y pide la activación solo si aprobó.
La activación se reemplaza por un doble que anota qué se pidió (ia_backend no está levantado).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from uuid import UUID

import pytest

from comun.base_datos import crear_pool
from comun.tokens import Rol
from services.retrain_service.app.configuracion import Configuracion
from services.retrain_service.app.dominio.entrenamientos import Activacion, Etapa
from services.retrain_service.app.interfaces.servicios import ClienteDeActivacion
from services.retrain_service.app.repositorios.entrenamientos import (
    RepositorioDeEntrenamientosPostgres,
)
from services.retrain_service.app.repositorios.modelos import RepositorioDeModelosPostgres
from services.retrain_service.trabajador.bucle import una_vuelta
from services.retrain_service.trabajador.entrenador import Entrenador
from tests.helpers import pg
from tests.helpers.datos import datos_sinteticos
from tests.helpers.servicios import api_de_entrenamiento, cabecera

pytestmark = [pytest.mark.integration, pytest.mark.slow]


@dataclass
class ActivadorDePrueba(ClienteDeActivacion):
    pedidos: list[int] = field(default_factory=list)

    def solicitar(self, modelo_id: int) -> bool:
        self.pedidos.append(modelo_id)
        return True


@dataclass
class Trabajador:
    entrenador: Entrenador
    entrenamientos: RepositorioDeEntrenamientosPostgres
    activador: ActivadorDePrueba
    config: Configuracion

    def una_vuelta(self) -> bool:
        return una_vuelta(self.entrenador, self.entrenamientos, self.config)


@pytest.fixture
def admin(base: str) -> UUID:
    return pg.crear_usuario(base, "docente@ejemplo.com", "admin")


@pytest.fixture
def trabajador(base: str) -> Iterator[Trabajador]:
    url = pg.url_de("app_entrenamiento", base)
    pool = crear_pool(url, nombre="prueba_trabajador")
    pool.open(wait=True, timeout=10)
    entrenamientos = RepositorioDeEntrenamientosPostgres(pool)
    activador = ActivadorDePrueba()
    entrenador = Entrenador(
        entrenamientos=entrenamientos,
        modelos=RepositorioDeModelosPostgres(pool),
        activador=activador,
    )
    try:
        yield Trabajador(
            entrenador, entrenamientos, activador, Configuracion(url, abandonado_tras_s=60)
        )
    finally:
        pool.close()


def _fila(base: str, consulta: str, *parametros: object) -> dict:
    with pg.conectar("lector", base) as conexion:
        fila = conexion.execute(consulta, parametros).fetchone()
    assert fila is not None
    return dict(fila)


def test_sin_pedidos_no_hace_nada(trabajador: Trabajador) -> None:
    assert trabajador.una_vuelta() is False


def test_entrena_con_los_datos_de_la_base_y_respeta_la_politica(
    base: str, admin: UUID, trabajador: Trabajador
) -> None:
    csv = datos_sinteticos(2000).to_csv(index=False).encode()
    with api_de_entrenamiento(base) as cliente:
        encabezado = cabecera(admin, Rol.ADMIN)
        carga = cliente.post(
            "/cargas",
            params={"nombre_archivo": "sinteticos.csv"},
            content=csv,
            headers={**encabezado, "Content-Type": "text/csv"},
        ).json()
        assert carga["filas_nuevas"] == 2000, carga
        pedido = cliente.post(
            "/entrenamientos",
            json={"algoritmo": "arbol_decision", "activar_si_aprueba": True},
            headers=encabezado,
        ).json()

    assert trabajador.una_vuelta() is True

    entrenamiento = _fila(base, "SELECT * FROM entrenamientos WHERE id = %s", pedido["id"])
    assert entrenamiento["estado"] == "terminado", entrenamiento["error"]
    modelo = _fila(base, "SELECT * FROM modelos WHERE entrenamiento_id = %s", pedido["id"])
    aprobado = modelo["decision_calidad"]["aprobado"]
    assert modelo["estado"] == ("aprobado" if aprobado else "rechazado")
    assert modelo["politica_calidad"] == "qp-2"
    assert (
        modelo["filas_entrenamiento"] + modelo["filas_validacion"] + modelo["filas_prueba"] == 2000
    )
    assert modelo["archivo_sha256"] and modelo["muestra_control"]
    # Solo se pide activar un modelo aprobado; uno rechazado nunca llega a ia_backend.
    assert trabajador.activador.pedidos == ([modelo["id"]] if aprobado else [])
    assert entrenamiento["activacion"] == ("activado" if aprobado else "omitida")


def test_un_pedido_sin_datos_suficientes_queda_fallido_con_el_motivo(
    base: str, admin: UUID, trabajador: Trabajador
) -> None:
    pedido = pg.crear_entrenamiento(base, admin)  # directo en la cola: la base está vacía
    assert trabajador.una_vuelta() is True
    entrenamiento = _fila(base, "SELECT estado, error FROM entrenamientos WHERE id = %s", pedido)
    assert entrenamiento["estado"] == "fallido"
    assert "al menos 500" in entrenamiento["error"]
    assert trabajador.activador.pedidos == []


def test_un_pedido_abandonado_se_marca_fallido(
    base: str, admin: UUID, trabajador: Trabajador
) -> None:
    pedido = pg.crear_entrenamiento(base, admin)
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        conexion.execute(
            "UPDATE entrenamientos SET estado = 'entrenando',"
            " iniciado_en = now() - interval '1 hour', latido_en = now() - interval '1 hour'"
            " WHERE id = %s",
            (pedido,),
        )
    trabajador.una_vuelta()
    entrenamiento = _fila(base, "SELECT estado, error FROM entrenamientos WHERE id = %s", pedido)
    assert entrenamiento["estado"] == "fallido"
    assert entrenamiento["error"]


def test_una_escritura_tardia_no_revive_un_pedido_abandonado(
    base: str, admin: UUID, trabajador: Trabajador
) -> None:
    pedido = pg.crear_entrenamiento(base, admin)
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        conexion.execute(
            "UPDATE entrenamientos SET estado = 'fallido', iniciado_en = now(),"
            " latido_en = now() - interval '1 hour', terminado_en = now() - interval '1 hour',"
            " error = 'abandonado' WHERE id = %s",
            (pedido,),
        )
    consulta = (
        "SELECT estado, error, activacion, etapa, latido_en, terminado_en"
        " FROM entrenamientos WHERE id = %s"
    )
    antes = _fila(base, consulta, pedido)

    repositorio = trabajador.entrenamientos
    repositorio.latido(pedido)
    repositorio.cambiar_etapa(pedido, Etapa.EVALUANDO)
    repositorio.fallar(pedido, "otro error")
    assert _fila(base, consulta, pedido) == antes  # ninguna de las tres cambió nada

    repositorio.terminar(pedido, Activacion.ACTIVADO)
    despues = _fila(base, consulta, pedido)
    # Sigue fallido, pero el pedido avisa que el trabajador terminó y con qué activación.
    assert {**despues, "error": None} == {**antes, "error": None}
    assert despues["error"].startswith("abandonado Después de eso el trabajador terminó igual")
    assert "activación: activado" in despues["error"]
