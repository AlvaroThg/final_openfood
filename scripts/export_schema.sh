#!/usr/bin/env bash
# Genera docs/database/schema.sql, el esquema completo de la base de datos.
#
# Procedimiento: levanta un PostgreSQL efímero con los mismos roles que producción, aplica las
# migraciones de Alembic desde cero y vuelca el esquema con pg_dump. Así el archivo siempre
# corresponde a las migraciones y no a una base editada a mano.
#
#   bash scripts/export_schema.sh
#
# Requiere Docker y el entorno virtual con alembic instalado (pip install -r db/requirements.txt
# -c services/constraints.txt). En Windows usa Git Bash.
set -euo pipefail

cd "$(dirname "$0")/.."
COMPOSE="docker compose -f docker-compose.test.yml"
DB="nutriscore_schema_export"
PY=".venv/Scripts/python"
[ -x "$PY" ] || PY=".venv/bin/python"
ALEMBIC="${PY%python}alembic"

# Si el PostgreSQL de prueba ya estaba levantado (por ejemplo, para correr pytest), se deja
# levantado; si lo levanta este script, lo apaga. La base temporal se borra aunque algo falle.
ya_estaba=$($COMPOSE ps --status running -q postgres 2>/dev/null || true)
limpiar() {
  $COMPOSE exec -T postgres psql -U postgres -qc "DROP DATABASE IF EXISTS $DB WITH (FORCE)" \
    > /dev/null 2>&1 || true
  [ -n "$ya_estaba" ] || $COMPOSE down
}
trap limpiar EXIT

$COMPOSE up -d --wait
$COMPOSE exec -T postgres psql -U postgres -qc "DROP DATABASE IF EXISTS $DB WITH (FORCE)"
$COMPOSE exec -T postgres psql -U postgres -qc "CREATE DATABASE $DB OWNER app_migraciones"

(cd db && URL_BD_MIGRACIONES="postgresql://app_migraciones:test-migraciones@127.0.0.1:55432/$DB" \
    "../$ALEMBIC" upgrade head)

mkdir -p docs/database
# --schema-only: sin datos. --no-owner y --no-privileges se omiten a propósito, porque los
# dueños, los permisos y las políticas RLS forman parte del diseño que se quiere documentar.
# --restrict-key fija: pg_dump genera una clave aleatoria en cada volcado, y el archivo cambiaría
# siempre aunque el esquema no. La clave solo protege al restaurar volcados de servidores no
# confiables con psql; este archivo es documentación generada aquí mismo.
$COMPOSE exec -T postgres pg_dump -U postgres -d "$DB" --schema-only \
    --restrict-key=nutriscoreesquema > docs/database/schema.sql

echo "Generado docs/database/schema.sql ($(wc -l < docs/database/schema.sql) líneas)"
