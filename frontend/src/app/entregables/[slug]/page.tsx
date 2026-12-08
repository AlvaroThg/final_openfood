// Detalle de un entregable. Se genera en el build (una página estática por entregable).
import { ArrowLeft, ArrowRight, ArrowUpRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { DiagramaBase } from "@/components/diagrama-base";
import { ChipGrado } from "@/components/grados";
import { IconoEntregable } from "@/components/iconos-entregables";
import { Logo } from "@/components/marca";
import { DOCUMENTO_CRISP, ENTREGABLES, buscarEntregable } from "@/lib/entregables";
import type { Seccion } from "@/lib/entregables";
import type { Grado } from "@/lib/tipos";

interface Props {
  params: Promise<{ slug: string }>;
}

export function generateStaticParams() {
  return ENTREGABLES.map((e) => ({ slug: e.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const entregable = buscarEntregable((await params).slug);
  return { title: entregable ? `${entregable.numero}. ${entregable.titulo}` : "Entregable" };
}

const esGrado = (texto: string): texto is Grado => /^[A-E]$/.test(texto);

function Bloque({ seccion }: { seccion: Seccion }) {
  return (
    <section className="rounded-2xl bg-white p-6 shadow-suave ring-1 ring-linea/70">
      <h2 className="text-xl font-semibold">{seccion.titulo}</h2>
      {seccion.parrafos?.map((p) => (
        <p key={p} className="mt-3 leading-relaxed text-tinta-suave">{p}</p>
      ))}
      {seccion.lista && (
        <ul className="mt-3 space-y-2">
          {seccion.lista.map((item) => (
            <li key={item} className="flex gap-2.5 text-tinta-suave">
              <span className="mt-2 size-1.5 shrink-0 rounded-full bg-hoja" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      )}
      {seccion.tabla && (
        <div className="-mx-2 mt-4 overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
              <tr className="border-b border-linea">
                {seccion.tabla.cabeceras.map((c) => <th key={c} className="px-2 py-2 font-semibold">{c}</th>)}
              </tr>
            </thead>
            <tbody>
              {seccion.tabla.filas.map((fila) => (
                <tr key={fila.join("|")} className="border-b border-linea/60 last:border-0">
                  {fila.map((celda, i) => (
                    <td key={i} className={i === 0 ? "px-2 py-2.5 font-medium" : "px-2 py-2.5 text-tinta-suave"}>
                      {i === 0 && esGrado(celda) ? <ChipGrado grado={celda} tamano="sm" /> : celda}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {seccion.codigo && (
        <pre className="mt-4 overflow-x-auto rounded-xl bg-tinta p-4 text-sm text-menta"><code>{seccion.codigo}</code></pre>
      )}
    </section>
  );
}

export default async function PaginaEntregable({ params }: Props) {
  const { slug } = await params;
  const entregable = buscarEntregable(slug);
  if (!entregable) notFound();

  const indice = ENTREGABLES.indexOf(entregable);
  const anterior = ENTREGABLES[indice - 1];
  const siguiente = ENTREGABLES[indice + 1];
  const enlaces = [...entregable.enlaces];
  if (entregable.slug === "cronograma-crisp-ml-q" && DOCUMENTO_CRISP) {
    enlaces.unshift({ texto: "Documento CRISP-ML(Q) en Google Docs", href: DOCUMENTO_CRISP });
  }

  return (
    <div className="min-h-dvh">
      <header className="border-b border-linea/60 bg-crema/80 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3">
          <Logo />
          <Link href="/#entregables" className="inline-flex items-center gap-1 text-sm font-semibold text-tinta-suave hover:text-tinta">
            <ArrowLeft className="size-4" /> Todos los entregables
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 py-12">
        <div className="flex items-start gap-4">
          <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-bosque text-crema shadow-elevada">
            <IconoEntregable icono={entregable.icono} className="size-7" />
          </span>
          <div>
            <p className="text-xs font-semibold tracking-[0.16em] text-bosque-claro uppercase">Entregable {entregable.numero} de {ENTREGABLES.length}</p>
            <h1 className="mt-1 text-4xl font-bold">{entregable.titulo}</h1>
            <p className="mt-3 max-w-2xl text-lg text-tinta-suave">{entregable.resumen}</p>
          </div>
        </div>

        {(enlaces.length > 0 || entregable.enLaApp) && (
          <div className="mt-8 flex flex-wrap gap-2">
            {entregable.enLaApp && (
              <Link href={entregable.enLaApp.href} className="inline-flex items-center gap-1.5 rounded-xl bg-bosque px-4 py-2 text-sm font-semibold text-crema shadow-suave hover:bg-bosque-claro">
                {entregable.enLaApp.texto} <ArrowRight className="size-4" />
              </Link>
            )}
            {enlaces.map((e) => (
              <a key={e.href} href={e.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-sm font-semibold ring-1 ring-linea hover:ring-tinta-tenue">
                {e.texto} <ArrowUpRight className="size-4" />
              </a>
            ))}
          </div>
        )}

        <div className="mt-10 space-y-6">
          {entregable.especial === "diagrama-base" && (
            <section className="rounded-2xl bg-crema-oscura/60 p-6 ring-1 ring-linea/70">
              <h2 className="mb-5 text-xl font-semibold">Diagrama de tablas</h2>
              <DiagramaBase />
            </section>
          )}
          {entregable.secciones.map((s) => <Bloque key={s.titulo} seccion={s} />)}
        </div>

        <nav className="mt-12 grid gap-3 sm:grid-cols-2" aria-label="Otros entregables">
          {anterior ? (
            <Link href={`/entregables/${anterior.slug}`} className="rounded-2xl bg-white p-4 ring-1 ring-linea hover:ring-hoja/40">
              <span className="text-xs text-tinta-tenue">← Anterior</span>
              <p className="font-semibold">{anterior.numero}. {anterior.titulo}</p>
            </Link>
          ) : <span />}
          {siguiente && (
            <Link href={`/entregables/${siguiente.slug}`} className="rounded-2xl bg-white p-4 text-right ring-1 ring-linea hover:ring-hoja/40">
              <span className="text-xs text-tinta-tenue">Siguiente →</span>
              <p className="font-semibold">{siguiente.numero}. {siguiente.titulo}</p>
            </Link>
          )}
        </nav>
      </main>
    </div>
  );
}
