# Ciclo de vida de ML

Cómo entra un dato, cómo se entrena, evalúa, aprueba y activa un modelo. Todo el código de ML está en **un solo archivo**: [ml/entrenamiento_nutriscore.py](../ml/entrenamiento_nutriscore.py). Los servicios importan sus funciones; no existe una segunda copia de las reglas.

## 1. Datos

**Origen.** El dataset de Kaggle *Open Food Facts* (`en.openfoodfacts.org.products.tsv`, 356.027 filas y 163 columnas). `scripts/preparar_csv.py` lo convierte en los dos CSV de la demo (`datos/`), con columnas en español:

| Paso | Regla |
|---|---|
| Columnas | 23 del original: código, nombre, el grado (`nutrition_grade_fr` → `nutriscore`), 18 nutrientes por 100 g y dos categorías de alimento (PNNS). Se excluyen `nutrition-score-fr_100g` y `nutrition-score-uk_100g` porque el grado se deriva de ese puntaje (sería **fuga de información**) y `sodium_100g` por ser redundante con la sal. |
| Objetivo | Fila sin grado A a E: se descarta. |
| Fuera de rango | El valor pasa a faltante; no se inventa un valor. |
| Obligatorios | Si falta energía, grasas saturadas, azúcares, proteínas o sal, la fila se descarta. La API siempre pide esos cinco: entrenar con ellos imputados haría que el modelo vea datos distintos de los que recibe al predecir. |
| Coherencia | Grasas saturadas o trans > grasas totales; azúcares > carbohidratos; grasas + carbohidratos + proteínas + sal > 105 g. La fila se descarta. |
| Duplicados | Por código de barras; se conserva la última aparición. |

**Carga en el sistema.** El admin sube el CSV desde la interfaz y `validar_filas` clasifica cada fila con las mismas reglas de obligatorios, rangos y coherencia (sección 2 del script), con una diferencia: en la preparación un valor fuera de rango pasa a faltante (si el nutriente es obligatorio, la fila se descarta después por faltarle; si es opcional, la fila sigue si pasa los demás filtros), mientras que en la carga ese valor hace **inválida** la fila completa, aunque el nutriente sea opcional. Hay dos diferencias más del mismo tipo: un texto que no es número (`fibra_g = abc`) en la preparación pasa a faltante y en la carga invalida la fila, y la coma decimal (`3,5`) solo la acepta la carga (la preparación la toma como faltante). La carga no corrige datos: los rechaza con su motivo. Las inválidas no se cargan y quedan con su motivo; las duplicadas (código ya cargado o repetido en el archivo) tampoco. El resultado de la demo, con el dataset limpio partido en 60 %, 30 % y 10 % (`scripts/preparar_csv.py`):

| Archivo | Enviadas | Nuevas | Duplicadas | Inválidas |
|---|---|---|---|---|
| `01_parte_60.csv` | 151.610 | 151.610 | 0 | 0 |
| `02_parte_30.csv` | 76.606 | 75.806 | 600 | 200 |
| `03_parte_10.csv` | 26.068 | 25.268 | 600 | 200 |

**Datos de entrenamiento.** Todas las filas de `productos` con `nutriscore_real`: las de los CSV y las predicciones a las que un usuario les escribió el resultado real. El admin puede elegir *solo CSV*.

## 2. División

- **Determinista por hash del código de barras** (`SAL_DIVISION = nutriscore-split-v1`): 70 % entrenamiento, 15 % validación y 15 % prueba.
- Un producto cae siempre en el mismo conjunto, también cuando se agregan datos. Así un producto de prueba nunca termina entrenando un modelo futuro, y la división se reproduce sin guardar índices.
- **Validación** decide la aprobación. **Prueba** solo se informa: nunca se usa para elegir el algoritmo, los hiperparámetros ni para aprobar.

## 3. Pipeline y algoritmos

Todo el preprocesamiento va **dentro** del pipeline y se guarda con el modelo, así la predicción aplica exactamente las mismas transformaciones:

- **numéricas:** el faltante se rellena con la mediana y se agrega una columna que avisa que faltaba;
- **categóricas:** normalización, `desconocido` si falta y one-hot (las categorías con menos de 50 productos se agrupan);
- sin escalado: los árboles no dependen de la escala.

| Algoritmo | Papel | Hiperparámetros ajustables (por defecto · rango) |
|---|---|---|
| LightGBM | Modelo de producción | `n_arboles` 400 · 50–1500; `tasa_aprendizaje` 0,05 · 0,01–0,3; `hojas_por_arbol` 63 · 8–255 |
| Random Forest | Ensamble por votación | `n_arboles` 150 · 20–400; `profundidad_maxima` 18 · 3–40 |
| Árbol de decisión | Línea base interpretable | `profundidad_maxima` 20 · 2–50; `minimo_por_hoja` 20 · 1–500 |

Los tres usan pesos de clase balanceados y la semilla 42. LightGBM corre en modo determinista: los mismos datos y la misma semilla dan el mismo modelo. Un valor fuera de rango se rechaza antes de encolar el entrenamiento.

## 4. Métricas

Exactitud, precisión, recall y F1 por clase y macro, matriz de confusión y F1 por grupo de alimento (grupos con al menos 200 productos). La **métrica principal es el F1 macro**: las cinco clases pesan lo mismo aunque tengan distinta cantidad de productos, así que un modelo que descuide una clase chica no puede esconderlo detrás de una exactitud alta.

## 5. Política de calidad (versión `qp-2`)

