// Tipos de los contratos HTTP del backend. Son copia fiel de los esquemas Pydantic de cada
// servicio (services/*/app/esquemas); si un esquema cambia, este archivo cambia con él.
// tests/contratos/test_tipos_frontend.py compara los campos de cada interfaz con su esquema.
// Swagger de cada servicio: /api/autenticacion/docs, /api/ia/docs, /api/entrenamiento/docs.

export type Grado = "A" | "B" | "C" | "D" | "E";
export const GRADOS: readonly Grado[] = ["A", "B", "C", "D", "E"];
export type Rol = "usuario" | "admin";

// ---------- Errores (formato común de los tres servicios) ----------
export interface DetalleDeErrorApi {
  codigo: string;
  mensaje: string;
  solicitud_id: string | null;
  detalles?: Array<Record<string, unknown>>;
}

// ---------- auth_service ----------
export interface Token {
  token_acceso: string;
  tipo: "bearer";
  expira_en_s: number;
}

export interface Usuario {
  id: string;
  email: string;
  nombre: string;
  rol: Rol;
}

// ---------- ia_backend ----------
export interface Nutriente {
  columna: string;
  etiqueta: string;
  unidad: string;
  minimo: number;
  maximo: number;
  obligatorio: boolean;
}

export interface EsquemaDeEntrada {
  nutrientes: Nutriente[];
  grupos_alimento: Record<string, string[]>;
  grados: Grado[];
}

export interface ModeloUsado {
  id: number;
  version: string;
  algoritmo: string;
}

export interface Prediccion {
  id: number;
  creado_en: string;
  codigo: string | null;
  nombre: string | null;
  nutriscore_ia: Grado;
  confianza: number;
  probabilidades: Record<string, number>;
  nutriscore_real: Grado | null;
  acierto: boolean | null;
  modelo: ModeloUsado;
  tiempo_inferencia_ms: number | null;
  usuario_id: string;
  usuario_email: string | null;
  entradas: Record<string, unknown>;
}

export interface Pagina<T> {
  total: number;
  pagina: number;
  por_pagina: number;
  elementos: T[];
}

export interface ResumenDePredicciones {
  total: number;
  con_resultado_real: number;
  aciertos: number;
  exactitud_real: number | null;
  por_grado_ia: Record<string, number>;
}

export type EstadoModelo =
  | "candidato"
  | "evaluando"
  | "aprobado"
  | "activo"
  | "rechazado"
  | "archivado";

export interface FichaDeModelo {
  id: number;
  version: string;
  entrenamiento_id: number;
  algoritmo: string;
  estado: EstadoModelo;
  hiperparametros: Record<string, number | string>;
  filas_entrenamiento: number | null;
  filas_validacion: number | null;
  filas_prueba: number | null;
  f1_macro: number | null;
  exactitud: number | null;
  precision_macro: number | null;
  recall_macro: number | null;
  f1_macro_prueba: number | null;
  archivo_bytes: number | null;
  archivo_sha256: string | null;
  segundos_entrenamiento: number | null;
  creado_en: string;
  actualizado_en: string;
}

export interface MetricasDeConjunto {
  filas: number;
  exactitud: number;
  precision_macro: number;
  recall_macro: number;
  f1_macro: number;
  por_clase: Record<string, { precision: number; recall: number; f1: number; soporte: number }>;
  matriz_confusion: { etiquetas: string[]; valores: number[][] };
  por_grupo: Record<string, { soporte: number; f1_macro: number }>;
}

export interface CriterioDeCalidad {
  nombre: string;
  descripcion: string;
  valor: number | null;
  umbral: number | null;
  cumple: boolean;
  bloqueante: boolean;
}

export interface CambioDeEstado {
  estado_anterior: string | null;
  estado_nuevo: string;
  usuario_bd: string;
  usuario_email: string | null;
  creado_en: string;
}

export interface DetalleDeModelo extends FichaDeModelo {
  metricas: { validacion: MetricasDeConjunto; prueba: MetricasDeConjunto } | null;
  decision_calidad: {
    version_politica: string;
    aprobado: boolean;
    criterios: CriterioDeCalidad[];
  } | null;
  politica_calidad: string | null;
  huella_datos: string | null;
  librerias: Record<string, string> | null;
  historial: CambioDeEstado[];
}

export interface ResultadoDeActivacion {
  modelo_id: number;
  version: string;
  hubo_cambio: boolean;
  anterior_id: number | null;
}

export interface SaludIa {
  estado: "ok" | "sin_modelo";
  servicio: "ia_backend";
  base_de_datos: "ok";
  modelo_activo: {
    id: number;
    version: string;
    algoritmo: string;
    f1_macro: number | null;
    cargado_en: string;
  } | null;
}

// ---------- retrain_service ----------
export interface Carga {
  id: number;
  nombre_archivo: string;
  tamano_bytes: number;
  sha256_archivo: string;
  estado: "completada" | "rechazada";
  error: string | null;
  filas_enviadas: number;
  filas_nuevas: number;
  filas_duplicadas: number;
  filas_invalidas: number;
  mensaje: string;
  segundos: number | null;
  usuario_id: string;
  usuario_email: string | null;
  creada_en: string;
}

export type TipoDeRechazo = "duplicada" | "invalida";

export interface FilaRechazada {
  numero_fila: number;
  codigo: string | null;
  tipo: TipoDeRechazo;
  motivo: string;
}

export interface ResumenDeDatos {
  productos_csv: number;
  predicciones: number;
  predicciones_con_real: number;
  filas_para_entrenar: number;
  por_grado: Record<string, number>;
  cargas: number;
  modelos: number;
}

export type NombreAlgoritmo = "lightgbm" | "random_forest" | "arbol_decision";
export type OrigenDeDatos = "todos" | "solo_csv";

export interface Hiperparametro {
  nombre: string;
  nombre_libreria: string;
  descripcion: string;
  por_defecto: number;
  minimo: number;
  maximo: number;
  entero: boolean;
}

export interface OpcionesDeEntrenamiento {
  algoritmos: Array<{
    nombre: NombreAlgoritmo;
    titulo: string;
    descripcion: string;
    hiperparametros: Hiperparametro[];
    fijos: Record<string, string>;
  }>;
  datos: Array<{ valor: OrigenDeDatos; descripcion: string }>;
  minimo_filas: number;
  politica_calidad: Record<string, number | string>;
}

export interface PedidoDeEntrenamiento {
  algoritmo: NombreAlgoritmo;
  hiperparametros: Record<string, number>;
  datos: OrigenDeDatos;
  activar_si_aprueba: boolean;
}

export type EstadoEntrenamiento = "en_cola" | "entrenando" | "terminado" | "fallido";

export interface Entrenamiento {
  id: number;
  algoritmo: NombreAlgoritmo;
  hiperparametros: Record<string, number>;
  datos: OrigenDeDatos;
  activar_si_aprueba: boolean;
  estado: EstadoEntrenamiento;
  etapa: string | null;
  activacion: "no_solicitada" | "activado" | "fallida" | "omitida";
  error: string | null;
  intentos: number;
  creado_en: string;
  iniciado_en: string | null;
  terminado_en: string | null;
  segundos: number | null;
  solicitado_por_email: string | null;
  modelo: { id: number; version: string; estado: EstadoModelo; f1_macro: number | null } | null;
}

export interface SaludSimple {
  estado: "ok";
  servicio: string;
  base_de_datos: "ok";
}
