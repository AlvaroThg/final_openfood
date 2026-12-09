"""Script de entrenamiento del clasificador Nutri-Score (A, B, C, D, E).

Problema: CLASIFICACIÓN multiclase. A partir de los nutrientes de un producto (por cada 100 g)
se predice su Nutri-Score, que es una etiqueta entre cinco categorías ordenadas (A es la mejor,
E la peor). No es regresión porque la salida no es un número continuo sino una de cinco clases.

El archivo está ordenado como el pipeline, de arriba hacia abajo:

    1. Contrato de datos ........ qué columnas existen, sus unidades, rangos y reglas
    2. Validación de filas ...... cada fila de un CSV queda como nueva, duplicada o inválida
    3. División de datos ........ entrenamiento 70 % · validación 15 % · prueba 15 %
    4. Pipeline ................. preprocesamiento + algoritmo (LightGBM, Random Forest, árbol)
    5. Entrenamiento ............ ajusta el pipeline y mide el tiempo
    6. Métricas ................. exactitud, precisión, recall, F1 macro y matriz de confusión
    7. Política de calidad ...... reglas para aprobar o rechazar un modelo
    8. Guardar y cargar ......... el modelo se convierte en bytes para guardarlo en la base de datos
    9. Ejecución desde terminal . python ml/entrenamiento_nutriscore.py --csv <archivo.csv>

Los servicios del sistema importan estas mismas funciones (no hay una segunda copia):
- retrain_service valida los CSV con `validar_filas` y entrena con `entrenar_modelo`;
- ia_backend valida cada predicción con `validar_entrada` y carga el modelo con `cargar_modelo`.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from importlib.metadata import version as version_instalada
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

# =================================================================================================
# 1. CONTRATO DE DATOS
# =================================================================================================
# Variable objetivo: la columna `nutriscore`, con el grado real del producto.

GRADOS: tuple[str, ...] = ("A", "B", "C", "D", "E")
COLUMNA_CODIGO = "codigo"  # código de barras: identifica al producto (y detecta duplicados)
COLUMNA_NOMBRE = "nombre"  # nombre del producto: opcional, solo para que una persona lo reconozca
COLUMNA_OBJETIVO = "nutriscore"  # lo que el modelo aprende a predecir
LARGO_MAXIMO_CODIGO = 40
LARGO_MAXIMO_NOMBRE = 200


@dataclass(frozen=True)
class Nutriente:
    """Una columna numérica de entrada. Todos los valores son por cada 100 g de producto."""

    columna: str
    etiqueta: str
    unidad: str
    minimo: float
    maximo: float
    obligatorio: bool  # sin este dato no se puede predecir ni entrenar
    en_formula: bool  # lo usa la fórmula oficial del Nutri-Score


def _gramos(
    columna: str, etiqueta: str, *, obligatorio: bool = False, formula: bool = False
) -> Nutriente:
    # Un nutriente en gramos por 100 g nunca puede ser negativo ni superar 100.
    return Nutriente(columna, etiqueta, "g", 0.0, 100.0, obligatorio, formula)


NUTRIENTES: tuple[Nutriente, ...] = (
    # 3800 kJ ≈ 900 kcal: es el máximo físico (la grasa pura tiene unos 3700 kJ).
    Nutriente("energia_kj", "Energía", "kJ", 0.0, 3800.0, obligatorio=True, en_formula=True),
    _gramos("grasas_g", "Grasas totales"),
    _gramos("grasas_saturadas_g", "Grasas saturadas", obligatorio=True, formula=True),
    _gramos("grasas_trans_g", "Grasas trans"),
    _gramos("colesterol_g", "Colesterol"),
    _gramos("carbohidratos_g", "Carbohidratos"),
    _gramos("azucares_g", "Azúcares", obligatorio=True, formula=True),
    _gramos("fibra_g", "Fibra", formula=True),
    _gramos("proteinas_g", "Proteínas", obligatorio=True, formula=True),
    _gramos("sal_g", "Sal", obligatorio=True, formula=True),
    _gramos("calcio_g", "Calcio"),
    _gramos("hierro_g", "Hierro"),
    _gramos("vitamina_a_g", "Vitamina A"),
    _gramos("vitamina_c_g", "Vitamina C"),
    Nutriente(
        "frutas_verduras_pct",
        "Frutas, verduras y frutos secos",
        "%",
        0.0,
        100.0,
        obligatorio=False,
        en_formula=True,
    ),
    Nutriente(
        "aditivos",
        "Cantidad de aditivos",
        "unidades",
        0.0,
        100.0,
        obligatorio=False,
        en_formula=False,
    ),
    Nutriente(
        "aceite_palma",
        "Ingredientes de aceite de palma",
        "unidades",
        0.0,
        20.0,
        obligatorio=False,
        en_formula=False,
    ),
    Nutriente(
        "posible_aceite_palma",
        "Ingredientes que pueden ser de aceite de palma",
        "unidades",
        0.0,
        20.0,
        obligatorio=False,
        en_formula=False,
    ),
)

# Grupos de alimento (clasificación PNNS de Open Food Facts, traducida). Cada grupo con sus
# subgrupos. La interfaz los muestra como listas desplegables.
GRUPOS_ALIMENTO: dict[str, tuple[str, ...]] = {
    "bebidas": (
        "bebidas edulcoradas",
        "jugos de fruta",
        "nectares de fruta",
        "bebidas sin azucar",
        "bebidas azucaradas",
    ),
    "cereales y papas": ("pan", "cereales de desayuno", "cereales", "legumbres", "papas"),
    "platos preparados": ("platos unicos", "pizzas tartas y quiches", "sandwiches"),
    "grasas y salsas": ("aderezos y salsas", "grasas"),
    "pescados carnes y huevos": ("huevos", "pescados y mariscos", "carnes", "carnes procesadas"),
    "frutas y verduras": ("frutas secas", "frutas", "sopas", "verduras"),
    "lacteos": ("quesos", "postres lacteos", "helados", "leche y yogur"),
    "snacks salados": ("aperitivos", "frutos secos", "productos salados y grasos"),
    "snacks dulces": ("galletas y pasteles", "chocolates", "bolleria", "dulces"),
}
SUBGRUPOS_ALIMENTO: tuple[str, ...] = tuple(s for lista in GRUPOS_ALIMENTO.values() for s in lista)
CATEGORIAS: dict[str, tuple[str, ...]] = {
    "grupo_alimento": tuple(GRUPOS_ALIMENTO),
    "subgrupo_alimento": SUBGRUPOS_ALIMENTO,
}

COLUMNAS_NUMERICAS: tuple[str, ...] = tuple(n.columna for n in NUTRIENTES)
COLUMNAS_CATEGORICAS: tuple[str, ...] = tuple(CATEGORIAS)
COLUMNAS_ENTRADA: tuple[str, ...] = COLUMNAS_NUMERICAS + COLUMNAS_CATEGORICAS  # lo que ve el modelo
COLUMNAS_OBLIGATORIAS: tuple[str, ...] = tuple(n.columna for n in NUTRIENTES if n.obligatorio)
COLUMNAS_FORMULA: tuple[str, ...] = tuple(n.columna for n in NUTRIENTES if n.en_formula)
COLUMNAS_CSV: tuple[str, ...] = (
    COLUMNA_CODIGO,
    COLUMNA_NOMBRE,
    COLUMNA_OBJETIVO,
    *COLUMNAS_ENTRADA,
)
NUTRIENTE_POR_COLUMNA: dict[str, Nutriente] = {n.columna: n for n in NUTRIENTES}

# Reglas de coherencia entre nutrientes. Una fila que las rompe es físicamente imposible.
# Tolerancia de 0,5 g por el redondeo de las etiquetas nutricionales.
TOLERANCIA_G = 0.5


@dataclass(frozen=True)
class ReglaCoherencia:
    codigo: str
    mensaje: str
    parte: tuple[str, ...]  # columnas que se suman
    limite: str | float  # columna con la que se compara, o un número fijo


REGLAS_COHERENCIA: tuple[ReglaCoherencia, ...] = (
    ReglaCoherencia(
        "saturadas_mayor_que_grasas",
        "Las grasas saturadas superan a las grasas totales",
        ("grasas_saturadas_g",),
        "grasas_g",
    ),
    ReglaCoherencia(
        "trans_mayor_que_grasas",
        "Las grasas trans superan a las grasas totales",
        ("grasas_trans_g",),
        "grasas_g",
    ),
    ReglaCoherencia(
        "azucares_mayor_que_carbohidratos",
        "Los azúcares superan a los carbohidratos",
        ("azucares_g",),
        "carbohidratos_g",
    ),
    # La fibra se excluye: en EE. UU. se informa dentro de los carbohidratos y se contaría dos
    # veces. 105 g deja margen para el redondeo.
    ReglaCoherencia(
        "suma_mayor_que_100",
        "Grasas + carbohidratos + proteínas + sal superan los 100 g por cada 100 g",
        ("grasas_g", "carbohidratos_g", "proteinas_g", "sal_g"),
        105.0,
    ),
)


def reglas_incumplidas(tabla: pd.DataFrame) -> pd.DataFrame:
    """Una columna booleana por regla: True donde la fila la incumple. Un valor vacío nunca
    incumple una regla (no se puede afirmar nada sobre un dato que falta)."""
    resultado = {}
    for regla in REGLAS_COHERENCIA:
        suma = tabla[list(regla.parte)].sum(axis=1, min_count=1)
        if isinstance(regla.limite, str):
            incumple = suma > tabla[regla.limite] + TOLERANCIA_G
        else:
            incumple = suma > regla.limite
        resultado[regla.codigo] = incumple.fillna(False).astype(bool)
    return pd.DataFrame(resultado, index=tabla.index)


# =================================================================================================
# 2. VALIDACIÓN DE FILAS
# =================================================================================================
# Cada fila de un CSV termina en uno de tres estados. El orden de las preguntas importa:
#   ¿es inválida?  → no se carga; se cuenta y se informa el motivo
#   ¿es duplicada? → no se carga; el código ya está en la base o se repite en el mismo archivo
#   si no          → es nueva y se guarda en la base de datos

ESTADO_NUEVA = "nueva"
ESTADO_DUPLICADA = "duplicada"
ESTADO_INVALIDA = "invalida"
# [0-9] y no \d: \d también acepta dígitos de otros alfabetos (١٢٣) y la base solo admite 0-9.
PATRON_CODIGO = rf"[0-9]{{1,{LARGO_MAXIMO_CODIGO}}}"


class ArchivoInvalidoError(ValueError):
    """El archivo completo no se puede procesar (no es un CSV o le faltan columnas)."""


@dataclass
class ResultadoValidacion:
    filas_enviadas: int
    filas_nuevas: pd.DataFrame  # columnas de COLUMNAS_CSV, con números ya convertidos
    rechazadas: pd.DataFrame  # columnas: numero_fila, codigo, tipo, motivo
    columnas_ignoradas: list[str] = field(default_factory=list)

    @property
    def cantidad_nuevas(self) -> int:
        return len(self.filas_nuevas)

    @property
    def cantidad_duplicadas(self) -> int:
        return int((self.rechazadas["tipo"] == ESTADO_DUPLICADA).sum())

    @property
    def cantidad_invalidas(self) -> int:
        return int((self.rechazadas["tipo"] == ESTADO_INVALIDA).sum())

    def mensaje(self) -> str:
        """El resumen que se muestra en la interfaz después de cada carga."""
        return mensaje_de_carga(
            self.filas_enviadas,
            self.cantidad_nuevas,
            self.cantidad_duplicadas,
            self.cantidad_invalidas,
        )


def mensaje_de_carga(enviadas: int, nuevas: int, duplicadas: int, invalidas: int) -> str:
    """'Se enviaron N filas para carga: se cargaron X filas exitosamente, Y filas no fueron
    cargadas por duplicidad y Z eran inválidas.' Con punto como separador de miles."""
    return (
        f"Se enviaron {_miles(enviadas)} filas para carga: "
        f"se cargaron {_miles(nuevas)} filas exitosamente, "
        f"{_miles(duplicadas)} filas no fueron cargadas por duplicidad y "
        f"{_miles(invalidas)} eran inválidas."
    )


