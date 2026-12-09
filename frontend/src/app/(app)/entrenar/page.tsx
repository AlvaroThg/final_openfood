"use client";

// Reentrenamiento con opciones (solo admin). Las opciones (algoritmos, hiperparámetros con sus
// límites, origen de datos) vienen de /entrenamientos/opciones, que las lee del script de
// entrenamiento: la interfaz no inventa valores. El pedido queda en cola y el trabajador lo
// ejecuta; aquí se consulta cada 2 s para mostrar la etapa.
import { AnimatePresence, motion } from "motion/react";
import { CircleCheck, CircleX, FlaskConical, LoaderCircle, Play, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { SoloAdmin } from "@/components/armazon";
import {
  Aviso,
  Boton,
  Encabezado,
  Esqueleto,
  Insignia,
  Tarjeta,
  TituloDeSeccion,
  cx,
} from "@/components/ui";
import { RUTAS, api, mensajeDeError } from "@/lib/api";
import { NOMBRES_ALGORITMO, decimal, fechaHora, numero, segundos } from "@/lib/formato";
import type {
  Entrenamiento,
  NombreAlgoritmo,
  OpcionesDeEntrenamiento,
  OrigenDeDatos,
  ResumenDeDatos,
} from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

const ETAPAS = [
  { clave: "en_cola", titulo: "En cola" },
  { clave: "leyendo_datos", titulo: "Leyendo datos de la base" },
  { clave: "entrenando", titulo: "Entrenando" },
  { clave: "evaluando", titulo: "Evaluando con validación" },
  { clave: "comparando_con_el_activo", titulo: "Comparando con el modelo activo" },
  { clave: "guardando", titulo: "Guardando en la base" },
  { clave: "activando", titulo: "Activando" },
];

function indiceDeEtapa(e: Entrenamiento): number {
  if (e.estado === "en_cola") return 0;
  if (e.estado === "terminado" || e.estado === "fallido") return ETAPAS.length;
  const i = ETAPAS.findIndex((x) => x.clave === e.etapa);
  return i < 0 ? 1 : i;
}

function Progreso({ entrenamiento }: { entrenamiento: Entrenamiento }) {
  const actual = indiceDeEtapa(entrenamiento);
  const terminado = entrenamiento.estado === "terminado";
  const fallido = entrenamiento.estado === "fallido";
  const modelo = entrenamiento.modelo;

  return (
    <Tarjeta className="overflow-hidden">
      <TituloDeSeccion
        titulo={`Entrenamiento #${entrenamiento.id} · ${NOMBRES_ALGORITMO[entrenamiento.algoritmo]}`}
        descripcion={`Pedido ${fechaHora(entrenamiento.creado_en)} · datos: ${entrenamiento.datos === "todos" ? "CSV + predicciones con real" : "solo CSV"}`}
        accion={
          <Insignia tono={terminado ? "exito" : fallido ? "error" : "acento"}>
            {!terminado && !fallido && <LoaderCircle className="size-3 animate-spin" />}
            {entrenamiento.estado.replace("_", " ")}
          </Insignia>
        }
      />
      <ol className="relative space-y-3 pl-1">
        {ETAPAS.map((etapa, i) => {
          const hecha = i < actual;
          const enCurso = i === actual && !terminado && !fallido;
          return (
            <motion.li
              key={etapa.clave}
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.04 }}
              className="flex items-center gap-3 text-sm"
            >
              <span
                className={cx(
                  "grid size-7 shrink-0 place-items-center rounded-full ring-1 transition",
                  hecha && "bg-hoja text-white ring-hoja",
                  enCurso && "bg-mandarina-suave text-[#9a4d05] ring-mandarina",
                  !hecha && !enCurso && "bg-white text-tinta-tenue ring-linea",
                )}
              >
                {hecha ? <CircleCheck className="size-4" /> : enCurso ? <LoaderCircle className="size-4 animate-spin" /> : i + 1}
              </span>
              <span className={cx(hecha ? "text-tinta" : enCurso ? "font-semibold text-tinta" : "text-tinta-tenue")}>
                {etapa.titulo}
              </span>
            </motion.li>
          );
        })}
      </ol>

      <AnimatePresence>
        {terminado && modelo && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className={cx(
              "mt-6 rounded-2xl p-5 ring-1",
              modelo.estado === "rechazado" ? "bg-peligro-suave ring-peligro/20" : "bg-menta ring-hoja/30",
            )}
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                {modelo.estado === "rechazado" ? <CircleX className="size-7 text-peligro" /> : <ShieldCheck className="size-7 text-bosque" />}
                <div>
                  <p className="font-display text-lg font-bold">
                    Modelo {modelo.version}: {modelo.estado === "activo" ? "aprobado y activo" : modelo.estado}
                  </p>
                  <p className="text-sm text-tinta-suave">
                    F1 macro {decimal(modelo.f1_macro)} · {segundos(entrenamiento.segundos)} ·{" "}
                    {{ activado: "ya responde las predicciones", omitida: "no se activó", fallida: "la activación falló; sigue el anterior", no_solicitada: "no se pidió activarlo" }[entrenamiento.activacion]}
                  </p>
                </div>
              </div>
              <Link href={`/modelos/${modelo.id}`} className="text-sm font-semibold text-bosque-claro hover:underline">
                Ver métricas y criterios
              </Link>
            </div>
          </motion.div>
        )}
        {fallido && (
          <Aviso tipo="error" titulo="El entrenamiento falló" className="mt-6">
            {entrenamiento.error ?? "Error sin detalle."} Revisa en Modelos cuál quedó activo antes de
            volver a pedirlo.
          </Aviso>
        )}
      </AnimatePresence>
    </Tarjeta>
  );
}

