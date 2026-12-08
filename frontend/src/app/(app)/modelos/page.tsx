"use client";

// Modelos entrenados (solo admin): todas las versiones, su estado y sus métricas. Un modelo
// aprobado o archivado se puede activar; ia_backend lo verifica (hash, librerías, muestra de
// control) antes de cambiarlo y, si algo falla, sigue respondiendo el anterior.
import { motion } from "motion/react";
import { ArrowRight, ChartColumn, Power } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { SoloAdmin } from "@/components/armazon";
import {
  Aviso,
  Boton,
  Encabezado,
  Esqueleto,
  Insignia,
  Tarjeta,
  TituloDeSeccion,
  Vacio,
  cx,
} from "@/components/ui";
import { RUTAS, api, mensajeDeError } from "@/lib/api";
import { NOMBRES_ALGORITMO, TONO_ESTADO, bytes, decimal, fechaHora, numero, segundos } from "@/lib/formato";
import type { FichaDeModelo, ResultadoDeActivacion } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

/** F1 macro de validación por modelo: una sola serie, valor en la punta de cada barra. */
function ComparacionF1({ modelos }: { modelos: FichaDeModelo[] }) {
  const conF1 = modelos.filter((m) => m.f1_macro !== null).slice(0, 10);
  const minimo = 0.8;
  return (
    <figure>
      <ul className="space-y-2.5">
        {conF1.map((m, i) => {
          const f1 = m.f1_macro ?? 0;
          const ancho = Math.max(0, (f1 - minimo) / (1 - minimo)) * 100;
          return (
            <li key={m.id} className="grid grid-cols-[3.5rem_1fr_3.5rem] items-center gap-3 text-sm" title={`${m.version}: ${decimal(f1, 4)}`}>
              <span className="font-semibold">{m.version}</span>
              <div className="h-3">
                <motion.div
                  className={cx("h-3 rounded-r-[4px]", m.estado === "activo" ? "bg-hoja" : m.estado === "rechazado" ? "bg-tinta-tenue/50" : "bg-bosque-claro/70")}
                  initial={{ width: 0 }}
                  animate={{ width: `${ancho}%` }}
                  transition={{ duration: 0.8, delay: i * 0.06, ease: [0.22, 1, 0.36, 1] }}
                />
              </div>
              <span className="text-right font-semibold numeros">{decimal(f1)}</span>
            </li>
          );
        })}
      </ul>
      <figcaption className="mt-3 text-xs text-tinta-tenue">
        El eje empieza en 0,80 para que se vean las diferencias. Verde: activo · gris: rechazado.
      </figcaption>
    </figure>
  );
}

function Contenido() {
  const modelos = useConsulta<FichaDeModelo[]>(`${RUTAS.ia}/admin/modelos`);
  const [activando, setActivando] = useState<number | null>(null);
  const [mensaje, setMensaje] = useState<{ tipo: "exito" | "error"; texto: string } | null>(null);

  async function activar(m: FichaDeModelo) {
    setActivando(m.id);
    setMensaje(null);
    try {
      const r = await api<ResultadoDeActivacion>(`${RUTAS.ia}/admin/modelos/${m.id}/activar`, { metodo: "POST" });
      setMensaje({
        tipo: "exito",
        texto: r.hubo_cambio
          ? `${r.version} ya responde las predicciones${r.anterior_id ? ` (v${r.anterior_id} quedó archivado)` : ""}.`
          : `${r.version} ya era el modelo activo.`,
      });
      await modelos.recargar();
    } catch (e) {
      setMensaje({ tipo: "error", texto: mensajeDeError(e) });
    } finally {
      setActivando(null);
    }
  }

  return (
    <>
      <Encabezado
        etiqueta="Modelos"
        titulo="Versiones del modelo"
        descripcion="Cada entrenamiento crea una versión que nunca se sobrescribe. Solo una está activa; las predicciones guardan cuál respondió."
      />
      {mensaje && <Aviso tipo={mensaje.tipo} className="mb-6">{mensaje.texto}</Aviso>}

      {!modelos.datos ? (
        modelos.error ? <Aviso tipo="error">{mensajeDeError(modelos.error)}</Aviso> : <Esqueleto className="h-80" />
      ) : modelos.datos.length === 0 ? (
        <Vacio icono={<ChartColumn className="size-6" />} titulo="Todavía no hay modelos">
          <Link href="/entrenar" className="font-semibold text-bosque-claro">Entrena el primero</Link>.
        </Vacio>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {modelos.datos.map((m, i) => (
              <motion.article
                key={m.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.04 }}
                className={cx(
                  "rounded-2xl bg-white p-5 shadow-suave ring-1 transition hover:shadow-elevada",
                  m.estado === "activo" ? "ring-2 ring-hoja" : "ring-linea/70",
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-display text-xl font-bold">{m.version}</h3>
                      <Insignia tono={TONO_ESTADO[m.estado]}>{m.estado}</Insignia>
                    </div>
                    <p className="mt-0.5 text-sm text-tinta-suave">
                      {NOMBRES_ALGORITMO[m.algoritmo] ?? m.algoritmo} · entrenamiento #{m.entrenamiento_id} · {fechaHora(m.creado_en)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {(m.estado === "aprobado" || m.estado === "archivado") && (
                      <Boton variante="secundario" cargando={activando === m.id} disabled={activando !== null} onClick={() => activar(m)} icono={<Power className="size-4" />}>
                        Activar
                      </Boton>
                    )}
                    <Link href={`/modelos/${m.id}`} className="inline-flex items-center gap-1 rounded-xl px-3 py-2.5 text-sm font-semibold text-bosque-claro hover:bg-menta">
                      Detalle <ArrowRight className="size-4" />
                    </Link>
                  </div>
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-5">
                  {[
                    ["F1 macro (val.)", decimal(m.f1_macro)],
                    ["F1 macro (prueba)", decimal(m.f1_macro_prueba)],
                    ["Exactitud", decimal(m.exactitud)],
                    ["Filas de entrenamiento", numero(m.filas_entrenamiento)],
                    ["Tamaño · tiempo", `${bytes(m.archivo_bytes)} · ${segundos(m.segundos_entrenamiento)}`],
                  ].map(([k, v]) => (
                    <div key={k} className="rounded-xl bg-crema px-3 py-2">
                      <dt className="text-xs text-tinta-suave">{k}</dt>
                      <dd className="font-semibold numeros">{v}</dd>
                    </div>
                  ))}
                </dl>
              </motion.article>
            ))}
          </div>
          <Tarjeta className="lg:sticky lg:top-8" retraso={0.1}>
            <TituloDeSeccion titulo="Comparación de F1 macro" descripcion="La métrica principal, medida en validación." />
            <ComparacionF1 modelos={modelos.datos} />
          </Tarjeta>
        </div>
      )}
    </>
  );
}

export default function PaginaModelos() {
  return (
    <SoloAdmin>
      <Contenido />
    </SoloAdmin>
  );
}
