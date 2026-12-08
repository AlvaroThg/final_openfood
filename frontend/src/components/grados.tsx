"use client";

// Todo lo que muestra un Nutri-Score. Regla de accesibilidad: el color de un grado nunca va
// solo; la letra siempre se escribe al lado (la escala verde → rojo no se distingue con
// daltonismo). Las barras siguen una sola línea base, con extremos redondeados y valores en
// la punta.
import { motion } from "motion/react";

import { GRADOS } from "@/lib/tipos";
import type { Grado } from "@/lib/tipos";

import { cx } from "./ui";

export const COLOR_GRADO: Record<Grado, string> = {
  A: "var(--color-grado-a)",
  B: "var(--color-grado-b)",
  C: "var(--color-grado-c)",
  D: "var(--color-grado-d)",
  E: "var(--color-grado-e)",
};

const TEXTO_SOBRE: Record<Grado, string> = {
  A: "#ffffff",
  B: "#13281c",
  C: "#13281c",
  D: "#13281c",
  E: "#ffffff",
};

export const SIGNIFICADO_GRADO: Record<Grado, string> = {
  A: "Muy buena calidad nutricional",
  B: "Buena calidad nutricional",
  C: "Calidad nutricional media",
  D: "Baja calidad nutricional",
  E: "Muy baja calidad nutricional",
};

export function ChipGrado({
  grado,
  tamano = "md",
  className,
}: {
  grado: Grado;
  tamano?: "sm" | "md" | "lg" | "xl";
  className?: string;
}) {
  const tamanos = {
    sm: "size-6 text-xs rounded-md",
    md: "size-8 text-sm rounded-lg",
    lg: "size-14 text-2xl rounded-2xl",
    xl: "size-28 text-6xl rounded-[1.75rem]",
  };
  return (
    <span
      className={cx(
        "inline-grid shrink-0 place-items-center font-display font-bold shadow-suave",
        tamanos[tamano],
        className,
      )}
      style={{ background: COLOR_GRADO[grado], color: TEXTO_SOBRE[grado] }}
      aria-label={`Nutri-Score ${grado}`}
    >
      {grado}
    </span>
  );
}

/** Escala A-E con el grado elegido resaltado (como una regla, no la etiqueta oficial). */
export function EscalaDeGrados({ elegido }: { elegido: Grado }) {
  return (
    <div className="flex items-end gap-1.5" aria-label={`Nutri-Score ${elegido} en la escala A a E`}>
      {GRADOS.map((g) => {
        const activo = g === elegido;
        return (
          <motion.span
            key={g}
            initial={false}
            animate={{ height: activo ? 44 : 30, opacity: activo ? 1 : 0.4 }}
            transition={{ type: "spring", stiffness: 300, damping: 20 }}
            className="grid w-9 place-items-center rounded-lg font-display text-sm font-bold"
            style={{ background: COLOR_GRADO[g], color: TEXTO_SOBRE[g] }}
          >
            {g}
          </motion.span>
        );
      })}
    </div>
  );
}

/** Barras horizontales de probabilidad por grado, con el valor en la punta. */
export function BarrasDeProbabilidad({ probabilidades }: { probabilidades: Record<string, number> }) {
  return (
    <ul className="space-y-2" aria-label="Probabilidad de cada grado">
      {GRADOS.map((g, i) => {
        const p = probabilidades[g] ?? 0;
        return (
          <li key={g} className="flex items-center gap-3" title={`${g}: ${(p * 100).toFixed(2)} %`}>
            <ChipGrado grado={g} tamano="sm" />
            <div className="relative h-3 flex-1">
              <motion.div
                className="h-3 rounded-r-[4px]"
                style={{ background: COLOR_GRADO[g] }}
                initial={{ width: 0 }}
                animate={{ width: `${Math.max(p * 100, 0.6)}%` }}
                transition={{ duration: 0.7, delay: 0.1 + i * 0.06, ease: [0.22, 1, 0.36, 1] }}
              />
            </div>
            <span className="w-16 text-right text-sm font-semibold text-tinta-suave numeros">
              {(p * 100).toLocaleString("es-ES", { maximumFractionDigits: 1 })} %
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Cuántos productos hay de cada grado: columnas con el número en la tapa. */
export function DistribucionDeGrados({
  conteos,
  alto = 150,
}: {
  conteos: Record<string, number>;
  alto?: number;
}) {
  const maximo = Math.max(1, ...GRADOS.map((g) => conteos[g] ?? 0));
  const total = GRADOS.reduce((s, g) => s + (conteos[g] ?? 0), 0);
  return (
    <figure>
      <div className="flex items-end gap-3 border-b border-linea pb-0" style={{ height: alto + 28 }}>
        {GRADOS.map((g, i) => {
          const n = conteos[g] ?? 0;
          return (
            <div
              key={g}
              className="flex flex-1 flex-col items-center justify-end gap-1"
              title={`${g}: ${n.toLocaleString("es-ES")} (${total ? ((n / total) * 100).toFixed(1) : 0} %)`}
            >
              <span className="text-xs font-semibold text-tinta-suave numeros">
                {n.toLocaleString("es-ES", { useGrouping: "always" })}
              </span>
              <motion.div
                className="w-full max-w-6 rounded-t-[4px]"
                style={{ background: COLOR_GRADO[g] }}
                initial={{ height: 0 }}
                animate={{ height: (n / maximo) * alto }}
                transition={{ duration: 0.8, delay: i * 0.07, ease: [0.22, 1, 0.36, 1] }}
              />
            </div>
          );
        })}
      </div>
      <div className="mt-2 flex gap-3">
        {GRADOS.map((g) => (
          <span key={g} className="flex flex-1 justify-center">
            <ChipGrado grado={g} tamano="sm" />
          </span>
        ))}
      </div>
    </figure>
  );
}
