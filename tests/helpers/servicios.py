"""Arma las APIs de ia_backend y retrain_service contra la base de prueba.

En lugar de descargar el JWKS de auth_service, verifican con la clave del firmador de prueba:
el resto (rutas, casos de uso, repositorios, RLS) es el código real de producción.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient

from comun.base_datos import crear_pool, transaccion
from comun.tokens import Rol
from services.auth_service.app.adaptadores.firmador_jwt import FirmadorRs256
from services.auth_service.app.dominio.cuentas import Usuario
from tests.helpers import pg
from tests.helpers.claves import clave_privada_pem

FIRMADOR = FirmadorRs256(clave_privada_pem(), duracion_acceso_s=900, duracion_servicio_s=300)


def cabecera(usuario_id: uuid.UUID, rol: Rol) -> dict[str, str]:
    usuario = Usuario(usuario_id, "x@ejemplo.com", "X", "hash", rol, True)
    return {"Authorization": f"Bearer {FIRMADOR.token_de_acceso(usuario)}"}


@contextmanager
def api_de_entrenamiento(base: str) -> Iterator[TestClient]:
    from services.retrain_service.app.configuracion import Configuracion
    from services.retrain_service.app.contenedor import Contenedor
    from services.retrain_service.app.main import crear_aplicacion
    from services.retrain_service.app.repositorios.cargas import RepositorioDeCargasPostgres
    from services.retrain_service.app.repositorios.entrenamientos import (
        RepositorioDeEntrenamientosPostgres,
    )

    pool = crear_pool(pg.url_de("app_entrenamiento", base), nombre="prueba_entrenamiento")

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    contenedor = Contenedor.crear(
        Configuracion(url_base_datos=pg.url_de("app_entrenamiento", base)),
        cargas=RepositorioDeCargasPostgres(pool),
        entrenamientos=RepositorioDeEntrenamientosPostgres(pool),
        buscar_clave=FIRMADOR._buscar_clave,
        comprobar_base=comprobar_base,
        al_arrancar=lambda: pool.open(wait=True, timeout=10),
        al_detener=pool.close,
    )
    with TestClient(crear_aplicacion(contenedor)) as cliente:
        yield cliente


def modelo_real_aprobado(base: str, admin_id: uuid.UUID) -> int:
    """Entrena un árbol chico con datos sintéticos y lo guarda en la base como 'aprobado',
    con su archivo, hash, versiones de librerías y muestra de control (como el worker)."""
    import json

    from psycopg.types.json import Jsonb

    import entrenamiento_nutriscore as ml
    from tests.helpers.datos import datos_sinteticos

    datos = datos_sinteticos(1500)
    resultado = ml.entrenar_modelo(datos, "arbol_decision")
    archivo = ml.modelo_a_bytes(resultado.pipeline)
    muestra = ml.crear_muestra_control(resultado.pipeline, ml.dividir_datos(datos)["validacion"])
    # El algoritmo y los hiperparámetros guardados son los del modelo que de verdad se entrenó.
    algoritmo, hiperparametros = resultado.algoritmo, resultado.hiperparametros
    modelo_id = pg.crear_modelo(
        base,
        pg.crear_entrenamiento(base, admin_id, algoritmo, hiperparametros),
        algoritmo,
        hiperparametros,
    )
    with pg.conectar("app_entrenamiento", base) as conexion:
        pg.con_contexto(conexion, None, "servicio")
        conexion.execute("UPDATE modelos SET estado = 'evaluando' WHERE id = %s", (modelo_id,))
        conexion.execute(
            "UPDATE modelos SET archivo = %s, archivo_sha256 = %s, archivo_bytes = %s,"
            " metricas = %s, decision_calidad = %s, librerias = %s, muestra_control = %s,"
            " f1_macro = %s WHERE id = %s",
            (
                archivo,
                ml.huella_sha256(archivo),
                len(archivo),
                Jsonb(json.loads(json.dumps(resultado.metricas_validacion, default=float))),
                Jsonb({"aprobado": True}),
                Jsonb(ml.versiones_librerias()),
                Jsonb(muestra),
                resultado.metricas_validacion["f1_macro"],
                modelo_id,
            ),
        )
        conexion.execute("UPDATE modelos SET estado = 'aprobado' WHERE id = %s", (modelo_id,))
    return modelo_id


@contextmanager
def api_de_ia(base: str) -> Iterator[TestClient]:
    from services.ia_backend.app.configuracion import Configuracion
    from services.ia_backend.app.contenedor import Contenedor
    from services.ia_backend.app.main import crear_aplicacion
    from services.ia_backend.app.repositorios.postgres import (
        RepositorioDeModelosPostgres,
        RepositorioDePrediccionesPostgres,
    )

    pool = crear_pool(pg.url_de("app_ia", base), nombre="prueba_ia")
    pool.open(wait=True, timeout=10)

    def comprobar_base() -> None:
        with transaccion(pool) as conexion:
            conexion.execute("SELECT 1")

    contenedor = Contenedor.crear(
        Configuracion(url_base_datos=pg.url_de("app_ia", base), url_jwks="http://no-se-usa"),
        modelos=RepositorioDeModelosPostgres(pool),
        predicciones=RepositorioDePrediccionesPostgres(pool),
        buscar_clave=FIRMADOR._buscar_clave,
        comprobar_base=comprobar_base,
        al_detener=pool.close,
    )
    with TestClient(crear_aplicacion(contenedor)) as cliente:
        yield cliente
