# ADR 0007: Modelos y datos en la base; carga de CSV desde la interfaz

- **Estado:** aceptada (reemplaza la parte de volúmenes de [ADR 0001](0001-servicios-monorepo.md) y la cola por datasets de [ADR 0004](0004-cola-en-postgres.md))
- **Fecha:** 2026-12-08

## Contexto

En la versión 1, el dataset se preparaba fuera del sistema (un notebook generaba un parquet), se registraba con un contenedor `bootstrap` y los modelos se guardaban como archivos en un volumen de Docker. En la revisión, el docente pidió:

1. que la base empiece vacía y el primer entrenamiento se haga subiendo un CSV desde la interfaz;
2. que todos los registros estén en la base de datos, no en archivos;
3. que cada carga se valide fila por fila contra la base y muestre cuántas filas se cargaron, cuántas eran duplicadas y cuántas inválidas;
4. que cada predicción guarde el resultado de la IA y el resultado real que escribe el usuario;
5. que el entrenamiento use tanto las filas del CSV como las predicciones con resultado real.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Seguir con archivos y sumar una tabla de índice | Contradice el punto 2; dos fuentes de verdad que pueden desincronizarse |
| Guardar el CSV completo en la base y procesarlo después | Duplica cada fila y no permite contar duplicados contra lo ya cargado |
| Una tabla por origen (`filas_csv` y `predicciones`) | El entrenamiento tendría que unir dos tablas con columnas iguales |
| Una tabla `productos` con `origen` y dos columnas de resultado | — (elegida) |

## Decisión

- **Una sola tabla `productos`** con los nutrientes y dos resultados: `nutriscore_real` (dato verdadero) y `nutriscore_ia` (lo que predijo el modelo, con `modelo_id`). Un `CHECK` exige que las filas de CSV traigan el real y nunca el de la IA, y que las predicciones traigan el de la IA, sus probabilidades y el modelo.
- **Duplicado = mismo código de barras.** Un índice único parcial `productos (codigo) WHERE origen = 'carga_csv'` lo garantiza en la base; la validación además detecta códigos repetidos dentro del mismo archivo.
- **El CSV no se guarda.** Se guardan sus filas válidas en `productos`, las rechazadas con su motivo en `filas_rechazadas` y su SHA-256 en `cargas_csv`. La carga entera es una transacción.
- **El modelo se guarda en `modelos.archivo` (`bytea`)** junto con su SHA-256, las versiones de las librerías y una muestra de control. `ia_backend` verifica las tres cosas antes de usarlo.
- **Entrenar con lo que hay en la base:** todas las filas con `nutriscore_real`, o solo las de CSV si el admin lo elige.
- **Las migraciones se reescribieron** (`0001_esquema` y `0002_seguridad`) en lugar de agregar una migración sobre el esquema anterior: no había datos en uso que conservar y el esquema anterior tenía otro idioma y otra forma.

## Consecuencias

- Una sola fuente de verdad: un respaldo de PostgreSQL incluye datos, modelos e historial.
- Desaparecen los volúmenes `models` y `datasets` y el contenedor `bootstrap`.
- La base crece con cada modelo (unos 6 MB por un LightGBM). La política de calidad limita el tamaño a 20 MB.
- PostgreSQL no permite `COPY` directo a una tabla con RLS: la carga copia a una tabla temporal y desde ahí inserta con `INSERT ... SELECT`, que sí pasa por las políticas.
- La versión 2 usa volúmenes con otros nombres (`datos_postgres` y `claves_jwt`), así que arranca con una base vacía aunque existan los de la versión 1. Los volúmenes viejos (`pgdata`, `models`, `datasets` y `jwt_keys`) quedan sin uso y se pueden borrar con `docker volume rm`.
