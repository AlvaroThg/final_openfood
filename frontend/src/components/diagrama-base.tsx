// Diagrama de la base de datos en formato de tablas (columnas, tipos, PK y FK), agrupado en sus
// tres áreas. Sale de docs/database/schema.sql, que se genera aplicando las migraciones.
import { KeyRound, Link2 } from "lucide-react";

interface Columna {
  nombre: string;
  tipo: string;
  pk?: boolean;
  fk?: string;
  nulo?: boolean;
}
interface Tabla {
  nombre: string;
  nota: string;
  columnas: Columna[];
}

const AREAS: Array<{ titulo: string; color: string; tablas: Tabla[] }> = [
  {
    titulo: "Cuentas",
    color: "#2f9e62",
    tablas: [
      {
        nombre: "usuarios",
        nota: "personas y su rol (usuario o admin)",
        columnas: [
          { nombre: "id", tipo: "uuid", pk: true },
          { nombre: "email", tipo: "text · único" },
          { nombre: "nombre", tipo: "text" },
          { nombre: "contrasena_hash", tipo: "text (argon2id)" },
          { nombre: "rol", tipo: "text" },
          { nombre: "activo", tipo: "boolean" },
          { nombre: "creado_en / actualizado_en", tipo: "timestamptz" },
        ],
      },
      {
        nombre: "sesiones",
        nota: "tokens de renovación (solo su hash) y su rotación",
        columnas: [
          { nombre: "id", tipo: "uuid", pk: true },
          { nombre: "usuario_id", tipo: "uuid", fk: "usuarios.id" },
          { nombre: "familia_id", tipo: "uuid" },
          { nombre: "token_hash", tipo: "char(64) · único" },
          { nombre: "expira_en / revocada_en", tipo: "timestamptz" },
          { nombre: "motivo_revocacion", tipo: "text", nulo: true },
          { nombre: "reemplazada_por", tipo: "uuid", fk: "sesiones.id", nulo: true },
        ],
      },
    ],
  },
  {
    titulo: "Datos",
    color: "#f08a24",
    tablas: [
      {
        nombre: "cargas_csv",
        nota: "cada archivo subido: conteos, nunca el archivo",
        columnas: [
          { nombre: "id", tipo: "bigint", pk: true },
          { nombre: "usuario_id", tipo: "uuid", fk: "usuarios.id" },
          { nombre: "nombre_archivo", tipo: "text" },
          { nombre: "tamano_bytes / sha256_archivo", tipo: "bigint / char(64)" },
          { nombre: "estado", tipo: "completada | rechazada" },
          { nombre: "filas_enviadas / nuevas", tipo: "integer" },
          { nombre: "filas_duplicadas / invalidas", tipo: "integer" },
          { nombre: "creada_en", tipo: "timestamptz" },
        ],
      },
      {
        nombre: "filas_rechazadas",
        nota: "filas no cargadas y su motivo",
        columnas: [
          { nombre: "id", tipo: "bigint", pk: true },
          { nombre: "carga_id", tipo: "bigint", fk: "cargas_csv.id" },
          { nombre: "numero_fila", tipo: "integer" },
          { nombre: "codigo", tipo: "text", nulo: true },
          { nombre: "tipo", tipo: "duplicada | invalida" },
          { nombre: "motivo", tipo: "text" },
        ],
      },
      {
        nombre: "productos",
        nota: "filas de CSV y predicciones, en una sola tabla",
        columnas: [
          { nombre: "id", tipo: "bigint", pk: true },
          { nombre: "origen", tipo: "carga_csv | prediccion" },
          { nombre: "carga_id", tipo: "bigint", fk: "cargas_csv.id", nulo: true },
          { nombre: "usuario_id", tipo: "uuid", fk: "usuarios.id" },
          { nombre: "codigo · nombre", tipo: "text" },
          { nombre: "18 nutrientes por 100 g", tipo: "double precision" },
          { nombre: "grupo / subgrupo_alimento", tipo: "text" },
          { nombre: "nutriscore_real", tipo: "char(1)", nulo: true },
          { nombre: "nutriscore_ia · confianza_ia", tipo: "char(1) · real", nulo: true },
          { nombre: "modelo_id", tipo: "bigint", fk: "modelos.id", nulo: true },
          { nombre: "real_registrado_en · creado_en", tipo: "timestamptz" },
        ],
      },
    ],
  },
  {
    titulo: "Modelos",
    color: "#134e32",
    tablas: [
      {
        nombre: "entrenamientos",
        nota: "la cola de pedidos de entrenamiento",
        columnas: [
          { nombre: "id", tipo: "bigint", pk: true },
          { nombre: "solicitado_por", tipo: "uuid", fk: "usuarios.id" },
          { nombre: "algoritmo · hiperparametros", tipo: "text · jsonb" },
          { nombre: "datos", tipo: "todos | solo_csv" },
          { nombre: "estado · etapa", tipo: "text" },
          { nombre: "activacion", tipo: "text" },
          { nombre: "intentos · latido_en", tipo: "integer · timestamptz" },
          { nombre: "creado / iniciado / terminado_en", tipo: "timestamptz" },
        ],
      },
      {
        nombre: "modelos",
        nota: "cada versión, con el modelo en bytes",
        columnas: [
          { nombre: "id (= versión)", tipo: "bigint", pk: true },
          { nombre: "entrenamiento_id", tipo: "bigint · único", fk: "entrenamientos.id" },
          { nombre: "estado", tipo: "candidato … activo" },
          { nombre: "f1_macro · exactitud · …", tipo: "real" },
          { nombre: "metricas · decision_calidad", tipo: "jsonb" },
          { nombre: "archivo", tipo: "bytea", nulo: true },
          { nombre: "archivo_sha256 · librerias", tipo: "char(64) · jsonb" },
          { nombre: "huella_datos", tipo: "char(64)" },
        ],
      },
      {
        nombre: "historial_modelos",
        nota: "cada cambio de estado (trigger)",
        columnas: [
          { nombre: "id", tipo: "bigint", pk: true },
          { nombre: "modelo_id", tipo: "bigint", fk: "modelos.id" },
          { nombre: "estado_anterior → nuevo", tipo: "text" },
          { nombre: "usuario_bd · usuario_id", tipo: "text · uuid", fk: "usuarios.id" },
          { nombre: "creado_en", tipo: "timestamptz" },
        ],
      },
    ],
  },
];

