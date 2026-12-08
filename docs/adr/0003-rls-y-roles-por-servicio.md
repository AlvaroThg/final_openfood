# ADR 0003: RLS nativa y un usuario de base de datos por servicio

- **Estado:** aceptada
- **Fecha:** 2026-11-18

## Contexto

Las predicciones pertenecen a un usuario y AGENTS.md pide aislarlas incluso si el frontend manipula identificadores. También exige mínimo privilegio por servicio.

## Alternativas

1. **Filtrar solo en el código (`WHERE user_id`):** un olvido expone datos ajenos.
2. **Usar un único usuario de base de datos para todo:** un servicio comprometido lo puede todo.
3. **Combinar filtro explícito, RLS forzada y usuarios separados.**

## Decisión

Opción 3, con estos elementos:

- **Usuarios:** `app_auth`, `app_ia` y `app_retrain`. Ninguno es superusuario, ni dueño de una tabla, ni tiene `BYPASSRLS`. El dueño es `app_migrator`, que solo usa el contenedor `migrate`.
- **RLS:** en `predictions` y `retrain_jobs`, con `FORCE ROW LEVEL SECURITY`.
- **Contexto:** se fija por transacción con `set_config(..., true)`.
- **Triggers:**
  - auditan cada cambio de estado de un modelo;
  - restringen quién puede activar un modelo (solo `app_ia`) y quién puede aprobarlo (solo `app_retrain`).

## Consecuencias

- **Errores del código:** la RLS los cubre, como un filtro olvidado o un ID manipulado.
- **Servicio comprometido:** la RLS no lo detiene, porque ese servicio puede fijar otro `app.user_id`. Lo limitan los permisos mínimos.
- **Transacciones:** cada consulta corre dentro de una transacción con el contexto fijado, lo que agrega un *round-trip* más por transacción.

## Actualización (2026-12-08)

La decisión se mantiene con el esquema de la versión 2:

- **Usuarios de base:** `app_autenticacion`, `app_ia`, `app_entrenamiento` y uno nuevo, `lector`, de solo lectura, para abrir la base con TablePlus. El dueño es `app_migraciones`, que solo usa el contenedor `migraciones`.
- **RLS:** en `productos` (antes `predictions`) y `entrenamientos` (antes `retrain_jobs`), con `FORCE ROW LEVEL SECURITY`. El contexto se fija con `app.usuario_id`, `app.rol` y `app.solicitud_id`.
- `productos` guarda tanto las filas de CSV como las predicciones; las políticas separan los dos casos: con `app_ia` cada usuario ve solo sus predicciones, y con `app_entrenamiento` solo un admin carga filas de CSV.
- Los triggers siguen restringiendo quién activa un modelo (solo `app_ia`) y quién lo evalúa (solo `app_entrenamiento`).

[tests/db/](../../tests/db/) se conecta con cada usuario y prueba el aislamiento, los permisos y los triggers.
