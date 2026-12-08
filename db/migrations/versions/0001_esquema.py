"""Esquema de la base de datos: 8 tablas en 3 áreas.

Revision ID: 0001
Revises:
Create Date: 2026-12-08

    ÁREA            TABLA               QUÉ GUARDA                                   LA ESCRIBE
    1. Cuentas      usuarios            personas que usan el sistema (y su rol)      auth_service
                    sesiones            sesiones abiertas (solo el hash del token)   auth_service
    2. Datos        cargas_csv          cada CSV subido y su resumen de filas        retrain_service
                    filas_rechazadas    cada fila duplicada o inválida y su motivo   retrain_service
                    productos           TODOS los productos: los de los CSV y las    retrain_service
                                        predicciones. Es la tabla de entrenamiento   e ia_backend
    3. Modelos      entrenamientos      cada pedido de entrenamiento y su estado     retrain_service
                    modelos             cada modelo entrenado, sus métricas y el     retrain_service
                                        modelo mismo (columna archivo)               e ia_backend
                    historial_modelos   cada cambio de estado de un modelo           un trigger

Ningún dato vive en archivos: ni los CSV (se guardan sus filas) ni los modelos (columna
modelos.archivo). Permisos y seguridad por filas: migración 0002.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# SQL explícito. Evitar el signo de porcentaje y los dos puntos seguidos de una palabra:
# SQLAlchemy los interpreta como parámetros.

GRADO = "('A', 'B', 'C', 'D', 'E')"
ESTADOS_MODELO = "('candidato', 'evaluando', 'aprobado', 'activo', 'rechazado', 'archivado')"


def _gramos(columna: str, obligatorio: bool = False) -> str:
    nulo = " NOT NULL" if obligatorio else ""
    return f"{columna} double precision{nulo} CHECK ({columna} BETWEEN 0 AND 100)"


UPGRADE = rf"""
-- Contexto de cada petición. Lo fija el código del servicio al abrir la transacción y lo leen
-- las políticas de seguridad por filas (RLS).
CREATE FUNCTION usuario_actual() RETURNS uuid
LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.usuario_id', true), '')::uuid $$;

CREATE FUNCTION rol_actual() RETURNS text
LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.rol', true), '') $$;

CREATE FUNCTION solicitud_actual() RETURNS text
LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.solicitud_id', true), '') $$;

-- ================================================================== 1. CUENTAS
CREATE TABLE usuarios (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email           text NOT NULL,
    nombre          text NOT NULL,
    contrasena_hash text NOT NULL,
    rol             text NOT NULL DEFAULT 'usuario',
    activo          boolean NOT NULL DEFAULT true,
    creado_en       timestamptz NOT NULL DEFAULT now(),
    actualizado_en  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT usuarios_email_unico UNIQUE (email),
    CONSTRAINT usuarios_email_normalizado CHECK (
        email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254
        AND position('@' IN email) > 1),
    CONSTRAINT usuarios_nombre_largo CHECK (char_length(btrim(nombre)) BETWEEN 1 AND 80),
    CONSTRAINT usuarios_rol_valido CHECK (rol IN ('usuario', 'admin'))
);
COMMENT ON TABLE usuarios IS 'Personas que usan el sistema. La contraseña se guarda como hash argon2id.';

CREATE TABLE sesiones (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id        uuid NOT NULL REFERENCES usuarios (id),
    familia_id        uuid NOT NULL,
    token_hash        char(64) NOT NULL,
    creada_en         timestamptz NOT NULL DEFAULT now(),
    expira_en         timestamptz NOT NULL,
    revocada_en       timestamptz,
    motivo_revocacion text,
    reemplazada_por   uuid REFERENCES sesiones (id),
    CONSTRAINT sesiones_token_hash_unico UNIQUE (token_hash),
    CONSTRAINT sesiones_hash_formato CHECK (token_hash ~ '^[0-9a-f]{{64}}$'),
    CONSTRAINT sesiones_expira_despues CHECK (expira_en > creada_en),
    CONSTRAINT sesiones_revocacion CHECK ((revocada_en IS NULL) = (motivo_revocacion IS NULL)),
    CONSTRAINT sesiones_motivo_valido CHECK (
        motivo_revocacion IN ('rotada', 'cierre_sesion', 'reuso_detectado')),
    CONSTRAINT sesiones_reemplazo CHECK (reemplazada_por IS NULL OR motivo_revocacion = 'rotada')
);
COMMENT ON TABLE sesiones IS
    'Una fila por cada token de renovación. Solo se guarda su SHA-256. familia_id agrupa las '
    'renovaciones de un mismo inicio de sesión.';
