# Ficha del modelo: clasificador Nutri-Score

> Las cifras salen de entrenar fuera de la plataforma con los CSV de `datos/`: la comparación de algoritmos con la primera parte ([metricas_modelos.json](resultados/metricas_modelos.json)) y la evolución con las partes acumuladas ([evolucion_metricas.json](resultados/evolucion_metricas.json)). La aplicación muestra las del modelo activo en **Modelos**.

## Uso previsto

- **Para qué sirve:** estimar el Nutri-Score (A a E) de un producto envasado a partir de su información nutricional por 100 g.
- **Contexto:** trabajo final de Sistemas Inteligentes.
- **Qué no es:**
  - no reemplaza el cálculo oficial del Nutri-Score;
  - no es un consejo nutricional;
  - no debe usarse para decisiones de salud ni regulatorias.

## Datos

- **Fuente:** Open Food Facts (Kaggle `openfoodfacts/world-food-facts`), 356.027 filas leídas.
- **Objetivo:** `nutriscore` (en el original, `nutrition_grade_fr`).
- **Excluidas por fuga de información:** `nutrition-score-fr_100g` y `nutrition-score-uk_100g`, de las que el grado se deriva por umbrales.
- **Entradas:** 18 numéricas y 2 categorías de alimento. 14 numéricas son cantidades por 100 g (energía en kJ, las otras 13 en g), una es un porcentaje (`frutas_verduras_pct`) y 3 son recuentos de ingredientes sin normalizar por peso (`aditivos`, `aceite_palma` y `posible_aceite_palma`); al predecir se escriben igual que en el entrenamiento. Están definidas en `NUTRIENTES` y `CATEGORIAS` de [ml/entrenamiento_nutriscore.py](../ml/entrenamiento_nutriscore.py). Cinco son obligatorias: energía, grasas saturadas, azúcares, proteínas y sal.
- **Limpieza:** valores fuera de rango físico → faltante; filas imposibles o sin los obligatorios → descartadas; duplicados por código → se conserva uno.
- **Cargas de la demo:** el dataset limpio (252.684 productos) partido en 60 % (151.610), 30 % (75.806) y 10 % (25.268), que se suben y se entrenan en orden.
- **División:** por hash del código de barras, 70 / 15 / 15. Con todo el dataset: 177.135 para entrenar, 37.989 para validar (decide la aprobación) y 37.560 para prueba (solo se informa).

## Modelo

| Campo | Valor |
|---|---|
| Algoritmo de producción | LightGBM: 400 árboles, tasa de aprendizaje 0,05, 63 hojas por árbol, pesos de clase balanceados, semilla 42, modo determinista |
| Líneas base | Árbol de decisión y Random Forest |
| Preprocesamiento | Mediana + columna que avisa el faltante; categorías normalizadas + one-hot (las de menos de 50 productos se agrupan) |
| Guardado | En la base (`modelos.archivo`), con SHA-256, versiones exactas de las librerías y una muestra de control que se verifica al cargar |

## Métricas

**Comparación de algoritmos con la primera parte** (60 %, 151.610 productos):

| Modelo | F1 macro validación | Exactitud validación | F1 macro prueba | Tamaño | Política `qp-2` |
|---|---|---|---|---|---|
| **LightGBM** | **0,975** | **0,976** | **0,974** | 5,9 MB | Aprobado |
| Árbol de decisión | 0,905 | 0,906 | 0,908 | 0,2 MB | Rechazado: precisión de B 0,828, bajo 0,85 |
| Random Forest | 0,883 | 0,886 | 0,883 | 35,3 MB | Rechazado: F1 < 0,90; precisión y recall de B y de C bajo 0,85; más de 20 MB |

**Evolución de LightGBM al sumar las partes:**

| Datos | Productos | F1 macro validación | F1 macro prueba | Errores en validación |
|---|---|---|---|---|
| 60 % | 151.610 | 0,975 | 0,974 | 558 de 22.813 |
| 60 % + 30 % | 227.416 | 0,978 | 0,978 | 710 de 34.250 |
| 60 % + 30 % + 10 % | 252.684 | 0,979 | 0,978 | 768 de 37.989 |

Con más datos el F1 sube poco: con el 60 % el modelo ya aproxima la fórmula del Nutri-Score (ver el experimento de abajo).

**Dentro de la plataforma** (ensayo del 09/12/2026 en un sistema aparte, con las tres cargas y una predicción con resultado real):

| Paso | Tiempo | Resultado |
|---|---|---|
| Subir `01_parte_60.csv` | 17,1 s | 151.610 cargadas |
| LightGBM, del pedido al modelo activo | 35,7 s | F1 macro 0,975, activado |
| Subir `02_parte_30.csv` | 7,7 s | 75.806 cargadas, 600 duplicadas, 200 inválidas |
| Árbol de decisión | 12,2 s | F1 macro 0,917, rechazado; el activo no cambia |
| LightGBM con el 90 % | 37,5 s | F1 macro 0,978, activado |
| Subir `03_parte_10.csv` | 3,2 s | 25.268 cargadas, 600 duplicadas, 200 inválidas |
| LightGBM con todo | 36,5 s | F1 macro 0,978, activado |
| Volver a la versión anterior | — | activada |

Las milésimas de diferencia con la tabla de arriba probablemente vienen de que la plataforma entrena con una fila más (la predicción con resultado real) y lee los datos de la base en otro orden.

**LightGBM por clase, con todo el dataset (validación):**

| Grado | Precisión | Recall |
|---|---|---|
| A | 0,990 | 0,981 |
| B | 0,958 | 0,969 |
| C | 0,969 | 0,973 |
| D | 0,988 | 0,981 |
| E | 0,989 | 0,992 |

- **La clase más difícil es B.** Queda entre A y C, que son las que más se le parecen.
- **Errores entre grados vecinos.** De los 768 errores en validación (37.989 productos), 714 son entre grados vecinos (por ejemplo, C confundida con B o con D) y 54 saltan dos grados o más.
- **Advertencia por grupo.** *Frutas y verduras* obtiene F1 macro 0,701 en validación, por debajo de 0,80. Es una advertencia: no bloquea la aprobación, pero indica que en ese grupo el modelo es menos confiable. Una causa probable: el porcentaje de frutas y verduras, que el Nutri-Score usa, está vacío en el 98,8 % de los productos.
- **Experimento sin las variables de la fórmula** (notebook de la versión 1, 23/11/2026; no se repitió con la versión 2). Al quitar energía, grasas saturadas, azúcares, fibra, proteínas, sal y porcentaje de frutas y verduras, el F1 macro bajó de 0,979 a 0,669. Muestra cuánto del resultado viene de aproximar la fórmula del Nutri-Score.

## Limitaciones y riesgos

- **Exactitud alta por construcción:** el Nutri-Score es una fórmula sobre casi las mismas variables, así que el modelo la aproxima. El experimento anterior cuantifica cuánta señal hay fuera de ella.
- **Sesgo de la fuente:** Open Food Facts es colaborativo, con muchos productos franceses, datos faltantes y errores de carga.
- **Frutas y verduras:** rendimiento más bajo que el resto (ver arriba).
- **Algoritmo vigente:** el modelo refleja el Nutri-Score de cuando se recolectaron los datos, no la revisión del algoritmo de 2023.
- **Resultados reales de los usuarios:** se usan para reentrenar sin revisión manual. Un usuario que cargue grados falsos podría sesgar el siguiente modelo; la política de calidad (medida sobre el mismo conjunto de validación) frena un retroceso grande, pero no uno pequeño.
