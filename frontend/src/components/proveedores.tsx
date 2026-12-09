"use client";

// Proveedores de toda la aplicación. MotionConfig reducedMotion="user" hace que las animaciones
// de Motion respeten "reducir movimiento" del sistema (por defecto Motion lo ignora).
import { MotionConfig } from "motion/react";
import type { ReactNode } from "react";

import { ProveedorDeSesion } from "@/lib/sesion";

export function Proveedores({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <ProveedorDeSesion>{children}</ProveedorDeSesion>
    </MotionConfig>
  );
}
