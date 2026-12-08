"use client";

// Página de inicio (pública): qué hace el sistema, cómo funciona y los 14 entregables.
import { motion, useReducedMotion } from "motion/react";
import {
  ArrowRight,
  ArrowUpRight,
  BrainCircuit,
  Database,
  FlaskConical,
  FolderGit2,
  KeyRound,
  LayoutDashboard,
  RefreshCw,
  Server,
  ShieldCheck,
  Upload,
} from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";

import { ChipGrado } from "@/components/grados";
import { IconoEntregable } from "@/components/iconos-entregables";
import { Logo } from "@/components/marca";
import { BotonEnlace } from "@/components/ui";
import { RUTAS } from "@/lib/api";
import { ENTREGABLES, KAGGLE, REPOSITORIO } from "@/lib/entregables";
import { NOMBRES_ALGORITMO, decimal } from "@/lib/formato";
import { useSesion } from "@/lib/sesion";
import { GRADOS } from "@/lib/tipos";
import type { SaludIa } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

// three.js solo se descarga en el navegador y después de pintar la página.
const Escena3D = dynamic(() => import("@/components/escena-3d"), {
  ssr: false,
  loading: () => <div className="size-full animate-pulse rounded-full bg-hoja/10" />,
});

const aparecer = {
  initial: { opacity: 0, y: 24 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: "-80px" },
  transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1] as const },
};

const PASOS = [
  { icono: Upload, titulo: "Carga un CSV", texto: "El admin sube productos con su Nutri-Score real. Cada fila se valida contra la base." },
  { icono: ShieldCheck, titulo: "Validación fila por fila", texto: "Nuevas se cargan; duplicadas e inválidas se cuentan y se explican. El archivo no se guarda." },
  { icono: FlaskConical, titulo: "Entrena y evalúa", texto: "Un trabajador entrena, mide F1 macro y aplica la política de calidad antes de activar." },
  { icono: BrainCircuit, titulo: "Predice", texto: "Escribes los nutrientes y el modelo activo responde la letra y su confianza." },
  { icono: RefreshCw, titulo: "Aprende del real", texto: "Si escribes el Nutri-Score real, esa fila entra al próximo entrenamiento." },
];

const SERVICIOS = [
  { icono: LayoutDashboard, nombre: "frontend", texto: "Next.js: interfaz y proxy hacia las APIs." },
  { icono: KeyRound, nombre: "auth_service", texto: "Cuentas, sesiones y tokens RS256." },
  { icono: BrainCircuit, nombre: "ia_backend", texto: "Predicciones e historial; activa modelos." },
  { icono: FlaskConical, nombre: "retrain_service", texto: "API de cargas y trabajador de entrenamiento." },
  { icono: Database, nombre: "PostgreSQL", texto: "Todo vive aquí: datos, modelos y permisos por fila." },
];

function Encabezado() {
  const { usuario } = useSesion();
  return (
    <header className="sticky top-0 z-40 border-b border-linea/60 bg-crema/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3">
        <Logo />
        <nav className="hidden items-center gap-1 text-sm font-medium text-tinta-suave md:flex">
          <a href="#como-funciona" className="rounded-lg px-3 py-2 hover:bg-crema-oscura hover:text-tinta">Cómo funciona</a>
          <a href="#arquitectura" className="rounded-lg px-3 py-2 hover:bg-crema-oscura hover:text-tinta">Arquitectura</a>
          <a href="#entregables" className="rounded-lg px-3 py-2 hover:bg-crema-oscura hover:text-tinta">Entregables</a>
          <a href={`${RUTAS.ia}/docs`} target="_blank" rel="noreferrer" className="rounded-lg px-3 py-2 hover:bg-crema-oscura hover:text-tinta">API</a>
        </nav>
        {usuario ? (
          <BotonEnlace href="/panel" icono={<ArrowRight className="size-4" />}>Ir al panel</BotonEnlace>
        ) : (
          <div className="flex gap-2">
            <BotonEnlace href="/ingresar" variante="fantasma" className="hidden sm:inline-flex">Ingresar</BotonEnlace>
            <BotonEnlace href="/registro">Crear cuenta</BotonEnlace>
          </div>
        )}
      </div>
    </header>
  );
}

