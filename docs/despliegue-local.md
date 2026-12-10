# Ejecución local con Docker Compose

El sistema corre en local, en cualquier computadora con Docker. No se publica en internet: no hay dominio, TLS público ni Dokploy ([ADR 0005](adr/0005-ejecucion-local.md)). Los pasos para la primera vez están en [LEVANTAR.md](../LEVANTAR.md); este documento explica qué pasa por dentro y cómo operarlo.

## Orden de arranque

`docker compose up -d --build` levanta los servicios en este orden; cada uno espera a que el anterior esté sano:

| Servicio | Qué hace | Termina |
|---|---|---|
| `postgres` | Crea los usuarios de base con `db/initdb/00_roles.sh` (solo con el volumen vacío) | No |
| `migraciones` | Aplica las migraciones de Alembic con `app_migraciones` | Sí |
| `generar_clave` | Crea la clave privada RSA del JWT en el volumen `claves_jwt` (solo si no existe) | Sí |
| `auth_service` | Crea la cuenta del docente (`ADMIN_EMAIL`) si no existe | No |
| `ia_backend` | Carga el modelo activo, si hay uno; si no, responde `sin_modelo` | No |
| `retrain_api`, `retrain_trabajador` | API de cargas y entrenamientos; el trabajador revisa la cola cada 5 s | No |
| `frontend` | Interfaz y proxy en `127.0.0.1:3000` | No |

La base empieza **vacía**: no hay dataset ni modelo hasta que el admin sube un CSV y entrena desde la interfaz.

## Salud

Cada servicio tiene un `healthcheck` de Docker:

- los servicios HTTP piden su `/health` cada pocos segundos;
- el trabajador escribe `/tmp/trabajador.vivo` en cada vuelta del bucle y en cada latido mientras entrena; Docker lo da por caído si pasan más de 120 s sin escribirlo;
- el frontend pide `/`.

`docker compose ps` muestra el estado. El **Panel** de la aplicación consulta `/health` de los tres servicios y lo muestra.

## Operación

| Tarea | Cómo |
|---|---|
| Ver el estado | `docker compose ps` |
| Registros (JSON, con `solicitud_id`) | `docker compose logs -f ia_backend` |
| Cargar datos | Interfaz → **Datos** → subir CSV |
| Entrenar | Interfaz → **Entrenar** |
| Activar un modelo o volver a uno anterior | Interfaz → **Modelos** → *Activar* |
| Ver la base con TablePlus | `docker compose --profile visor up -d visor_bd` ([docs/database.md](database.md#ver-la-base-con-tableplus)) |
| Respaldo | `bash scripts/backup_db.sh` → `backups/nutriscore_<fecha>.dump` |
| Restaurar | `bash scripts/restore_db.sh backups/<archivo>.dump` |
| Detener (conserva los datos) | `docker compose down` |
| Borrar todo, datos incluidos | `docker compose down -v` y después borrar `.env` |

Un respaldo de PostgreSQL lo incluye todo: usuarios, productos, predicciones, modelos (el archivo de cada modelo está en la base) e historial.

## Recursos

Límites de memoria definidos en `docker-compose.yml`:

| Servicio | Límite | Pico medido | Por qué |
|---|---|---|---|
| `postgres` | 1 GB | 187 MB | Inserciones masivas de la primera carga |
| `auth_service` | 256 MB | 52 MB | Solo cuentas y tokens |
| `ia_backend` | 768 MB | 171 MB | Un modelo en memoria (LightGBM ocupa 5,9 MB en disco) |
| `retrain_api` | 2 GB | 531 MB | Lee y valida un CSV de hasta 64 MB con pandas |
| `retrain_trabajador` | 4 GB | 424 MB | Entrena con todas las filas de la base |
| `frontend` | 512 MB | 83 MB | Next.js en modo producción |

**Cómo se midió (08/12/2026).** En un sistema aparte (`-p nutriscore_e2e`), con `docker stats` cada 2 a 3 segundos, mientras se hacía la demo completa con los dos CSV de entonces (antes de partir el dataset en tres):

- carga de un CSV de 247.684 filas: 31,6 s;
- carga de un CSV de 6.000 filas: 1,3 s;
- entrenamiento de LightGBM con las 252.684 filas, más evaluación, guardado y activación: 44,5 s;
- 50 predicciones.

El pico más alto respecto del límite es el de `retrain_api` al validar el CSV inicial: 26 %. Los límites no se bajaron por dos motivos. El muestreo cada 2 o 3 segundos puede perder picos cortos, y un CSV más grande (hasta 64 MB) o más datos de entrenamiento suben el consumo.

Si el trabajador se queda sin memoria, muere solo ese contenedor: la predicción sigue funcionando y, al reiniciarse, el entrenamiento en curso se marca como fallido (no tiene latido reciente).

> Los límites no se midieron con `docker stats` durante un entrenamiento completo. El de 4 GB alcanzó para entrenar LightGBM con las 252.684 filas en este equipo; con más datos puede hacer falta subirlo.

## Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `docker compose up` pide variables | Falta el `.env`: `python scripts/init_env.py` |
| Al recargar la página se pierde la sesión | El navegador rechaza cookies `Secure` en `http://`. Pon `COOKIE_SEGURA=false` en `.env` y `docker compose up -d auth_service` |
| **Predecir** dice que no hay un modelo activo | Falta el primer entrenamiento, o el modelo fue rechazado por la política de calidad (ver **Modelos**) |
| `ia_backend` no queda sano (`MODELO_NO_CARGADO`) | El modelo activo no pasó la verificación (hash, librerías o muestra de control). El frontend espera a que `ia_backend` esté sano, así que primero arráncalo sin esperar: `docker compose up -d --no-deps frontend`. Después activa otro modelo desde **Modelos** |
| La carga de un CSV falla con `ARCHIVO_RECHAZADO` | Faltan columnas obligatorias o el archivo no está en UTF-8. El motivo exacto aparece en la interfaz |
| `localhost:3000` abre otra aplicación | Otro programa usa el puerto. Usa `127.0.0.1:3000` o cambia `PUERTO_FRONTEND` en `.env` |