function Contenido() {
  const opciones = useConsulta<OpcionesDeEntrenamiento>(`${RUTAS.entrenamiento}/entrenamientos/opciones`);
  const resumen = useConsulta<ResumenDeDatos>(`${RUTAS.entrenamiento}/datos/resumen`);
  const historial = useConsulta<Entrenamiento[]>(`${RUTAS.entrenamiento}/entrenamientos`);

  const [algoritmo, setAlgoritmo] = useState<NombreAlgoritmo>("lightgbm");
  const [valores, setValores] = useState<Record<string, number>>({});
  const [datos, setDatos] = useState<OrigenDeDatos>("todos");
  const [activar, setActivar] = useState(true);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [seguido, setSeguido] = useState<Entrenamiento | null>(null);

  const elegido = useMemo(() => opciones.datos?.algoritmos.find((a) => a.nombre === algoritmo), [opciones.datos, algoritmo]);

  // Al cambiar de algoritmo, los hiperparámetros vuelven a sus valores por defecto.
  useEffect(() => {
    if (elegido) setValores(Object.fromEntries(elegido.hiperparametros.map((h) => [h.nombre, h.por_defecto])));
  }, [elegido]);

  // Si hay uno en curso al abrir la página, se sigue ese.
  useEffect(() => {
    if (!seguido && historial.datos) {
      const enCurso = historial.datos.find((e) => e.estado === "en_cola" || e.estado === "entrenando");
      if (enCurso) setSeguido(enCurso);
    }
  }, [historial.datos, seguido]);

  // Consulta cada 2 s mientras el entrenamiento seguido no termine.
  const recargarHistorial = historial.recargar;
  const recargarResumen = resumen.recargar;
  const idSeguido = seguido?.id;
  const sigueCorriendo = seguido?.estado === "en_cola" || seguido?.estado === "entrenando";
  useEffect(() => {
    if (!idSeguido || !sigueCorriendo) return;
    const intervalo = window.setInterval(async () => {
      try {
        const e = await api<Entrenamiento>(`${RUTAS.entrenamiento}/entrenamientos/${idSeguido}`);
        setSeguido(e);
        if (e.estado === "terminado" || e.estado === "fallido") {
          void recargarHistorial();
          void recargarResumen();
        }
      } catch {
        // un fallo puntual de red no corta el seguimiento
      }
    }, 2000);
    return () => window.clearInterval(intervalo);
  }, [idSeguido, sigueCorriendo, recargarHistorial, recargarResumen]);

  async function entrenar() {
    setEnviando(true);
    setError(null);
    try {
      const e = await api<Entrenamiento>(`${RUTAS.entrenamiento}/entrenamientos`, {
        metodo: "POST",
        cuerpo: { algoritmo, hiperparametros: valores, datos, activar_si_aprueba: activar },
      });
      setSeguido(e);
      void historial.recargar();
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  const enCurso = seguido && (seguido.estado === "en_cola" || seguido.estado === "entrenando");
  const filasPorOrigen = {
    todos: resumen.datos?.filas_para_entrenar,
    solo_csv: resumen.datos?.productos_csv,
  };
  const politica = opciones.datos?.politica_calidad;

  return (
    <>
      <Encabezado
        etiqueta="Entrenamiento"
        titulo="Entrenar un modelo nuevo"
        descripcion="Elige el algoritmo, ajusta sus hiperparámetros y de dónde salen los datos. El modelo nuevo solo reemplaza al activo si aprueba la política de calidad."
      />

      {!opciones.datos ? (
        opciones.error ? <Aviso tipo="error">{mensajeDeError(opciones.error)}</Aviso> : <Esqueleto className="h-96" />
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-5">
          <div className="space-y-6 lg:col-span-3">
            <Tarjeta>
              <TituloDeSeccion titulo="1. Algoritmo" />
              <div className="grid gap-3 sm:grid-cols-3" role="radiogroup">
                {opciones.datos.algoritmos.map((a) => (
                  <button
                    key={a.nombre}
                    role="radio"
                    aria-checked={algoritmo === a.nombre}
                    onClick={() => setAlgoritmo(a.nombre)}
                    className={cx(
                      "relative rounded-2xl p-4 text-left ring-1 transition",
                      algoritmo === a.nombre ? "bg-menta/60 ring-2 ring-hoja" : "bg-white ring-linea hover:ring-tinta-tenue",
                    )}
                  >
                    <p className="font-display font-bold">{a.titulo}</p>
                    <p className="mt-1 text-xs text-tinta-suave">{a.descripcion}</p>
                    {algoritmo === a.nombre && (
                      <motion.span layoutId="algoritmo-elegido" className="absolute top-3 right-3 text-hoja">
                        <CircleCheck className="size-5" />
                      </motion.span>
                    )}
                  </button>
                ))}
              </div>
            </Tarjeta>

            <Tarjeta retraso={0.05}>
              <TituloDeSeccion titulo="2. Hiperparámetros" descripcion="Cada uno con el rango que acepta el backend." />
              <div className="space-y-5">
                {elegido?.hiperparametros.map((h) => (
                  <div key={h.nombre}>
                    <div className="flex items-baseline justify-between gap-3 text-sm">
                      <label htmlFor={h.nombre} className="font-medium">
                        {h.descripcion} <code className="text-xs text-tinta-tenue">{h.nombre_libreria}</code>
                      </label>
                      <input
                        type="number"
                        aria-label={`${h.descripcion} (valor)`}
                        min={h.minimo}
                        max={h.maximo}
                        step={h.entero ? 1 : 0.01}
                        value={valores[h.nombre] ?? h.por_defecto}
                        onChange={(e) => setValores((v) => ({ ...v, [h.nombre]: Number(e.target.value) }))}
                        className="w-24 rounded-lg bg-crema px-2 py-1 text-right text-sm font-semibold ring-1 ring-linea numeros focus:ring-2 focus:ring-hoja focus:outline-none"
                      />
                    </div>
                    <input
                      id={h.nombre}
                      type="range"
                      min={h.minimo}
                      max={h.maximo}
                      step={h.entero ? 1 : 0.01}
                      value={valores[h.nombre] ?? h.por_defecto}
                      onChange={(e) => setValores((v) => ({ ...v, [h.nombre]: Number(e.target.value) }))}
                      className="mt-2 w-full accent-bosque"
                    />
                    <div className="flex justify-between text-xs text-tinta-tenue numeros">
                      <span>{h.minimo}</span>
                      <span>por defecto {h.por_defecto}</span>
                      <span>{h.maximo}</span>
                    </div>
                  </div>
                ))}
                {elegido && Object.keys(elegido.fijos).length > 0 && (
                  <p className="text-xs text-tinta-tenue">
                    Fijos: {Object.entries(elegido.fijos).map(([k, v]) => `${k}=${v}`).join(" · ")}
                  </p>
                )}
              </div>
            </Tarjeta>

            <Tarjeta retraso={0.1}>
              <TituloDeSeccion titulo="3. Datos y activación" />
              <div className="grid gap-3 sm:grid-cols-2" role="radiogroup">
                {opciones.datos.datos.map((d) => (
                  <button
                    key={d.valor}
                    role="radio"
                    aria-checked={datos === d.valor}
                    onClick={() => setDatos(d.valor)}
                    className={cx(
                      "rounded-2xl p-4 text-left ring-1 transition",
                      datos === d.valor ? "bg-menta/60 ring-2 ring-hoja" : "bg-white ring-linea hover:ring-tinta-tenue",
                    )}
                  >
                    <p className="font-semibold">{d.valor === "todos" ? "Todo lo disponible" : "Solo los CSV"}</p>
                    <p className="mt-1 text-xs text-tinta-suave">{d.descripcion}</p>
                    <p className="mt-2 font-display text-lg font-bold numeros">{numero(filasPorOrigen[d.valor])} filas</p>
                  </button>
                ))}
              </div>
              <label className="mt-4 flex cursor-pointer items-center gap-3 rounded-xl bg-crema p-3 text-sm">
                <input type="checkbox" checked={activar} onChange={(e) => setActivar(e.target.checked)} className="size-4 accent-bosque" />
                <span>
                  <span className="font-semibold">Activar si aprueba</span>
                  <span className="block text-xs text-tinta-suave">Si cumple la política de calidad, pasa a responder las predicciones.</span>
                </span>
              </label>
              {error && <Aviso tipo="error" className="mt-4">{error}</Aviso>}
              <Boton onClick={entrenar} cargando={enviando} disabled={Boolean(enCurso)} icono={<Play className="size-4" />} className="mt-5 w-full py-3">
                {enCurso ? "Hay un entrenamiento en curso" : "Entrenar"}
              </Boton>
              <p className="mt-2 text-center text-xs text-tinta-tenue">Mínimo {numero(opciones.datos.minimo_filas)} filas con Nutri-Score real.</p>
            </Tarjeta>
          </div>

          <div className="space-y-6 lg:sticky lg:top-8 lg:col-span-2">
            {seguido ? (
              <Progreso entrenamiento={seguido} />
            ) : (
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                className="grano rounded-2xl bg-bosque p-6 text-crema shadow-suave"
              >
                <FlaskConical className="size-8 text-menta" />
                <p className="mt-4 font-display text-xl font-bold">El progreso aparece aquí</p>
                <p className="mt-2 text-sm text-menta/75">
                  El entrenamiento corre en un trabajador aparte: puedes cerrar esta página y volver.
                </p>
              </motion.div>
            )}
            {politica && (
              <Tarjeta retraso={0.1}>
                <TituloDeSeccion titulo={`Política de calidad ${politica.version}`} descripcion="Se aprueba solo si cumple todo, nunca por una sola métrica." />
                <ul className="space-y-2 text-sm">
                  <li className="flex justify-between"><span className="text-tinta-suave">F1 macro mínimo</span><b className="numeros">{decimal(Number(politica.f1_macro_minimo), 2)}</b></li>
                  <li className="flex justify-between"><span className="text-tinta-suave">Precisión mínima por clase</span><b className="numeros">{decimal(Number(politica.precision_minima_por_clase), 2)}</b></li>
                  <li className="flex justify-between"><span className="text-tinta-suave">Recall mínimo por clase</span><b className="numeros">{decimal(Number(politica.recall_minimo_por_clase), 2)}</b></li>
                  <li className="flex justify-between"><span className="text-tinta-suave">Caída máxima vs. activo</span><b className="numeros">{decimal(Number(politica.caida_maxima_f1), 2)}</b></li>
                  <li className="flex justify-between"><span className="text-tinta-suave">Tamaño máximo</span><b className="numeros">{Number(politica.tamano_maximo_bytes) / 1024 / 1024} MB</b></li>
                </ul>
              </Tarjeta>
            )}
          </div>
        </div>
      )}

      <Tarjeta className="mt-6">
        <TituloDeSeccion titulo="Historial de entrenamientos" />
        {!historial.datos ? (
          <Esqueleto className="h-32" />
        ) : historial.datos.length === 0 ? (
          <p className="text-sm text-tinta-suave">Todavía no hay entrenamientos.</p>
        ) : (
          <div className="-mx-2 overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="text-xs tracking-wide text-tinta-tenue uppercase">
                <tr className="border-b border-linea">
                  {["#", "Fecha", "Algoritmo", "Datos", "Estado", "Modelo", "F1 macro", "Duración", "Activación"].map((h) => (
                    <th key={h} className="px-2 py-2 font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {historial.datos.map((e) => (
                  <tr key={e.id} onClick={() => setSeguido(e)} className="cursor-pointer border-b border-linea/60 last:border-0 hover:bg-crema/70">
                    <td className="px-2 py-2.5 text-tinta-tenue numeros">{e.id}</td>
                    <td className="px-2 py-2.5 whitespace-nowrap text-tinta-suave">{fechaHora(e.creado_en)}</td>
                    <td className="px-2 py-2.5 font-medium">{NOMBRES_ALGORITMO[e.algoritmo]}</td>
                    <td className="px-2 py-2.5 text-tinta-suave">{e.datos === "todos" ? "CSV + reales" : "Solo CSV"}</td>
                    <td className="px-2 py-2.5"><Insignia tono={e.estado === "terminado" ? "exito" : e.estado === "fallido" ? "error" : "acento"}>{e.estado.replace("_", " ")}</Insignia></td>
                    <td className="px-2 py-2.5">
                      {e.modelo ? (
                        <Link href={`/modelos/${e.modelo.id}`} onClick={(ev) => ev.stopPropagation()} className="font-semibold text-bosque-claro hover:underline">
                          {e.modelo.version} · {e.modelo.estado}
                        </Link>
                      ) : "—"}
                    </td>
                    <td className="px-2 py-2.5 numeros">{decimal(e.modelo?.f1_macro)}</td>
                    <td className="px-2 py-2.5 numeros">{segundos(e.segundos)}</td>
                    <td className="px-2 py-2.5 text-tinta-suave">{e.activacion.replace("_", " ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Tarjeta>
    </>
  );
}

export default function PaginaEntrenar() {
  return (
    <SoloAdmin>
      <Contenido />
    </SoloAdmin>
  );
}
