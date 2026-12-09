# Ficha del modelo: clasificador Nutri-Score

> Las cifras salen de entrenar con `datos/01_carga_inicial.csv` ([docs/resultados/metricas_modelos.json](resultados/metricas_modelos.json)). La aplicación muestra las del modelo activo en **Modelos**.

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
- **Carga inicial:** 247.684 productos; con la segunda carga de la demo, 252.684.
- **División:** por hash del código de barras: 173.656 para entrenar, 37.229 para validar (decide la aprobación) y 36.799 para prueba (solo se informa).

## Modelo

| Campo | Valor |
|---|---|
| Algoritmo de producción | LightGBM: 400 árboles, tasa de aprendizaje 0,05, 63 hojas por árbol, pesos de clase balanceados, semilla 42, modo determinista |
| Líneas base | Árbol de decisión y Random Forest |
| Preprocesamiento | Mediana + columna que avisa el faltante; categorías normalizadas + one-hot (las de menos de 50 productos se agrupan) |
| Guardado | En la base (`modelos.archivo`), con SHA-256, versiones exactas de las librerías y una muestra de control que se verifica al cargar |

## Métricas (carga inicial)

| Modelo | F1 macro validación | Exactitud validación | F1 macro prueba | Tamaño | Política `qp-2` |
|---|---|---|---|---|---|
| **LightGBM** | **0,978** | **0,979** | **0,978** | 5,9 MB | Aprobado |
| Árbol de decisión | 0,920 | 0,921 | 0,921 | 0,2 MB | Aprobado |
| Random Forest | 0,888 | 0,891 | 0,890 | 46,5 MB | Rechazado: F1 < 0,90; precisión de B (0,795) y de C (0,8496) y recall de B (0,841) bajo 0,85; más de 20 MB |

**Dentro de la plataforma, con las dos cargas de la demo** (252.684 productos; medición del 08/12/2026 en un sistema aparte): LightGBM con los valores por defecto obtuvo F1 macro 0,979 en validación y se activó. Del pedido al modelo activo pasaron 44,5 s: leer los datos de la base, entrenar, evaluar, guardar y activar.

**LightGBM por clase (validación):**

| Grado | Precisión | Recall |
|---|---|---|
| A | 0,989 | 0,980 |
| B | 0,959 | 0,970 |
| C | 0,968 | 0,973 |
| D | 0,987 | 0,981 |
| E | 0,988 | 0,991 |

- **La clase más difícil es B.** Queda entre A y C, que son las que más se le parecen.
- **Errores entre grados vecinos.** De los 774 errores de LightGBM en validación (37.229 productos), 719 son entre grados vecinos (por ejemplo, C confundida con B o con D) y 55 saltan dos grados o más.
- **Advertencia por grupo.** *Frutas y verduras* obtiene F1 macro 0,699 en validación, por debajo de 0,80. Es una advertencia: no bloquea la aprobación, pero indica que en ese grupo el modelo es menos confiable. El resto de los grupos está entre 0,905 y 0,986.
- **Experimento sin las variables de la fórmula** (notebook de la versión 1, 23/11/2026; no se repitió con la versión 2). Al quitar energía, grasas saturadas, azúcares, fibra, proteínas, sal y porcentaje de frutas y verduras, el F1 macro bajó de 0,979 a 0,669. Muestra cuánto del resultado viene de aproximar la fórmula del Nutri-Score.

## Limitaciones y riesgos

- **Exactitud alta por construcción:** el Nutri-Score es una fórmula sobre casi las mismas variables, así que el modelo la aproxima. El experimento anterior cuantifica cuánta señal hay fuera de ella.
- **Sesgo de la fuente:** Open Food Facts es colaborativo, con muchos productos franceses, datos faltantes y errores de carga.
- **Frutas y verduras:** rendimiento más bajo que el resto (ver arriba).
- **Algoritmo vigente:** el modelo refleja el Nutri-Score de cuando se recolectaron los datos, no la revisión del algoritmo de 2023.
- **Resultados reales de los usuarios:** se usan para reentrenar sin revisión manual. Un usuario que cargue grados falsos podría sesgar el siguiente modelo; la política de calidad (medida sobre el mismo conjunto de validación) frena un retroceso grande, pero no uno pequeño.