| Criterio | Umbral | Tipo |
|---|---|---|
| F1 macro (validación) | ≥ 0,90 | Bloqueante |
| Sin retroceso | F1 macro ≥ F1 del modelo activo − 0,01, medidos sobre el mismo conjunto de validación | Bloqueante |
| Precisión y recall por clase | ≥ 0,85 en cada una de A a E | Bloqueante |
| Tamaño del modelo | ≤ 20 MB (se guarda en la base y se carga en memoria) | Bloqueante |
| Paridad | Predice igual después de guardarlo y volver a cargarlo | Bloqueante |
| F1 por grupo de alimento | ≥ 0,80 | Advertencia, no bloquea |

**Por qué estos umbrales.** `qp-1` (F1 ≥ 0,80 y 0,70 por clase) resultó demasiado permisiva con los datos reales. En `qp-2`, el suelo de F1 queda en 0,90 porque el árbol de decisión, la línea base más simple, obtuvo 0,921 en la versión 1: un modelo de producción debe ser al menos tan bueno como ella. El mínimo por clase (0,85) sale de la peor clase de esa línea base (precisión de B: 0,861 en la versión 1). Con la primera parte de la demo (60 %), el árbol obtiene F1 0,905 pero precisión de B 0,828, así que la política lo rechaza. Un cambio de umbral crea una versión nueva de la política; cada modelo guarda con cuál fue evaluado.

**Ningún modelo se aprueba por una sola métrica:** tiene que cumplir todos los criterios bloqueantes.

## 6. Estados de un modelo

```text
candidato → evaluando → aprobado → activo ⇄ archivado
                      ↘ rechazado (final)
```

- `retrain_service` crea el modelo y lo lleva de `candidato` a `aprobado` o `rechazado`.
- Solo `ia_backend` lo pasa a `activo`; el que estaba activo pasa a `archivado`. Volver atrás es activar uno `archivado`.
- La base garantiza las transiciones válidas, un único modelo activo y que quién cambia cada estado sea el servicio correcto (triggers en [docs/database.md](database.md#triggers)). Cada cambio queda en `historial_modelos`.
- La prueba de punta a punta ([tests/e2e/](../tests/e2e/test_flujo_completo.py)) recorre el ciclo con el sistema levantado: un primer modelo se activa solo al aprobar; un segundo, entrenado sin activar, queda `aprobado`; el admin lo activa (el primero pasa a `archivado`), vuelve al primero y el historial registra cada paso con su email. Mientras un entrenamiento está en cola o en curso, otro pedido recibe `409 ENTRENAMIENTO_EN_CURSO`.

## 7. Guardado y carga

- El pipeline se serializa con `joblib` y se guarda en `modelos.archivo` (`bytea`) con su SHA-256, las versiones de `scikit-learn`, `lightgbm`, `numpy`, `pandas` y `joblib`, y una **muestra de control** de 50 entradas de validación con sus probabilidades.
- Antes de cargarlo, `ia_backend` comprueba el hash (`joblib` ejecuta código al deserializar), que las versiones de las librerías sean idénticas y que el modelo reproduzca la muestra de control. Si algo falla, el modelo no se usa.
- Cada predicción guarda el `modelo_id` exacto que la hizo.

## 8. Resultados

**Comparación de algoritmos con la primera parte** (`01_parte_60.csv`, 151.610 productos):

| Modelo | F1 macro validación | F1 macro prueba | Tamaño | Tiempo de entrenamiento | `qp-2` |
|---|---|---|---|---|---|
| **LightGBM** | **0,975** | **0,974** | 5,9 MB | 13,1 s | Aprobado |
| Árbol de decisión | 0,905 | 0,908 | 0,2 MB | 2,0 s | Rechazado (precisión de B 0,828) |
| Random Forest | 0,883 | 0,883 | 35,3 MB | 8,0 s | Rechazado |

**Evolución al sumar las partes** (LightGBM con los valores por defecto, reentrenado con los datos acumulados):

| Datos | Productos | Entrenamiento / validación / prueba | F1 macro validación | F1 macro prueba | Exactitud validación |
|---|---|---|---|---|---|
| 60 % | 151.610 | 106.195 / 22.813 / 22.602 | 0,975 | 0,974 | 0,976 |
| 60 % + 30 % | 227.416 | 159.318 / 34.250 / 33.848 | 0,978 | 0,978 | 0,979 |
| 60 % + 30 % + 10 % | 252.684 | 177.135 / 37.989 / 37.560 | 0,979 | 0,978 | 0,980 |

Con más datos el F1 sube poco, porque con el 60 % el modelo ya aproxima la fórmula del Nutri-Score (ver la ficha del modelo). Lo que más cambia es el conjunto de validación: crece con cada parte, así que la medición es más estable.

Detalle por clase y matrices de confusión: [docs/resultados/metricas_modelos.json](resultados/metricas_modelos.json) y [docs/resultados/evolucion_metricas.json](resultados/evolucion_metricas.json). Ficha del modelo: [docs/model_card.md](model_card.md).

## 9. Reproducir fuera de la plataforma

```bash
pip install -e "ml[dev]"
python ml/entrenamiento_nutriscore.py --csv datos/01_parte_60.csv              # LightGBM
python ml/entrenamiento_nutriscore.py --csv datos/01_parte_60.csv --comparar   # los tres
```

Valida el CSV con las mismas reglas, divide, entrena, imprime las métricas y la decisión de la política, y guarda el modelo y sus métricas en `resultados/` (fuera de git).
