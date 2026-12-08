"""Datos sintéticos para entrenar modelos chicos en las pruebas (sin el CSV real)."""

from __future__ import annotations

import numpy as np
import pandas as pd

import entrenamiento_nutriscore as ml


def datos_sinteticos(filas: int = 2500) -> pd.DataFrame:
    """Productos cuyo grado depende del azúcar y la sal, para que el modelo tenga qué aprender."""
    azar = np.random.default_rng(ml.SEMILLA)
    azucares = azar.uniform(0, 50, filas)
    sal = azar.uniform(0, 3, filas)
    puntaje = azucares / 10 + sal
    grado = np.array(ml.GRADOS)[np.digitize(puntaje, [1.5, 3, 4.5, 6])]
    saturadas = azar.uniform(0, 10, filas)
    tabla = pd.DataFrame(
        {
            "codigo": [str(7790000000 + i) for i in range(filas)],
            "nutriscore": grado,
            "energia_kj": azar.uniform(100, 2500, filas),
            "grasas_g": saturadas + azar.uniform(0, 5, filas),
            "grasas_saturadas_g": saturadas,
            "carbohidratos_g": azucares + azar.uniform(0, 10, filas),
            "azucares_g": azucares,
            "proteinas_g": azar.uniform(0, 20, filas),
            "sal_g": sal,
            "grupo_alimento": azar.choice(list(ml.GRUPOS_ALIMENTO), filas),
            "subgrupo_alimento": azar.choice(ml.SUBGRUPOS_ALIMENTO, filas),
        }
    )
    # El resto de las columnas con valores chicos y válidos: el modelo ve todas las entradas.
    for nutriente in ml.NUTRIENTES:
        if nutriente.columna not in tabla:
            tabla[nutriente.columna] = azar.uniform(0, min(nutriente.maximo, 1), filas)
    # Las grasas trans no pueden superar a las grasas totales (regla de coherencia).
    tabla["grasas_trans_g"] = np.minimum(tabla["grasas_trans_g"], tabla["grasas_g"])
    return tabla
