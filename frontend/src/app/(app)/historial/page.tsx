"use client";

// Historial de predicciones. Cada persona ve solo las suyas (lo garantiza el backend con RLS,
// aunque alguien cambie la URL); el administrador puede pedir las de todos.
import { motion } from "motion/react";
import { CircleCheck, CircleX, History, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { ChipGrado } from "@/components/grados";
import {
  Aviso,
  BotonEnlace,
  Contador,
  Dato,
  Encabezado,
  Esqueleto,
  Insignia,
  Paginacion,
  Tarjeta,
  Vacio,
  cx,
} from "@/components/ui";
import { RUTAS, api, mensajeDeError } from "@/lib/api";
import { fechaHora, numero, porcentaje } from "@/lib/formato";
import { useSesion } from "@/lib/sesion";
import { GRADOS } from "@/lib/tipos";
import type { Grado, Pagina, Prediccion, ResumenDePredicciones } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

const POR_PAGINA = 15;

function Interruptor({ activo, alCambiar, children }: { activo: boolean; alCambiar: (v: boolean) => void; children: ReactNode }) {
  return (
    <button
      role="switch"
      aria-checked={activo}
      onClick={() => alCambiar(!activo)}
      className={cx(
        "inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-semibold ring-1 transition",
        activo ? "bg-bosque text-crema ring-bosque" : "bg-white text-tinta-suave ring-linea hover:ring-tinta-tenue",
      )}
    >
      <span className={cx("relative h-4 w-7 rounded-full transition", activo ? "bg-hoja" : "bg-linea")}>
        <motion.span
          layout
          className="absolute top-0.5 size-3 rounded-full bg-white shadow"
          style={{ left: activo ? 14 : 2 }}
        />
      </span>
      {children}
    </button>
  );
}

function CeldaReal({
  prediccion,
  propia,
  alGuardar,
}: {
  prediccion: Prediccion;
  propia: boolean;
  alGuardar: (p: Prediccion) => void;
}) {
  const [abierto, setAbierto] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (prediccion.nutriscore_real) return <ChipGrado grado={prediccion.nutriscore_real} tamano="sm" />;
  // Solo quien hizo la predicción puede escribir su resultado real (el backend también lo exige).
  if (!propia) return <span className="text-tinta-tenue">Pendiente</span>;

  async function guardar(g: Grado) {
    try {
      alGuardar(
        await api<Prediccion>(`${RUTAS.ia}/predicciones/${prediccion.id}/resultado-real`, {
          metodo: "PUT",
          cuerpo: { nutriscore_real: g },
        }),
      );
      setAbierto(false);
    } catch (e) {
      setError(mensajeDeError(e));
    }
  }

  return (
    <div className="relative">
      {!abierto ? (
        <button
          onClick={() => setAbierto(true)}
          className="rounded-lg bg-mandarina-suave px-2 py-1 text-xs font-semibold text-[#9a4d05] transition hover:brightness-95"
        >
          Escribir real
        </button>
      ) : (
        <motion.div initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} className="flex gap-1">
          {GRADOS.map((g) => (
            <button key={g} onClick={() => guardar(g)} aria-label={`Real ${g}`} className="transition hover:-translate-y-0.5">
              <ChipGrado grado={g} tamano="sm" />
            </button>
          ))}
        </motion.div>
      )}
      {error && <p className="mt-1 text-xs text-peligro">{error}</p>}
    </div>
  );
}