CREATE INDEX sesiones_familia_vigente ON sesiones (familia_id) WHERE revocada_en IS NULL;
CREATE INDEX sesiones_usuario ON sesiones (usuario_id);

-- ================================================================== 2. DATOS
CREATE TABLE cargas_csv (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id       uuid NOT NULL REFERENCES usuarios (id),
    nombre_archivo   text NOT NULL,
    tamano_bytes     bigint NOT NULL,
    sha256_archivo   char(64) NOT NULL,
    estado           text NOT NULL,
    error            text,
    filas_enviadas   integer NOT NULL DEFAULT 0,
    filas_nuevas     integer NOT NULL DEFAULT 0,
    filas_duplicadas integer NOT NULL DEFAULT 0,
    filas_invalidas  integer NOT NULL DEFAULT 0,
    segundos         real,
    creada_en        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT cargas_estado_valido CHECK (estado IN ('completada', 'rechazada')),
    CONSTRAINT cargas_rechazada_con_error CHECK ((estado = 'rechazada') = (error IS NOT NULL)),
    CONSTRAINT cargas_filas_cuadran CHECK (
        filas_enviadas = filas_nuevas + filas_duplicadas + filas_invalidas),
    CONSTRAINT cargas_filas_positivas CHECK (
        filas_nuevas >= 0 AND filas_duplicadas >= 0 AND filas_invalidas >= 0),
    CONSTRAINT cargas_nombre_largo CHECK (char_length(nombre_archivo) BETWEEN 1 AND 255),
    CONSTRAINT cargas_sha256_formato CHECK (sha256_archivo ~ '^[0-9a-f]{{64}}$')
);
COMMENT ON TABLE cargas_csv IS
    'Cada CSV subido desde la interfaz. El archivo NO se guarda: sus filas válidas van a '
    'productos y las rechazadas a filas_rechazadas. Se guarda su SHA-256 como huella.';

CREATE TABLE filas_rechazadas (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    carga_id    bigint NOT NULL REFERENCES cargas_csv (id),
    numero_fila integer NOT NULL,
    codigo      text,
    tipo        text NOT NULL,
    motivo      text NOT NULL,
    CONSTRAINT filas_rechazadas_tipo_valido CHECK (tipo IN ('duplicada', 'invalida')),
    CONSTRAINT filas_rechazadas_fila_valida CHECK (numero_fila >= 2)
);
COMMENT ON TABLE filas_rechazadas IS
    'Filas de un CSV que no se cargaron. numero_fila es la línea del archivo (la 1 es el '
    'encabezado).';
CREATE INDEX filas_rechazadas_por_carga ON filas_rechazadas (carga_id, numero_fila);

-- ================================================================== 3. MODELOS
CREATE TABLE entrenamientos (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitado_por     uuid NOT NULL REFERENCES usuarios (id),
    algoritmo          text NOT NULL,
    hiperparametros    jsonb NOT NULL,
    datos              text NOT NULL,
    activar_si_aprueba boolean NOT NULL DEFAULT true,
    estado             text NOT NULL DEFAULT 'en_cola',
    etapa              text,
    activacion         text NOT NULL DEFAULT 'no_solicitada',
    error              text,
    intentos           integer NOT NULL DEFAULT 0,
    creado_en          timestamptz NOT NULL DEFAULT now(),
    iniciado_en        timestamptz,
    latido_en          timestamptz,
    terminado_en       timestamptz,
    CONSTRAINT entrenamientos_algoritmo_valido CHECK (
        algoritmo IN ('lightgbm', 'random_forest', 'arbol_decision')),
    CONSTRAINT entrenamientos_datos_validos CHECK (datos IN ('todos', 'solo_csv')),
    CONSTRAINT entrenamientos_estado_valido CHECK (
        estado IN ('en_cola', 'entrenando', 'terminado', 'fallido')),
    CONSTRAINT entrenamientos_activacion_valida CHECK (
        activacion IN ('no_solicitada', 'activado', 'fallida', 'omitida')),
    CONSTRAINT entrenamientos_hiperparametros_objeto CHECK (
        jsonb_typeof(hiperparametros) = 'object'),
    CONSTRAINT entrenamientos_intentos_positivos CHECK (intentos >= 0),
    CONSTRAINT entrenamientos_iniciado CHECK (estado = 'en_cola' OR iniciado_en IS NOT NULL),
    CONSTRAINT entrenamientos_terminado CHECK (
        (estado IN ('terminado', 'fallido')) = (terminado_en IS NOT NULL)),
    CONSTRAINT entrenamientos_fallido_con_error CHECK (estado <> 'fallido' OR error IS NOT NULL)
);
COMMENT ON TABLE entrenamientos IS
    'Cola de entrenamiento. La API crea la fila (en_cola) y el worker la ejecuta. datos = '
    'todos (CSV + predicciones con resultado real) o solo_csv.';
