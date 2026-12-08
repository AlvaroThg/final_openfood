"""Seguridad: permisos mínimos por servicio, seguridad por filas (RLS) y guardia de estados.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08

Permisos (S = leer, I = insertar, U = actualizar). Nadie puede borrar.

    tabla              app_autenticacion  app_ia                     app_entrenamiento     lector
    usuarios           S I U              S (id, email, nombre)      S (id, email, nombre)  S *
    sesiones           S I U              -                          -                      -
    cargas_csv         -                  -                          S I                    S
    filas_rechazadas   -                  -                          S I                    S
    productos          -                  S I U(resultado real) RLS  S I  RLS               S
    entrenamientos     -                  -                          S I U  RLS             S
    modelos            -                  S U(estado)                S I U                  S
    historial_modelos  -                  S                          S                      S

    * lector ve usuarios sin el hash de la contraseña. Es el usuario para TablePlus.

Seguridad por filas (segunda capa; la primera es la autorización en el código):
- productos: un usuario ve y crea solo SUS predicciones y solo él puede escribir su resultado
  real; un admin ve todas. retrain_service ve todo (para entrenar) y solo carga filas de CSV.
- entrenamientos: visibles solo en contexto admin (API) o servicio (worker).

Guardia de estados: solo app_ia activa o archiva un modelo; solo app_entrenamiento lo evalúa,
aprueba o rechaza (ia_backend es el único que decide qué modelo responde predicciones).
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ROLES = "app_autenticacion, app_ia, app_entrenamiento, lector"
TODAS = (
    "usuarios, sesiones, cargas_csv, filas_rechazadas, productos, entrenamientos, modelos,"
    " historial_modelos"
)

UPGRADE = f"""
-- ============================================================ conexión y esquema
DO $$
BEGIN
    EXECUTE 'REVOKE ALL ON DATABASE ' || quote_ident(current_database()) || ' FROM PUBLIC';
    EXECUTE 'GRANT CONNECT ON DATABASE ' || quote_ident(current_database()) || ' TO {ROLES}';
    -- Tablas temporales: la carga de CSV copia las filas a una tabla temporal y desde ahí las
    -- inserta (COPY no se permite directo en tablas con RLS).
    EXECUTE 'GRANT TEMPORARY ON DATABASE ' || quote_ident(current_database())
        || ' TO app_entrenamiento';
END
$$;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO {ROLES};
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
GRANT EXECUTE ON FUNCTION usuario_actual(), rol_actual(), solicitud_actual(),
    transicion_permitida(text, text) TO app_ia, app_entrenamiento;

-- ============================================================ auth_service
GRANT SELECT, INSERT, UPDATE ON usuarios, sesiones TO app_autenticacion;

-- ============================================================ ia_backend
GRANT SELECT (id, email, nombre) ON usuarios TO app_ia;
GRANT SELECT, INSERT ON productos TO app_ia;
GRANT UPDATE (nutriscore_real, real_registrado_en) ON productos TO app_ia;
GRANT SELECT ON modelos, historial_modelos TO app_ia;
GRANT UPDATE (estado) ON modelos TO app_ia;

-- ============================================================ retrain_service
GRANT SELECT (id, email, nombre) ON usuarios TO app_entrenamiento;
GRANT SELECT, INSERT ON cargas_csv, filas_rechazadas, productos TO app_entrenamiento;
GRANT SELECT, INSERT, UPDATE ON entrenamientos TO app_entrenamiento;
GRANT SELECT, INSERT ON modelos TO app_entrenamiento;
GRANT UPDATE (estado, filas_entrenamiento, filas_validacion, filas_prueba, huella_datos,
              f1_macro, exactitud, precision_macro, recall_macro, f1_macro_prueba, metricas,
              decision_calidad, politica_calidad, archivo, archivo_sha256, archivo_bytes,
              librerias, muestra_control, segundos_entrenamiento)
    ON modelos TO app_entrenamiento;
GRANT SELECT ON historial_modelos TO app_entrenamiento;

-- ============================================================ lector (TablePlus)
GRANT SELECT (id, email, nombre, rol, activo, creado_en, actualizado_en) ON usuarios TO lector;
GRANT SELECT ON cargas_csv, filas_rechazadas, productos, entrenamientos, modelos,
    historial_modelos TO lector;

