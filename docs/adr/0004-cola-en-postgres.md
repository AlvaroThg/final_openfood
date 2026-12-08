# ADR 0004: Cola de entrenamiento en PostgreSQL (sin Redis ni Celery)

- **Estado:** aceptada
- **Fecha:** 2026-11-18

## Contexto

Un entrenamiento dura minutos y AGENTS.md prohíbe que dependa de una petición HTTP abierta. Se necesita separar la API del worker.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| `BackgroundTasks` de FastAPI | Muere con la API y no deja rastro si se interrumpe |
| Redis + Celery | Dos piezas más que operar para un trabajo a la vez |
| Tabla `retrain_jobs` como cola | — (elegida) |

## Decisión

Se usa la tabla `retrain_jobs` como cola:

- **Toma de trabajos:** `SELECT … FOR UPDATE SKIP LOCKED`.
- **Un trabajo a la vez:** un índice único parcial impide dos trabajos `running` simultáneos.
- **Heartbeat:** el worker lo actualiza cada 15 s.
- **Trabajos huérfanos:** si el heartbeat tiene más de 10 minutos, el trabajo se marca como fallido y **no** se reintenta solo; un admin decide.

## Consecuencias

- No se agrega infraestructura.
- El estado de cada trabajo es auditable con SQL.
- Si en el futuro hubiera mucho volumen o prioridades, habría que pasar a una cola dedicada.

## Actualización (2026-12-08)

La cola sigue en PostgreSQL. La tabla `retrain_jobs` pasó a ser `entrenamientos`, con estados `en_cola`, `entrenando`, `terminado` y `fallido`:

- un índice único parcial permite un solo `entrenando` a la vez, y la API responde 409 `ENTRENAMIENTO_EN_CURSO` si ya hay uno en cola o entrenando;
- el latido (`latido_en`) se actualiza cada 15 s; un pedido sin latido por más de 15 minutos (`ABANDONADO_TRAS_S`, 900 s) se marca como fallido;
- un pedido ya no apunta a un dataset: el trabajador lee de `productos` todas las filas con resultado real ([ADR 0007](0007-modelos-y-datos-en-la-base.md)).
