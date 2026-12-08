#!/bin/sh
# Crea los usuarios de base de datos. Postgres ejecuta este script UNA sola vez, cuando el
# volumen de datos está vacío (docker-entrypoint-initdb.d). Solo crea usuarios: las tablas,
# los permisos y la seguridad por filas los aplica Alembic (contenedor `migrate`).
#
#   app_migraciones    dueño de la base y de las tablas; solo lo usa `migrate`
#   app_autenticacion  auth_service
#   app_ia             ia_backend
#   app_entrenamiento  retrain_service (API y worker)
#   lector             solo lectura, para ver la base con TablePlus
#
# Ninguno es superusuario, ninguno puede crear usuarios ni bases y ninguno salta la seguridad
# por filas (NOBYPASSRLS). Los servicios no son dueños de ninguna tabla, así que la RLS siempre
# se les aplica.
#
# El entrypoint de Postgres puede ejecutar este archivo o leerlo con `.`; por eso no usa
# `set -u` ni `exit`. Los `:?` detienen la inicialización si falta una contraseña.

: "${CLAVE_BD_MIGRACIONES:?Falta CLAVE_BD_MIGRACIONES}"
: "${CLAVE_BD_AUTENTICACION:?Falta CLAVE_BD_AUTENTICACION}"
: "${CLAVE_BD_IA:?Falta CLAVE_BD_IA}"
: "${CLAVE_BD_ENTRENAMIENTO:?Falta CLAVE_BD_ENTRENAMIENTO}"
: "${CLAVE_BD_LECTOR:?Falta CLAVE_BD_LECTOR}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v base="$POSTGRES_DB" \
    -v clave_migraciones="$CLAVE_BD_MIGRACIONES" \
    -v clave_autenticacion="$CLAVE_BD_AUTENTICACION" \
    -v clave_ia="$CLAVE_BD_IA" \
    -v clave_entrenamiento="$CLAVE_BD_ENTRENAMIENTO" \
    -v clave_lector="$CLAVE_BD_LECTOR" <<'SQL'
CREATE ROLE app_migraciones   LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'clave_migraciones';
CREATE ROLE app_autenticacion LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'clave_autenticacion';
CREATE ROLE app_ia            LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'clave_ia';
CREATE ROLE app_entrenamiento LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'clave_entrenamiento';
CREATE ROLE lector            LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'clave_lector';

-- El dueño de la base es dueño del esquema public (pg_database_owner, PostgreSQL 15+):
-- así app_migraciones puede crear las tablas sin ser superusuario.
ALTER DATABASE :"base" OWNER TO app_migraciones;
SQL