function Heroe() {
  const reducir = useReducedMotion();
  const salud = useConsulta<SaludIa>(`${RUTAS.ia}/health`, { conToken: false });
  const modelo = salud.datos?.modelo_activo;
  return (
    <section className="relative overflow-hidden">
      <div className="pointer-events-none absolute -top-40 -left-40 size-[34rem] rounded-full bg-hoja/15 blur-3xl" />
      <div className="pointer-events-none absolute top-20 -right-40 size-[30rem] rounded-full bg-mandarina/15 blur-3xl" />
      <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-5 pt-14 pb-20 lg:grid-cols-2 lg:pt-20">
        <div>
          <motion.p {...aparecer} className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-semibold text-bosque shadow-suave ring-1 ring-linea">
            <span className="size-1.5 rounded-full bg-hoja" /> Proyecto final · Sistemas Inteligentes
          </motion.p>
          <motion.h1 {...aparecer} transition={{ ...aparecer.transition, delay: 0.05 }} className="mt-5 text-5xl leading-[1.02] font-bold sm:text-6xl">
            El Nutri-Score de cualquier alimento, <span className="text-bosque-claro">en segundos</span>.
          </motion.h1>
          <motion.p {...aparecer} transition={{ ...aparecer.transition, delay: 0.1 }} className="mt-5 max-w-xl text-lg text-tinta-suave">
            Un clasificador entrenado con más de 250.000 productos de Open Food Facts. Escribe los
            nutrientes, obtén la letra de la A a la E y ayúdalo a mejorar con el valor real.
          </motion.p>
          <motion.div {...aparecer} transition={{ ...aparecer.transition, delay: 0.15 }} className="mt-8 flex flex-wrap gap-3">
            <BotonEnlace href="/predecir" className="px-6 py-3 text-base" icono={<ArrowRight className="size-4" />}>Probar una predicción</BotonEnlace>
            <BotonEnlace href="#entregables" variante="secundario" className="px-6 py-3 text-base">Ver entregables</BotonEnlace>
          </motion.div>
          <motion.dl {...aparecer} transition={{ ...aparecer.transition, delay: 0.2 }} className="mt-10 grid max-w-lg grid-cols-3 gap-4">
            <div>
              <dt className="text-xs text-tinta-suave">Productos</dt>
              <dd className="font-display text-2xl font-bold">252.684</dd>
            </div>
            <div>
              <dt className="text-xs text-tinta-suave">Modelo activo</dt>
              <dd className="font-display text-2xl font-bold">{modelo ? modelo.version : "—"}</dd>
              <dd className="text-xs text-tinta-tenue">{modelo ? NOMBRES_ALGORITMO[modelo.algoritmo] : "sin entrenar aún"}</dd>
            </div>
            <div>
              <dt className="text-xs text-tinta-suave">F1 macro</dt>
              <dd className="font-display text-2xl font-bold">{modelo?.f1_macro ? decimal(modelo.f1_macro) : "—"}</dd>
            </div>
          </motion.dl>
        </div>

        <motion.div
          initial={{ opacity: 0, scale: 0.94 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
          className="relative aspect-square w-full max-w-xl justify-self-center"
        >
          <div className="absolute inset-[8%] rounded-full bg-gradient-to-br from-menta via-white to-mandarina-suave shadow-elevada" />
          <div className="absolute inset-0">
            <Escena3D quieta={Boolean(reducir)} />
          </div>
          <div className="absolute bottom-[6%] left-1/2 flex -translate-x-1/2 gap-2 rounded-2xl bg-white/85 p-2 shadow-elevada ring-1 ring-linea backdrop-blur">
            {GRADOS.map((g, i) => (
              <motion.span key={g} initial={{ y: 12, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.6 + i * 0.08 }}>
                <ChipGrado grado={g} tamano="md" />
              </motion.span>
            ))}
          </div>
        </motion.div>
      </div>
    </section>
  );
}

function ComoFunciona() {
  return (
    <section id="como-funciona" className="grano scroll-mt-20 bg-bosque py-20 text-crema">
      <div className="mx-auto max-w-7xl px-5">
        <motion.h2 {...aparecer} className="max-w-2xl text-4xl font-bold">Un ciclo que mejora con los datos reales</motion.h2>
        <motion.p {...aparecer} className="mt-3 max-w-2xl text-menta/75">
          La base de datos empieza vacía. Todo lo que el modelo sabe entra por la interfaz, validado.
        </motion.p>
        <ol className="mt-12 grid gap-4 md:grid-cols-5">
          {PASOS.map((p, i) => (
            <motion.li
              key={p.titulo}
              {...aparecer}
              transition={{ ...aparecer.transition, delay: i * 0.08 }}
              className="relative rounded-2xl bg-white/5 p-5 ring-1 ring-white/10"
            >
              <span className="font-display text-sm font-bold text-mandarina">0{i + 1}</span>
              <p.icono className="mt-3 size-7 text-menta" />
              <h3 className="mt-3 text-lg font-semibold">{p.titulo}</h3>
              <p className="mt-1 text-sm text-menta/70">{p.texto}</p>
            </motion.li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Arquitectura() {
  return (
    <section id="arquitectura" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20">
      <motion.h2 {...aparecer} className="text-4xl font-bold">Cinco piezas, cada una con un trabajo</motion.h2>
      <motion.p {...aparecer} className="mt-3 max-w-2xl text-tinta-suave">
        Se levanta todo con Docker Compose. Solo el frontend se ve desde fuera; los servicios hablan
        por una red interna y cada uno entra a PostgreSQL con su propio usuario.
      </motion.p>
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {SERVICIOS.map((s, i) => (
          <motion.div
            key={s.nombre}
            {...aparecer}
            transition={{ ...aparecer.transition, delay: i * 0.06 }}
            className="rounded-2xl bg-white p-5 shadow-suave ring-1 ring-linea/70 transition hover:-translate-y-1 hover:shadow-elevada"
          >
            <span className="grid size-10 place-items-center rounded-xl bg-menta text-bosque"><s.icono className="size-5" /></span>
            <p className="mt-4 font-mono text-sm font-bold">{s.nombre}</p>
            <p className="mt-1 text-sm text-tinta-suave">{s.texto}</p>
          </motion.div>
        ))}
      </div>
    </section>
  );
}

function Entregables() {
  return (
    <section id="entregables" className="scroll-mt-20 bg-crema-oscura/60 py-20">
      <div className="mx-auto max-w-7xl px-5">
        <motion.h2 {...aparecer} className="text-4xl font-bold">Entregables</motion.h2>
        <motion.p {...aparecer} className="mt-3 max-w-2xl text-tinta-suave">
          Cada punto de la rúbrica con su explicación, sus enlaces y dónde verlo funcionando.
        </motion.p>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {ENTREGABLES.map((e, i) => (
            <motion.div key={e.slug} {...aparecer} transition={{ ...aparecer.transition, delay: (i % 4) * 0.05 }}>
              <Link
                href={`/entregables/${e.slug}`}
                className="group flex h-full flex-col rounded-2xl bg-white p-5 shadow-suave ring-1 ring-linea/70 transition hover:-translate-y-1 hover:shadow-elevada hover:ring-hoja/40"
              >
                <div className="flex items-center justify-between">
                  <span className="grid size-10 place-items-center rounded-xl bg-menta text-bosque transition group-hover:bg-bosque group-hover:text-crema">
                    <IconoEntregable icono={e.icono} />
                  </span>
                  <span className="font-display text-sm font-bold text-tinta-tenue">{String(e.numero).padStart(2, "0")}</span>
                </div>
                <h3 className="mt-4 font-semibold">{e.titulo}</h3>
                <p className="mt-1 flex-1 text-sm text-tinta-suave">{e.resumen}</p>
                <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-bosque-claro">
                  Ver detalle <ArrowRight className="size-4 transition group-hover:translate-x-1" />
                </span>
              </Link>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Pie() {
  return (
    <footer className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-10 text-sm text-tinta-suave">
      <Logo />
      <div className="flex flex-wrap gap-4">
        <a href={REPOSITORIO} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-tinta">
          <FolderGit2 className="size-4" /> GitHub <ArrowUpRight className="size-3" />
        </a>
        <a href={KAGGLE} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-tinta">
          <Database className="size-4" /> Dataset en Kaggle <ArrowUpRight className="size-3" />
        </a>
        <a href={`${RUTAS.ia}/docs`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-tinta">
          <Server className="size-4" /> Swagger <ArrowUpRight className="size-3" />
        </a>
      </div>
      <p className="w-full text-xs text-tinta-tenue">
        Datos de Open Food Facts bajo licencia ODbL. El logo y la escala son diseño propio; no es la etiqueta oficial del Nutri-Score.
      </p>
    </footer>
  );
}

export function Portada() {
  return (
    <>
      <Encabezado />
      <main>
        <Heroe />
        <ComoFunciona />
        <Arquitectura />
        <Entregables />
      </main>
      <Pie />
    </>
  );
}
