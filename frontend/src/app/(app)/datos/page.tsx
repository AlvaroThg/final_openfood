"use client";

// Carga de CSV (solo admin). El archivo NO se guarda: el backend revisa cada fila contra la base
// de datos, inserta las nuevas y registra las duplicadas e inválidas con su motivo. Aquí solo se
// muestra lo que respondió, con el mensaje que pidió el docente.
import { AnimatePresence, motion } from "motion/react";
import { CircleCheck, Copy, FileSpreadsheet, FileWarning, Send, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";

import { SoloAdmin } from "@/components/armazon";
import {
  Aviso,
  Boton,
  Contador,
  Encabezado,
  Esqueleto,
  Insignia,
  Paginacion,
  Tarjeta,
  TituloDeSeccion,
  Vacio,
  cx,
} from "@/components/ui";
import { RUTAS, mensajeDeError, subirCsv } from "@/lib/api";
import { bytes, fechaHora, numero, segundos } from "@/lib/formato";
import type { Carga, FilaRechazada, Pagina, ResumenDeDatos, TipoDeRechazo } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

const PARTES = [
  { clave: "filas_nuevas", etiqueta: "Cargadas", color: "var(--color-hoja)", icono: <CircleCheck className="size-4" /> },
  { clave: "filas_duplicadas", etiqueta: "Duplicadas", color: "var(--color-mandarina)", icono: <Copy className="size-4" /> },
  { clave: "filas_invalidas", etiqueta: "Inválidas", color: "var(--color-peligro)", icono: <FileWarning className="size-4" /> },
] as const;

/** Barra apilada: cuánto de lo enviado se cargó, se repitió o era inválido. */
function BarraDeResultado({ carga }: { carga: Carga }) {
  const total = Math.max(carga.filas_enviadas, 1);
  return (
    <div>
      <div className="flex h-3 w-full gap-0.5 overflow-hidden rounded-[4px] bg-crema-oscura">
        {PARTES.map((p, i) => {
          const n = carga[p.clave];
          if (n === 0) return null;
          return (
            <motion.div
              key={p.clave}
              title={`${p.etiqueta}: ${numero(n)}`}
              initial={{ width: 0 }}
              animate={{ width: `${(n / total) * 100}%` }}
              transition={{ duration: 0.9, delay: 0.2 + i * 0.1, ease: [0.22, 1, 0.36, 1] }}
              style={{ background: p.color }}
            />
          );
        })}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-tinta-suave">
        {PARTES.map((p) => (
          <li key={p.clave} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-sm" style={{ background: p.color }} /> {p.etiqueta}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ResultadoDeCarga({ carga }: { carga: Carga }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="rounded-2xl bg-gradient-to-br from-menta/70 to-white p-5 ring-1 ring-hoja/25"
    >
      <p className="text-xs font-semibold tracking-wide text-bosque-claro uppercase">Carga #{carga.id} · {carga.nombre_archivo}</p>
      <p className="mt-2 font-display text-lg leading-snug font-semibold text-tinta sm:text-xl">{carga.mensaje}</p>
      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-white p-3 ring-1 ring-linea/70">
          <p className="text-xs text-tinta-suave">Enviadas</p>
          <p className="font-display text-2xl font-bold"><Contador valor={carga.filas_enviadas} /></p>
        </div>
        {PARTES.map((p) => (
          <div key={p.clave} className="rounded-xl bg-white p-3 ring-1 ring-linea/70">
            <p className="flex items-center gap-1 text-xs text-tinta-suave">
              <span style={{ color: p.color }}>{p.icono}</span> {p.etiqueta}
            </p>
            <p className="font-display text-2xl font-bold"><Contador valor={carga[p.clave]} /></p>
          </div>
        ))}
      </div>
      <div className="mt-5">
        <BarraDeResultado carga={carga} />
      </div>
      <p className="mt-3 text-xs text-tinta-tenue">
        Revisado en {segundos(carga.segundos)} · {bytes(carga.tamano_bytes)} · el archivo no se guardó, solo sus filas válidas.
      </p>
    </motion.div>
  );
}

type Fase = { tipo: "elegir" } | { tipo: "subiendo"; avance: number } | { tipo: "validando" };

function ZonaDeCarga({ alTerminar, alFallar }: { alTerminar: (c: Carga) => void; alFallar: () => void }) {
  const entrada = useRef<HTMLInputElement>(null);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [encima, setEncima] = useState(false);
  const [fase, setFase] = useState<Fase>({ tipo: "elegir" });
  const [error, setError] = useState<string | null>(null);

  const elegir = (f: File | undefined) => {
    setError(null);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".csv")) {
      setError("Elige un archivo con extensión .csv.");
      return;
    }
    setArchivo(f);
  };

  const soltar = (e: DragEvent) => {
    e.preventDefault();
    setEncima(false);
    elegir(e.dataTransfer.files[0]);
  };

  async function subir() {
    if (!archivo) return;
    setError(null);
    setFase({ tipo: "subiendo", avance: 0 });
    try {
      const carga = await subirCsv<Carga>(archivo, (avance) =>
        setFase(avance >= 1 ? { tipo: "validando" } : { tipo: "subiendo", avance }),
      );
      alTerminar(carga);
      setArchivo(null);
    } catch (e) {
      setError(mensajeDeError(e));
      alFallar(); // un archivo rechazado entero también queda en el historial
    } finally {
      setFase({ tipo: "elegir" });
    }
  }

  const ocupado = fase.tipo !== "elegir";

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setEncima(true);
        }}
        onDragLeave={() => setEncima(false)}
        onDrop={soltar}
        onClick={() => !ocupado && entrada.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && !ocupado && entrada.current?.click()}
        role="button"
        tabIndex={0}
        aria-label="Elegir un archivo CSV"
        className={cx(
          "relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed px-6 py-10 text-center transition",
          encima ? "border-hoja bg-menta/60" : "border-linea bg-crema/50 hover:border-hoja/60 hover:bg-menta/30",
          ocupado && "cursor-wait",
        )}
      >
        <input ref={entrada} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => elegir(e.target.files?.[0])} />
        <motion.div
          animate={encima ? { scale: 1.12, rotate: -6 } : { scale: 1, rotate: 0 }}
          className="grid size-14 place-items-center rounded-2xl bg-white text-bosque shadow-suave"
        >
          <Upload className="size-6" />
        </motion.div>
        <p className="mt-4 font-display text-lg font-semibold">Arrastra aquí tu CSV o haz clic para elegirlo</p>
        <p className="mt-1 text-sm text-tinta-suave">Separador coma o punto y coma · UTF-8 · hasta 64 MB</p>

        <AnimatePresence>
          {ocupado && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/90 px-8 backdrop-blur-sm"
            >
              <p className="font-display text-lg font-semibold">
                {fase.tipo === "subiendo" ? "Subiendo el archivo…" : "Revisando fila por fila contra la base de datos…"}
              </p>
              <div className="h-2.5 w-full max-w-md overflow-hidden rounded-full bg-crema-oscura">
                {fase.tipo === "subiendo" ? (
                  <motion.div className="h-full rounded-full bg-hoja" animate={{ width: `${Math.round(fase.avance * 100)}%` }} />
                ) : (
                  <motion.div
                    className="h-full w-1/3 rounded-full bg-hoja"
                    animate={{ x: ["-100%", "300%"] }}
                    transition={{ repeat: Infinity, duration: 1.3, ease: "easeInOut" }}
                  />
                )}
              </div>
              <p className="text-xs text-tinta-suave numeros">
                {fase.tipo === "subiendo" ? `${Math.round(fase.avance * 100)} %` : "Con 250.000 filas tarda unos segundos."}
              </p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <AnimatePresence>
        {archivo && !ocupado && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white p-3 ring-1 ring-linea">
              <div className="flex min-w-0 items-center gap-3">
                <span className="grid size-10 place-items-center rounded-xl bg-menta text-bosque">
                  <FileSpreadsheet className="size-5" />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold">{archivo.name}</p>
                  <p className="text-xs text-tinta-suave">{bytes(archivo.size)}</p>
                </div>
              </div>
              <div className="flex gap-2">
                <Boton variante="fantasma" onClick={() => setArchivo(null)} icono={<X className="size-4" />}>
                  Quitar
                </Boton>
                <Boton onClick={subir} icono={<Send className="size-4" />}>
                  Subir y validar
                </Boton>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      {error && <Aviso tipo="error" className="mt-4" titulo="No se pudo cargar">{error}</Aviso>}
    </div>
  );
}