export function DiagramaBase() {
  return (
    <div className="space-y-6">
      {AREAS.map((area) => (
        <section key={area.titulo}>
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold tracking-[0.14em] uppercase" style={{ color: area.color }}>
            <span className="size-2.5 rounded-full" style={{ background: area.color }} /> {area.titulo}
          </h3>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {area.tablas.map((t) => (
              <article key={t.nombre} id={`tabla-${t.nombre}`} className="overflow-hidden rounded-xl bg-white shadow-suave ring-1 ring-linea">
                <header className="px-4 py-2.5 text-white" style={{ background: area.color }}>
                  <p className="font-mono text-sm font-bold">{t.nombre}</p>
                  <p className="text-xs opacity-85">{t.nota}</p>
                </header>
                <table className="w-full text-xs">
                  <tbody>
                    {t.columnas.map((c) => (
                      <tr key={c.nombre} className="border-b border-linea/70 last:border-0">
                        <td className="w-5 py-1.5 pl-3">
                          {c.pk ? (
                            <KeyRound className="size-3.5 text-mandarina" aria-label="clave primaria" />
                          ) : c.fk ? (
                            <Link2 className="size-3.5 text-bosque-claro" aria-label="clave foránea" />
                          ) : null}
                        </td>
                        <td className="py-1.5 pr-2 font-mono font-semibold">
                          {c.nombre}
                          {c.nulo && <span className="text-tinta-tenue">?</span>}
                        </td>
                        <td className="py-1.5 pr-3 text-right text-tinta-suave">
                          {c.tipo}
                          {c.fk && <span className="block text-[0.65rem] text-bosque-claro">→ {c.fk}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </article>
            ))}
          </div>
        </section>
      ))}
      <p className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-tinta-suave">
        <span className="inline-flex items-center gap-1"><KeyRound className="size-3.5 text-mandarina" /> clave primaria</span>
        <span className="inline-flex items-center gap-1"><Link2 className="size-3.5 text-bosque-claro" /> clave foránea (→ tabla.columna)</span>
        <span>? = puede ser nulo</span>
      </p>
    </div>
  );
}
