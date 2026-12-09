"""Arma los dos CSV de la demo a partir del archivo original de Kaggle (Open Food Facts).

    python scripts/preparar_csv.py data/raw/en.openfoodfacts.org.products.tsv

Resultado (carpeta datos/):

    01_carga_inicial.csv   247.684 productos válidos: el primer entrenamiento
    02_carga_nueva.csv       6.000 filas: 5.000 nuevas, 600 duplicadas y 400 inválidas

Al subir los dos archivos en orden, la base de datos queda con 252.684 productos, que es el
dataset completo después de la limpieza.

Limpieza (las mismas decisiones del informe CRISP-ML(Q)):
1. Se descartan las filas sin Nutri-Score (A a E) o sin código de barras.
2. Un valor fuera de su rango físico se trata como dato faltante.
3. Se descartan las filas sin alguno de los 5 nutrientes obligatorios.
4. Se descartan las filas físicamente imposibles (reglas de coherencia).
5. Si un código se repite, se conserva su última aparición.

Las 400 filas inválidas del segundo archivo NO son inventadas: son productos reales de Open
Food Facts que la limpieza descartó (100 sin Nutri-Score, 100 sin un nutriente obligatorio,
100 con datos imposibles y 100 con valores fuera de rango).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ml"))

import entrenamiento_nutriscore as ns  # noqa: E402  (después de agregar ml/ al path)

CARPETA_SALIDA = RAIZ / "datos"
SEMILLA = 42
PRODUCTOS_RESERVADOS = 5_000  # llegan recién en la segunda carga
DUPLICADAS_DE_LA_BASE = 500
REPETIDAS_EN_EL_ARCHIVO = 100
INVALIDAS_POR_MOTIVO = 100

# Nombre de cada columna en el TSV de Kaggle → nombre en español del proyecto.
COLUMNAS_KAGGLE = {
    "code": "codigo",
    "product_name": "nombre",
    "nutrition_grade_fr": "nutriscore",
    "energy_100g": "energia_kj",
    "fat_100g": "grasas_g",
    "saturated-fat_100g": "grasas_saturadas_g",
    "trans-fat_100g": "grasas_trans_g",
    "cholesterol_100g": "colesterol_g",
    "carbohydrates_100g": "carbohidratos_g",
    "sugars_100g": "azucares_g",
    "fiber_100g": "fibra_g",
    "proteins_100g": "proteinas_g",
    "salt_100g": "sal_g",
    "calcium_100g": "calcio_g",
    "iron_100g": "hierro_g",
    "vitamin-a_100g": "vitamina_a_g",
    "vitamin-c_100g": "vitamina_c_g",
    "fruits-vegetables-nuts_100g": "frutas_verduras_pct",
    "additives_n": "aditivos",
    "ingredients_from_palm_oil_n": "aceite_palma",
    "ingredients_that_may_be_from_palm_oil_n": "posible_aceite_palma",
    "pnns_groups_1": "grupo_alimento",
    "pnns_groups_2": "subgrupo_alimento",
}

TRADUCCION_GRUPOS = {
    "beverages": "bebidas",
    "cereals and potatoes": "cereales y papas",
    "composite foods": "platos preparados",
    "fat and sauces": "grasas y salsas",
    "fish meat eggs": "pescados carnes y huevos",
    "fruits and vegetables": "frutas y verduras",
    "milk and dairy products": "lacteos",
    "salty snacks": "snacks salados",
    "sugary snacks": "snacks dulces",
}
TRADUCCION_SUBGRUPOS = {
    "artificially sweetened beverages": "bebidas edulcoradas",
    "fruit juices": "jugos de fruta",
    "fruit nectars": "nectares de fruta",
    "non sugared beverages": "bebidas sin azucar",
    "sweetened beverages": "bebidas azucaradas",
    "bread": "pan",
    "breakfast cereals": "cereales de desayuno",
    "cereals": "cereales",
    "legumes": "legumbres",
    "potatoes": "papas",
    "one dish meals": "platos unicos",
    "pizza pies and quiche": "pizzas tartas y quiches",
    "sandwich": "sandwiches",
    "dressings and sauces": "aderezos y salsas",
    "fats": "grasas",
    "eggs": "huevos",
    "fish and seafood": "pescados y mariscos",
    "meat": "carnes",
    "processed meat": "carnes procesadas",
    "dried fruits": "frutas secas",
    "fruits": "frutas",
    "soups": "sopas",
    "vegetables": "verduras",
    "cheese": "quesos",
    "dairy desserts": "postres lacteos",
    "ice cream": "helados",
    "milk and yogurt": "leche y yogur",
    "appetizers": "aperitivos",
    "nuts": "frutos secos",
    "salty and fatty products": "productos salados y grasos",
    "biscuits and cakes": "galletas y pasteles",
    "chocolate products": "chocolates",
    "pastries": "bolleria",
    "sweets": "dulces",
}


def leer_kaggle(ruta: Path) -> pd.DataFrame:
    print(f"Leyendo {ruta.name} (puede tardar un minuto)...")
    tabla = pd.read_csv(
        ruta,
        sep="\t",
        usecols=list(COLUMNAS_KAGGLE),
        dtype=str,
        on_bad_lines="skip",
        encoding="utf-8",
    )
    tabla = tabla.rename(columns=COLUMNAS_KAGGLE)
    tabla["codigo"] = tabla["codigo"].str.strip()
    tabla["nutriscore"] = tabla["nutriscore"].str.strip().str.upper()
    tabla["nombre"] = tabla["nombre"].str.strip().str.slice(0, ns.LARGO_MAXIMO_NOMBRE)
    for columna, traduccion in (
        ("grupo_alimento", TRADUCCION_GRUPOS),
        ("subgrupo_alimento", TRADUCCION_SUBGRUPOS),
    ):
        normalizado = tabla[columna].str.replace(r"[\s_-]+", " ", regex=True)
        normalizado = normalizado.str.strip().str.lower()
        tabla[columna] = normalizado.map(traduccion)  # 'unknown' y vacíos quedan como faltantes
    print(f"Filas leídas: {len(tabla):,}")
    return tabla


def limpiar(crudo: pd.DataFrame) -> pd.DataFrame:
    """Aplica los 5 pasos de limpieza y devuelve los productos válidos."""
    tabla = crudo[crudo["nutriscore"].isin(ns.GRADOS)]
    tabla = tabla[tabla["codigo"].notna() & (tabla["codigo"] != "")].copy()
    for nutriente in ns.NUTRIENTES:
        valor = pd.to_numeric(tabla[nutriente.columna], errors="coerce")
        fuera_de_rango = (valor < nutriente.minimo) | (valor > nutriente.maximo)
        tabla[nutriente.columna] = valor.mask(fuera_de_rango)
    tabla = tabla[tabla[list(ns.COLUMNAS_OBLIGATORIAS)].notna().all(axis=1)]
    tabla = tabla[~ns.reglas_incumplidas(tabla).any(axis=1)]
    tabla = tabla.drop_duplicates(subset="codigo", keep="last")
    return tabla.reset_index(drop=True)


def elegir_invalidas(crudo: pd.DataFrame, codigos_validos: set[str]) -> pd.DataFrame:
    """100 productos reales por cada motivo de rechazo, que no estén entre los válidos."""
    candidatas = crudo[crudo["codigo"].notna() & ~crudo["codigo"].isin(codigos_validos)]
    candidatas = candidatas[candidatas["codigo"].str.fullmatch(r"\d{1,40}")]
    candidatas = candidatas.drop_duplicates(subset="codigo")
    numeros = candidatas[list(ns.COLUMNAS_NUMERICAS)].apply(pd.to_numeric, errors="coerce")
    con_grado = candidatas["nutriscore"].isin(ns.GRADOS)
    con_obligatorios = numeros[list(ns.COLUMNAS_OBLIGATORIAS)].notna().all(axis=1)
    fuera_de_rango = pd.concat(
        [(numeros[n.columna] < n.minimo) | (numeros[n.columna] > n.maximo) for n in ns.NUTRIENTES],
        axis=1,
    ).any(axis=1)
    imposible = ns.reglas_incumplidas(numeros).any(axis=1)

    motivos = {
        "sin Nutri-Score": candidatas["nutriscore"].isna() & con_obligatorios & ~fuera_de_rango,
        "sin nutriente obligatorio": con_grado & ~con_obligatorios & ~fuera_de_rango,
        "datos imposibles": con_grado & con_obligatorios & ~fuera_de_rango & imposible,
        "fuera de rango": con_grado & fuera_de_rango,
    }
    elegidas = []
    for motivo, condicion in motivos.items():
        grupo = candidatas[condicion]
        print(
            f"  inválidas '{motivo}': {len(grupo):,} disponibles, se toman {INVALIDAS_POR_MOTIVO}"
        )
        elegidas.append(grupo.sample(n=INVALIDAS_POR_MOTIVO, random_state=SEMILLA))
    return pd.concat(elegidas)


def escribir(tabla: pd.DataFrame, nombre: str) -> Path:
    ruta = CARPETA_SALIDA / nombre
    tabla[list(ns.COLUMNAS_CSV)].to_csv(ruta, index=False, encoding="utf-8")
    print(f"{nombre}: {len(tabla):,} filas · {ruta.stat().st_size / 1e6:.1f} MB")
    return ruta


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows usa cp1252
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    crudo = leer_kaggle(Path(sys.argv[1]))
    validos = limpiar(crudo)
    print(f"Productos válidos después de la limpieza: {len(validos):,}")

    reservados = validos.sample(n=PRODUCTOS_RESERVADOS, random_state=SEMILLA)
    inicial = validos.drop(reservados.index)
    duplicadas = inicial.sample(n=DUPLICADAS_DE_LA_BASE, random_state=SEMILLA)
    repetidas = reservados.sample(n=REPETIDAS_EN_EL_ARCHIVO, random_state=SEMILLA)
    invalidas = elegir_invalidas(crudo, set(validos["codigo"]))
    nueva = pd.concat([reservados, duplicadas, repetidas, invalidas])
    nueva = nueva.sample(frac=1, random_state=SEMILLA)  # mezcla las filas

    CARPETA_SALIDA.mkdir(exist_ok=True)
    ruta_inicial = escribir(inicial, "01_carga_inicial.csv")
    ruta_nueva = escribir(nueva, "02_carga_nueva.csv")

    # Verificación: se valida igual que lo hará el sistema al subir los archivos.
    primera = ns.validar_filas(ns.leer_csv(ruta_inicial), codigos_existentes=set())
    segunda = ns.validar_filas(
        ns.leer_csv(ruta_nueva), codigos_existentes=set(primera.filas_nuevas["codigo"])
    )
    print("\nCarga 1 →", primera.mensaje())
    print("Carga 2 →", segunda.mensaje())
    esperado = (5_000, 600, 400)
    obtenido = (segunda.cantidad_nuevas, segunda.cantidad_duplicadas, segunda.cantidad_invalidas)
    if primera.cantidad_nuevas != len(inicial) or obtenido != esperado:
        print(f"ERROR: se esperaba {esperado} y se obtuvo {obtenido}")
        return 1
    total = primera.cantidad_nuevas + segunda.cantidad_nuevas
    print(f"Total en la base después de las dos cargas: {total:,}")
    return 0 if np.isclose(total, len(validos)) else 1


if __name__ == "__main__":
    sys.exit(main())