def _miles(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def leer_csv(origen: bytes | str | Path) -> pd.DataFrame:
    """Lee un CSV dejando cada celda como texto (la validación decide qué es un número).

    Acepta separador coma o punto y coma, y archivos UTF-8 con o sin BOM (Excel lo agrega).
    """
    contenido = Path(origen).read_bytes() if isinstance(origen, (str, Path)) else origen
    if not contenido.strip():
        raise ArchivoInvalidoError("El archivo está vacío.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ArchivoInvalidoError(
            "El archivo no está en UTF-8. Guárdalo como CSV UTF-8."
        ) from error
    primera_linea = texto.split("\n", 1)[0]
    separador = ";" if primera_linea.count(";") > primera_linea.count(",") else ","
    try:
        # El encabezado se lee aparte, sin que pandas lo use como encabezado: así se ven los
        # nombres tal como vienen (pandas renombraría una segunda "codigo" a "codigo.1") y se
        # saltan las mismas líneas vacías iniciales que salta la lectura completa.
        encabezado = pd.read_csv(
            io.StringIO(texto),
            sep=separador,
            header=None,
            nrows=1,
            dtype=str,
            keep_default_na=False,
        )
        tabla = pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, keep_default_na=False)
    except (pd.errors.ParserError, ValueError) as error:
        raise ArchivoInvalidoError(f"No se pudo leer como CSV: {error}") from error
    apariciones = Counter(str(c).strip().lower() for c in encabezado.iloc[0])
    repetidas = sorted(columna for columna, veces in apariciones.items() if veces > 1)
    if repetidas:
        # El motivo se guarda y se muestra: se acota a unos pocos nombres cortos.
        muestra = ", ".join(columna[:40] for columna in repetidas[:5])
        resto = f" y {len(repetidas) - 5} más" if len(repetidas) > 5 else ""
        raise ArchivoInvalidoError(f"Columnas repetidas en el encabezado: {muestra}{resto}")
    tabla.columns = [str(columna).strip().lower() for columna in tabla.columns]
    faltantes = [
        c
        for c in (COLUMNA_CODIGO, COLUMNA_OBJETIVO, *COLUMNAS_OBLIGATORIAS)
        if c not in tabla.columns
    ]
    if faltantes:
        raise ArchivoInvalidoError(f"Faltan columnas obligatorias: {', '.join(faltantes)}")
    return tabla


