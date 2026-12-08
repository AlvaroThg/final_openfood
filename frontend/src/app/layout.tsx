import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/figtree";
import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { ProveedorDeSesion } from "@/lib/sesion";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "OpenFood NutriScore", template: "%s · OpenFood NutriScore" },
  description:
    "Predice el Nutri-Score (A a E) de un alimento a partir de sus nutrientes, con un modelo que se reentrena con datos validados.",
  icons: { icon: "/icono.svg" },
};

export const viewport: Viewport = { themeColor: "#134e32" };

export default function RaizLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body>
        <ProveedorDeSesion>{children}</ProveedorDeSesion>
      </body>
    </html>
  );
}
