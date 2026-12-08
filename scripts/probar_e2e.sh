#!/usr/bin/env bash
# Prueba de punta a punta sobre un sistema APARTE, que se crea y se borra solo:
#   bash scripts/probar_e2e.sh
# Usa las imágenes ya construidas (docker compose build) con otro nombre de proyecto, así que sus
# volúmenes son otros y la base de la demo no se toca. Variables opcionales:
#   PUERTO_E2E (3100)   PYTHON (python)
set -euo pipefail

PROYECTO=nutriscore_e2e
PUERTO=${PUERTO_E2E:-3100}
PYTHON=${PYTHON:-python}
temporal=$(mktemp -d)
entorno="$temporal/e2e.env"
compose() { docker compose -p "$PROYECTO" --env-file "$entorno" "$@"; }

limpiar() {
  compose down -v --remove-orphans > /dev/null 2>&1 || true
  rm -rf "$temporal"
}
trap limpiar EXIT

"$PYTHON" scripts/init_env.py --salida "$entorno" --admin-email admin-e2e@prueba.local > /dev/null
PUERTO_FRONTEND=$PUERTO compose up -d --wait

valor() { grep "^$1=" "$entorno" | cut -d= -f2-; }
REQUIERE_E2E=1 \
E2E_URL="http://127.0.0.1:$PUERTO" \
E2E_ADMIN_EMAIL=$(valor ADMIN_EMAIL) \
E2E_ADMIN_CONTRASENA=$(valor ADMIN_CONTRASENA) \
  "$PYTHON" -m pytest tests/e2e -m e2e "$@"