def validar_filas(tabla: pd.DataFrame, codigos_existentes: set[str]) -> ResultadoValidacion:
    """Clasifica cada fila del CSV como nueva, duplicada o inválida.

    `tabla` viene de `leer_csv` (todo texto). `codigos_existentes` son los códigos que ya
    están en la base de datos. Devuelve las filas nuevas listas para guardar y el detalle de
    cada fila rechazada con su motivo.
    """
    columnas_ignoradas = [c for c in tabla.columns if c not in COLUMNAS_CSV]
    texto = tabla.reindex(columns=list(COLUMNAS_CSV), fill_value="").fillna("")
    texto = texto.apply(lambda columna: columna.astype(str).str.strip())
    # Número de línea en el archivo: la línea 1 es el encabezado.
    numero_fila = pd.Series(np.arange(len(texto)) + 2, index=texto.index)

    motivo = pd.Series("", index=texto.index, dtype=object)

    def marcar_invalida(condicion: pd.Series, mensaje: pd.Series | str) -> None:
        # Solo se guarda el PRIMER motivo de cada fila: es el que la persona debe corregir.
        sin_motivo = condicion & (motivo == "")
        motivo.loc[sin_motivo] = mensaje[sin_motivo] if isinstance(mensaje, pd.Series) else mensaje

    codigo = texto[COLUMNA_CODIGO]
    marcar_invalida(codigo == "", "Falta el código de barras")
    marcar_invalida(
        ~codigo.str.fullmatch(PATRON_CODIGO) & (codigo != ""),
        "El código '" + codigo.str.slice(0, 50) + "' debe tener solo dígitos "
        f"(máximo {LARGO_MAXIMO_CODIGO})",
    )

    grado = texto[COLUMNA_OBJETIVO].str.upper()
    marcar_invalida(grado == "", "Falta el Nutri-Score real")
    marcar_invalida(
        ~grado.isin(GRADOS) & (grado != ""),
        "El Nutri-Score '" + grado.str.slice(0, 10) + "' no es A, B, C, D ni E",
    )
    marcar_invalida(
        texto[COLUMNA_NOMBRE].str.len() > LARGO_MAXIMO_NOMBRE,
        f"El nombre supera los {LARGO_MAXIMO_NOMBRE} caracteres",
    )

    numeros = pd.DataFrame(index=texto.index)
    for nutriente in NUTRIENTES:
        celda = texto[nutriente.columna]
        # Se acepta la coma decimal ("3,5") si no hay punto: es común en planillas en español.
        celda_normalizada = celda.where(celda.str.contains(r"\."), celda.str.replace(",", "."))
        valor = pd.to_numeric(celda_normalizada, errors="coerce")
        numeros[nutriente.columna] = valor
        if nutriente.obligatorio:
            marcar_invalida(celda == "", f"Falta {nutriente.columna} (obligatorio)")
        marcar_invalida(
            (celda != "") & valor.isna(),
            f"{nutriente.columna} = '" + celda.str.slice(0, 20) + "' no es un número",
        )
        fuera = (valor < nutriente.minimo) | (valor > nutriente.maximo)
        marcar_invalida(
            fuera,
            f"{nutriente.columna} = " + celda + " está fuera del rango "
            f"{nutriente.minimo:g} a {nutriente.maximo:g} {nutriente.unidad}",
        )

    for columna, permitidos in CATEGORIAS.items():
        celda = texto[columna].str.lower()
        texto[columna] = celda
        marcar_invalida(
            (celda != "") & ~celda.isin(permitidos),
            f"{columna} '" + celda.str.slice(0, 40) + "' no es un valor conocido",
        )

    incumplidas = reglas_incumplidas(numeros)
    for regla in REGLAS_COHERENCIA:
        marcar_invalida(incumplidas[regla.codigo], regla.mensaje)

    # Duplicadas: solo se revisan las filas válidas.
    invalida = motivo != ""
    ya_existe = ~invalida & codigo.isin(codigos_existentes)
    motivo.loc[ya_existe] = "El producto " + codigo[ya_existe] + " ya estaba en la base de datos"

    candidata = ~invalida & ~ya_existe
    repetida = candidata & codigo.where(candidata).duplicated(keep="first")
    primera_fila = numero_fila[candidata].groupby(codigo[candidata]).transform("min")
    primera_fila = primera_fila.reindex(texto.index)
    motivo.loc[repetida] = (
        "Código repetido dentro del archivo (ya aparece en la fila "
        + primera_fila[repetida].astype(int).astype(str)
        + ")"
    )
    duplicada = ya_existe | repetida
    nueva = ~invalida & ~duplicada

    filas_nuevas = pd.DataFrame(
        {
            COLUMNA_CODIGO: codigo[nueva],
            COLUMNA_NOMBRE: _vacio_a_none(texto.loc[nueva, COLUMNA_NOMBRE]),
            COLUMNA_OBJETIVO: grado[nueva],
        }
    )
    for columna in COLUMNAS_NUMERICAS:
        filas_nuevas[columna] = numeros.loc[nueva, columna]
    for columna in COLUMNAS_CATEGORICAS:
        filas_nuevas[columna] = _vacio_a_none(texto.loc[nueva, columna])

    rechazada = ~nueva
    rechazadas = pd.DataFrame(
        {
            "numero_fila": numero_fila[rechazada].astype(int),
            "codigo": _vacio_a_none(codigo[rechazada].str.slice(0, LARGO_MAXIMO_CODIGO)),
            "tipo": np.where(duplicada[rechazada], ESTADO_DUPLICADA, ESTADO_INVALIDA),
            "motivo": motivo[rechazada],
        }
    ).reset_index(drop=True)

    return ResultadoValidacion(
        filas_enviadas=len(texto),
        filas_nuevas=filas_nuevas.reset_index(drop=True),
        rechazadas=rechazadas,
        columnas_ignoradas=columnas_ignoradas,
    )