export default function PaginaHistorial() {
  const { esAdmin, usuario } = useSesion();
  const [pagina, setPagina] = useState(1);
  const [todas, setTodas] = useState(false);
  const [pendientes, setPendientes] = useState(false);
  const [cambios, setCambios] = useState<Record<number, Prediccion>>({});

  const filtros = `todas=${todas && esAdmin}&pendientes=${pendientes}`;
  const lista = useConsulta<Pagina<Prediccion>>(
    `${RUTAS.ia}/predicciones?pagina=${pagina}&por_pagina=${POR_PAGINA}&${filtros}`,
  );
  const resumen = useConsulta<ResumenDePredicciones>(`${RUTAS.ia}/predicciones/resumen?todas=${todas && esAdmin}`);

  const filas = (lista.datos?.elementos ?? []).map((p) => cambios[p.id] ?? p);
  // El guardado termina después: debe recargar la consulta de ese momento (página y filtros
  // actuales), no la que existía al empezar.
  const recargas = useRef({ lista: lista.recargar, resumen: resumen.recargar });
  useEffect(() => {
    recargas.current = { lista: lista.recargar, resumen: resumen.recargar };
  }, [lista.recargar, resumen.recargar]);
  // Si la página quedó vacía (por ejemplo, se guardó el último pendiente de la página 2), ir a la
  // última página que todavía tiene filas.
  const total = lista.datos?.total;
  const vacia = lista.datos?.elementos.length === 0;
  useEffect(() => {
    if (vacia && total !== undefined && pagina > 1) {
      setPagina(Math.max(1, Math.ceil(total / POR_PAGINA)));
    }
  }, [vacia, total, pagina]);
  const alGuardar = (p: Prediccion) => {
    setCambios((c) => ({ ...c, [p.id]: p }));
    // Con "solo pendientes" la fila guardada debe salir de la lista y el total cambia.
    void recargas.current.lista();
    void recargas.current.resumen();
  };

  return (
    <>
      <Encabezado
        etiqueta="Historial"
        titulo={todas ? "Predicciones de todos" : "Tus predicciones"}
        descripcion="Cada predicción guarda el grado de la IA, el modelo que respondió y, si lo escribes, el Nutri-Score real."
        accion={<BotonEnlace href="/predecir">Nueva predicción</BotonEnlace>}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <Dato etiqueta="Predicciones" icono={<History className="size-4" />} valor={resumen.datos ? <Contador valor={resumen.datos.total} /> : "—"} />
        <Dato
          etiqueta="Con resultado real"
          icono={<CircleCheck className="size-4" />}
          valor={resumen.datos ? <Contador valor={resumen.datos.con_resultado_real} /> : "—"}
          detalle="Se usan para reentrenar"
        />
        <Dato
          etiqueta="Exactitud contra el real"
          tono="exito"
          icono={<CircleCheck className="size-4" />}
          valor={porcentaje(resumen.datos?.exactitud_real)}
          detalle={resumen.datos ? `${numero(resumen.datos.aciertos)} aciertos` : undefined}
        />
      </div>

      <Tarjeta className="mt-6">
        <div className="mb-4 flex flex-wrap gap-2">
          <Interruptor activo={pendientes} alCambiar={(v) => { setPendientes(v); setPagina(1); }}>
            Solo sin resultado real
          </Interruptor>
          {esAdmin && (
            <Interruptor activo={todas} alCambiar={(v) => { setTodas(v); setPagina(1); }}>
              <Users className="size-4" /> Todas las personas
            </Interruptor>
          )}
        </div>

        {lista.error ? (
          <Aviso tipo="error">{mensajeDeError(lista.error)}</Aviso>
        ) : !lista.datos ? (
          <div className="space-y-2">
            {Array.from({ length: 6 }, (_, i) => <Esqueleto key={i} className="h-12" />)}
          </div>
        ) : filas.length === 0 ? (
          <Vacio icono={<History className="size-6" />} titulo="Nada por aquí todavía">
            {pendientes ? "Todas tus predicciones ya tienen resultado real." : "Cuando hagas una predicción, aparecerá en esta lista."}
          </Vacio>
        ) : (
          <div className="-mx-2 overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
                <tr className="border-b border-linea">
                  <th className="px-2 py-2 font-semibold">#</th>
                  <th className="px-2 py-2 font-semibold">Fecha</th>
                  <th className="px-2 py-2 font-semibold">Producto</th>
                  {todas && <th className="px-2 py-2 font-semibold">Persona</th>}
                  <th className="px-2 py-2 font-semibold">IA</th>
                  <th className="px-2 py-2 font-semibold">Confianza</th>
                  <th className="px-2 py-2 font-semibold">Real</th>
                  <th className="px-2 py-2 font-semibold">¿Acertó?</th>
                  <th className="px-2 py-2 font-semibold">Modelo</th>
                </tr>
              </thead>
                <tbody>
                  {filas.map((p, i) => (
                    <motion.tr
                      key={p.id}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: i * 0.025 }}
                      className="border-b border-linea/60 last:border-0 hover:bg-crema/60"
                    >
                      <td className="px-2 py-2.5 text-tinta-tenue numeros">{p.id}</td>
                      <td className="px-2 py-2.5 whitespace-nowrap text-tinta-suave">{fechaHora(p.creado_en)}</td>
                      <td className="max-w-[220px] truncate px-2 py-2.5 font-medium">{p.nombre ?? p.codigo ?? "Sin nombre"}</td>
                      {todas && <td className="max-w-[180px] truncate px-2 py-2.5 text-tinta-suave">{p.usuario_email}</td>}
                      <td className="px-2 py-2.5"><ChipGrado grado={p.nutriscore_ia} tamano="sm" /></td>
                      <td className="px-2 py-2.5 numeros">{porcentaje(p.confianza)}</td>
                      <td className="px-2 py-2.5"><CeldaReal prediccion={p} propia={p.usuario_id === usuario?.id} alGuardar={alGuardar} /></td>
                      <td className="px-2 py-2.5">
                        {p.acierto === null ? (
                          <span className="text-tinta-tenue">—</span>
                        ) : p.acierto ? (
                          <Insignia tono="exito"><CircleCheck className="size-3" /> Sí</Insignia>
                        ) : (
                          <Insignia tono="error"><CircleX className="size-3" /> No</Insignia>
                        )}
                      </td>
                      <td className="px-2 py-2.5"><Insignia tono="info">{p.modelo.version}</Insignia></td>
                    </motion.tr>
                  ))}
                </tbody>
            </table>
          </div>
        )}
        {lista.datos && (
          <Paginacion pagina={pagina} porPagina={POR_PAGINA} total={lista.datos.total} alCambiar={setPagina} />
        )}
      </Tarjeta>
    </>
  );
}
