# API

Cada servicio publica su especificación OpenAPI en `/openapi.json`, su Swagger en `/docs` y su estado en `/health`. Desde el navegador todo pasa por el proxy del frontend, que agrega un prefijo por servicio:

| Prefijo | Servicio | Swagger |
|---|---|---|
| `/api/autenticacion` | `auth_service` | http://localhost:3000/api/autenticacion/docs |
| `/api/ia` | `ia_backend` | http://localhost:3000/api/ia/docs |
| `/api/entrenamiento` | `retrain_api` | http://localhost:3000/api/entrenamiento/docs |

En Swagger, el botón **Authorize** recibe el `token_acceso` que devuelve `/auth/iniciar-sesion`. Una copia que no necesita el sistema levantado está en [docs/swagger/](swagger/) (`python scripts/export_openapi.py` la regenera).

## Formato de error (común a todos los servicios)

```json
{"error": {"codigo": "ENTRADA_INVALIDA", "mensaje": "Los datos del producto no son válidos.",
           "solicitud_id": "…", "detalles": [{"mensaje": "Las grasas saturadas superan a las grasas totales"}]}}
```

- `codigo` es estable: es el contrato con el frontend. `mensaje` está en español y se puede mostrar tal cual.
- `detalles` aparece en las validaciones (422). En los errores de Pydantic cada detalle trae `campo`, `mensaje` y `tipo`. Nunca repite el valor recibido.
- Cada respuesta lleva la cabecera `X-Request-ID`. Si llega una válida se reutiliza, y así una operación se puede seguir de un servicio a otro en los registros.
- Comunes a todos: 401 `FALTA_TOKEN`, `TOKEN_INVALIDO` o `TOKEN_EXPIRADO`; 403 `SIN_PERMISO`; 404 `NO_ENCONTRADO`; 422 `DATOS_INVALIDOS`; 429 `DEMASIADAS_PETICIONES`; 503 `BASE_NO_DISPONIBLE` o `AUTENTICACION_NO_DISPONIBLE`.

## auth_service — `/api/autenticacion`

| Método | Ruta | Acceso | Respuesta |
|---|---|---|---|
| POST | `/auth/registro` | Público (10 por hora por IP) | `201 {id, email, nombre, rol}` · 409 `EMAIL_YA_REGISTRADO` · 422 `EMAIL_INVALIDO`, `NOMBRE_INVALIDO`, `CONTRASENA_DEBIL` |
| POST | `/auth/iniciar-sesion` | Público (5 por minuto por email, 20 por IP) | `200 {token_acceso, expira_en_s}` y cookie de sesión · 401 `CREDENCIALES_INVALIDAS` |
| POST | `/auth/renovar-sesion` | Cookie | `200` y cookie nueva · 401 `SESION_INVALIDA` o `SESION_REUTILIZADA` |
| POST | `/auth/cerrar-sesion` | Cookie | `204` (se puede repetir) |
| GET | `/auth/usuario-actual` | Token | `{id, email, nombre, rol}` |
| POST | `/auth/token-servicio` | Interno, no pasa por el proxy | Token de servicio · 401 `CLIENTE_INVALIDO` |
| GET | `/.well-known/jwks.json` | Interno, no pasa por el proxy | `{keys: [{kty, n, e, kid, alg, use}]}` |
| GET | `/health` | Público | `{estado, servicio, base_de_datos}` · 503 si no llega a la base |

## ia_backend — `/api/ia`

