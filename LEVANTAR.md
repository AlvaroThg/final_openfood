# Cómo levantar el proyecto

Necesitas **Docker Desktop** (con Docker Compose) y **Python 3.11 o superior**. Python solo se usa para crear el archivo `.env`.

## 1. Primera vez

```bash
git clone https://github.com/AlvaroThg/final_openfood.git
cd final_openfood
python scripts/init_env.py          # crea .env con claves aleatorias
docker compose up -d --build        # construye y levanta todo (tarda unos minutos)
```

`init_env.py` muestra **una sola vez** la contraseña del docente (administrador) y la del usuario `lector` de la base de datos. Anótalas. Si las pierdes, están en `.env` (`ADMIN_CONTRASENA` y `CLAVE_BD_LECTOR`).

Cuando `docker compose ps` muestre todos los servicios `healthy`, abre **http://localhost:3000**.

> Si en tu equipo `localhost:3000` abre otra aplicación, usa **http://127.0.0.1:3000** o cambia `PUERTO_FRONTEND` en `.env`.

## 2. Primer entrenamiento (la base empieza vacía)

1. Inicia sesión con `ADMIN_EMAIL` (por defecto `docente@nutriscore.local`) y la contraseña del paso 1.
2. Ve a **Datos** y sube `datos/01_parte_60.csv` (151.610 productos, el 60 % del dataset).
3. Ve a **Entrenar**, elige LightGBM y pulsa **Entrenar**. La pantalla muestra cada etapa mientras avanza.
4. Si el modelo aprueba la política de calidad, se activa solo y ya se puede **Predecir**.
5. Sube `datos/02_parte_30.csv` (el 30 %). El mensaje de carga dice: *se cargaron 75.806 filas exitosamente, 600 filas no fueron cargadas por duplicidad y 200 eran inválidas*. Vuelve a **Entrenar** y compara las métricas en **Modelos**.
6. Sube `datos/03_parte_10.csv` (el 10 % restante: 25.268 nuevas, 600 duplicadas y 200 inválidas) y entrena otra vez.

## 3. Ver la base de datos con TablePlus

```bash
docker compose --profile visor up -d visor_bd
```

| Campo | Valor |
|---|---|
| Host | `127.0.0.1` |
| Puerto | `5433` |
| Usuario | `lector` |
| Contraseña | `CLAVE_BD_LECTOR` del `.env` |
| Base de datos | `nutriscore` |

`lector` solo puede leer y no ve contraseñas ni sesiones.

## 4. Comandos útiles

| Para | Comando |
|---|---|
| Ver el estado | `docker compose ps` |
| Ver los registros de un servicio | `docker compose logs -f ia_backend` |
| Apagar (conserva los datos) | `docker compose down` |
| Respaldo de la base | `bash scripts/backup_db.sh` |
| Restaurar un respaldo | `bash scripts/restore_db.sh backups/<archivo>.dump` |
| Borrar todo y empezar de cero | `docker compose down -v` y borrar `.env` |

## 5. Documentación de la API (Swagger)

| Servicio | Swagger |
|---|---|
| Autenticación | http://localhost:3000/api/autenticacion/docs |
| Predicción | http://localhost:3000/api/ia/docs |
| Datos y entrenamiento | http://localhost:3000/api/entrenamiento/docs |

Cada servicio tiene además `/health`, por ejemplo http://localhost:3000/api/ia/health.

## 6. Pruebas

```bash
python -m venv .venv && .venv/Scripts/activate      # en Linux o macOS: source .venv/bin/activate
pip install -e "ml[dev]"
pip install -c services/constraints.txt fastapi uvicorn pydantic "pyjwt[crypto]" cryptography \
    "pwdlib[argon2]" "psycopg[binary]" psycopg-pool alembic sqlalchemy httpx2 mypy
docker compose -f docker-compose.test.yml up -d --wait   # PostgreSQL de prueba
pytest
docker compose -f docker-compose.test.yml down
```

**Prueba de punta a punta.** Recorre la demo completa por el proxy del frontend: carga de CSV con duplicadas e inválidas, entrenamiento, activación, predicción válida e inválida, resultado real e historial de dos usuarios. Corre sobre un sistema aparte (proyecto `nutriscore_e2e`, puerto 3100) que el script crea y borra al terminar; la base de la demo no se toca.

```bash
docker compose build              # si todavía no construiste las imágenes
bash scripts/probar_e2e.sh        # unos 15 s una vez levantado
```

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `docker compose up` pide variables | Falta el `.env`: ejecuta `python scripts/init_env.py`. |
| Al recargar la página se cierra la sesión | Tu navegador rechaza cookies `Secure` en `http://`. Pon `COOKIE_SEGURA=false` en `.env` y ejecuta `docker compose up -d auth_service`. |
| *Predecir* dice que no hay un modelo activo | Falta el primer entrenamiento, o el modelo no aprobó la política de calidad (ver **Modelos**). |
| `probar_e2e.sh` dice que el puerto ya está en uso | Otro programa usa el 3100: `PUERTO_E2E=3200 bash scripts/probar_e2e.sh`. |
| El entrenamiento falla por memoria | El trabajador tiene un límite de 4 GB (`memory: 4g` de `retrain_trabajador` en `docker-compose.yml`). Súbelo ahí y recrea el contenedor con `docker compose up -d retrain_trabajador`. Si Docker Desktop tiene menos memoria que ese límite, dale más en Settings → Resources. |
