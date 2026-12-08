"use client";

// Ficha completa de un modelo: métricas de validación y prueba, matriz de confusión, criterios
// de la política de calidad, hiperparámetros, librerías y la historia de sus estados.
import { motion } from "motion/react";
import { ArrowLeft, CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { SoloAdmin } from "@/components/armazon";
import { ChipGrado } from "@/components/grados";
import { Aviso, Dato, Encabezado, Esqueleto, Insignia, Tarjeta, TituloDeSeccion, cx } from "@/components/ui";
import { RUTAS, mensajeDeError } from "@/lib/api";
import { NOMBRES_ALGORITMO, TONO_ESTADO, bytes, decimal, fechaHora, numero, segundos } from "@/lib/formato";
import type { CriterioDeCalidad, DetalleDeModelo, Grado, MetricasDeConjunto } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

/** Matriz de confusión: filas = real, columnas = predicho. Intensidad = % de la fila. */
function MatrizDeConfusion({ metricas }: { metricas: MetricasDeConjunto }) {
  const { etiquetas, valores } = metricas.matriz_confusion;
  return (
    <figure>
      <div className="overflow-x-auto">
        <table className="mx-auto border-separate border-spacing-0.5 text-sm">
          <thead>
            <tr>
              <th className="p-1 text-xs font-normal text-tinta-tenue">real ↓ / predicho →</th>
              {etiquetas.map((e) => (
                <th key={e} className="p-1"><ChipGrado grado={e as Grado} tamano="sm" /></th>
              ))}
            </tr>
          </thead>
          <tbody>
            {valores.map((fila, i) => {
              const total = fila.reduce((s, v) => s + v, 0) || 1;
              return (
                <tr key={etiquetas[i]}>
                  <th className="p-1"><ChipGrado grado={etiquetas[i] as Grado} tamano="sm" /></th>
                  {fila.map((v, j) => {
                    const fraccion = v / total;
                    return (
                      <td
                        key={j}
                        title={`Real ${etiquetas[i]}, predicho ${etiquetas[j]}: ${numero(v)} (${(fraccion * 100).toFixed(1)} % de la fila)`}
                        className={cx("h-12 w-16 rounded-md text-center font-semibold numeros", fraccion > 0.5 ? "text-white" : "text-tinta")}
                        style={{ background: `rgb(19 78 50 / ${Math.max(0.04, fraccion)})` }}
                      >
                        {numero(v)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <figcaption className="mt-3 text-center text-xs text-tinta-tenue">
        La diagonal son los aciertos. Más oscuro = mayor parte de esa fila real.
      </figcaption>
    </figure>
  );
}

function Criterio({ c }: { c: CriterioDeCalidad }) {
  const esTamano = c.nombre === "tamano";
  const mostrar = (v: number | null) => (v === null ? "—" : esTamano ? bytes(v) : c.nombre === "paridad" ? (v >= 1 ? "sí" : "no") : decimal(v));
  return (
    <li className="flex items-center gap-3 rounded-xl bg-crema px-3 py-2 text-sm">
      {c.cumple ? (
        <CircleCheck className="size-4 shrink-0 text-hoja" />
      ) : c.bloqueante ? (
        <CircleX className="size-4 shrink-0 text-peligro" />
      ) : (
        <TriangleAlert className="size-4 shrink-0 text-aviso" />
      )}
      <span className="min-w-0 flex-1">{c.descripcion}</span>
      <span className="text-right text-xs text-tinta-suave numeros">
        <b className="text-sm text-tinta">{mostrar(c.valor)}</b> {esTamano ? "≤" : "≥"} {mostrar(c.umbral)}
      </span>
    </li>
  );
}

function Contenido() {
  const { id } = useParams<{ id: string }>();
  const consulta = useConsulta<DetalleDeModelo>(`${RUTAS.ia}/admin/modelos/${id}`);
  const [conjunto, setConjunto] = useState<"validacion" | "prueba">("validacion");
  const m = consulta.datos;

  if (consulta.error) return <Aviso tipo="error">{mensajeDeError(consulta.error)}</Aviso>;
  if (!m) return <Esqueleto className="h-[70vh]" />;

  const metricas = m.metricas?.[conjunto] ?? null;
  const criterios = m.decision_calidad?.criterios ?? [];
  const bloqueantes = criterios.filter((c) => c.bloqueante);
  const avisos = criterios.filter((c) => !c.bloqueante);

  return (
    <>
      <Link href="/modelos" className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-tinta-suave hover:text-tinta">
        <ArrowLeft className="size-4" /> Todos los modelos
      </Link>
      <Encabezado
        etiqueta={`Modelo ${m.version}`}
        titulo={`${NOMBRES_ALGORITMO[m.algoritmo] ?? m.algoritmo} · ${m.version}`}
        descripcion={`Entrenamiento #${m.entrenamiento_id} · creado ${fechaHora(m.creado_en)} · política ${m.politica_calidad ?? "—"}`}
        accion={<Insignia tono={TONO_ESTADO[m.estado]} className="px-3 py-1 text-sm">{m.estado}</Insignia>}
      />

      <div className="mb-4 inline-flex rounded-xl bg-white p-1 ring-1 ring-linea">
        {(["validacion", "prueba"] as const).map((c) => (
          <button
            key={c}
            onClick={() => setConjunto(c)}
            className={cx("relative rounded-lg px-4 py-1.5 text-sm font-semibold", conjunto === c ? "text-crema" : "text-tinta-suave")}
          >
            {conjunto === c && <motion.span layoutId="conjunto" className="absolute inset-0 rounded-lg bg-bosque" />}
            <span className="relative">{c === "validacion" ? "Validación" : "Prueba"}</span>
          </button>
        ))}
      </div>
      <p className="mb-4 text-sm text-tinta-suave">
        {conjunto === "validacion"
          ? "Con validación se decide si el modelo se aprueba."
          : "Prueba se mide una sola vez y no se usa para decidir: es la estimación honesta."}
      </p>

      {metricas ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Dato etiqueta="F1 macro" tono="exito" valor={decimal(metricas.f1_macro)} detalle="La métrica principal" />
          <Dato etiqueta="Exactitud" valor={decimal(metricas.exactitud)} />
          <Dato etiqueta="Precisión macro" valor={decimal(metricas.precision_macro)} />
          <Dato etiqueta="Recall macro" valor={decimal(metricas.recall_macro)} />
          <Dato etiqueta="Filas evaluadas" valor={numero(metricas.filas)} />
        </div>
      ) : (
        <Aviso tipo="aviso">Este modelo no tiene métricas registradas.</Aviso>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {metricas && (
          <Tarjeta>
            <TituloDeSeccion titulo="Matriz de confusión" descripcion={`Conjunto de ${conjunto === "validacion" ? "validación" : "prueba"}.`} />
            <MatrizDeConfusion metricas={metricas} />
          </Tarjeta>
        )}
        {metricas && (
          <Tarjeta retraso={0.05}>
            <TituloDeSeccion titulo="Rendimiento por clase" descripcion="Ninguna clase puede quedar abandonada." />
            <table className="w-full text-left text-sm">
              <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
                <tr className="border-b border-linea">
                  {["Grado", "Precisión", "Recall", "F1", "Soporte"].map((h) => <th key={h} className="py-2 font-semibold">{h}</th>)}
                </tr>
              </thead>
              <tbody>
                {Object.entries(metricas.por_clase).map(([g, c]) => (
                  <tr key={g} className="border-b border-linea/60 last:border-0">
                    <td className="py-2"><ChipGrado grado={g as Grado} tamano="sm" /></td>
                    <td className="py-2 numeros">{decimal(c.precision)}</td>
                    <td className="py-2 numeros">{decimal(c.recall)}</td>
                    <td className="py-2 font-semibold numeros">{decimal(c.f1)}</td>
                    <td className="py-2 text-tinta-suave numeros">{numero(c.soporte)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {Object.keys(metricas.por_grupo ?? {}).length > 0 && (
              <>
                <p className="mt-5 mb-2 text-sm font-semibold">F1 macro por grupo de alimento</p>
                <ul className="space-y-1.5 text-sm">
                  {Object.entries(metricas.por_grupo).map(([grupo, r]) => (
                    <li key={grupo} className="flex items-center justify-between gap-3">
                      <span className="truncate text-tinta-suave">{grupo}</span>
                      <span className={cx("font-semibold numeros", r.f1_macro < 0.8 && "text-aviso")}>
                        {decimal(r.f1_macro)} <span className="text-xs font-normal text-tinta-tenue">({numero(r.soporte)})</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Tarjeta>
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Tarjeta>
          <TituloDeSeccion
            titulo={m.decision_calidad?.aprobado ? "Aprobó la política de calidad" : "No aprobó la política de calidad"}
            descripcion="Criterios bloqueantes: debe cumplirlos todos."
          />
          <ul className="space-y-1.5">{bloqueantes.map((c) => <Criterio key={c.nombre} c={c} />)}</ul>
          {avisos.length > 0 && (
            <>
              <p className="mt-4 mb-2 text-sm font-semibold">Advertencias (no bloquean)</p>
              <ul className="space-y-1.5">{avisos.map((c) => <Criterio key={c.nombre} c={c} />)}</ul>
            </>
          )}
        </Tarjeta>

        <div className="space-y-6">
          <Tarjeta retraso={0.05}>
            <TituloDeSeccion titulo="Cómo se entrenó" />
            <dl className="grid grid-cols-2 gap-3 text-sm">
              {Object.entries(m.hiperparametros).map(([k, v]) => (
                <div key={k} className="rounded-xl bg-crema px-3 py-2">
                  <dt className="text-xs text-tinta-suave">{k}</dt>
                  <dd className="font-semibold numeros">{String(v)}</dd>
                </div>
              ))}
              <div className="rounded-xl bg-crema px-3 py-2"><dt className="text-xs text-tinta-suave">Filas entren. / valid. / prueba</dt><dd className="font-semibold numeros">{numero(m.filas_entrenamiento)} / {numero(m.filas_validacion)} / {numero(m.filas_prueba)}</dd></div>
              <div className="rounded-xl bg-crema px-3 py-2"><dt className="text-xs text-tinta-suave">Duración · tamaño</dt><dd className="font-semibold numeros">{segundos(m.segundos_entrenamiento)} · {bytes(m.archivo_bytes)}</dd></div>
            </dl>
            <div className="mt-4 space-y-1 text-xs text-tinta-suave">
              {m.archivo_sha256 && <p className="truncate">SHA-256: <code>{m.archivo_sha256}</code></p>}
              {m.huella_datos && <p className="truncate">Huella de los datos: <code>{m.huella_datos}</code></p>}
              {m.librerias && <p>{Object.entries(m.librerias).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>}
            </div>
          </Tarjeta>
          <Tarjeta retraso={0.1}>
            <TituloDeSeccion titulo="Historia de estados" descripcion="Registrada por un trigger de la base de datos." />
            <ol className="relative space-y-3 border-l border-linea pl-5">
              {m.historial.map((h, i) => (
                <li key={i} className="relative text-sm">
                  <span className="absolute top-1.5 -left-[25px] size-2.5 rounded-full bg-hoja ring-4 ring-white" />
                  <p>
                    <b>{h.estado_anterior ?? "—"}</b> → <b>{h.estado_nuevo}</b>
                  </p>
                  <p className="text-xs text-tinta-tenue">
                    {fechaHora(h.creado_en)} · {h.usuario_email ?? h.usuario_bd}
                  </p>
                </li>
              ))}
            </ol>
          </Tarjeta>
        </div>
      </div>
    </>
  );
}

export default function PaginaModelo() {
  return (
    <SoloAdmin>
      <Contenido />
    </SoloAdmin>
  );
}