| Método | Ruta | Acceso | Respuesta |
|---|---|---|---|
| GET | `/modelo/esquema` | Público | Nutrientes (columna, etiqueta, unidad, rango, obligatorio), grupos de alimento y grados |
| GET | `/modelo/activo` | Usuario o admin | Ficha del modelo activo · 404 `SIN_MODELO_ACTIVO` |
| POST | `/predicciones` | Usuario o admin (60 por minuto por usuario) | `201` con grado, confianza, probabilidades y el modelo exacto · 422 `ENTRADA_INVALIDA` · 503 `SIN_MODELO_ACTIVO` |
| GET | `/predicciones?pagina&por_pagina&pendientes&todas` | Usuario o admin | Historial propio; `todas=true` solo para admin; `pendientes=true` solo las que no tienen resultado real |
| GET | `/predicciones/resumen` | Usuario o admin | Cuántas acertó la IA según los resultados reales |
| GET | `/predicciones/{id}` | Dueño o admin | Una predicción · 404 `PREDICCION_NO_ENCONTRADA` (también si es de otro usuario) |
| PUT | `/predicciones/{id}/resultado-real` | Dueño | `{nutriscore_real}` → la predicción con `acierto` · 409 `RESULTADO_REAL_YA_REGISTRADO` |
| GET | `/admin/modelos` | Admin | Todos los modelos con estado, F1 y decisión |
| GET | `/admin/modelos/{id}` | Admin | Métricas completas, decisión de calidad e historial de estados |
| POST | `/admin/modelos/{id}/activar` | Admin | Activa o vuelve a un modelo anterior · 404 `MODELO_NO_ENCONTRADO` · 409 `MODELO_NO_ACTIVABLE` · 422 `MODELO_NO_CONFIABLE` |
| POST | `/interno/modelos/{id}/activar` | Token de servicio (`retrain_service`), no pasa por el proxy | Igual que la anterior; si el modelo ya está activo no cambia nada |
| GET | `/health` | Público | `estado` = `ok` (con el modelo activo) o `sin_modelo` (base recién creada) · 503 `MODELO_NO_CARGADO` si el modelo activo no pasó la verificación |

## retrain_api — `/api/entrenamiento` (todo requiere rol admin)

| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/cargas?nombre_archivo=datos.csv` | Cuerpo `text/csv` (hasta 64 MB). `201` con `filas_enviadas`, `filas_nuevas`, `filas_duplicadas`, `filas_invalidas` y `mensaje` · 422 `ARCHIVO_RECHAZADO` o `NOMBRE_DE_ARCHIVO_INVALIDO` · 413 `ARCHIVO_DEMASIADO_GRANDE` · 400 `SUBIDA_INTERRUMPIDA` |
| GET | `/cargas?pagina&por_pagina` | Historial de cargas |
| GET | `/cargas/{id}` | Una carga · 404 `CARGA_NO_ENCONTRADA` |
| GET | `/cargas/{id}/rechazadas?tipo&pagina&por_pagina` | Filas no cargadas con su número de línea y motivo; `tipo` = `duplicada` o `invalida` |
| GET | `/datos/resumen` | Productos de CSV, predicciones, predicciones con resultado real, filas para entrenar y su distribución por grado |
| GET | `/entrenamientos/opciones` | Algoritmos, hiperparámetros con rango y valor por defecto, y la política de calidad |
| POST | `/entrenamientos` | `{algoritmo, hiperparametros, datos, activar_si_aprueba}` → `202` en cola · 422 `OPCIONES_INVALIDAS` o `DATOS_INSUFICIENTES` · 409 `ENTRENAMIENTO_EN_CURSO` |
| GET | `/entrenamientos` | Últimos entrenamientos |
| GET | `/entrenamientos/{id}` | Estado (`en_cola`, `entrenando`, `terminado`, `fallido`), etapa y modelo resultante · 404 `ENTRENAMIENTO_NO_ENCONTRADO` |
| GET | `/health` | Público. Estado del servicio y de la base |

## Pruebas del contrato

- [tests/contratos/](../tests/contratos/) comprueba que la API de predicción acepte exactamente las columnas, obligatorios y rangos del modelo, y que el Swagger publicado tenga las rutas principales.
- [tests/comun/test_tokens.py](../tests/comun/test_tokens.py) fija el formato del JWT.
- [tests/contratos/test_tipos_frontend.py](../tests/contratos/test_tipos_frontend.py) compara cada interfaz de `frontend/src/lib/tipos.ts` con el esquema Pydantic que la respalda: si un campo aparece o desaparece de un lado y no del otro, la prueba falla y dice cuál.
- Las pruebas de [tests/auth/](../tests/auth/), [tests/ia/](../tests/ia/) y [tests/entrenamiento/](../tests/entrenamiento/) llaman a cada ruta contra PostgreSQL real, incluidos los casos negativos.
- [tests/e2e/](../tests/e2e/) llama a las rutas **por el proxy del frontend**, con los servicios en Docker: confirma que los prefijos, los códigos de error, los permisos por rol y el `X-Request-ID` llegan iguales al navegador, y que las rutas internas (`/interno/...`, `/auth/token-servicio`, JWKS) no se pueden alcanzar desde afuera.