CREATE INDEX entrenamientos_en_cola ON entrenamientos (creado_en) WHERE estado = 'en_cola';
CREATE UNIQUE INDEX entrenamientos_uno_a_la_vez ON entrenamientos (estado)
    WHERE estado = 'entrenando';

CREATE TABLE modelos (
    id                     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entrenamiento_id       bigint NOT NULL REFERENCES entrenamientos (id),
    algoritmo              text NOT NULL,
    hiperparametros        jsonb NOT NULL,
    estado                 text NOT NULL DEFAULT 'candidato',
    filas_entrenamiento    integer,
    filas_validacion       integer,
    filas_prueba           integer,
    huella_datos           char(64),
    f1_macro               real,
    exactitud              real,
    precision_macro        real,
    recall_macro           real,
    f1_macro_prueba        real,
    metricas               jsonb,
    decision_calidad       jsonb,
    politica_calidad       text,
    archivo                bytea,
    archivo_sha256         char(64),
    archivo_bytes          integer,
    librerias              jsonb,
    muestra_control        jsonb,
    segundos_entrenamiento real,
    creado_en              timestamptz NOT NULL DEFAULT now(),
    actualizado_en         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT modelos_un_entrenamiento UNIQUE (entrenamiento_id),
    CONSTRAINT modelos_estado_valido CHECK (estado IN {ESTADOS_MODELO}),
    CONSTRAINT modelos_sha256_formato CHECK (archivo_sha256 ~ '^[0-9a-f]{{64}}$'),
    CONSTRAINT modelos_huella_formato CHECK (huella_datos ~ '^[0-9a-f]{{64}}$'),
    CONSTRAINT modelos_evaluado_completo CHECK (
        estado IN ('candidato', 'evaluando', 'rechazado')
        OR (archivo IS NOT NULL AND archivo_sha256 IS NOT NULL AND metricas IS NOT NULL
            AND decision_calidad IS NOT NULL AND librerias IS NOT NULL
            AND muestra_control IS NOT NULL AND f1_macro IS NOT NULL))
);
COMMENT ON TABLE modelos IS
    'Cada modelo entrenado. Su número de versión es el id (v1, v2...). La columna archivo '
    'guarda el modelo mismo (joblib); archivo_sha256 se verifica antes de cargarlo.';
COMMENT ON COLUMN modelos.f1_macro IS 'F1 macro en validación: la métrica principal.';
COMMENT ON COLUMN modelos.huella_datos IS 'SHA-256 de los datos con que se entrenó (reproducibilidad).';
-- Un único modelo activo: el índice solo contiene filas 'activo' y es único por estado.
CREATE UNIQUE INDEX modelos_un_activo ON modelos (estado) WHERE estado = 'activo';

