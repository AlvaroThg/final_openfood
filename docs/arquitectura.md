# Arquitectura

## Servicios

Cada servicio es un proceso con un solo motivo de cambio. Se comunican **solo por HTTP** dentro de la red interna de Docker, y cada uno entra a PostgreSQL con **su propio usuario**, que tiene solo los permisos que necesita.

| Servicio | Hace | No hace |
|---|---|---|
| `frontend` (Next.js) | Interfaz y proxy de rutas explícitas | Reglas de negocio, acceso a la base, guardar tokens en `localStorage` |
| `auth_service` (FastAPI) | Cuentas, contraseñas (argon2id), sesiones, firma de JWT RS256, JWKS y tokens de servicio | Predecir ni conocer modelos |
| `ia_backend` (FastAPI) | Validar la entrada, predecir, guardar el historial y el resultado real, activar modelos **aprobados** después de verificarlos | Entrenar ni crear modelos |
| `retrain_api` (FastAPI) | Recibir CSV, validarlos fila por fila contra la base y encolar entrenamientos (solo admin) | Entrenar dentro de una petición |
| `retrain_trabajador` | Tomar pedidos de la cola, entrenar, evaluar con la política de calidad, guardar el modelo y **pedir** su activación | Activar ni atender predicciones |
| `postgres` | Persistencia, integridad (`CHECK`, claves foráneas, triggers) y RLS | — |

Dos contenedores corren una sola vez al arrancar:

- `migraciones`: aplica las migraciones de Alembic con el usuario `app_migraciones`;
- `generar_clave`: crea la clave privada del JWT dentro del volumen `claves_jwt`, que solo monta `auth_service`.

Uno es opcional: `visor_bd` (perfil `visor`) reenvía `127.0.0.1:5433` a PostgreSQL para abrir la base con TablePlus como `lector`.

```text
                         127.0.0.1:3000
 navegador ────────────► frontend ── red "externa" (la única con puerto publicado)
                           │ proxy:  /api/autenticacion/auth/{registro,iniciar-sesion,...}
                           │         /api/ia/{predicciones*,modelo/*,admin/modelos*}
                           │         /api/entrenamiento/{cargas*,datos/resumen,entrenamientos*}
 ══════════════════════════╪════════ red "interna" (internal: sin salida ni puertos) ══════
           ┌───────────────┼────────────────────┐
           ▼               ▼                    ▼
     auth_service      ia_backend ◄───────── retrain_trabajador ◄── cola ── retrain_api
      │  JWKS ───────►  │ (verifica)    POST /interno/modelos/{id}/activar
      │                 │               (token de servicio, audiencia nutriscore-interno)
      ▼                 ▼                       ▼
    ┌──────────────────────────────────────────────────────────────────┐
    │ postgres · app_autenticacion · app_ia · app_entrenamiento · RLS │
    └──────────────────────────────────────────────────────────────────┘
      volúmenes: datos_postgres · claves_jwt (solo auth_service)
```

No hay volúmenes de modelos ni de datasets: los productos, los modelos (archivo joblib en `modelos.archivo`) y sus métricas están en PostgreSQL ([ADR 0007](adr/0007-modelos-y-datos-en-la-base.md)).

## Código compartido

**`ml/entrenamiento_nutriscore.py`** es el único lugar con las reglas de los datos y del modelo:

- las columnas, sus rangos y las reglas de coherencia entre nutrientes;
- la validación de cada fila de un CSV (nueva, duplicada o inválida) y el mensaje de carga;
- la división 70/15/15 por código de barras, el pipeline y los hiperparámetros permitidos;
- las métricas, la política de calidad y el guardado y la carga verificada del modelo.

Lo usan `retrain_service` (al cargar CSV y al entrenar) e `ia_backend` (al validar y predecir). Así lo que se valida al cargar un CSV es exactamente lo que se valida al predecir.

**`services/comun`** contiene la infraestructura que comparten los servicios: registros en JSON, `X-Request-ID`, formato de errores en español, verificación de JWT, cliente JWKS, limitador de peticiones y transacciones con el contexto de RLS. No tiene reglas de negocio.

## Organización interna de cada servicio

| Carpeta | Contenido |
|---|---|
| `dominio/` | Entidades, reglas y errores del negocio. No depende de FastAPI ni de PostgreSQL. |
| `casos_de_uso/` | Lo que el servicio sabe hacer. Depende de interfaces, no de implementaciones. |
| `interfaces/` | Los contratos (`Protocol`) que piden los casos de uso: repositorios y servicios externos. |
| `repositorios/`, `adaptadores/` | Las implementaciones: PostgreSQL, argon2, RS256 y HTTP saliente. |
| `rutas/`, `esquemas/` | FastAPI: rutas, autorización por rol, validación y traducción de errores. |
| `contenedor.py` | El único lugar que arma las piezas concretas. |

Por esta separación, las pruebas pueden armar cada servicio contra la base de prueba con otra forma de verificar tokens, sin tocar el resto del código (`tests/helpers/servicios.py`).

## Flujos

### Inicio de sesión

