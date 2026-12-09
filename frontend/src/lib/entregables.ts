// Contenido de la página de inicio y de /entregables/[slug]: un apartado por cada punto de la
// rúbrica. Todo lo que se afirma aquí sale del repositorio (script de entrenamiento, migraciones,
// docs/resultados/) o del sistema funcionando; las cifras de modelos son las de la comparación
// con la primera parte de la demo (01_parte_60.csv, 151.610 filas).

export const REPOSITORIO = "https://github.com/AlvaroThg/final_openfood";
export const KAGGLE = "https://www.kaggle.com/datasets/openfoodfacts/world-food-facts";
export const ARCHIVO = (ruta: string) => `${REPOSITORIO}/blob/main/${ruta}`;
/** Documento CRISP-ML(Q) en Google Docs (cronograma y fases). */
export const DOCUMENTO_CRISP = "https://docs.google.com/document/d/1ORHGjRrOU9F58YCwM1biYh_btyG8W8LIYPCxPVB1OCE/edit";

export type Icono =
  | "datos"
  | "repo"
  | "clasificacion"
  | "cronograma"
  | "base"
  | "script"
  | "api"
  | "interfaz"
  | "modelos"
  | "metricas"
  | "prediccion"
  | "historial"
  | "reentrenamiento"
  | "archivos";

export interface Seccion {
  titulo: string;
  parrafos?: string[];
  lista?: string[];
  tabla?: { cabeceras: string[]; filas: string[][] };
  codigo?: string;
}

export interface Entregable {
  slug: string;
  numero: number;
  titulo: string;
  resumen: string;
  icono: Icono;
  secciones: Seccion[];
  enlaces: Array<{ texto: string; href: string }>;
  /** Dónde verlo funcionando dentro de la aplicación. */
  enLaApp?: { texto: string; href: string };
  /** Componente especial que se dibuja en la página (por ahora, el diagrama de la base). */
  especial?: "diagrama-base";
}