CREATE TABLE productos (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    origen               text NOT NULL,
    carga_id             bigint REFERENCES cargas_csv (id),
    usuario_id           uuid NOT NULL REFERENCES usuarios (id),
    codigo               text,
    nombre               text,
    energia_kj           double precision NOT NULL CHECK (energia_kj BETWEEN 0 AND 3800),
    {_gramos("grasas_g")},
    {_gramos("grasas_saturadas_g", obligatorio=True)},
    {_gramos("grasas_trans_g")},
    {_gramos("colesterol_g")},
    {_gramos("carbohidratos_g")},
    {_gramos("azucares_g", obligatorio=True)},
    {_gramos("fibra_g")},
    {_gramos("proteinas_g", obligatorio=True)},
    {_gramos("sal_g", obligatorio=True)},
    {_gramos("calcio_g")},
    {_gramos("hierro_g")},
    {_gramos("vitamina_a_g")},
    {_gramos("vitamina_c_g")},
    frutas_verduras_pct  double precision CHECK (frutas_verduras_pct BETWEEN 0 AND 100),
    aditivos             double precision CHECK (aditivos BETWEEN 0 AND 100),
    aceite_palma         double precision CHECK (aceite_palma BETWEEN 0 AND 20),
    posible_aceite_palma double precision CHECK (posible_aceite_palma BETWEEN 0 AND 20),
    grupo_alimento       text,
    subgrupo_alimento    text,
    nutriscore_real      char(1),
    nutriscore_ia        char(1),
    confianza_ia         real,
    probabilidades_ia    jsonb,
    modelo_id            bigint REFERENCES modelos (id),
    tiempo_inferencia_ms real,
    real_registrado_en   timestamptz,
    solicitud_id         text,
    creado_en            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT productos_origen_valido CHECK (origen IN ('carga_csv', 'prediccion')),
    CONSTRAINT productos_codigo_formato CHECK (codigo ~ '^[0-9]{{1,40}}$'),
    CONSTRAINT productos_nombre_largo CHECK (char_length(nombre) <= 200),
    CONSTRAINT productos_real_valido CHECK (nutriscore_real IN {GRADO}),
    CONSTRAINT productos_ia_valido CHECK (nutriscore_ia IN {GRADO}),
    CONSTRAINT productos_confianza_rango CHECK (confianza_ia BETWEEN 0 AND 1),
    -- Una fila de CSV trae el grado real y nunca el de la IA.
    CONSTRAINT productos_fila_de_csv CHECK (
        origen <> 'carga_csv' OR (carga_id IS NOT NULL AND codigo IS NOT NULL
            AND nutriscore_real IS NOT NULL AND nutriscore_ia IS NULL AND modelo_id IS NULL)),
    -- Una predicción trae el grado de la IA, el modelo exacto que la hizo y sus probabilidades.
    CONSTRAINT productos_prediccion CHECK (
        origen <> 'prediccion' OR (carga_id IS NULL AND nutriscore_ia IS NOT NULL
            AND modelo_id IS NOT NULL AND probabilidades_ia IS NOT NULL
            AND confianza_ia IS NOT NULL
            AND (nutriscore_real IS NULL) = (real_registrado_en IS NULL))),
    -- Las mismas reglas de coherencia que valida el código (defensa en profundidad).
    CONSTRAINT productos_saturadas_coherentes CHECK (grasas_saturadas_g <= grasas_g + 0.5),
    CONSTRAINT productos_trans_coherentes CHECK (grasas_trans_g <= grasas_g + 0.5),
    CONSTRAINT productos_azucares_coherentes CHECK (azucares_g <= carbohidratos_g + 0.5),
    CONSTRAINT productos_suma_coherente CHECK (
        coalesce(grasas_g, 0) + coalesce(carbohidratos_g, 0) + proteinas_g + sal_g <= 105)
);
COMMENT ON TABLE productos IS
    'Un producto por fila, con sus nutrientes por 100 g y DOS resultados: nutriscore_real '
    '(dato verdadero) y nutriscore_ia (lo que predijo el modelo). Filas de CSV: real sí, IA no. '
    'Predicciones: IA sí, y real cuando el usuario lo escribe. El entrenamiento usa TODAS las '
    'filas con nutriscore_real.';
COMMENT ON COLUMN productos.nutriscore_real IS 'Grado verdadero: del CSV o escrito por el usuario.';
COMMENT ON COLUMN productos.nutriscore_ia IS 'Grado que predijo el modelo (modelo_id).';
-- Un producto (código de barras) se carga por CSV una sola vez: así se detectan duplicados.
CREATE UNIQUE INDEX productos_codigo_cargado ON productos (codigo) WHERE origen = 'carga_csv';
CREATE INDEX productos_predicciones_por_usuario ON productos (usuario_id, creado_en DESC)
    WHERE origen = 'prediccion';
CREATE INDEX productos_por_carga ON productos (carga_id) WHERE carga_id IS NOT NULL;

-- Un producto no se edita, salvo para escribir UNA vez el resultado real de una predicción.
CREATE FUNCTION productos_proteger() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.origen <> 'prediccion' OR OLD.nutriscore_real IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = 'Solo se puede registrar una vez el resultado real de una predicción';
    END IF;
    IF (to_jsonb(NEW) - 'nutriscore_real' - 'real_registrado_en')
       IS DISTINCT FROM (to_jsonb(OLD) - 'nutriscore_real' - 'real_registrado_en') THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = 'Solo se puede cambiar el resultado real de una predicción';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER productos_proteger BEFORE UPDATE ON productos
    FOR EACH ROW EXECUTE FUNCTION productos_proteger();

