# Base de datos

PostgreSQL 16. La base **empieza vacía**: el primer dato entra cuando el admin sube un CSV desde la interfaz. El esquema se crea con **Alembic**:

| Ubicación | Contenido |
|---|---|
| `db/initdb/00_roles.sh` | Solo los usuarios de base. Corre una vez, con el volumen vacío. |
| `db/migrations/versions/0001_esquema.py` | Tablas, restricciones, triggers e integridad del ciclo de vida del modelo |
| `db/migrations/versions/0002_seguridad.py` | Permisos, RLS y guardia de quién cambia el estado de un modelo |

## Diagrama

Ocho tablas en tres áreas. La misma información está en [docs/diagramas/modelo-datos.excalidraw](diagramas/modelo-datos.excalidraw) (se abre en https://excalidraw.com con *Open*) y en la página `/entregables/base-de-datos` de la aplicación.

```mermaid
erDiagram
    usuarios ||--o{ sesiones : "inicia"
    usuarios ||--o{ cargas_csv : "sube"
    usuarios ||--o{ productos : "carga o predice"
    usuarios ||--o{ entrenamientos : "pide"
    cargas_csv ||--o{ productos : "aporta filas nuevas"
    cargas_csv ||--o{ filas_rechazadas : "guarda el motivo"
    entrenamientos ||--o| modelos : "produce"
    modelos ||--o{ productos : "predijo"
    modelos ||--o{ historial_modelos : "cambia de estado"

    usuarios {
        uuid id PK
        text email UK "normalizado"
        text nombre
        text contrasena_hash "argon2id"
        text rol "usuario | admin"
        boolean activo
    }
    sesiones {
        uuid id PK
        uuid usuario_id FK
        uuid familia_id "renovaciones de un mismo ingreso"
        char64 token_hash UK "SHA-256, nunca el token"
        timestamptz expira_en
        text motivo_revocacion "rotada | cierre_sesion | reuso_detectado"
    }
    cargas_csv {
        bigint id PK
        uuid usuario_id FK
        text nombre_archivo
        char64 sha256_archivo
        text estado "completada | rechazada"
        int filas_enviadas "= nuevas + duplicadas + invalidas"
        int filas_nuevas
        int filas_duplicadas
        int filas_invalidas
    }
    filas_rechazadas {
        bigint id PK
        bigint carga_id FK
        int numero_fila "línea del archivo"
        text codigo
        text tipo "duplicada | invalida"
        text motivo
    }
    productos {
        bigint id PK
        text origen "carga_csv | prediccion"
        bigint carga_id FK
        uuid usuario_id FK
        text codigo "único por carga_csv"
        float energia_kj "y 17 nutrientes más"
        text grupo_alimento
        char1 nutriscore_real "dato verdadero"
        char1 nutriscore_ia "lo que predijo el modelo"
        real confianza_ia
        jsonb probabilidades_ia
        bigint modelo_id FK
    }
    entrenamientos {
        bigint id PK
        uuid solicitado_por FK
        text algoritmo
        jsonb hiperparametros
        text datos "todos | solo_csv"
        text estado "en_cola | entrenando | terminado | fallido"
        text etapa
        timestamptz latido_en
    }
    modelos {
        bigint id PK "la versión: v1, v2..."
        bigint entrenamiento_id FK
        text estado "candidato ... activo | archivado"
        real f1_macro "validación"
        jsonb metricas
        jsonb decision_calidad
        bytea archivo "el modelo (joblib)"
        char64 archivo_sha256
        jsonb muestra_control
    }
    historial_modelos {
        bigint id PK
        bigint modelo_id FK
        text estado_anterior
        text estado_nuevo
        text usuario_bd
        uuid usuario_id FK
    }
```

## Tablas

| Tabla | Claves e invariantes | Quién escribe |
|---|---|---|
| `usuarios` | email único y normalizado (`CHECK`); rol `usuario` o `admin` | `app_autenticacion` |
| `sesiones` | `token_hash` único (SHA-256); `familia_id`; motivo de cierre (`CHECK`); `reemplazada_por` solo al rotar | `app_autenticacion` |
| `cargas_csv` | `filas_enviadas = nuevas + duplicadas + inválidas` (`CHECK`); una carga rechazada lleva su error | `app_entrenamiento` |
| `filas_rechazadas` | FK a `cargas_csv`; tipo `duplicada` o `invalida`; número de línea ≥ 2 | `app_entrenamiento` |
| `productos` | rangos de cada nutriente y reglas de coherencia (`CHECK`); un código se carga por CSV **una sola vez** (índice único parcial); una fila de CSV trae el grado real y nunca el de la IA, una predicción trae el de la IA y el modelo exacto | `app_entrenamiento` (CSV), `app_ia` (predicciones y resultado real) |
| `entrenamientos` | algoritmo, datos y estado con `CHECK`; **un solo `entrenando`** a la vez (índice único parcial); `fallido` ⇒ `error` | `app_entrenamiento` + RLS |
| `modelos` | FK a `entrenamientos`; estado con `CHECK`; **un solo `activo`** (índice único parcial); un modelo aprobado o activo tiene archivo, hash, métricas, decisión y muestra de control (`CHECK`) | `app_entrenamiento` (crear y evaluar), `app_ia` (solo `estado`) |
| `historial_modelos` | Auditoría de cada cambio de estado: usuario de base, usuario de la app y `solicitud_id` | Solo el trigger (`SECURITY DEFINER`) |

## Triggers

- **`productos_proteger`:** un producto no se edita. La única excepción es escribir **una vez** el resultado real de una predicción.
- **`modelos_integridad`:**
  - un modelo nuevo empieza en `candidato`;
  - solo se permiten estas transiciones: `candidato → evaluando → aprobado | rechazado`, `aprobado → activo` y `activo ⇄ archivado`;
  - la identidad del modelo no cambia y, una vez evaluado, solo puede cambiar su estado.
- **`modelos_quien_cambia_estado`:** solo `app_ia` pone un modelo en `activo` o `archivado`; solo `app_entrenamiento` lo pone en `evaluando`, `aprobado` o `rechazado`.
- **`modelos_auditar_*`:** escriben `historial_modelos`. Ningún servicio puede insertar ni falsificar esa auditoría.

## Usuarios de base y permisos

| Tabla | `app_autenticacion` | `app_ia` | `app_entrenamiento` | `lector` |
|---|---|---|---|---|
| `usuarios` | S I U | S (`id`, `email`, `nombre`) | S (`id`, `email`, `nombre`) | S (sin `contrasena_hash`) |
| `sesiones` | S I U | — | — | — |
| `cargas_csv`, `filas_rechazadas` | — | — | S I | S |
| `productos` | — | S I, U (solo el resultado real) — RLS | S I — RLS | S |
| `entrenamientos` | — | — | S I U — RLS | S |
| `modelos` | — | S, U (`estado`) | S I, U (evaluación y `estado`) | S |
| `historial_modelos` | — | S | S | S |

S = SELECT, I = INSERT, U = UPDATE. **Nadie tiene `DELETE`**: el historial no se borra.

RLS sobre `productos`: con `app_ia`, cada usuario ve y modifica solo sus predicciones (el admin las ve todas); con `app_entrenamiento`, solo un admin carga filas de CSV y solo un admin o el trabajador las leen.

`app_migraciones` es el dueño de todo y solo lo usa el contenedor `migraciones`. Ningún usuario es superusuario ni tiene `BYPASSRLS`. Las pruebas de [tests/db/](../tests/db/) se conectan con cada usuario y verifican los permisos, la RLS, los triggers y las negaciones.

## Ver la base con TablePlus

```bash
docker compose --profile visor up -d visor_bd
```

Conexión PostgreSQL a `127.0.0.1:5433`, base `nutriscore`, usuario `lector` y la contraseña `CLAVE_BD_LECTOR` del `.env`. `lector` solo lee y no ve contraseñas ni sesiones.

## Migraciones

```bash
docker compose run --rm migraciones          # aplica las pendientes (también corre al levantar)
```

- Cada migración tiene `downgrade`. [tests/db/test_migraciones.py](../tests/db/test_migraciones.py) prueba `upgrade → downgrade → upgrade` y que el esquema quede igual.
- **Un cambio de esquema = una migración nueva.** No se edita una migración ya aplicada en una base con datos, ni se corrige la base a mano. La reescritura de `0001` y `0002` para la versión 2 se explica en [ADR 0007](adr/0007-modelos-y-datos-en-la-base.md).
- Antes de una migración destructiva se hace un respaldo (`scripts/backup_db.sh`).

## Respaldos

| Script | Qué hace |
|---|---|
| `scripts/backup_db.sh` | `pg_dump` en formato custom y verifica el archivo con `pg_restore --list` |
| `scripts/restore_db.sh` | `pg_restore --clean --single-transaction`; pide confirmación |

**Restauración probada con el esquema actual (08/12/2026),** sobre un sistema aparte (`-p nutriscore_e2e`) para no tocar la demo:

1. Se cargó la base con `scripts/probar_e2e.sh`: 30.101 productos, 250 filas rechazadas, un modelo LightGBM activo y predicciones de dos usuarios.
2. `backup_db.sh` generó un respaldo de 7,9 MB, que incluye el modelo guardado como bytes.
3. Se borraron los volúmenes (`down -v`), se levantó una base nueva y vacía, se detuvieron los servicios que escriben y se ejecutó `restore_db.sh`.
4. Antes y después coinciden las cantidades de filas de las 8 tablas, el SHA-256 del modelo activo, las 8 políticas RLS, las 2 tablas con `FORCE ROW LEVEL SECURITY`, los 5 triggers, el dueño de las tablas y la versión de Alembic.
5. Con los servicios de nuevo arriba, `ia_backend` cargó y verificó el modelo, el admin inició sesión y predijo, y vio las predicciones de antes.

Para usarlo con ese sistema aparte: `COMPOSE="docker compose -p nutriscore_e2e --env-file <archivo>" bash scripts/backup_db.sh`.

## Esquema en SQL

[docs/database/schema.sql](database/schema.sql) tiene el esquema completo: tablas, índices, funciones, triggers, permisos y políticas RLS. Siempre sale de las migraciones, no de una base editada a mano:

```bash
bash scripts/export_schema.sh
```

El script levanta un PostgreSQL efímero con los mismos usuarios que producción, aplica las migraciones desde cero, vuelca el esquema con `pg_dump --schema-only` y borra la base temporal.
