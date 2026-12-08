"use client";

// Lado izquierdo de ingresar/registro: la marca y una muestra animada de lo que hace el sistema.
import { motion } from "motion/react";

import { ChipGrado } from "@/components/grados";
import { Logo } from "@/components/marca";
import { GRADOS } from "@/lib/tipos";

export function PanelDeMarca() {
  return (
    <aside className="grano relative hidden overflow-hidden bg-bosque p-12 text-crema lg:flex lg:flex-col">
      <Logo claro />
      <div className="my-auto max-w-md">
        <motion.h2
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
          className="text-4xl leading-tight font-bold"
        >
          Lo que comes, explicado en una sola letra.
        </motion.h2>
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2, duration: 0.6 }}
          className="mt-4 text-menta/80"
        >
          Escribe los nutrientes de un producto y el modelo predice su Nutri-Score. Si conoces el
          valor real, lo guardas y el sistema aprende con él en el próximo entrenamiento.
        </motion.p>
        <div className="mt-10 flex gap-3">
          {GRADOS.map((g, i) => (
            <motion.div
              key={g}
              initial={{ opacity: 0, y: 30, rotate: -8 }}
              animate={{ opacity: 1, y: 0, rotate: 0 }}
              transition={{ delay: 0.35 + i * 0.08, type: "spring", stiffness: 220, damping: 16 }}
              className="animate-flotar"
              style={{ animationDelay: `${i * 0.4}s` }}
            >
              <ChipGrado grado={g} tamano="lg" />
            </motion.div>
          ))}
        </div>
      </div>
      <p className="text-xs text-menta/50">
        Datos de Open Food Facts · licencia ODbL · Proyecto final de Sistemas Inteligentes
      </p>
      <div className="pointer-events-none absolute -right-32 -bottom-32 size-96 rounded-full bg-hoja/30 blur-3xl" />
    </aside>
  );
}
