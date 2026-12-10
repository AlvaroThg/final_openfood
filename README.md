# OpenFood NutriScore

Plataforma que predice el **Nutri-Score (A a E)** de un alimento a partir de sus nutrientes por cada 100 g. Los datos vienen de [Open Food Facts](https://www.kaggle.com/datasets/openfoodfacts/world-food-facts) y el trabajo sigue la metodología **CRISP-ML(Q)**.

Trabajo final de Sistemas Inteligentes. Todo corre **en local con Docker**: **[LEVANTAR.md](LEVANTAR.md)** explica cómo ponerlo en marcha en cinco minutos.

## Qué hace

- **Cargar datos desde la interfaz.** El administrador sube un CSV. Cada fila se revisa contra la base de datos y termina como *nueva* (se guarda), *duplicada* (ese código de barras ya se había cargado en un CSV anterior o se repite en el archivo) o *inválida* (falta un dato obligatorio o el dato es imposible). Al final se muestra: *Se enviaron N filas para carga: se cargaron X filas exitosamente, Y filas no fueron cargadas por duplicidad y Z eran inválidas.* Las filas rechazadas quedan guardadas con su motivo.
- **Entrenar desde la interfaz.** Se elige el algoritmo (LightGBM, Random Forest o árbol de decisión), sus hiperparámetros y los datos. El modelo se evalúa con una política de calidad y solo se activa si la aprueba.
- **Predecir.** Cualquier usuario registrado ingresa los nutrientes y recibe el grado con la probabilidad de cada clase. Después puede escribir el **resultado real**, y esa fila también sirve para el próximo entrenamiento.
- **Historial.** Cada predicción guarda el grado de la IA, el resultado real y el modelo exacto que la hizo.

**No hay archivos sueltos.** Los productos, las predicciones, los modelos entrenados (el archivo joblib en una columna `bytea`) y sus métricas viven en PostgreSQL. La base empieza vacía.

## Arquitectura

```text
 navegador ──► frontend (Next.js, único puerto publicado: 3000)
                  │ proxy con lista blanca: /api/autenticacion · /api/ia · /api/entrenamiento
      ┌───────────┼────────────────────────┐
      ▼           ▼                        ▼
 auth_service   ia_backend            retrain_api ──► retrain_trabajador
 (JWT RS256)    (predicción,          (cargas CSV,     (entrena, evalúa y
      │          historial)            entrenamientos)  pide la activación)
      │             │  ▲ activación         │                 │
      │             │  └──────────────────────────────────────┘
      └─────────────┴──────► postgres ◄─────┘   (RLS y un usuario por servicio)
```

| Servicio | Responsabilidad |
|---|---|
| `frontend` | Interfaz: portada, ingreso, predicción, historial, datos, entrenamiento y modelos |
| `auth_service` | Registro, inicio de sesión, renovación con rotación, JWT RS256 y JWKS |
| `ia_backend` | Predicción, historial, resultado real y activación verificada de modelos |
| `retrain_service` | API de cargas y entrenamientos, y trabajador que entrena y evalúa |
| `postgres` | Persistencia, seguridad por filas (RLS) y permisos mínimos por servicio |

Más detalle: [arquitectura](docs/arquitectura.md) · [seguridad](docs/seguridad.md) · [base de datos](docs/database.md) · [API](docs/api.md) · [ciclo de vida del modelo](docs/ml-lifecycle.md) · [ficha del modelo](docs/model_card.md) · [decisiones (ADR)](docs/adr/).

## Resultados

El dataset limpio (252.684 productos) se sube en tres partes: 60 %, 30 % y 10 %. Comparación de algoritmos con la primera parte (151.610 productos; 70 % entrenamiento, 15 % validación y 15 % prueba, separados por código de barras):

| Modelo | F1 macro validación | F1 macro prueba | Tamaño | Política qp-2 |
|---|---|---|---|---|
| **LightGBM** | **0,975** | **0,974** | 5,9 MB | Aprobado |
| Árbol de decisión | 0,905 | 0,908 | 0,2 MB | Rechazado: precisión de B 0,828, bajo 0,85 |
| Random Forest | 0,883 | 0,883 | 35,3 MB | Rechazado: F1 bajo 0,90, clases B y C bajo 0,85 y más de 20 MB |

LightGBM reentrenado después de cada parte:

| Datos | Productos | F1 macro validación | F1 macro prueba |
|---|---|---|---|
| 60 % | 151.610 | 0,975 | 0,974 |
| 60 % + 30 % | 227.416 | 0,978 | 0,978 |
| 60 % + 30 % + 10 % | 252.684 | 0,979 | 0,978 |

La métrica principal es el **F1 macro**: da el mismo peso a las cinco clases aunque tengan distinta cantidad de productos. Fuentes: [docs/resultados/metricas_modelos.json](docs/resultados/metricas_modelos.json) y [docs/resultados/evolucion_metricas.json](docs/resultados/evolucion_metricas.json).

## Estructura

```text
ml/entrenamiento_nutriscore.py   script único: contrato de datos, validación, pipeline,
                                 métricas, política de calidad, guardado y carga del modelo
db/                              roles (initdb) y migraciones Alembic (esquema, permisos, RLS)
services/
  comun/                         infraestructura compartida: errores, JWT, JWKS, límites, RLS
  auth_service/app/              rutas · casos_de_uso · dominio · interfaces · repositorios
  ia_backend/app/                igual
  retrain_service/app/           API de cargas y entrenamientos
  retrain_service/trabajador/    bucle de la cola, entrenamiento y activación
frontend/                        Next.js 16 (App Router)
datos/                           los tres CSV de la demo (60 %, 30 % y 10 %)
tests/                           ml · db · auth · ia · entrenamiento · comun · contratos · e2e
docs/                            documentación, ADR, Swagger exportado y esquema SQL
scripts/                         init_env · preparar_csv · export_openapi · backup y restore · probar_e2e
```

## Pruebas

```bash
docker compose -f docker-compose.test.yml up -d --wait   # PostgreSQL efímero
pytest                                                   # 207 pruebas + 4 de punta a punta
ruff check . && mypy services/comun services/auth_service/app services/ia_backend/app services/retrain_service
```

Las pruebas de integración usan PostgreSQL real con el usuario de cada servicio, así que también comprueban la RLS y los permisos. Sin el PostgreSQL de prueba se omiten y muestran el motivo; en la CI (`REQUIERE_INTEGRACION=1`) fallan. La instalación de dependencias está en [LEVANTAR.md](LEVANTAR.md#6-pruebas).

La prueba de punta a punta (`bash scripts/probar_e2e.sh`) levanta un sistema aparte con las imágenes construidas, recorre la demo completa por el proxy del frontend (carga de CSV, entrenamiento, activación, predicción, resultado real, historial de dos usuarios y vuelta a un modelo anterior) y lo borra al terminar. Sin ese sistema, `pytest` la omite. La CI la corre después de construir las imágenes.

## Licencia de los datos

Productos de Open Food Facts bajo la [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