def _vacio_a_none(texto: pd.Series) -> pd.Series:
    """Las celdas vacías pasan a None, que la base de datos guarda como NULL."""
    return texto.astype(object).where(texto != "", None)


def validar_entrada(valores: dict[str, Any]) -> list[str]:
    """Valida los datos de UNA predicción con las mismas reglas que las filas del CSV.

    Devuelve la lista de problemas en lenguaje simple; vacía significa válida.
    """
    problemas: list[str] = []
    for nutriente in NUTRIENTES:
        valor = valores.get(nutriente.columna)
        if valor is None:
            if nutriente.obligatorio:
                problemas.append(f"Falta {nutriente.etiqueta.lower()} (obligatorio)")
            continue
        if not nutriente.minimo <= float(valor) <= nutriente.maximo:
            problemas.append(
                f"{nutriente.etiqueta} debe estar entre {nutriente.minimo:g} y "
                f"{nutriente.maximo:g} {nutriente.unidad}"
            )
    for columna, permitidos in CATEGORIAS.items():
        valor = valores.get(columna)
        if valor is not None and valor not in permitidos:
            problemas.append(f"{columna} '{valor}' no es un valor conocido")
    fila = tabla_de_entrada([valores])
    for regla in REGLAS_COHERENCIA:
        if reglas_incumplidas(fila)[regla.codigo].iloc[0]:
            problemas.append(regla.mensaje)
    return problemas


def tabla_de_entrada(registros: list[dict[str, Any]]) -> pd.DataFrame:
    """Convierte registros (diccionarios) en la tabla que espera el modelo: mismas columnas,
    mismo orden y mismos tipos que en el entrenamiento. Una clave ausente queda vacía (NaN)."""
    tabla = pd.DataFrame(
        [{c: r.get(c) for c in COLUMNAS_ENTRADA} for r in registros], columns=list(COLUMNAS_ENTRADA)
    )
    for columna in COLUMNAS_NUMERICAS:
        tabla[columna] = pd.to_numeric(tabla[columna], errors="raise").astype("float64")
    for columna in COLUMNAS_CATEGORICAS:
        tabla[columna] = tabla[columna].astype(object).where(tabla[columna].notna(), np.nan)
    return tabla


# =================================================================================================
# 3. DIVISIÓN DE DATOS
# =================================================================================================
# Cada producto cae siempre en el mismo conjunto: se decide con un hash de su código, no al azar.
# Así un producto que se usó para medir (validación o prueba) nunca pasa a entrenamiento en un
# reentrenamiento futuro, y la división se puede reproducir sin guardar índices.

SAL_DIVISION = "nutriscore-split-v1"  # cambiarla invalida la comparación entre modelos
PORCENTAJE_ENTRENAMIENTO = 70
PORCENTAJE_VALIDACION = 15  # el resto (15 %) es prueba
CONJUNTOS = ("entrenamiento", "validacion", "prueba")


def conjunto_de(clave: str) -> str:
    """Devuelve a qué conjunto pertenece un producto según su clave (código de barras)."""
    resumen = hashlib.sha256(f"{SAL_DIVISION}:{clave}".encode()).hexdigest()
    cubeta = int(resumen[:8], 16) % 100  # número estable entre 0 y 99
    if cubeta < PORCENTAJE_ENTRENAMIENTO:
        return "entrenamiento"
    if cubeta < PORCENTAJE_ENTRENAMIENTO + PORCENTAJE_VALIDACION:
        return "validacion"
    return "prueba"