-- ============================================================ seguridad por filas
ALTER TABLE productos ENABLE ROW LEVEL SECURITY;
ALTER TABLE productos FORCE ROW LEVEL SECURITY;

CREATE POLICY productos_ia_ver ON productos FOR SELECT TO app_ia
    USING (origen = 'prediccion'
           AND (usuario_id = usuario_actual() OR rol_actual() = 'admin'));
CREATE POLICY productos_ia_predecir ON productos FOR INSERT TO app_ia
    WITH CHECK (origen = 'prediccion' AND usuario_id = usuario_actual()
                AND rol_actual() IN ('usuario', 'admin'));
CREATE POLICY productos_ia_resultado_real ON productos FOR UPDATE TO app_ia
    USING (origen = 'prediccion' AND usuario_id = usuario_actual())
    WITH CHECK (origen = 'prediccion' AND usuario_id = usuario_actual());

CREATE POLICY productos_entrenamiento_ver ON productos FOR SELECT TO app_entrenamiento
    USING (rol_actual() IN ('admin', 'servicio'));
CREATE POLICY productos_entrenamiento_cargar ON productos FOR INSERT TO app_entrenamiento
    WITH CHECK (origen = 'carga_csv' AND rol_actual() = 'admin');

CREATE POLICY productos_lector ON productos FOR SELECT TO lector USING (true);

ALTER TABLE entrenamientos ENABLE ROW LEVEL SECURITY;
ALTER TABLE entrenamientos FORCE ROW LEVEL SECURITY;
CREATE POLICY entrenamientos_admin_o_worker ON entrenamientos FOR ALL TO app_entrenamiento
    USING (rol_actual() IN ('admin', 'servicio'))
    WITH CHECK (rol_actual() IN ('admin', 'servicio'));
CREATE POLICY entrenamientos_lector ON entrenamientos FOR SELECT TO lector USING (true);

-- ============================================================ guardia de estados del modelo
CREATE FUNCTION modelos_quien_cambia_estado() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.estado IN ('activo', 'archivado') AND current_user <> 'app_ia' THEN
        RAISE EXCEPTION USING ERRCODE = 'insufficient_privilege',
            MESSAGE = 'Solo ia_backend (app_ia) puede activar o archivar modelos';
    END IF;
    IF NEW.estado IN ('evaluando', 'aprobado', 'rechazado')
       AND current_user <> 'app_entrenamiento' THEN
        RAISE EXCEPTION USING ERRCODE = 'insufficient_privilege',
            MESSAGE = 'Solo retrain_service (app_entrenamiento) puede evaluar modelos';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER modelos_quien_cambia_estado BEFORE UPDATE OF estado ON modelos
    FOR EACH ROW WHEN (OLD.estado IS DISTINCT FROM NEW.estado)
    EXECUTE FUNCTION modelos_quien_cambia_estado();
"""

DOWNGRADE = f"""
DROP TRIGGER modelos_quien_cambia_estado ON modelos;
DROP FUNCTION modelos_quien_cambia_estado();
DROP POLICY entrenamientos_lector ON entrenamientos;
DROP POLICY entrenamientos_admin_o_worker ON entrenamientos;
ALTER TABLE entrenamientos NO FORCE ROW LEVEL SECURITY;
ALTER TABLE entrenamientos DISABLE ROW LEVEL SECURITY;
DROP POLICY productos_lector ON productos;
DROP POLICY productos_entrenamiento_cargar ON productos;
DROP POLICY productos_entrenamiento_ver ON productos;
DROP POLICY productos_ia_resultado_real ON productos;
DROP POLICY productos_ia_predecir ON productos;
DROP POLICY productos_ia_ver ON productos;
ALTER TABLE productos NO FORCE ROW LEVEL SECURITY;
ALTER TABLE productos DISABLE ROW LEVEL SECURITY;
REVOKE ALL ON {TODAS} FROM {ROLES};
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM {ROLES};
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO PUBLIC;
REVOKE USAGE ON SCHEMA public FROM {ROLES};
GRANT USAGE ON SCHEMA public TO PUBLIC;
DO $$
BEGIN
    EXECUTE 'REVOKE CONNECT, TEMPORARY ON DATABASE ' || quote_ident(current_database())
        || ' FROM {ROLES}';
    EXECUTE 'GRANT CONNECT, TEMPORARY ON DATABASE ' || quote_ident(current_database())
        || ' TO PUBLIC';
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