-- ------------------------------------------------------------ ciclo de vida de un modelo
--   candidato → evaluando → aprobado → activo ⇄ archivado
--                         ↘ rechazado
CREATE FUNCTION transicion_permitida(desde text, hacia text) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT (desde, hacia) IN (VALUES
        ('candidato', 'evaluando'),
        ('evaluando', 'aprobado'),
        ('evaluando', 'rechazado'),
        ('aprobado', 'activo'),
        ('activo', 'archivado'),
        ('archivado', 'activo'))
$$;

CREATE FUNCTION modelos_integridad() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.estado <> 'candidato' THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation',
                MESSAGE = 'Un modelo nuevo empieza en candidato, no en ' || NEW.estado;
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.entrenamiento_id IS DISTINCT FROM OLD.entrenamiento_id
       OR NEW.algoritmo IS DISTINCT FROM OLD.algoritmo
       OR NEW.hiperparametros IS DISTINCT FROM OLD.hiperparametros
       OR NEW.creado_en IS DISTINCT FROM OLD.creado_en THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = 'La identidad de un modelo no se puede cambiar';
    END IF;
    IF OLD.estado NOT IN ('candidato', 'evaluando')
       AND (to_jsonb(NEW) - 'estado' - 'actualizado_en')
           IS DISTINCT FROM (to_jsonb(OLD) - 'estado' - 'actualizado_en') THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = 'Un modelo ya evaluado no se puede modificar (solo cambiar de estado)';
    END IF;
    IF NEW.estado IS DISTINCT FROM OLD.estado
       AND NOT transicion_permitida(OLD.estado, NEW.estado) THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = 'Cambio de estado no permitido: ' || OLD.estado || ' → ' || NEW.estado;
    END IF;
    NEW.actualizado_en := now();
    RETURN NEW;
END
$$;
CREATE TRIGGER modelos_integridad BEFORE INSERT OR UPDATE ON modelos
    FOR EACH ROW EXECUTE FUNCTION modelos_integridad();

CREATE TABLE historial_modelos (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    modelo_id       bigint NOT NULL REFERENCES modelos (id),
    estado_anterior text,
    estado_nuevo    text NOT NULL,
    usuario_bd      text NOT NULL,
    usuario_id      uuid REFERENCES usuarios (id),
    solicitud_id    text,
    creado_en       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT historial_estado_nuevo_valido CHECK (estado_nuevo IN {ESTADOS_MODELO}),
    CONSTRAINT historial_estado_anterior_valido CHECK (
        estado_anterior IS NULL OR estado_anterior IN {ESTADOS_MODELO})
);
COMMENT ON TABLE historial_modelos IS
    'Auditoría: una fila por cada cambio de estado de un modelo, con quién y cuándo. La escribe '
    'solo un trigger; ningún servicio puede insertar ni borrar.';
COMMENT ON COLUMN historial_modelos.usuario_bd IS
    'Usuario de base de datos que hizo el cambio (app_ia o app_entrenamiento).';
CREATE INDEX historial_por_modelo ON historial_modelos (modelo_id, creado_en);

-- SECURITY DEFINER: los servicios no pueden escribir la auditoría; solo este trigger.
CREATE FUNCTION registrar_cambio_de_estado() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    INSERT INTO historial_modelos
        (modelo_id, estado_anterior, estado_nuevo, usuario_bd, usuario_id, solicitud_id)
    VALUES (NEW.id, CASE WHEN TG_OP = 'UPDATE' THEN OLD.estado END, NEW.estado,
            session_user, usuario_actual(), solicitud_actual());
    RETURN NULL;
END
$$;
CREATE TRIGGER modelos_auditar_alta AFTER INSERT ON modelos
    FOR EACH ROW EXECUTE FUNCTION registrar_cambio_de_estado();
CREATE TRIGGER modelos_auditar_estado AFTER UPDATE OF estado ON modelos
    FOR EACH ROW WHEN (OLD.estado IS DISTINCT FROM NEW.estado)
    EXECUTE FUNCTION registrar_cambio_de_estado();
"""

DOWNGRADE = """
DROP TABLE historial_modelos;
DROP TABLE productos;
DROP FUNCTION productos_proteger();
DROP TABLE modelos;
DROP FUNCTION registrar_cambio_de_estado();
DROP FUNCTION modelos_integridad();
DROP FUNCTION transicion_permitida(text, text);
DROP TABLE entrenamientos;
DROP TABLE filas_rechazadas;
DROP TABLE cargas_csv;
DROP TABLE sesiones;
DROP TABLE usuarios;
DROP FUNCTION solicitud_actual();
DROP FUNCTION rol_actual();
DROP FUNCTION usuario_actual();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