def dividir_datos(tabla: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Separa la tabla en entrenamiento, validación y prueba usando la columna `codigo`."""
    conjunto = tabla[COLUMNA_CODIGO].astype(str).map(conjunto_de)
    return {nombre: tabla[conjunto == nombre].reset_index(drop=True) for nombre in CONJUNTOS}


# =================================================================================================
# 4. PIPELINE: PREPROCESAMIENTO + ALGORITMO
# =================================================================================================
# Todo el preprocesamiento vive DENTRO del pipeline y se guarda junto con el modelo. Así la
# predicción aplica exactamente las mismas transformaciones que el entrenamiento.
# Ojo: `normalizar_categorias` y `nombre_columna_segura` deben quedarse en este módulo con este
# nombre; el modelo guardado las referencia por nombre.

SEMILLA = 42
FRECUENCIA_MINIMA_CATEGORIA = 50  # categorías más raras se agrupan como "infrecuentes"


def normalizar_categoria(valor: object) -> object:
    """'  Snacks   dulces ' → 'snacks dulces'. Un valor vacío pasa a NaN (dato faltante)."""
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return np.nan
    texto = " ".join(str(valor).split()).lower()
    return texto if texto else np.nan


def normalizar_categorias(tabla: pd.DataFrame) -> pd.DataFrame:
    """Aplica `normalizar_categoria` a todas las columnas de la tabla."""
    tabla = pd.DataFrame(tabla).copy()
    for columna in tabla.columns:
        tabla[columna] = pd.Series(
            [normalizar_categoria(v) for v in tabla[columna]], index=tabla.index, dtype=object
        )
    return tabla


def nombre_columna_segura(columna: str, categoria: object) -> str:
    """Nombre de la columna one-hot sin caracteres que LightGBM rechaza (comas, dos puntos)."""
    limpia = re.sub(r"[^0-9a-zA-Z]+", "_", str(categoria)).strip("_").lower()
    return f"{columna}__{limpia}"


def construir_preprocesamiento() -> ColumnTransformer:
    """Numéricas: el valor faltante se rellena con la mediana y se agrega una columna que avisa
    que faltaba (en Open Food Facts que falte un dato también es información). Categóricas:
    normalización, "desconocido" si falta y codificación one-hot. No se escala nada: los
    árboles no dependen de la escala de los números."""
    numericas = SimpleImputer(strategy="median", add_indicator=True)
    categoricas = Pipeline(
        steps=[
            (
                "normalizar",
                FunctionTransformer(normalizar_categorias, feature_names_out="one-to-one"),
            ),
            ("rellenar", SimpleImputer(strategy="constant", fill_value="desconocido")),
            (
                "one_hot",
                OneHotEncoder(
                    handle_unknown="infrequent_if_exist",
                    min_frequency=FRECUENCIA_MINIMA_CATEGORIA,
                    sparse_output=False,
                    feature_name_combiner=nombre_columna_segura,
                ),
            ),
        ]
    )
    preprocesamiento = ColumnTransformer(
        [
            ("numericas", numericas, list(COLUMNAS_NUMERICAS)),
            ("categoricas", categoricas, list(COLUMNAS_CATEGORICAS)),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    return preprocesamiento.set_output(transform="pandas")


@dataclass(frozen=True)
class Hiperparametro:
    """Un hiperparámetro que la persona puede ajustar desde la interfaz, con su rango permitido."""

    nombre_libreria: str  # cómo lo llama scikit-learn o LightGBM
    descripcion: str
    por_defecto: float
    minimo: float
    maximo: float
    entero: bool = True


@dataclass(frozen=True)
class Algoritmo:
    nombre: str
    descripcion: str
    clase: type
    ajustables: dict[str, Hiperparametro]
    fijos: dict[str, Any]  # se usan siempre y no se exponen


ALGORITMOS: dict[str, Algoritmo] = {
    "lightgbm": Algoritmo(
        nombre="LightGBM",
        descripcion="Boosting de árboles: cada árbol corrige los errores del anterior. "
        "Es el modelo de producción: el más preciso y liviano.",
        clase=LGBMClassifier,
        ajustables={
            "n_arboles": Hiperparametro("n_estimators", "Cantidad de árboles", 400, 50, 1500),
            "tasa_aprendizaje": Hiperparametro(
                "learning_rate", "Cuánto corrige cada árbol nuevo", 0.05, 0.01, 0.3, entero=False
            ),
            "hojas_por_arbol": Hiperparametro(
                "num_leaves", "Complejidad de cada árbol", 63, 8, 255
            ),
        },
        # deterministic + force_row_wise + n_jobs fijo: mismos datos y semilla → mismo modelo.
        fijos={
            "min_child_samples": 20,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "reg_lambda": 1.0,
            "class_weight": "balanced",
            "n_jobs": 4,
            "deterministic": True,
            "force_row_wise": True,
            "verbose": -1,
        },
    ),
    "random_forest": Algoritmo(
        nombre="Random Forest",
        descripcion="Bosque de árboles independientes que votan. Preciso, pero pesado.",
        clase=RandomForestClassifier,
        ajustables={
            "n_arboles": Hiperparametro("n_estimators", "Cantidad de árboles", 150, 20, 400),
            "profundidad_maxima": Hiperparametro(
                "max_depth", "Preguntas como máximo por árbol", 18, 3, 40
            ),
        },
        fijos={
            "min_samples_leaf": 5,
            "max_features": "sqrt",
            "class_weight": "balanced_subsample",
            "n_jobs": 4,
        },
    ),
    "arbol_decision": Algoritmo(
        nombre="Árbol de decisión",
        descripcion="Un solo árbol de preguntas sí/no. Es la línea base: simple e interpretable.",
        clase=DecisionTreeClassifier,
        ajustables={
            "profundidad_maxima": Hiperparametro("max_depth", "Preguntas como máximo", 20, 2, 50),
            "minimo_por_hoja": Hiperparametro(
                "min_samples_leaf", "Productos como mínimo en cada hoja", 20, 1, 500
            ),
        },
        fijos={"class_weight": "balanced"},
    ),
}


class ConfiguracionInvalidaError(ValueError):
    """El algoritmo o los hiperparámetros pedidos no son válidos."""


def resolver_hiperparametros(algoritmo: str, pedidos: dict[str, float] | None) -> dict[str, float]:
    """Completa los hiperparámetros con los valores por defecto y verifica sus rangos."""
    if algoritmo not in ALGORITMOS:
        raise ConfiguracionInvalidaError(
            f"Algoritmo '{algoritmo}' desconocido. Opciones: {', '.join(ALGORITMOS)}"
        )
    ajustables = ALGORITMOS[algoritmo].ajustables
    pedidos = pedidos or {}
    desconocidos = sorted(set(pedidos) - set(ajustables))
    if desconocidos:
        raise ConfiguracionInvalidaError(
            f"Hiperparámetros no permitidos para {algoritmo}: {', '.join(desconocidos)}"
        )
    resueltos: dict[str, float] = {}
    for nombre, definicion in ajustables.items():
        valor = float(pedidos.get(nombre, definicion.por_defecto))
        if not definicion.minimo <= valor <= definicion.maximo:
            raise ConfiguracionInvalidaError(
                f"{nombre} debe estar entre {definicion.minimo:g} y {definicion.maximo:g}"
            )
        resueltos[nombre] = int(valor) if definicion.entero else valor
    return resueltos


def construir_pipeline(algoritmo: str, hiperparametros: dict[str, float]) -> Pipeline:
    definicion = ALGORITMOS[algoritmo]
    parametros_libreria = {
        definicion.ajustables[nombre].nombre_libreria: valor
        for nombre, valor in hiperparametros.items()
    }
    modelo = definicion.clase(random_state=SEMILLA, **definicion.fijos, **parametros_libreria)
    return Pipeline(steps=[("preprocesamiento", construir_preprocesamiento()), ("modelo", modelo)])


# =================================================================================================
# 5. ENTRENAMIENTO
# =================================================================================================

MINIMO_FILAS_PARA_ENTRENAR = 500


class DatosInsuficientesError(ValueError):
    """No hay datos suficientes (o falta alguna clase) para entrenar."""


@dataclass
class ResultadoEntrenamiento:
    pipeline: Pipeline
    algoritmo: str
    hiperparametros: dict[str, float]
    filas_por_conjunto: dict[str, int]
    metricas_validacion: dict[str, Any]  # deciden si el modelo se aprueba
    metricas_prueba: dict[str, Any]  # solo se informan: nunca se usan para elegir
    segundos_entrenamiento: float


def entrenar_modelo(
    tabla: pd.DataFrame,
    algoritmo: str = "lightgbm",
    hiperparametros: dict[str, float] | None = None,
) -> ResultadoEntrenamiento:
    """Divide los datos, entrena con el conjunto de entrenamiento y mide en validación y prueba.

    `tabla` necesita las columnas `codigo`, `nutriscore` y las de entrada (COLUMNAS_ENTRADA).
    """
    hiperparametros = resolver_hiperparametros(algoritmo, hiperparametros)
    if len(tabla) < MINIMO_FILAS_PARA_ENTRENAR:
        raise DatosInsuficientesError(
            f"Se necesitan al menos {MINIMO_FILAS_PARA_ENTRENAR} filas con Nutri-Score real; "
            f"hay {len(tabla)}."
        )
    conjuntos = dividir_datos(tabla)
    entrenamiento = conjuntos["entrenamiento"]
    faltan = sorted(set(GRADOS) - set(entrenamiento[COLUMNA_OBJETIVO]))
    if faltan:
        raise DatosInsuficientesError(f"Faltan ejemplos de los grados {', '.join(faltan)}.")

    pipeline = construir_pipeline(algoritmo, hiperparametros)
    inicio = time.perf_counter()
    pipeline.fit(entrenamiento[list(COLUMNAS_ENTRADA)], entrenamiento[COLUMNA_OBJETIVO])
    segundos = time.perf_counter() - inicio

    return ResultadoEntrenamiento(
        pipeline=pipeline,
        algoritmo=algoritmo,
        hiperparametros=hiperparametros,
        filas_por_conjunto={nombre: len(parte) for nombre, parte in conjuntos.items()},
        metricas_validacion=calcular_metricas(pipeline, conjuntos["validacion"]),
        metricas_prueba=calcular_metricas(pipeline, conjuntos["prueba"]),
        segundos_entrenamiento=round(segundos, 2),
    )


# =================================================================================================
# 6. MÉTRICAS
# =================================================================================================
# - exactitud: de cada 100 productos, cuántos acierta. Engaña si las clases están desbalanceadas.
# - precisión de una clase: de los que el modelo dijo "A", cuántos eran A de verdad.
# - recall de una clase: de los que eran A de verdad, cuántos encontró el modelo.
# - F1: equilibrio entre precisión y recall (su media armónica).
# - F1 macro: promedio del F1 de las 5 clases, todas con el mismo peso. Es la métrica PRINCIPAL:
#   un modelo que ignora una clase poco frecuente obtiene un F1 macro bajo aunque su exactitud
#   sea alta.
# - matriz de confusión: filas = grado real, columnas = grado predicho.

COLUMNA_POR_GRUPO = "grupo_alimento"
SOPORTE_MINIMO_GRUPO = 200  # grupos con menos productos dan métricas inestables y se omiten


def calcular_metricas(pipeline: Pipeline, tabla: pd.DataFrame) -> dict[str, Any]:
    reales = tabla[COLUMNA_OBJETIVO].to_numpy()
    predichos = pipeline.predict(tabla[list(COLUMNAS_ENTRADA)])
    etiquetas = list(GRADOS)
    precision, recall, f1, soporte = precision_recall_fscore_support(
        reales, predichos, labels=etiquetas, zero_division=0
    )
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        reales, predichos, labels=etiquetas, average="macro", zero_division=0
    )

    # F1 por grupo de alimento: detecta si el modelo funciona peor para algún tipo de producto.
    por_grupo: dict[str, dict[str, float | int]] = {}
    grupos = normalizar_categorias(tabla[[COLUMNA_POR_GRUPO]])[COLUMNA_POR_GRUPO]
    grupos = grupos.fillna("desconocido").to_numpy()
    for grupo in sorted(set(grupos)):
        del_grupo = grupos == grupo
        if del_grupo.sum() < SOPORTE_MINIMO_GRUPO:
            continue
        por_grupo[str(grupo)] = {
            "soporte": int(del_grupo.sum()),
            "f1_macro": float(
                f1_score(
                    reales[del_grupo],
                    predichos[del_grupo],
                    labels=etiquetas,
                    average="macro",
                    zero_division=0,
                )
            ),
        }

    return {
        "filas": int(len(reales)),
        "exactitud": float(accuracy_score(reales, predichos)),
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "por_clase": {
            grado: {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "soporte": int(soporte[i]),
            }
            for i, grado in enumerate(etiquetas)
        },
        "matriz_confusion": {
            "etiquetas": etiquetas,
            "valores": confusion_matrix(reales, predichos, labels=etiquetas).tolist(),
        },
        "por_grupo": por_grupo,
    }


# =================================================================================================
# 7. POLÍTICA DE CALIDAD
# =================================================================================================
# Un modelo se aprueba solo si cumple TODOS los criterios bloqueantes, nunca por una sola métrica.
# Se evalúa con el conjunto de VALIDACIÓN; el de prueba queda guardado y solo se informa.
#
# Versión qp-2 (reemplaza a qp-1, cuyo suelo de 0,80 resultó demasiado bajo con datos reales):
# - F1 macro mínimo 0,90: el árbol de decisión, la línea base más simple, obtuvo 0,921 con el
#   dataset real. Un modelo de producción debe ser al menos tan bueno como esa línea base.
# - Precisión y recall mínimos de 0,85 en CADA clase: ninguna clase puede quedar abandonada.
#   La línea base obtuvo como mínimo 0,861 (precisión de B).
# - No retroceder más de 0,01 de F1 frente al modelo activo, medidos sobre los MISMOS datos.
# - Modelo de 20 MB como máximo: se guarda en la base de datos y se carga en memoria.
# - Paridad: el modelo guardado y recargado debe predecir exactamente lo mismo.
# - Advertencia (no bloquea): un grupo de alimento con F1 por debajo de 0,80.


@dataclass(frozen=True)
class PoliticaCalidad:
    version: str = "qp-2"
    f1_macro_minimo: float = 0.90
    precision_minima_por_clase: float = 0.85
    recall_minimo_por_clase: float = 0.85
    caida_maxima_f1: float = 0.01
    tamano_maximo_bytes: int = 20 * 1024 * 1024
    f1_minimo_por_grupo: float = 0.80


POLITICA_CALIDAD = PoliticaCalidad()


@dataclass(frozen=True)
class Criterio:
    nombre: str
    descripcion: str
    valor: float | None
    umbral: float | None
    cumple: bool
    bloqueante: bool


@dataclass(frozen=True)
class DecisionCalidad:
    version_politica: str
    aprobado: bool
    criterios: tuple[Criterio, ...]

    def a_diccionario(self) -> dict[str, Any]:
        return {
            "version_politica": self.version_politica,
            "aprobado": self.aprobado,
            "criterios": [asdict(criterio) for criterio in self.criterios],
        }


def evaluar_calidad(
    metricas_validacion: dict[str, Any],
    *,
    f1_modelo_activo: float | None,
    tamano_bytes: int,
    paridad_ok: bool,
    politica: PoliticaCalidad = POLITICA_CALIDAD,
) -> DecisionCalidad:
    """Aplica la política al resultado de validación. `f1_modelo_activo` es el F1 macro del
    modelo en uso medido sobre el MISMO conjunto de validación (None si todavía no hay uno)."""
    f1 = metricas_validacion["f1_macro"]
    criterios = [
        Criterio(
            "f1_macro_minimo",
            "F1 macro de validación",
            f1,
            politica.f1_macro_minimo,
            f1 >= politica.f1_macro_minimo,
            True,
        )
    ]
    if f1_modelo_activo is not None:
        piso = f1_modelo_activo - politica.caida_maxima_f1
        criterios.append(
            Criterio(
                "sin_retroceso",
                "No empeora frente al modelo activo",
                f1,
                round(piso, 4),
                f1 >= piso,
                True,
            )
        )
    for grado, clase in metricas_validacion["por_clase"].items():
        criterios.append(
            Criterio(
                f"precision_{grado}",
                f"Precisión de la clase {grado}",
                clase["precision"],
                politica.precision_minima_por_clase,
                clase["precision"] >= politica.precision_minima_por_clase,
                True,
            )
        )
        criterios.append(
            Criterio(
                f"recall_{grado}",
                f"Recall de la clase {grado}",
                clase["recall"],
                politica.recall_minimo_por_clase,
                clase["recall"] >= politica.recall_minimo_por_clase,
                True,
            )
        )
    criterios.append(
        Criterio(
            "tamano",
            "Tamaño del modelo (bytes)",
            tamano_bytes,
            politica.tamano_maximo_bytes,
            tamano_bytes <= politica.tamano_maximo_bytes,
            True,
        )
    )
    criterios.append(
        Criterio(
            "paridad",
            "Predice igual después de guardarlo y recargarlo",
            float(paridad_ok),
            1.0,
            paridad_ok,
            True,
        )
    )
    for grupo, resultado in metricas_validacion.get("por_grupo", {}).items():
        criterios.append(
            Criterio(
                f"grupo_{grupo}",
                f"F1 macro del grupo {grupo} (advertencia)",
                resultado["f1_macro"],
                politica.f1_minimo_por_grupo,
                resultado["f1_macro"] >= politica.f1_minimo_por_grupo,
                False,
            )
        )
    aprobado = all(criterio.cumple for criterio in criterios if criterio.bloqueante)
    return DecisionCalidad(politica.version, aprobado, tuple(criterios))


# =================================================================================================
# 8. GUARDAR Y CARGAR EL MODELO
# =================================================================================================
# El modelo se convierte en bytes (joblib) y se guarda en la tabla `modelos` de la base de datos.
# joblib ejecuta código al cargar, por eso ANTES de cargar se verifica el hash SHA-256 y que las
# versiones de las librerías sean exactamente las del entrenamiento.

LIBRERIAS_DEL_MODELO = ("scikit-learn", "lightgbm", "numpy", "pandas", "joblib")
FILAS_MUESTRA_CONTROL = 50


class ModeloNoConfiableError(ValueError):
    """El modelo guardado no pasó una verificación y no se debe usar."""


def versiones_librerias() -> dict[str, str]:
    return {libreria: version_instalada(libreria) for libreria in LIBRERIAS_DEL_MODELO}


def huella_sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def modelo_a_bytes(pipeline: Pipeline) -> bytes:
    buffer = io.BytesIO()
    joblib.dump(pipeline, buffer, compress=3)
    return buffer.getvalue()


def cargar_modelo(datos: bytes, sha256_esperado: str, librerias: dict[str, str]) -> Pipeline:
    """Carga un modelo desde bytes solo si su hash y las versiones de librerías coinciden."""
    if huella_sha256(datos) != sha256_esperado:
        raise ModeloNoConfiableError("El hash del modelo no coincide con el registrado.")
    instaladas = versiones_librerias()
    distintas = {
        nombre: {"entrenamiento": version, "instalada": instaladas.get(nombre)}
        for nombre, version in librerias.items()
        if instaladas.get(nombre) != version
    }
    if distintas:
        raise ModeloNoConfiableError(f"Versiones de librerías distintas: {distintas}")
    return joblib.load(io.BytesIO(datos))


def crear_muestra_control(pipeline: Pipeline, validacion: pd.DataFrame) -> dict[str, Any]:
    """Guarda 50 entradas de validación con las probabilidades esperadas. Al cargar el modelo
    en el servicio de predicción, se comprueba que reproduce exactamente estos resultados."""
    muestra = validacion.sample(n=min(FILAS_MUESTRA_CONTROL, len(validacion)), random_state=SEMILLA)
    entradas = muestra[list(COLUMNAS_ENTRADA)]
    # Los números se guardan exactos. to_json los redondea a 10 cifras (0.0299999999999999 pasa a
    # 0.03), y un valor justo en el corte de un árbol cambia la probabilidad: el modelo dejaba de
    # reproducir su propia muestra y ia_backend se negaba a activarlo.
    registros = [
        {columna: None if pd.isna(valor) else valor for columna, valor in fila.items()}
        for fila in entradas.to_dict(orient="records")
    ]
    return {
        "entradas": registros,
        "probabilidades": pipeline.predict_proba(entradas).round(6).tolist(),
    }


def reproduce_muestra_control(pipeline: Pipeline, muestra: dict[str, Any]) -> bool:
    entradas = tabla_de_entrada(muestra["entradas"])
    obtenidas = pipeline.predict_proba(entradas).round(6)
    return bool(np.allclose(obtenidas, np.array(muestra["probabilidades"]), atol=1e-6))


def predecir(pipeline: Pipeline, valores: dict[str, Any]) -> tuple[str, dict[str, float]]:
    """Predice el grado de UN producto. Devuelve el grado y la probabilidad de cada clase."""
    probabilidades = pipeline.predict_proba(tabla_de_entrada([valores]))[0]
    por_grado = {
        str(grado): round(float(probabilidad), 6)
        for grado, probabilidad in zip(pipeline.classes_, probabilidades, strict=True)
    }
    return max(por_grado, key=lambda grado: por_grado[grado]), por_grado


# =================================================================================================
# 9. EJECUCIÓN DESDE LA TERMINAL
# =================================================================================================


def _imprimir_titulo(texto: str) -> None:
    print(f"\n{'=' * 72}\n{texto}\n{'=' * 72}")


def _imprimir_metricas(nombre: str, resultado: ResultadoEntrenamiento) -> None:
    validacion, prueba = resultado.metricas_validacion, resultado.metricas_prueba
    print(
        f"{nombre:<20} F1 macro val {validacion['f1_macro']:.3f}"
        f" · prueba {prueba['f1_macro']:.3f}"
        f" · exactitud val {validacion['exactitud']:.3f}"
        f" · {resultado.segundos_entrenamiento:.1f} s"
    )


def main(argumentos: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows usa cp1252
    lector = argparse.ArgumentParser(description="Entrena el clasificador Nutri-Score con un CSV.")
    lector.add_argument("--csv", type=Path, required=True, help="CSV con Nutri-Score real")
    lector.add_argument("--algoritmo", default="lightgbm", choices=list(ALGORITMOS))
    lector.add_argument(
        "--comparar",
        action="store_true",
        help="entrena los tres algoritmos y muestra la comparación",
    )
    lector.add_argument(
        "--salida",
        type=Path,
        default=Path("resultados"),
        help="carpeta donde guardar el modelo y sus métricas",
    )
    opciones = lector.parse_args(argumentos)

    _imprimir_titulo("1-2. Lectura y validación del CSV")
    resultado_validacion = validar_filas(leer_csv(opciones.csv), codigos_existentes=set())
    print(resultado_validacion.mensaje())
    datos = resultado_validacion.filas_nuevas
    distribucion = datos[COLUMNA_OBJETIVO].value_counts().sort_index().to_dict()
    print(f"Distribución del Nutri-Score: {distribucion}")

    algoritmos = list(ALGORITMOS) if opciones.comparar else [opciones.algoritmo]
    _imprimir_titulo("3-6. División, entrenamiento y métricas")
    resultados = {nombre: entrenar_modelo(datos, nombre) for nombre in algoritmos}
    for nombre, resultado in resultados.items():
        _imprimir_metricas(ALGORITMOS[nombre].nombre, resultado)

    _imprimir_titulo("7-8. Política de calidad y guardado")
    opciones.salida.mkdir(parents=True, exist_ok=True)
    resumen: dict[str, Any] = {"csv": str(opciones.csv), "filas": len(datos), "modelos": {}}
    for nombre, resultado in resultados.items():
        datos_modelo = modelo_a_bytes(resultado.pipeline)
        recargado = joblib.load(io.BytesIO(datos_modelo))
        validacion = dividir_datos(datos)["validacion"]
        paridad = bool(
            np.array_equal(
                recargado.predict(validacion[list(COLUMNAS_ENTRADA)]),
                resultado.pipeline.predict(validacion[list(COLUMNAS_ENTRADA)]),
            )
        )
        decision = evaluar_calidad(
            resultado.metricas_validacion,
            f1_modelo_activo=None,
            tamano_bytes=len(datos_modelo),
            paridad_ok=paridad,
        )
        rechazos = [c.nombre for c in decision.criterios if c.bloqueante and not c.cumple]
        estado = "APROBADO" if decision.aprobado else f"RECHAZADO ({', '.join(rechazos)})"
        print(f"{ALGORITMOS[nombre].nombre:<20} {len(datos_modelo) / 1e6:.1f} MB · {estado}")
        (opciones.salida / f"modelo_{nombre}.joblib").write_bytes(datos_modelo)
        resumen["modelos"][nombre] = {
            "hiperparametros": resultado.hiperparametros,
            "filas_por_conjunto": resultado.filas_por_conjunto,
            "segundos_entrenamiento": resultado.segundos_entrenamiento,
            "tamano_bytes": len(datos_modelo),
            "sha256": huella_sha256(datos_modelo),
            "validacion": resultado.metricas_validacion,
            "prueba": resultado.metricas_prueba,
            "calidad": decision.a_diccionario(),
        }
    archivo_metricas = opciones.salida / "metricas.json"
    archivo_metricas.write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nModelos y métricas guardados en {opciones.salida}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