export const ENTREGABLES: Entregable[] = [
  {
    slug: "dataset-y-variable-objetivo",
    numero: 1,
    titulo: "Dataset y variable objetivo",
    resumen: "Open Food Facts (Kaggle): 252.684 productos limpios. Se predice el Nutri-Score, de A a E.",
    icono: "datos",
    secciones: [
      {
        titulo: "De dónde salen los datos",
        parrafos: [
          "Open Food Facts es una base colaborativa de productos alimenticios de todo el mundo. Se usó el volcado publicado en Kaggle (openfoodfacts/world-food-facts), bajo licencia ODbL.",
          "El script scripts/preparar_csv.py toma el TSV original, se queda con los productos que tienen Nutri-Score y nutrientes por 100 g, traduce las columnas al español y arma los dos CSV de la demo.",
        ],
      },
      {
        titulo: "Variable objetivo: nutriscore",
        parrafos: [
          "Es la letra del Nutri-Score: A (mejor calidad nutricional) a E (peor). Distribución en el dataset limpio (252.684 productos):",
        ],
        tabla: {
          cabeceras: ["Grado", "Productos", "Porcentaje"],
          filas: [
            ["A", "40.193", "15,9 %"],
            ["B", "38.743", "15,3 %"],
            ["C", "52.546", "20,8 %"],
            ["D", "71.785", "28,4 %"],
            ["E", "49.417", "19,6 %"],
          ],
        },
      },
      {
        titulo: "Variables de entrada",
        lista: [
          "Obligatorias: energía (kJ), grasas saturadas, azúcares, proteínas y sal, por 100 g.",
          "Opcionales: grasas totales y trans, colesterol, carbohidratos, fibra, calcio, hierro, vitaminas A y C, % de frutas y verduras, aditivos, aceite de palma.",
          "Categóricas: grupo y subgrupo de alimento (9 grupos).",
          "Identificador: código de barras, que define si una fila es duplicada.",
        ],
      },
      {
        titulo: "Archivos de la demo: el dataset en 60 %, 30 % y 10 %",
        tabla: {
          cabeceras: ["Archivo", "Filas", "Resultado al subirlo"],
          filas: [
            ["01_parte_60.csv", "151.610", "Todas nuevas: con ellas se entrena el primer modelo"],
            ["02_parte_30.csv", "76.606", "75.806 cargadas · 600 duplicadas · 200 inválidas"],
            ["03_parte_10.csv", "26.068", "25.268 cargadas · 600 duplicadas · 200 inválidas"],
          ],
        },
      },
    ],
    enlaces: [
      { texto: "Dataset en Kaggle", href: KAGGLE },
      { texto: "datos/LEEME.md", href: ARCHIVO("datos/LEEME.md") },
      { texto: "scripts/preparar_csv.py", href: ARCHIVO("scripts/preparar_csv.py") },
    ],
    enLaApp: { texto: "Subir un CSV", href: "/datos" },
  },
  {
    slug: "repositorio",
    numero: 2,
    titulo: "Repositorio en GitHub",
    resumen: "Repositorio público con historial de commits, README y revisión automática de PR con CodeRabbit.",
    icono: "repo",
    secciones: [
      {
        titulo: "Qué hay en el repositorio",
        lista: [
          "services/: auth_service, ia_backend y retrain_service, cada uno por capas.",
          "ml/entrenamiento_nutriscore.py: el script único de entrenamiento.",
          "db/: migraciones de Alembic (tablas, permisos y seguridad por filas).",
          "frontend/: la interfaz en Next.js.",
          "tests/: pruebas unitarias, de integración con PostgreSQL real y de punta a punta con el sistema en Docker.",
          "docs/: arquitectura, seguridad, base de datos, ciclo de vida del modelo, ADR y Swagger exportado.",
        ],
      },
      {
        titulo: "Revisión de código con IA",
        parrafos: [
          "Cada pull request lo revisa CodeRabbit (configurado en .coderabbit.yaml, en español). Además, GitHub Actions corre lint, formato, tipos, pruebas, build del frontend y de las imágenes Docker, y con esas imágenes recorre la demo completa (prueba de punta a punta).",
        ],
      },
    ],
    enlaces: [
      { texto: "Repositorio", href: REPOSITORIO },
      { texto: "README", href: ARCHIVO("README.md") },
      { texto: "Commits", href: `${REPOSITORIO}/commits/main` },
    ],
  },
  {
    slug: "tipo-de-problema",
    numero: 3,
    titulo: "Clasificación, y por qué",
    resumen: "Clasificación multiclase: la salida es una de cinco letras ordenadas, no un número continuo.",
    icono: "clasificacion",
    secciones: [
      {
        titulo: "Por qué clasificación",
        lista: [
          "Lo que se predice es una categoría (A, B, C, D o E). No tiene sentido predecir 'C y medio'.",
          "La persona necesita la letra: es lo que aparece en el envase y lo que se compara con el valor real.",
          "Permite medir el rendimiento por clase (precisión y recall de cada letra) y ver con la matriz de confusión entre qué letras se confunde.",
          "Las clases están algo desbalanceadas (D es la más común), por eso los modelos usan pesos balanceados y la métrica principal es F1 macro.",
        ],
      },
      {
        titulo: "Por qué no regresión",
        parrafos: [
          "Una regresión daría un número que después habría que cortar en rangos, sumando error en los bordes. Además las métricas de regresión (error cuadrático) no dicen si la letra final es correcta.",
        ],
      },
    ],
    enlaces: [{ texto: "Encabezado del script", href: ARCHIVO("ml/entrenamiento_nutriscore.py") }],
  },
  {
    slug: "cronograma-crisp-ml-q",
    numero: 4,
    titulo: "Cronograma CRISP-ML(Q)",
    resumen: "Seis fases de CRISP-ML(Q) en fechas consecutivas, sin solaparse.",
    icono: "cronograma",
    secciones: [
      {
        titulo: "Fases y fechas",
        tabla: {
          cabeceras: ["Fase", "Desde", "Hasta", "Resultado"],
          filas: [
            ["1. Comprensión del negocio y de los datos", "03/11/2026", "07/11/2026", "Objetivo, variable objetivo, criterios de éxito"],
            ["2. Ingeniería de datos", "08/11/2026", "14/11/2026", "Limpieza, contrato de datos, CSV de la demo"],
            ["3. Ingeniería del modelo", "15/11/2026", "18/11/2026", "Pipeline y comparación de 3 algoritmos"],
            ["4. Evaluación y aseguramiento de calidad", "19/11/2026", "21/11/2026", "Métricas, política de calidad qp-2"],
            ["5. Despliegue", "22/11/2026", "23/11/2026", "Servicios en Docker, API y primera entrega"],
            ["6. Monitoreo y mantenimiento", "24/11/2026", "09/12/2026", "Correcciones del docente, reentrenamiento con datos reales"],
          ],
        },
      },
    ],
    enlaces: [],
  },
  {
    slug: "base-de-datos",
    numero: 5,
    titulo: "Diagrama de la base de datos",
    resumen: "8 tablas en PostgreSQL, en tres áreas: cuentas, datos y modelos. Todo vive en la base, nada en archivos.",
    icono: "base",
    especial: "diagrama-base",
    secciones: [
      {
        titulo: "Decisiones de diseño",
        lista: [
          "productos guarda las filas de los CSV y también las predicciones (origen = carga_csv o prediccion). Así una predicción con resultado real sirve para entrenar sin copiarla a otra tabla.",
          "Un índice único parcial sobre codigo (solo para origen carga_csv) impide duplicados aunque dos cargas corran a la vez.",
          "Los modelos se guardan en la tabla modelos como bytes (bytea), con su SHA-256, métricas y librerías.",
          "historial_modelos registra cada cambio de estado con un trigger: quién y cuándo.",
          "Cada servicio entra con su propio usuario de PostgreSQL y permisos mínimos; la seguridad por filas (RLS) impide ver predicciones de otra persona.",
        ],
      },
    ],
    enlaces: [
      { texto: "Migración de tablas", href: ARCHIVO("db/migrations/versions/0001_esquema.py") },
      { texto: "Migración de seguridad", href: ARCHIVO("db/migrations/versions/0002_seguridad.py") },
      { texto: "docs/database.md", href: ARCHIVO("docs/database.md") },
    ],
  },
  {
    slug: "script-de-entrenamiento",
    numero: 6,
    titulo: "Script de entrenamiento",
    resumen: "Un solo archivo, ordenado como el pipeline: contrato de datos → validación → división → pipeline → métricas → calidad.",
    icono: "script",
    secciones: [
      {
        titulo: "El pipeline, de arriba hacia abajo",
        lista: [
          "1. Contrato de datos: columnas, unidades, rangos y obligatorias.",
          "2. Validación de filas: cada fila queda nueva, duplicada o inválida (con su motivo).",
          "3. División 70/15/15 por hash del código de barras: un producto siempre cae en el mismo conjunto, incluso al reentrenar.",
          "4. Pipeline: mediana + indicador de faltante para números; one-hot para grupo y subgrupo; luego el algoritmo.",
          "5. Entrenamiento con semilla fija (42).",
          "6. Métricas: exactitud, precisión, recall, F1 macro, por clase, por grupo y matriz de confusión.",
          "7. Política de calidad qp-2.",
          "8. Guardar y cargar el modelo como bytes con verificación de SHA-256 y versiones.",
          "9. Uso desde la terminal.",
        ],
      },
      {
        titulo: "Ejecutarlo a mano",
        codigo: "pip install ./ml\npython ml/entrenamiento_nutriscore.py --csv datos/01_parte_60.csv",
      },
      {
        titulo: "Una sola fuente",
        parrafos: [
          "retrain_service y ia_backend importan este mismo archivo: la validación del CSV, la del formulario de predicción y el entrenamiento usan exactamente las mismas reglas.",
        ],
      },
    ],
    enlaces: [{ texto: "ml/entrenamiento_nutriscore.py", href: ARCHIVO("ml/entrenamiento_nutriscore.py") }],
  },
  {
    slug: "api-rest",
    numero: 7,
    titulo: "API REST y Swagger",
    resumen: "Tres servicios con Swagger propio, /health visible y errores con un formato único en español.",
    icono: "api",
    secciones: [
      {
        titulo: "Servicios",
        tabla: {
          cabeceras: ["Servicio", "Prefijo", "Qué hace"],
          filas: [
            ["auth_service", "/api/autenticacion", "Registro, sesión, tokens RS256 y JWKS"],
            ["ia_backend", "/api/ia", "Predicciones, resultado real, historial, modelos"],
            ["retrain_service", "/api/entrenamiento", "Cargas de CSV, entrenamientos"],
          ],
        },
      },
      {
        titulo: "Cómo probarla",
        lista: [
          "Abrir el Swagger del servicio y pulsar Authorize con el token de acceso.",
          "GET /health de cada servicio responde sin sesión: estado y base de datos.",
          "Los errores siempre tienen la forma { error: { codigo, mensaje, solicitud_id } }.",
        ],
      },
    ],
    enlaces: [
      { texto: "Swagger autenticación", href: "/api/autenticacion/docs" },
      { texto: "Swagger IA", href: "/api/ia/docs" },
      { texto: "Swagger entrenamiento", href: "/api/entrenamiento/docs" },
    ],
    enLaApp: { texto: "Estado del sistema", href: "/panel" },
  },
  {
    slug: "interfaz",
    numero: 8,
    titulo: "Interfaz e identidad",
    resumen: "Logo propio, tipografías Bricolage Grotesque y Figtree, paleta crema y verde bosque, animaciones con Motion.",
    icono: "interfaz",
    secciones: [
      {
        titulo: "Identidad",
        lista: [
          "Logo: una hoja con la escala de cinco puntos A → E en su nervadura (diseño propio).",
          "Tipografías: Bricolage Grotesque para títulos, Figtree para el texto.",
          "Colores: crema cálido, verde bosque y mandarina; la escala A-E siempre acompañada de su letra.",
          "Animaciones cortas (Motion) que se desactivan si el sistema pide reducir movimiento.",
        ],
      },
      {
        titulo: "Roles",
        lista: [
          "Usuario: predice, escribe el resultado real y ve su historial.",
          "Administrador (el docente): además carga CSV, entrena, compara y activa modelos.",
        ],
      },
    ],
    enlaces: [],
    enLaApp: { texto: "Entrar a la aplicación", href: "/ingresar" },
  },
  {
    slug: "modelos-comparados",
    numero: 9,
    titulo: "Modelos comparados",
    resumen: "LightGBM, Random Forest y árbol de decisión con los mismos datos. Gana LightGBM: F1 macro 0,975 con el 60 % y 0,979 con todo.",
    icono: "modelos",
    secciones: [
      {
        titulo: "Resultados con la primera parte, el 60 % (validación)",
        tabla: {
          cabeceras: ["Algoritmo", "Hiperparámetros", "F1 macro", "F1 prueba", "Tamaño", "Tiempo", "Calidad"],
          filas: [
            ["LightGBM", "400 árboles · tasa 0,05 · 63 hojas", "0,975", "0,974", "5,9 MB", "13,1 s", "Aprobado"],
            ["Árbol de decisión", "profundidad 20 · 20 por hoja", "0,905", "0,908", "0,2 MB", "2,0 s", "Rechazado"],
            ["Random Forest", "150 árboles · profundidad 18", "0,883", "0,883", "35,3 MB", "8,0 s", "Rechazado"],
          ],
        },
      },
      {
        titulo: "LightGBM al sumar las partes",
        tabla: {
          cabeceras: ["Datos", "Productos", "F1 macro", "F1 prueba"],
          filas: [
            ["60 %", "151.610", "0,975", "0,974"],
            ["60 % + 30 %", "227.416", "0,978", "0,978"],
            ["60 % + 30 % + 10 %", "252.684", "0,979", "0,978"],
          ],
        },
      },
      {
        titulo: "Por qué LightGBM",
        lista: [
          "Mejor F1 macro y mejor rendimiento en cada clase (la más difícil, B, queda en 0,958).",
          "Liviano: 5,9 MB, se guarda en la base y se carga en memoria sin problema.",
          "El árbol de decisión es la línea base: simple e interpretable, pero 7 puntos por debajo y con precisión de B 0,828, bajo el mínimo de 0,85.",
          "Random Forest no cumple la política: F1 menor a 0,90, precisión de B 0,792 y pesa más de 20 MB.",
        ],
      },
    ],
    enlaces: [
      { texto: "docs/resultados/metricas_modelos.json", href: ARCHIVO("docs/resultados/metricas_modelos.json") },
      { texto: "docs/resultados/evolucion_metricas.json", href: ARCHIVO("docs/resultados/evolucion_metricas.json") },
    ],
    enLaApp: { texto: "Comparar modelos", href: "/modelos" },
  },
  {
    slug: "metricas",
    numero: 10,
    titulo: "Métricas",
    resumen: "F1 macro es la principal: trata igual a las cinco letras aunque haya más productos D que B.",
    icono: "metricas",
    secciones: [
      {
        titulo: "Qué mide cada una",
        tabla: {
          cabeceras: ["Métrica", "Pregunta que responde"],
          filas: [
            ["Exactitud", "¿Qué parte de todas las predicciones fue correcta?"],
            ["Precisión (por clase)", "Cuando el modelo dice 'B', ¿cuántas veces es B de verdad?"],
            ["Recall (por clase)", "De todos los productos B, ¿cuántos encontró el modelo?"],
            ["F1 (por clase)", "Equilibrio entre precisión y recall de esa letra."],
            ["F1 macro", "Promedio simple del F1 de las cinco letras."],
            ["Matriz de confusión", "Entre qué letras se equivoca (casi siempre letras vecinas)."],
          ],
        },
      },
      {
        titulo: "Por qué F1 macro es la más importante",
        parrafos: [
          "La exactitud se puede inflar acertando mucho la clase más común (D). F1 macro da el mismo peso a A, B, C, D y E, así que un modelo que abandona una letra baja mucho. Por eso la política de calidad pide F1 macro ≥ 0,90 y además precisión y recall ≥ 0,85 en cada clase.",
        ],
      },
    ],
    enlaces: [],
    enLaApp: { texto: "Ver métricas de un modelo", href: "/modelos" },
  },
  {
    slug: "prediccion-de-datos-nuevos",
    numero: 11,
    titulo: "Predicción de datos nuevos",
    resumen: "Casos válidos e inválidos, por formulario y por CSV. El archivo CSV no se guarda: solo sus filas.",
    icono: "prediccion",
    secciones: [
      {
        titulo: "Formulario de predicción",
        lista: [
          "Válido: los 5 nutrientes obligatorios dentro de rango → grado, confianza y probabilidad de cada letra.",
          "Inválido: falta un dato, un valor negativo o mayor a 100 g, o un campo desconocido → error 422 con el motivo por campo, en español.",
          "Cada predicción se guarda con el modelo que respondió; después se puede escribir el Nutri-Score real.",
        ],
      },
      {
        titulo: "Carga de CSV",
        parrafos: [
          "Ejemplo real con 02_parte_30.csv: «Se enviaron 76.606 filas para carga: se cargaron 75.806 filas exitosamente, 600 filas no fueron cargadas por duplicidad y 200 eran inválidas.»",
          "¿Se guarda el CSV? No. Se guardan las filas válidas en productos, las rechazadas con su motivo en filas_rechazadas y los datos de la carga (nombre, tamaño, SHA-256 y conteos) en cargas_csv.",
        ],
      },
    ],
    enlaces: [],
    enLaApp: { texto: "Predecir", href: "/predecir" },
  },
  {
    slug: "historial",
    numero: 12,
    titulo: "Historial",
    resumen: "Cargas, entrenamientos, modelos y predicciones con id, fecha, modelo, versión, filas y estado.",
    icono: "historial",
    secciones: [
      {
        titulo: "Qué se registra",
        tabla: {
          cabeceras: ["Historial", "Campos"],
          filas: [
            ["Cargas de CSV", "id, fecha, archivo, filas enviadas / cargadas / duplicadas / inválidas, estado, quién"],
            ["Entrenamientos", "id, fecha, algoritmo, datos usados, estado, modelo resultante, F1, duración, activación"],
            ["Modelos", "versión, algoritmo, estado, filas de entrenamiento / validación / prueba, métricas, historia de estados"],
            ["Predicciones", "id, fecha, producto, grado IA, real, acierto, modelo y versión"],
          ],
        },
      },
    ],
    enlaces: [],
    enLaApp: { texto: "Ver historial", href: "/historial" },
  },
  {
    slug: "reentrenamiento",
    numero: 13,
    titulo: "Reentrenamiento con opciones",
    resumen: "El admin elige algoritmo, hiperparámetros, datos y si activar. El modelo solo cambia si aprueba.",
    icono: "reentrenamiento",
    secciones: [
      {
        titulo: "Opciones",
        lista: [
          "Algoritmo: LightGBM, Random Forest o árbol de decisión.",
          "Hiperparámetros con su rango permitido (por ejemplo, cantidad de árboles entre 50 y 1.500).",
          "Datos: todo (CSV + predicciones con resultado real) o solo los CSV.",
          "Activar si aprueba: si cumple la política de calidad, pasa a responder.",
        ],
      },
      {
        titulo: "Qué pasa por dentro",
        lista: [
          "El pedido queda en cola y lo toma un trabajador aparte (no depende de que la página siga abierta).",
          "Lee los datos de la base, entrena, evalúa y compara con el modelo activo sobre los mismos datos de validación.",
          "Guarda el modelo en la base. Si aprueba, ia_backend lo verifica y lo activa; si algo falla, sigue el anterior.",
        ],
      },
    ],
    enlaces: [],
    enLaApp: { texto: "Entrenar", href: "/entrenar" },
  },
  {
    slug: "entrega-de-archivos",
    numero: 14,
    titulo: "Entrega de archivos",
    resumen: "Código, documentación, CSV de la demo y guía para levantar todo con un comando.",
    icono: "archivos",
    secciones: [
      {
        titulo: "Cómo levantarlo",
        codigo: "python scripts/init_env.py\ndocker compose up -d --build\n# abrir http://localhost:3000",
      },
      {
        titulo: "Qué se entrega",
        lista: [
          "Repositorio con el código y la documentación (README, LEVANTAR.md, docs/).",
          "CSV de la demo en datos/.",
          "Documento CRISP-ML(Q).",
        ],
      },
    ],
    enlaces: [
      { texto: "LEVANTAR.md", href: ARCHIVO("LEVANTAR.md") },
      { texto: "README", href: ARCHIVO("README.md") },
    ],
  },
];

export const buscarEntregable = (slug: string) => ENTREGABLES.find((e) => e.slug === slug);