function FilasRechazadas({ carga }: { carga: Carga }) {
  const [tipo, setTipo] = useState<TipoDeRechazo | "">("");
  const [pagina, setPagina] = useState(1);
  const por = 10;
  const filas = useConsulta<Pagina<FilaRechazada>>(
    `${RUTAS.entrenamiento}/cargas/${carga.id}/rechazadas?pagina=${pagina}&por_pagina=${por}${tipo ? `&tipo=${tipo}` : ""}`,
  );
  const pestanas: Array<{ valor: TipoDeRechazo | ""; titulo: string; n: number }> = [
    { valor: "", titulo: "Todas", n: carga.filas_duplicadas + carga.filas_invalidas },
    { valor: "duplicada", titulo: "Duplicadas", n: carga.filas_duplicadas },
    { valor: "invalida", titulo: "Inválidas", n: carga.filas_invalidas },
  ];

  return (
    <Tarjeta>
      <TituloDeSeccion
        titulo={`Filas no cargadas de la carga #${carga.id}`}
        descripcion="Cada fila rechazada queda registrada con su número de línea y el motivo."
      />
      <div className="mb-4 inline-flex rounded-xl bg-crema p-1">
        {pestanas.map((p) => (
          <button
            key={p.titulo}
            onClick={() => {
              setTipo(p.valor);
              setPagina(1);
            }}
            className={cx(
              "relative rounded-lg px-3 py-1.5 text-sm font-semibold transition",
              tipo === p.valor ? "text-tinta" : "text-tinta-suave hover:text-tinta",
            )}
          >
            {tipo === p.valor && <motion.span layoutId="pestana-rechazo" className="absolute inset-0 rounded-lg bg-white shadow-suave" />}
            <span className="relative">
              {p.titulo} <span className="text-tinta-tenue numeros">{numero(p.n)}</span>
            </span>
          </button>
        ))}
      </div>
      {!filas.datos ? (
        filas.error ? <Aviso tipo="error">{mensajeDeError(filas.error)}</Aviso> : <Esqueleto className="h-48" />
      ) : filas.datos.total === 0 ? (
        <Vacio icono={<CircleCheck className="size-6" />} titulo="Ninguna fila rechazada">
          Todas las filas de este archivo se cargaron.
        </Vacio>
      ) : (
        <div className="-mx-2 overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
              <tr className="border-b border-linea">
                <th className="px-2 py-2 font-semibold">Línea</th>
                <th className="px-2 py-2 font-semibold">Código</th>
                <th className="px-2 py-2 font-semibold">Tipo</th>
                <th className="px-2 py-2 font-semibold">Motivo</th>
              </tr>
            </thead>
            <tbody>
              {filas.datos.elementos.map((f) => (
                <tr key={`${f.numero_fila}-${f.tipo}`} className="border-b border-linea/60 last:border-0">
                  <td className="px-2 py-2 text-tinta-tenue numeros">{numero(f.numero_fila)}</td>
                  <td className="px-2 py-2 font-mono text-xs">{f.codigo ?? "—"}</td>
                  <td className="px-2 py-2">
                    <Insignia tono={f.tipo === "duplicada" ? "acento" : "error"}>{f.tipo === "duplicada" ? "Duplicada" : "Inválida"}</Insignia>
                  </td>
                  <td className="px-2 py-2 text-tinta-suave">{f.motivo}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {filas.datos && <Paginacion pagina={pagina} porPagina={por} total={filas.datos.total} alCambiar={setPagina} />}
    </Tarjeta>
  );
}

function Contenido() {
  const [ultima, setUltima] = useState<Carga | null>(null);
  const [elegida, setElegida] = useState<Carga | null>(null);
  const [pagina, setPagina] = useState(1);
  const cargas = useConsulta<Pagina<Carga>>(`${RUTAS.entrenamiento}/cargas?pagina=${pagina}&por_pagina=10`);
  // La subida termina después: debe recargar la página de cargas vigente, no la de cuando empezó.
  const recargarCargas = useRef(cargas.recargar);
  useEffect(() => {
    recargarCargas.current = cargas.recargar;
  }, [cargas.recargar]);
  const resumen = useConsulta<ResumenDeDatos>(`${RUTAS.entrenamiento}/datos/resumen`);
  // Si no se subió nada en esta visita, se muestra la carga más reciente.
  const reciente = ultima ?? cargas.datos?.elementos[0] ?? null;
  const mostrada = elegida ?? reciente;

  return (
    <>
      <Encabezado
        etiqueta="Datos"
        titulo="Cargar productos desde un CSV"
        descripcion="Cada fila se revisa contra la base de datos: las nuevas se cargan; las duplicadas (mismo código de barras) y las inválidas se cuentan y se explican."
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <Tarjeta className="lg:col-span-2">
          <ZonaDeCarga
            alTerminar={(c) => {
              setUltima(c);
              setElegida(null);
              setPagina(1);
              void cargas.recargar();
              void resumen.recargar();
            }}
            alFallar={() => void recargarCargas.current()}
          />
          <AnimatePresence>
            {reciente && (
              <div className="mt-5">
                {!ultima && <p className="mb-2 text-xs font-semibold text-tinta-tenue">Última carga</p>}
                <ResultadoDeCarga key={reciente.id} carga={reciente} />
              </div>
            )}
          </AnimatePresence>
        </Tarjeta>

        <div className="space-y-6">
          <Tarjeta retraso={0.05}>
            <TituloDeSeccion titulo="En la base de datos" />
            {resumen.datos ? (
              <dl className="space-y-3 text-sm">
                {[
                  ["Productos desde CSV", resumen.datos.productos_csv],
                  ["Predicciones con real", resumen.datos.predicciones_con_real],
                  ["Filas para entrenar", resumen.datos.filas_para_entrenar],
                  ["Cargas realizadas", resumen.datos.cargas],
                ].map(([k, v]) => (
                  <div key={k as string} className="flex items-center justify-between">
                    <dt className="text-tinta-suave">{k}</dt>
                    <dd className="font-display text-lg font-bold"><Contador valor={v as number} /></dd>
                  </div>
                ))}
              </dl>
            ) : (
              <Esqueleto className="h-32" />
            )}
          </Tarjeta>
          <Tarjeta retraso={0.1}>
            <TituloDeSeccion titulo="Columnas del CSV" />
            <p className="text-sm text-tinta-suave">Obligatorias:</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {["codigo", "nutriscore", "energia_kj", "grasas_saturadas_g", "azucares_g", "proteinas_g", "sal_g"].map((c) => (
                <code key={c} className="rounded-md bg-menta px-1.5 py-0.5 text-xs text-bosque">{c}</code>
              ))}
            </div>
            <p className="mt-3 text-sm text-tinta-suave">
              Las demás (nombre, otros nutrientes, grupo y subgrupo) pueden ir vacías. Archivos de la
              demo en <code className="text-xs">datos/</code>.
            </p>
          </Tarjeta>
        </div>
      </div>

      <Tarjeta className="mt-6">
        <TituloDeSeccion titulo="Historial de cargas" descripcion="Haz clic en una carga para ver sus filas no cargadas." />
        {!cargas.datos ? (
          cargas.error ? (
            <Aviso tipo="error" titulo={mensajeDeError(cargas.error)}>
              <Boton variante="secundario" className="mt-2" onClick={() => void cargas.recargar()}>
                Reintentar
              </Boton>
            </Aviso>
          ) : (
            <Esqueleto className="h-40" />
          )
        ) : cargas.datos.total === 0 ? (
          <Vacio icono={<FileSpreadsheet className="size-6" />} titulo="Aún no hay cargas">
            Empieza con <code>datos/01_parte_60.csv</code>, el 60 % del dataset.
          </Vacio>
        ) : (
          <div className="-mx-2 overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
                <tr className="border-b border-linea">
                  {["#", "Fecha", "Archivo", "Enviadas", "Cargadas", "Duplicadas", "Inválidas", "Estado", "Por"].map((h) => (
                    <th key={h} className="px-2 py-2 font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {cargas.datos.elementos.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => setElegida(c)}
                    className={cx(
                      "cursor-pointer border-b border-linea/60 transition last:border-0 hover:bg-crema/70",
                      mostrada?.id === c.id && "bg-menta/40",
                    )}
                  >
                    <td className="px-2 py-2.5 text-tinta-tenue numeros">{c.id}</td>
                    <td className="px-2 py-2.5 whitespace-nowrap text-tinta-suave">{fechaHora(c.creada_en)}</td>
                    <td className="max-w-[200px] truncate px-2 py-2.5 font-medium">{c.nombre_archivo}</td>
                    <td className="px-2 py-2.5 numeros">{numero(c.filas_enviadas)}</td>
                    <td className="px-2 py-2.5 font-semibold text-bosque numeros">{numero(c.filas_nuevas)}</td>
                    <td className="px-2 py-2.5 numeros">{numero(c.filas_duplicadas)}</td>
                    <td className="px-2 py-2.5 numeros">{numero(c.filas_invalidas)}</td>
                    <td className="px-2 py-2.5">
                      <Insignia tono={c.estado === "completada" ? "exito" : "error"}>{c.estado}</Insignia>
                    </td>
                    <td className="max-w-[160px] truncate px-2 py-2.5 text-tinta-suave">{c.usuario_email}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {cargas.datos && <Paginacion pagina={pagina} porPagina={10} total={cargas.datos.total} alCambiar={setPagina} />}
      </Tarjeta>

      {mostrada && (
        <div className="mt-6 space-y-6">
          {elegida && elegida.id !== reciente?.id && <ResultadoDeCarga carga={elegida} />}
          <FilasRechazadas key={mostrada.id} carga={mostrada} />
        </div>
      )}
    </>
  );
}

export default function PaginaDatos() {
  return (
    <SoloAdmin>
      <Contenido />
    </SoloAdmin>
  );
}
