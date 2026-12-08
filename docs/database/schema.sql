--
-- PostgreSQL database dump
--

\restrict oVZcZZYl0POfNCMHyjnzsw5836IrO6hqdAXq6c0npWSeg2UagPxXecq90uhtSAF

-- Dumped from database version 16.14
-- Dumped by pg_dump version 16.14

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: modelos_integridad(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.modelos_integridad() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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


ALTER FUNCTION public.modelos_integridad() OWNER TO app_migraciones;

--
-- Name: modelos_quien_cambia_estado(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.modelos_quien_cambia_estado() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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


ALTER FUNCTION public.modelos_quien_cambia_estado() OWNER TO app_migraciones;

--
-- Name: productos_proteger(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.productos_proteger() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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


ALTER FUNCTION public.productos_proteger() OWNER TO app_migraciones;

--
-- Name: registrar_cambio_de_estado(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.registrar_cambio_de_estado() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'public', 'pg_temp'
    AS $$
BEGIN
    INSERT INTO historial_modelos
        (modelo_id, estado_anterior, estado_nuevo, usuario_bd, usuario_id, solicitud_id)
    VALUES (NEW.id, CASE WHEN TG_OP = 'UPDATE' THEN OLD.estado END, NEW.estado,
            session_user, usuario_actual(), solicitud_actual());
    RETURN NULL;
END
$$;


ALTER FUNCTION public.registrar_cambio_de_estado() OWNER TO app_migraciones;

--
-- Name: rol_actual(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.rol_actual() RETURNS text
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.rol', true), '') $$;


ALTER FUNCTION public.rol_actual() OWNER TO app_migraciones;

--
-- Name: solicitud_actual(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.solicitud_actual() RETURNS text
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.solicitud_id', true), '') $$;


ALTER FUNCTION public.solicitud_actual() OWNER TO app_migraciones;

--
-- Name: transicion_permitida(text, text); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.transicion_permitida(desde text, hacia text) RETURNS boolean
    LANGUAGE sql IMMUTABLE
    AS $$
    SELECT (desde, hacia) IN (VALUES
        ('candidato', 'evaluando'),
        ('evaluando', 'aprobado'),
        ('evaluando', 'rechazado'),
        ('aprobado', 'activo'),
        ('activo', 'archivado'),
        ('archivado', 'activo'))
$$;


ALTER FUNCTION public.transicion_permitida(desde text, hacia text) OWNER TO app_migraciones;

--
-- Name: usuario_actual(); Type: FUNCTION; Schema: public; Owner: app_migraciones
--

CREATE FUNCTION public.usuario_actual() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.usuario_id', true), '')::uuid $$;


ALTER FUNCTION public.usuario_actual() OWNER TO app_migraciones;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO app_migraciones;

--
-- Name: cargas_csv; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.cargas_csv (
    id bigint NOT NULL,
    usuario_id uuid NOT NULL,
    nombre_archivo text NOT NULL,
    tamano_bytes bigint NOT NULL,
    sha256_archivo character(64) NOT NULL,
    estado text NOT NULL,
    error text,
    filas_enviadas integer DEFAULT 0 NOT NULL,
    filas_nuevas integer DEFAULT 0 NOT NULL,
    filas_duplicadas integer DEFAULT 0 NOT NULL,
    filas_invalidas integer DEFAULT 0 NOT NULL,
    segundos real,
    creada_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT cargas_estado_valido CHECK ((estado = ANY (ARRAY['completada'::text, 'rechazada'::text]))),
    CONSTRAINT cargas_filas_cuadran CHECK ((filas_enviadas = ((filas_nuevas + filas_duplicadas) + filas_invalidas))),
    CONSTRAINT cargas_filas_positivas CHECK (((filas_nuevas >= 0) AND (filas_duplicadas >= 0) AND (filas_invalidas >= 0))),
    CONSTRAINT cargas_nombre_largo CHECK (((char_length(nombre_archivo) >= 1) AND (char_length(nombre_archivo) <= 255))),
    CONSTRAINT cargas_rechazada_con_error CHECK (((estado = 'rechazada'::text) = (error IS NOT NULL))),
    CONSTRAINT cargas_sha256_formato CHECK ((sha256_archivo ~ '^[0-9a-f]{64}$'::text))
);


ALTER TABLE public.cargas_csv OWNER TO app_migraciones;

--
-- Name: TABLE cargas_csv; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.cargas_csv IS 'Cada CSV subido desde la interfaz. El archivo NO se guarda: sus filas válidas van a productos y las rechazadas a filas_rechazadas. Se guarda su SHA-256 como huella.';


--
-- Name: cargas_csv_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.cargas_csv ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.cargas_csv_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entrenamientos; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.entrenamientos (
    id bigint NOT NULL,
    solicitado_por uuid NOT NULL,
    algoritmo text NOT NULL,
    hiperparametros jsonb NOT NULL,
    datos text NOT NULL,
    activar_si_aprueba boolean DEFAULT true NOT NULL,
    estado text DEFAULT 'en_cola'::text NOT NULL,
    etapa text,
    activacion text DEFAULT 'no_solicitada'::text NOT NULL,
    error text,
    intentos integer DEFAULT 0 NOT NULL,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    iniciado_en timestamp with time zone,
    latido_en timestamp with time zone,
    terminado_en timestamp with time zone,
    CONSTRAINT entrenamientos_activacion_valida CHECK ((activacion = ANY (ARRAY['no_solicitada'::text, 'activado'::text, 'fallida'::text, 'omitida'::text]))),
    CONSTRAINT entrenamientos_algoritmo_valido CHECK ((algoritmo = ANY (ARRAY['lightgbm'::text, 'random_forest'::text, 'arbol_decision'::text]))),
    CONSTRAINT entrenamientos_datos_validos CHECK ((datos = ANY (ARRAY['todos'::text, 'solo_csv'::text]))),
    CONSTRAINT entrenamientos_estado_valido CHECK ((estado = ANY (ARRAY['en_cola'::text, 'entrenando'::text, 'terminado'::text, 'fallido'::text]))),
    CONSTRAINT entrenamientos_fallido_con_error CHECK (((estado <> 'fallido'::text) OR (error IS NOT NULL))),
    CONSTRAINT entrenamientos_hiperparametros_objeto CHECK ((jsonb_typeof(hiperparametros) = 'object'::text)),
    CONSTRAINT entrenamientos_iniciado CHECK (((estado = 'en_cola'::text) OR (iniciado_en IS NOT NULL))),
    CONSTRAINT entrenamientos_intentos_positivos CHECK ((intentos >= 0)),
    CONSTRAINT entrenamientos_terminado CHECK (((estado = ANY (ARRAY['terminado'::text, 'fallido'::text])) = (terminado_en IS NOT NULL)))
);

ALTER TABLE ONLY public.entrenamientos FORCE ROW LEVEL SECURITY;


ALTER TABLE public.entrenamientos OWNER TO app_migraciones;

--
-- Name: TABLE entrenamientos; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.entrenamientos IS 'Cola de entrenamiento. La API crea la fila (en_cola) y el worker la ejecuta. datos = todos (CSV + predicciones con resultado real) o solo_csv.';


--
-- Name: entrenamientos_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.entrenamientos ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.entrenamientos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: filas_rechazadas; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.filas_rechazadas (
    id bigint NOT NULL,
    carga_id bigint NOT NULL,
    numero_fila integer NOT NULL,
    codigo text,
    tipo text NOT NULL,
    motivo text NOT NULL,
    CONSTRAINT filas_rechazadas_fila_valida CHECK ((numero_fila >= 2)),
    CONSTRAINT filas_rechazadas_tipo_valido CHECK ((tipo = ANY (ARRAY['duplicada'::text, 'invalida'::text])))
);


ALTER TABLE public.filas_rechazadas OWNER TO app_migraciones;

--
-- Name: TABLE filas_rechazadas; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.filas_rechazadas IS 'Filas de un CSV que no se cargaron. numero_fila es la línea del archivo (la 1 es el encabezado).';


--
-- Name: filas_rechazadas_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.filas_rechazadas ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.filas_rechazadas_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: historial_modelos; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.historial_modelos (
    id bigint NOT NULL,
    modelo_id bigint NOT NULL,
    estado_anterior text,
    estado_nuevo text NOT NULL,
    usuario_bd text NOT NULL,
    usuario_id uuid,
    solicitud_id text,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT historial_estado_anterior_valido CHECK (((estado_anterior IS NULL) OR (estado_anterior = ANY (ARRAY['candidato'::text, 'evaluando'::text, 'aprobado'::text, 'activo'::text, 'rechazado'::text, 'archivado'::text])))),
    CONSTRAINT historial_estado_nuevo_valido CHECK ((estado_nuevo = ANY (ARRAY['candidato'::text, 'evaluando'::text, 'aprobado'::text, 'activo'::text, 'rechazado'::text, 'archivado'::text])))
);


ALTER TABLE public.historial_modelos OWNER TO app_migraciones;

--
-- Name: TABLE historial_modelos; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.historial_modelos IS 'Auditoría: una fila por cada cambio de estado de un modelo, con quién y cuándo. La escribe solo un trigger; ningún servicio puede insertar ni borrar.';


--
-- Name: COLUMN historial_modelos.usuario_bd; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON COLUMN public.historial_modelos.usuario_bd IS 'Usuario de base de datos que hizo el cambio (app_ia o app_entrenamiento).';


--
-- Name: historial_modelos_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.historial_modelos ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.historial_modelos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: modelos; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.modelos (
    id bigint NOT NULL,
    entrenamiento_id bigint NOT NULL,
    algoritmo text NOT NULL,
    hiperparametros jsonb NOT NULL,
    estado text DEFAULT 'candidato'::text NOT NULL,
    filas_entrenamiento integer,
    filas_validacion integer,
    filas_prueba integer,
    huella_datos character(64),
    f1_macro real,
    exactitud real,
    precision_macro real,
    recall_macro real,
    f1_macro_prueba real,
    metricas jsonb,
    decision_calidad jsonb,
    politica_calidad text,
    archivo bytea,
    archivo_sha256 character(64),
    archivo_bytes integer,
    librerias jsonb,
    muestra_control jsonb,
    segundos_entrenamiento real,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT modelos_estado_valido CHECK ((estado = ANY (ARRAY['candidato'::text, 'evaluando'::text, 'aprobado'::text, 'activo'::text, 'rechazado'::text, 'archivado'::text]))),
    CONSTRAINT modelos_evaluado_completo CHECK (((estado = ANY (ARRAY['candidato'::text, 'evaluando'::text, 'rechazado'::text])) OR ((archivo IS NOT NULL) AND (archivo_sha256 IS NOT NULL) AND (metricas IS NOT NULL) AND (decision_calidad IS NOT NULL) AND (librerias IS NOT NULL) AND (muestra_control IS NOT NULL) AND (f1_macro IS NOT NULL)))),
    CONSTRAINT modelos_huella_formato CHECK ((huella_datos ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT modelos_sha256_formato CHECK ((archivo_sha256 ~ '^[0-9a-f]{64}$'::text))
);


ALTER TABLE public.modelos OWNER TO app_migraciones;

--
-- Name: TABLE modelos; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.modelos IS 'Cada modelo entrenado. Su número de versión es el id (v1, v2...). La columna archivo guarda el modelo mismo (joblib); archivo_sha256 se verifica antes de cargarlo.';


--
-- Name: COLUMN modelos.huella_datos; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON COLUMN public.modelos.huella_datos IS 'SHA-256 de los datos con que se entrenó (reproducibilidad).';


--
-- Name: COLUMN modelos.f1_macro; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON COLUMN public.modelos.f1_macro IS 'F1 macro en validación: la métrica principal.';


--
-- Name: modelos_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.modelos ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.modelos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: productos; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.productos (
    id bigint NOT NULL,
    origen text NOT NULL,
    carga_id bigint,
    usuario_id uuid NOT NULL,
    codigo text,
    nombre text,
    energia_kj double precision NOT NULL,
    grasas_g double precision,
    grasas_saturadas_g double precision NOT NULL,
    grasas_trans_g double precision,
    colesterol_g double precision,
    carbohidratos_g double precision,
    azucares_g double precision NOT NULL,
    fibra_g double precision,
    proteinas_g double precision NOT NULL,
    sal_g double precision NOT NULL,
    calcio_g double precision,
    hierro_g double precision,
    vitamina_a_g double precision,
    vitamina_c_g double precision,
    frutas_verduras_pct double precision,
    aditivos double precision,
    aceite_palma double precision,
    posible_aceite_palma double precision,
    grupo_alimento text,
    subgrupo_alimento text,
    nutriscore_real character(1),
    nutriscore_ia character(1),
    confianza_ia real,
    probabilidades_ia jsonb,
    modelo_id bigint,
    tiempo_inferencia_ms real,
    real_registrado_en timestamp with time zone,
    solicitud_id text,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT productos_aceite_palma_check CHECK (((aceite_palma >= (0)::double precision) AND (aceite_palma <= (20)::double precision))),
    CONSTRAINT productos_aditivos_check CHECK (((aditivos >= (0)::double precision) AND (aditivos <= (100)::double precision))),
    CONSTRAINT productos_azucares_coherentes CHECK ((azucares_g <= (carbohidratos_g + (0.5)::double precision))),
    CONSTRAINT productos_azucares_g_check CHECK (((azucares_g >= (0)::double precision) AND (azucares_g <= (100)::double precision))),
    CONSTRAINT productos_calcio_g_check CHECK (((calcio_g >= (0)::double precision) AND (calcio_g <= (100)::double precision))),
    CONSTRAINT productos_carbohidratos_g_check CHECK (((carbohidratos_g >= (0)::double precision) AND (carbohidratos_g <= (100)::double precision))),
    CONSTRAINT productos_codigo_formato CHECK ((codigo ~ '^[0-9]{1,40}$'::text)),
    CONSTRAINT productos_colesterol_g_check CHECK (((colesterol_g >= (0)::double precision) AND (colesterol_g <= (100)::double precision))),
    CONSTRAINT productos_confianza_rango CHECK (((confianza_ia >= (0)::double precision) AND (confianza_ia <= (1)::double precision))),
    CONSTRAINT productos_energia_kj_check CHECK (((energia_kj >= (0)::double precision) AND (energia_kj <= (3800)::double precision))),
    CONSTRAINT productos_fibra_g_check CHECK (((fibra_g >= (0)::double precision) AND (fibra_g <= (100)::double precision))),
    CONSTRAINT productos_fila_de_csv CHECK (((origen <> 'carga_csv'::text) OR ((carga_id IS NOT NULL) AND (codigo IS NOT NULL) AND (nutriscore_real IS NOT NULL) AND (nutriscore_ia IS NULL) AND (modelo_id IS NULL)))),
    CONSTRAINT productos_frutas_verduras_pct_check CHECK (((frutas_verduras_pct >= (0)::double precision) AND (frutas_verduras_pct <= (100)::double precision))),
    CONSTRAINT productos_grasas_g_check CHECK (((grasas_g >= (0)::double precision) AND (grasas_g <= (100)::double precision))),
    CONSTRAINT productos_grasas_saturadas_g_check CHECK (((grasas_saturadas_g >= (0)::double precision) AND (grasas_saturadas_g <= (100)::double precision))),
    CONSTRAINT productos_grasas_trans_g_check CHECK (((grasas_trans_g >= (0)::double precision) AND (grasas_trans_g <= (100)::double precision))),
    CONSTRAINT productos_hierro_g_check CHECK (((hierro_g >= (0)::double precision) AND (hierro_g <= (100)::double precision))),
    CONSTRAINT productos_ia_valido CHECK ((nutriscore_ia = ANY (ARRAY['A'::bpchar, 'B'::bpchar, 'C'::bpchar, 'D'::bpchar, 'E'::bpchar]))),
    CONSTRAINT productos_nombre_largo CHECK ((char_length(nombre) <= 200)),
    CONSTRAINT productos_origen_valido CHECK ((origen = ANY (ARRAY['carga_csv'::text, 'prediccion'::text]))),
    CONSTRAINT productos_posible_aceite_palma_check CHECK (((posible_aceite_palma >= (0)::double precision) AND (posible_aceite_palma <= (20)::double precision))),
    CONSTRAINT productos_prediccion CHECK (((origen <> 'prediccion'::text) OR ((carga_id IS NULL) AND (nutriscore_ia IS NOT NULL) AND (modelo_id IS NOT NULL) AND (probabilidades_ia IS NOT NULL) AND (confianza_ia IS NOT NULL) AND ((nutriscore_real IS NULL) = (real_registrado_en IS NULL))))),
    CONSTRAINT productos_proteinas_g_check CHECK (((proteinas_g >= (0)::double precision) AND (proteinas_g <= (100)::double precision))),
    CONSTRAINT productos_real_valido CHECK ((nutriscore_real = ANY (ARRAY['A'::bpchar, 'B'::bpchar, 'C'::bpchar, 'D'::bpchar, 'E'::bpchar]))),
    CONSTRAINT productos_sal_g_check CHECK (((sal_g >= (0)::double precision) AND (sal_g <= (100)::double precision))),
    CONSTRAINT productos_saturadas_coherentes CHECK ((grasas_saturadas_g <= (grasas_g + (0.5)::double precision))),
    CONSTRAINT productos_suma_coherente CHECK (((((COALESCE(grasas_g, (0)::double precision) + COALESCE(carbohidratos_g, (0)::double precision)) + proteinas_g) + sal_g) <= (105)::double precision)),
    CONSTRAINT productos_trans_coherentes CHECK ((grasas_trans_g <= (grasas_g + (0.5)::double precision))),
    CONSTRAINT productos_vitamina_a_g_check CHECK (((vitamina_a_g >= (0)::double precision) AND (vitamina_a_g <= (100)::double precision))),
    CONSTRAINT productos_vitamina_c_g_check CHECK (((vitamina_c_g >= (0)::double precision) AND (vitamina_c_g <= (100)::double precision)))
);

ALTER TABLE ONLY public.productos FORCE ROW LEVEL SECURITY;


ALTER TABLE public.productos OWNER TO app_migraciones;

--
-- Name: TABLE productos; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.productos IS 'Un producto por fila, con sus nutrientes por 100 g y DOS resultados: nutriscore_real (dato verdadero) y nutriscore_ia (lo que predijo el modelo). Filas de CSV: real sí, IA no. Predicciones: IA sí, y real cuando el usuario lo escribe. El entrenamiento usa TODAS las filas con nutriscore_real.';


--
-- Name: COLUMN productos.nutriscore_real; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON COLUMN public.productos.nutriscore_real IS 'Grado verdadero: del CSV o escrito por el usuario.';


--
-- Name: COLUMN productos.nutriscore_ia; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON COLUMN public.productos.nutriscore_ia IS 'Grado que predijo el modelo (modelo_id).';


--
-- Name: productos_id_seq; Type: SEQUENCE; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.productos ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.productos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sesiones; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.sesiones (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    usuario_id uuid NOT NULL,
    familia_id uuid NOT NULL,
    token_hash character(64) NOT NULL,
    creada_en timestamp with time zone DEFAULT now() NOT NULL,
    expira_en timestamp with time zone NOT NULL,
    revocada_en timestamp with time zone,
    motivo_revocacion text,
    reemplazada_por uuid,
    CONSTRAINT sesiones_expira_despues CHECK ((expira_en > creada_en)),
    CONSTRAINT sesiones_hash_formato CHECK ((token_hash ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT sesiones_motivo_valido CHECK ((motivo_revocacion = ANY (ARRAY['rotada'::text, 'cierre_sesion'::text, 'reuso_detectado'::text]))),
    CONSTRAINT sesiones_reemplazo CHECK (((reemplazada_por IS NULL) OR (motivo_revocacion = 'rotada'::text))),
    CONSTRAINT sesiones_revocacion CHECK (((revocada_en IS NULL) = (motivo_revocacion IS NULL)))
);


ALTER TABLE public.sesiones OWNER TO app_migraciones;

--
-- Name: TABLE sesiones; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.sesiones IS 'Una fila por cada token de renovación. Solo se guarda su SHA-256. familia_id agrupa las renovaciones de un mismo inicio de sesión.';


--
-- Name: usuarios; Type: TABLE; Schema: public; Owner: app_migraciones
--

CREATE TABLE public.usuarios (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    email text NOT NULL,
    nombre text NOT NULL,
    contrasena_hash text NOT NULL,
    rol text DEFAULT 'usuario'::text NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT usuarios_email_normalizado CHECK (((email = lower(btrim(email))) AND ((char_length(email) >= 3) AND (char_length(email) <= 254)) AND (POSITION(('@'::text) IN (email)) > 1))),
    CONSTRAINT usuarios_nombre_largo CHECK (((char_length(btrim(nombre)) >= 1) AND (char_length(btrim(nombre)) <= 80))),
    CONSTRAINT usuarios_rol_valido CHECK ((rol = ANY (ARRAY['usuario'::text, 'admin'::text])))
);


ALTER TABLE public.usuarios OWNER TO app_migraciones;

--
-- Name: TABLE usuarios; Type: COMMENT; Schema: public; Owner: app_migraciones
--

COMMENT ON TABLE public.usuarios IS 'Personas que usan el sistema. La contraseña se guarda como hash argon2id.';


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: cargas_csv cargas_csv_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.cargas_csv
    ADD CONSTRAINT cargas_csv_pkey PRIMARY KEY (id);


--
-- Name: entrenamientos entrenamientos_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.entrenamientos
    ADD CONSTRAINT entrenamientos_pkey PRIMARY KEY (id);


--
-- Name: filas_rechazadas filas_rechazadas_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.filas_rechazadas
    ADD CONSTRAINT filas_rechazadas_pkey PRIMARY KEY (id);


--
-- Name: historial_modelos historial_modelos_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.historial_modelos
    ADD CONSTRAINT historial_modelos_pkey PRIMARY KEY (id);


--
-- Name: modelos modelos_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.modelos
    ADD CONSTRAINT modelos_pkey PRIMARY KEY (id);


--
-- Name: modelos modelos_un_entrenamiento; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.modelos
    ADD CONSTRAINT modelos_un_entrenamiento UNIQUE (entrenamiento_id);


--
-- Name: productos productos_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_pkey PRIMARY KEY (id);


--
-- Name: sesiones sesiones_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.sesiones
    ADD CONSTRAINT sesiones_pkey PRIMARY KEY (id);


--
-- Name: sesiones sesiones_token_hash_unico; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.sesiones
    ADD CONSTRAINT sesiones_token_hash_unico UNIQUE (token_hash);


--
-- Name: usuarios usuarios_email_unico; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_email_unico UNIQUE (email);


--
-- Name: usuarios usuarios_pkey; Type: CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_pkey PRIMARY KEY (id);


--
-- Name: entrenamientos_en_cola; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX entrenamientos_en_cola ON public.entrenamientos USING btree (creado_en) WHERE (estado = 'en_cola'::text);


--
-- Name: entrenamientos_uno_a_la_vez; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE UNIQUE INDEX entrenamientos_uno_a_la_vez ON public.entrenamientos USING btree (estado) WHERE (estado = 'entrenando'::text);


--
-- Name: filas_rechazadas_por_carga; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX filas_rechazadas_por_carga ON public.filas_rechazadas USING btree (carga_id, numero_fila);


--
-- Name: historial_por_modelo; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX historial_por_modelo ON public.historial_modelos USING btree (modelo_id, creado_en);


--
-- Name: modelos_un_activo; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE UNIQUE INDEX modelos_un_activo ON public.modelos USING btree (estado) WHERE (estado = 'activo'::text);


--
-- Name: productos_codigo_cargado; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE UNIQUE INDEX productos_codigo_cargado ON public.productos USING btree (codigo) WHERE (origen = 'carga_csv'::text);


--
-- Name: productos_por_carga; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX productos_por_carga ON public.productos USING btree (carga_id) WHERE (carga_id IS NOT NULL);


--
-- Name: productos_predicciones_por_usuario; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX productos_predicciones_por_usuario ON public.productos USING btree (usuario_id, creado_en DESC) WHERE (origen = 'prediccion'::text);


--
-- Name: sesiones_familia_vigente; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX sesiones_familia_vigente ON public.sesiones USING btree (familia_id) WHERE (revocada_en IS NULL);


--
-- Name: sesiones_usuario; Type: INDEX; Schema: public; Owner: app_migraciones
--

CREATE INDEX sesiones_usuario ON public.sesiones USING btree (usuario_id);


--
-- Name: modelos modelos_auditar_alta; Type: TRIGGER; Schema: public; Owner: app_migraciones
--

CREATE TRIGGER modelos_auditar_alta AFTER INSERT ON public.modelos FOR EACH ROW EXECUTE FUNCTION public.registrar_cambio_de_estado();


--
-- Name: modelos modelos_auditar_estado; Type: TRIGGER; Schema: public; Owner: app_migraciones
--

CREATE TRIGGER modelos_auditar_estado AFTER UPDATE OF estado ON public.modelos FOR EACH ROW WHEN ((old.estado IS DISTINCT FROM new.estado)) EXECUTE FUNCTION public.registrar_cambio_de_estado();


--
-- Name: modelos modelos_integridad; Type: TRIGGER; Schema: public; Owner: app_migraciones
--

CREATE TRIGGER modelos_integridad BEFORE INSERT OR UPDATE ON public.modelos FOR EACH ROW EXECUTE FUNCTION public.modelos_integridad();


--
-- Name: modelos modelos_quien_cambia_estado; Type: TRIGGER; Schema: public; Owner: app_migraciones
--

CREATE TRIGGER modelos_quien_cambia_estado BEFORE UPDATE OF estado ON public.modelos FOR EACH ROW WHEN ((old.estado IS DISTINCT FROM new.estado)) EXECUTE FUNCTION public.modelos_quien_cambia_estado();


--
-- Name: productos productos_proteger; Type: TRIGGER; Schema: public; Owner: app_migraciones
--

CREATE TRIGGER productos_proteger BEFORE UPDATE ON public.productos FOR EACH ROW EXECUTE FUNCTION public.productos_proteger();


--
-- Name: cargas_csv cargas_csv_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.cargas_csv
    ADD CONSTRAINT cargas_csv_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id);


--
-- Name: entrenamientos entrenamientos_solicitado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.entrenamientos
    ADD CONSTRAINT entrenamientos_solicitado_por_fkey FOREIGN KEY (solicitado_por) REFERENCES public.usuarios(id);


--
-- Name: filas_rechazadas filas_rechazadas_carga_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.filas_rechazadas
    ADD CONSTRAINT filas_rechazadas_carga_id_fkey FOREIGN KEY (carga_id) REFERENCES public.cargas_csv(id);


--
-- Name: historial_modelos historial_modelos_modelo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.historial_modelos
    ADD CONSTRAINT historial_modelos_modelo_id_fkey FOREIGN KEY (modelo_id) REFERENCES public.modelos(id);


--
-- Name: historial_modelos historial_modelos_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.historial_modelos
    ADD CONSTRAINT historial_modelos_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id);


--
-- Name: modelos modelos_entrenamiento_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.modelos
    ADD CONSTRAINT modelos_entrenamiento_id_fkey FOREIGN KEY (entrenamiento_id) REFERENCES public.entrenamientos(id);


--
-- Name: productos productos_carga_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_carga_id_fkey FOREIGN KEY (carga_id) REFERENCES public.cargas_csv(id);


--
-- Name: productos productos_modelo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_modelo_id_fkey FOREIGN KEY (modelo_id) REFERENCES public.modelos(id);


--
-- Name: productos productos_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id);


--
-- Name: sesiones sesiones_reemplazada_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.sesiones
    ADD CONSTRAINT sesiones_reemplazada_por_fkey FOREIGN KEY (reemplazada_por) REFERENCES public.sesiones(id);


--
-- Name: sesiones sesiones_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: app_migraciones
--

ALTER TABLE ONLY public.sesiones
    ADD CONSTRAINT sesiones_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id);


--
-- Name: entrenamientos; Type: ROW SECURITY; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.entrenamientos ENABLE ROW LEVEL SECURITY;

--
-- Name: entrenamientos entrenamientos_admin_o_worker; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY entrenamientos_admin_o_worker ON public.entrenamientos TO app_entrenamiento USING ((public.rol_actual() = ANY (ARRAY['admin'::text, 'servicio'::text]))) WITH CHECK ((public.rol_actual() = ANY (ARRAY['admin'::text, 'servicio'::text])));


--
-- Name: entrenamientos entrenamientos_lector; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY entrenamientos_lector ON public.entrenamientos FOR SELECT TO lector USING (true);


--
-- Name: productos; Type: ROW SECURITY; Schema: public; Owner: app_migraciones
--

ALTER TABLE public.productos ENABLE ROW LEVEL SECURITY;

--
-- Name: productos productos_entrenamiento_cargar; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_entrenamiento_cargar ON public.productos FOR INSERT TO app_entrenamiento WITH CHECK (((origen = 'carga_csv'::text) AND (public.rol_actual() = 'admin'::text)));


--
-- Name: productos productos_entrenamiento_ver; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_entrenamiento_ver ON public.productos FOR SELECT TO app_entrenamiento USING ((public.rol_actual() = ANY (ARRAY['admin'::text, 'servicio'::text])));


--
-- Name: productos productos_ia_predecir; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_ia_predecir ON public.productos FOR INSERT TO app_ia WITH CHECK (((origen = 'prediccion'::text) AND (usuario_id = public.usuario_actual()) AND (public.rol_actual() = ANY (ARRAY['usuario'::text, 'admin'::text]))));


--
-- Name: productos productos_ia_resultado_real; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_ia_resultado_real ON public.productos FOR UPDATE TO app_ia USING (((origen = 'prediccion'::text) AND (usuario_id = public.usuario_actual()))) WITH CHECK (((origen = 'prediccion'::text) AND (usuario_id = public.usuario_actual())));


--
-- Name: productos productos_ia_ver; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_ia_ver ON public.productos FOR SELECT TO app_ia USING (((origen = 'prediccion'::text) AND ((usuario_id = public.usuario_actual()) OR (public.rol_actual() = 'admin'::text))));


--
-- Name: productos productos_lector; Type: POLICY; Schema: public; Owner: app_migraciones
--

CREATE POLICY productos_lector ON public.productos FOR SELECT TO lector USING (true);


--
-- Name: SCHEMA public; Type: ACL; Schema: -; Owner: pg_database_owner
--

REVOKE USAGE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_autenticacion;
GRANT USAGE ON SCHEMA public TO app_ia;
GRANT USAGE ON SCHEMA public TO app_entrenamiento;
GRANT USAGE ON SCHEMA public TO lector;


--
-- Name: FUNCTION modelos_integridad(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.modelos_integridad() FROM PUBLIC;


--
-- Name: FUNCTION productos_proteger(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.productos_proteger() FROM PUBLIC;


--
-- Name: FUNCTION registrar_cambio_de_estado(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.registrar_cambio_de_estado() FROM PUBLIC;


--
-- Name: FUNCTION rol_actual(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.rol_actual() FROM PUBLIC;
GRANT ALL ON FUNCTION public.rol_actual() TO app_ia;
GRANT ALL ON FUNCTION public.rol_actual() TO app_entrenamiento;


--
-- Name: FUNCTION solicitud_actual(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.solicitud_actual() FROM PUBLIC;
GRANT ALL ON FUNCTION public.solicitud_actual() TO app_ia;
GRANT ALL ON FUNCTION public.solicitud_actual() TO app_entrenamiento;


--
-- Name: FUNCTION transicion_permitida(desde text, hacia text); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.transicion_permitida(desde text, hacia text) FROM PUBLIC;
GRANT ALL ON FUNCTION public.transicion_permitida(desde text, hacia text) TO app_ia;
GRANT ALL ON FUNCTION public.transicion_permitida(desde text, hacia text) TO app_entrenamiento;


--
-- Name: FUNCTION usuario_actual(); Type: ACL; Schema: public; Owner: app_migraciones
--

REVOKE ALL ON FUNCTION public.usuario_actual() FROM PUBLIC;
GRANT ALL ON FUNCTION public.usuario_actual() TO app_ia;
GRANT ALL ON FUNCTION public.usuario_actual() TO app_entrenamiento;


--
-- Name: TABLE cargas_csv; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT ON TABLE public.cargas_csv TO app_entrenamiento;
GRANT SELECT ON TABLE public.cargas_csv TO lector;


--
-- Name: TABLE entrenamientos; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT,UPDATE ON TABLE public.entrenamientos TO app_entrenamiento;
GRANT SELECT ON TABLE public.entrenamientos TO lector;


--
-- Name: TABLE filas_rechazadas; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT ON TABLE public.filas_rechazadas TO app_entrenamiento;
GRANT SELECT ON TABLE public.filas_rechazadas TO lector;


--
-- Name: TABLE historial_modelos; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT ON TABLE public.historial_modelos TO app_ia;
GRANT SELECT ON TABLE public.historial_modelos TO app_entrenamiento;
GRANT SELECT ON TABLE public.historial_modelos TO lector;


--
-- Name: TABLE modelos; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT ON TABLE public.modelos TO app_ia;
GRANT SELECT,INSERT ON TABLE public.modelos TO app_entrenamiento;
GRANT SELECT ON TABLE public.modelos TO lector;


--
-- Name: COLUMN modelos.estado; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(estado) ON TABLE public.modelos TO app_ia;
GRANT UPDATE(estado) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.filas_entrenamiento; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(filas_entrenamiento) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.filas_validacion; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(filas_validacion) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.filas_prueba; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(filas_prueba) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.huella_datos; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(huella_datos) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.f1_macro; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(f1_macro) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.exactitud; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(exactitud) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.precision_macro; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(precision_macro) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.recall_macro; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(recall_macro) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.f1_macro_prueba; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(f1_macro_prueba) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.metricas; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(metricas) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.decision_calidad; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(decision_calidad) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.politica_calidad; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(politica_calidad) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.archivo; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(archivo) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.archivo_sha256; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(archivo_sha256) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.archivo_bytes; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(archivo_bytes) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.librerias; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(librerias) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.muestra_control; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(muestra_control) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: COLUMN modelos.segundos_entrenamiento; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(segundos_entrenamiento) ON TABLE public.modelos TO app_entrenamiento;


--
-- Name: TABLE productos; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT ON TABLE public.productos TO app_ia;
GRANT SELECT,INSERT ON TABLE public.productos TO app_entrenamiento;
GRANT SELECT ON TABLE public.productos TO lector;


--
-- Name: COLUMN productos.nutriscore_real; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(nutriscore_real) ON TABLE public.productos TO app_ia;


--
-- Name: COLUMN productos.real_registrado_en; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT UPDATE(real_registrado_en) ON TABLE public.productos TO app_ia;


--
-- Name: TABLE sesiones; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT,UPDATE ON TABLE public.sesiones TO app_autenticacion;


--
-- Name: TABLE usuarios; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT,INSERT,UPDATE ON TABLE public.usuarios TO app_autenticacion;


--
-- Name: COLUMN usuarios.id; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(id) ON TABLE public.usuarios TO app_ia;
GRANT SELECT(id) ON TABLE public.usuarios TO app_entrenamiento;
GRANT SELECT(id) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.email; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(email) ON TABLE public.usuarios TO app_ia;
GRANT SELECT(email) ON TABLE public.usuarios TO app_entrenamiento;
GRANT SELECT(email) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.nombre; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(nombre) ON TABLE public.usuarios TO app_ia;
GRANT SELECT(nombre) ON TABLE public.usuarios TO app_entrenamiento;
GRANT SELECT(nombre) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.rol; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(rol) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.activo; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(activo) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.creado_en; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(creado_en) ON TABLE public.usuarios TO lector;


--
-- Name: COLUMN usuarios.actualizado_en; Type: ACL; Schema: public; Owner: app_migraciones
--

GRANT SELECT(actualizado_en) ON TABLE public.usuarios TO lector;


--
-- PostgreSQL database dump complete
--

\unrestrict oVZcZZYl0POfNCMHyjnzsw5836IrO6hqdAXq6c0npWSeg2UagPxXecq90uhtSAF

