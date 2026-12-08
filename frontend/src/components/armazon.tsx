"use client";

// Armazón de la aplicación: barra lateral según el rol, barra superior en celulares y la guarda
// que manda a /ingresar si no hay sesión. La guarda solo mejora la experiencia: el backend
// rechaza igual cualquier petición sin permiso.
import { AnimatePresence, motion } from "motion/react";
import {
  BrainCircuit,
  ChartColumn,
  Database,
  FlaskConical,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { useSesion } from "@/lib/sesion";

import { Logo } from "./marca";
import { Aviso, Cargando, cx } from "./ui";

interface Seccion {
  href: string;
  titulo: string;
  icono: ReactNode;
  soloAdmin?: boolean;
}

const SECCIONES: Seccion[] = [
  { href: "/panel", titulo: "Panel", icono: <LayoutDashboard className="size-[18px]" /> },
  { href: "/predecir", titulo: "Predecir", icono: <BrainCircuit className="size-[18px]" /> },
  { href: "/historial", titulo: "Historial", icono: <History className="size-[18px]" /> },
  { href: "/datos", titulo: "Datos (CSV)", icono: <Database className="size-[18px]" />, soloAdmin: true },
  { href: "/entrenar", titulo: "Entrenar", icono: <FlaskConical className="size-[18px]" />, soloAdmin: true },
  { href: "/modelos", titulo: "Modelos", icono: <ChartColumn className="size-[18px]" />, soloAdmin: true },
];

function Navegacion({ alElegir }: { alElegir?: () => void }) {
  const ruta = usePathname();
  const { esAdmin } = useSesion();
  const visibles = SECCIONES.filter((s) => !s.soloAdmin || esAdmin);
  return (
    <nav className="space-y-1" aria-label="Secciones">
      {visibles.map((s, i) => {
        const activa = ruta === s.href || ruta.startsWith(`${s.href}/`);
        const primeraAdmin = s.soloAdmin && !visibles[i - 1]?.soloAdmin;
        return (
          <div key={s.href}>
            {primeraAdmin && (
              <p className="mt-5 mb-2 px-3 text-[0.68rem] font-semibold tracking-[0.18em] text-menta/50 uppercase">
                Administración
              </p>
            )}
            <Link
              href={s.href}
              onClick={alElegir}
              className={cx(
                "relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                activa ? "text-tinta" : "text-menta/75 hover:bg-white/5 hover:text-crema",
              )}
            >
              {activa && (
                <motion.span
                  layoutId="seccion-activa"
                  className="absolute inset-0 rounded-xl bg-crema shadow-suave"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                />
              )}
              <span className="relative">{s.icono}</span>
              <span className="relative">{s.titulo}</span>
            </Link>
          </div>
        );
      })}
    </nav>
  );
}

function TarjetaDeUsuario() {
  const { usuario, esAdmin, cerrarSesion } = useSesion();
  const router = useRouter();
  if (!usuario) return null;
  return (
    <div className="rounded-2xl bg-white/5 p-3 ring-1 ring-white/10">
      <div className="flex items-center gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-hoja font-display font-bold text-white">
          {usuario.nombre.slice(0, 1).toUpperCase()}
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-crema">{usuario.nombre}</p>
          <p className="flex items-center gap-1 truncate text-xs text-menta/60">
            {esAdmin && <ShieldCheck className="size-3" />}
            {esAdmin ? "Administrador" : "Usuario"}
          </p>
        </div>
      </div>
      <button
        onClick={async () => {
          await cerrarSesion();
          router.replace("/");
        }}
        className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold text-menta/80 transition hover:bg-white/10 hover:text-crema"
      >
        <LogOut className="size-3.5" /> Cerrar sesión
      </button>
    </div>
  );
}

export function Armazon({ children }: { children: ReactNode }) {
  const { usuario, cargando } = useSesion();
  const router = useRouter();
  const ruta = usePathname();
  const [menuAbierto, setMenuAbierto] = useState(false);

  useEffect(() => {
    if (!cargando && !usuario) router.replace(`/ingresar?siguiente=${encodeURIComponent(ruta)}`);
  }, [cargando, usuario, router, ruta]);

  if (cargando || !usuario) {
    return (
      <div className="grid min-h-dvh place-items-center">
        <Cargando texto="Revisando tu sesión…" />
      </div>
    );
  }

  const lateral = (
    <div className="flex h-full flex-col gap-6 p-4">
      <div className="px-2 pt-2">
        <Logo href="/" claro />
      </div>
      <div className="flex-1">
        <Navegacion alElegir={() => setMenuAbierto(false)} />
      </div>
      <TarjetaDeUsuario />
    </div>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[264px_1fr]">
      <aside className="grano sticky top-0 hidden h-dvh bg-bosque lg:block">{lateral}</aside>

      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-linea bg-crema/85 px-4 py-3 backdrop-blur lg:hidden">
        <Logo href="/" />
        <button
          onClick={() => setMenuAbierto(true)}
          className="rounded-lg p-2 hover:bg-crema-oscura"
          aria-label="Abrir menú"
        >
          <Menu className="size-5" />
        </button>
      </header>

      <AnimatePresence>
        {menuAbierto && (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-tinta/40 lg:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMenuAbierto(false)}
            />
            <motion.aside
              className="grano fixed inset-y-0 left-0 z-50 w-72 bg-bosque lg:hidden"
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 38 }}
            >
              <button
                onClick={() => setMenuAbierto(false)}
                className="absolute top-4 right-4 rounded-lg p-2 text-menta hover:bg-white/10"
                aria-label="Cerrar menú"
              >
                <X className="size-5" />
              </button>
              {lateral}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <main className="min-w-0 px-4 py-6 sm:px-8 sm:py-10">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  );
}

/** Muestra el contenido solo a administradores; el backend igual responde 403 si no lo es. */
export function SoloAdmin({ children }: { children: ReactNode }) {
  const { esAdmin } = useSesion();
  if (!esAdmin) {
    return (
      <Aviso tipo="aviso" titulo="Esta sección es solo para administradores">
        Si necesitas acceso, pídeselo al docente a cargo.
      </Aviso>
    );
  }
  return <>{children}</>;
}