1. `POST /api/autenticacion/auth/iniciar-sesion` devuelve un token de acceso de 15 minutos en el cuerpo y deja el token de renovación en una cookie `httpOnly; SameSite=Strict` limitada a la ruta de autenticación.
2. El frontend guarda el token de acceso **solo en memoria**.
3. Si una llamada recibe 401 porque el token venció, el cliente hace un único `POST .../auth/renovar-sesion` (compartido entre llamadas simultáneas) y repite la llamada.
4. Cada renovación cambia la cookie. Si alguien presenta una cookie ya usada, se cierra toda la sesión ([ADR 0002](adr/0002-jwt-rs256-y-refresh-rotado.md)).

### Carga de un CSV

1. El admin sube el archivo desde **Datos**. El proxy lo reenvía como `text/csv` a `POST /api/entrenamiento/cargas` (hasta 64 MB).
2. `retrain_api` lee el archivo y, con `validar_filas`, clasifica cada fila:
   - **inválida**: falta un dato obligatorio, un valor está fuera de su rango o los nutrientes son imposibles;
   - **duplicada**: el código de barras ya se cargó en un CSV anterior, o se repite dentro del mismo archivo (los códigos escritos en predicciones no cuentan);
   - **nueva**: todo lo demás.
3. En una sola transacción guarda la carga en `cargas_csv`, las filas nuevas en `productos` y las rechazadas, con su motivo, en `filas_rechazadas`. El archivo no se guarda.
4. Responde con los contadores y el mensaje: *Se enviaron N filas para carga: se cargaron X filas exitosamente, Y filas no fueron cargadas por duplicidad y Z eran inválidas.*

Un índice único parcial sobre `productos (codigo) WHERE origen = 'carga_csv'` garantiza en la base que un código no se cargue dos veces.

### Predicción

1. El frontend envía `POST /api/ia/predicciones`.
2. `ia_backend` verifica el JWT con el JWKS en caché (firma, `iss`, `aud`, `exp` y rol).
3. Pydantic valida rangos y tipos, y `validar_entrada` aplica las reglas de coherencia. Si fallan → 422 con el motivo en español.
4. Se ejecuta `predict_proba` con el modelo activo que está en memoria.
5. En una transacción con el usuario fijado para la RLS, se guarda el producto con el grado de la IA, la confianza, las probabilidades y el **id exacto del modelo**. Si la base no responde → 503: no se entrega una predicción sin registrarla.
6. Más tarde el usuario puede escribir el **resultado real** una sola vez (`PUT .../resultado-real`). Desde ese momento la fila también sirve para entrenar.

### Entrenamiento y activación

1. Un admin pide un entrenamiento (`POST /api/entrenamiento/entrenamientos`). La API responde `202` y el pedido queda `en_cola`.
2. El trabajador lo toma con `FOR UPDATE SKIP LOCKED` y marca un latido cada 15 s. Si el trabajador muere, al volver a arrancar marca como fallidos los pedidos sin latido reciente.
3. Lee de la base **todas las filas con Nutri-Score real**: las de los CSV y las predicciones a las que el usuario les escribió el resultado real (o solo las de CSV, si así se pidió).
4. Divide 70/15/15 por código de barras, entrena con *entrenamiento*, decide con *validación* e informa *prueba*.
5. Comprueba que el modelo guardado y vuelto a cargar predice exactamente igual, y mide el modelo activo con el mismo conjunto de validación.
6. Aplica la política de calidad `qp-2` y guarda el modelo como `aprobado` o `rechazado`, con su archivo, hash, métricas y decisión.
7. Si quedó aprobado y se pidió activarlo, obtiene un token de servicio y llama a `POST /interno/modelos/{id}/activar` (60 s por intento, hasta 3 intentos, solo ante errores transitorios).
8. `ia_backend` activa:
   1. verifica que el modelo esté `aprobado` o `archivado`;
   2. comprueba el SHA-256 **antes** de deserializar, las versiones exactas de las librerías y la muestra de control;
   3. en una transacción archiva el modelo activo y activa el nuevo;
   4. cambia la referencia en memoria.

   Si algo falla, sigue usando el modelo anterior.
9. Volver atrás: un admin activa un modelo `archivado` desde **Modelos**.

## Decisiones

Están en [`docs/adr/`](adr/):

| ADR | Tema |
|---|---|
| [0001](adr/0001-servicios-monorepo.md) | Servicios y monorepo |
| [0002](adr/0002-jwt-rs256-y-refresh-rotado.md) | JWT RS256 y renovación rotada |
| [0003](adr/0003-rls-y-roles-por-servicio.md) | RLS y un usuario de base por servicio |
| [0004](adr/0004-cola-en-postgres.md) | Cola de entrenamiento en PostgreSQL |
| [0005](adr/0005-ejecucion-local.md) | Ejecución local |
| [0006](adr/0006-proxy-en-el-frontend.md) | Proxy en el frontend |
| [0007](adr/0007-modelos-y-datos-en-la-base.md) | Modelos y datos en la base, carga de CSV desde la interfaz |
