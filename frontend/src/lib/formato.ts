import type { EstadoModelo } from "./tipos";

// Formatos en español (separador de miles con punto, coma decimal).
const entero = new Intl.NumberFormat("es-ES", { useGrouping: "always" });
const fecha = new Intl.DateTimeFormat("es-ES", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export const numero = (n: number | null | undefined): string =>
  n === null || n === undefined ? "—" : entero.format(n);

export const decimal = (n: number | null | undefined, digitos = 3): string =>
  n === null || n === undefined
    ? "—"
    : n.toLocaleString("es-ES", { minimumFractionDigits: digitos, maximumFractionDigits: digitos });

export const porcentaje = (n: number | null | undefined, digitos = 1): string =>
  n === null || n === undefined
    ? "—"
    : `${(n * 100).toLocaleString("es-ES", {
        minimumFractionDigits: digitos,
        maximumFractionDigits: digitos,
      })} %`;

export const fechaHora = (iso: string | null | undefined): string =>
  iso ? fecha.format(new Date(iso)) : "—";

export const bytes = (n: number | null | undefined): string => {
  if (n === null || n === undefined) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toLocaleString("es-ES", { maximumFractionDigits: 1 })} KB`;
  return `${(n / 1024 / 1024).toLocaleString("es-ES", { maximumFractionDigits: 1 })} MB`;
};

export const segundos = (s: number | null | undefined): string => {
  if (s === null || s === undefined) return "—";
  if (s < 60) return `${s.toLocaleString("es-ES", { maximumFractionDigits: 1 })} s`;
  return `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
};

export const NOMBRES_ALGORITMO: Record<string, string> = {
  lightgbm: "LightGBM",
  random_forest: "Random Forest",
  arbol_decision: "Árbol de decisión",
};

export const TONO_ESTADO: Record<EstadoModelo, "exito" | "error" | "neutro" | "acento" | "info"> = {
  activo: "exito",
  aprobado: "info",
  rechazado: "error",
  archivado: "neutro",
  candidato: "acento",
  evaluando: "acento",
};
