"use client";

// Predecir el Nutri-Score de un producto. El formulario se arma con /modelo/esquema (los mismos
// nutrientes y límites que valida el backend), así la interfaz y la API no se desincronizan.
// El formulario no valida por su cuenta (noValidate): quien decide es el backend, que responde
// 422 con un mensaje en español por campo, y ese mensaje se muestra bajo cada casilla.
import { AnimatePresence, motion } from "motion/react";
import { BrainCircuit, ChevronDown, CircleCheck, CircleX, Clock, Cpu, Sparkles } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import type { FormEvent } from "react";

import {
  BarrasDeProbabilidad,
  ChipGrado,
  EscalaDeGrados,
  SIGNIFICADO_GRADO,
} from "@/components/grados";
import {
  Aviso,
  Boton,
  Campo,
  Cargando,
  Encabezado,
  Insignia,
  Selector,
  Tarjeta,
  cx,
} from "@/components/ui";
import { ErrorApi, RUTAS, api, mensajeDeError } from "@/lib/api";
import { NOMBRES_ALGORITMO, porcentaje } from "@/lib/formato";
import { GRADOS } from "@/lib/tipos";
import type { EsquemaDeEntrada, Grado, Prediccion, SaludIa } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

type Valores = Record<string, string>;

/** Productos de ejemplo (valores típicos por 100 g) para probar sin escribir todo. */
const EJEMPLOS: Array<{ nombre: string; valores: Valores }> = [
  {
    nombre: "Yogur natural",
    valores: { energia_kj: "255", grasas_g: "3.2", grasas_saturadas_g: "2.1", carbohidratos_g: "4.7", azucares_g: "4.7", fibra_g: "0", proteinas_g: "3.5", sal_g: "0.12", grupo_alimento: "lacteos", subgrupo_alimento: "leche y yogur" },
  },
  {
    nombre: "Galletas de chocolate",
    valores: { energia_kj: "2050", grasas_g: "22", grasas_saturadas_g: "11", carbohidratos_g: "65", azucares_g: "32", fibra_g: "3", proteinas_g: "6", sal_g: "0.7", grupo_alimento: "snacks dulces", subgrupo_alimento: "galletas y pasteles" },
  },
  {
    nombre: "Gaseosa azucarada",
    valores: { energia_kj: "180", grasas_g: "0", grasas_saturadas_g: "0", carbohidratos_g: "10.6", azucares_g: "10.6", proteinas_g: "0", sal_g: "0.01", grupo_alimento: "bebidas", subgrupo_alimento: "bebidas azucaradas" },
  },
  {
    nombre: "Lentejas cocidas",
    valores: { energia_kj: "490", grasas_g: "0.4", grasas_saturadas_g: "0.1", carbohidratos_g: "16", azucares_g: "1.8", fibra_g: "7.9", proteinas_g: "9", sal_g: "0.3", frutas_verduras_pct: "100", grupo_alimento: "cereales y papas", subgrupo_alimento: "legumbres" },
  },
  {
    nombre: "Manzana",
    valores: { energia_kj: "218", grasas_g: "0.2", grasas_saturadas_g: "0", carbohidratos_g: "14", azucares_g: "10.4", fibra_g: "2.4", proteinas_g: "0.3", sal_g: "0", frutas_verduras_pct: "100", grupo_alimento: "frutas y verduras", subgrupo_alimento: "frutas" },
  },
];

function armarCuerpo(valores: Valores, esquema: EsquemaDeEntrada): Record<string, unknown> {
  const cuerpo: Record<string, unknown> = {};
  for (const n of esquema.nutrientes) {
    const v = valores[n.columna]?.trim().replace(",", ".");
    if (v) cuerpo[n.columna] = Number(v);
  }
  for (const campo of ["codigo", "nombre", "grupo_alimento", "subgrupo_alimento", "nutriscore_real"]) {
    const v = valores[campo]?.trim();
    if (v) cuerpo[campo] = v;
  }
  return cuerpo;
}

function ResultadoReal({ prediccion, alGuardar }: { prediccion: Prediccion; alGuardar: (p: Prediccion) => void }) {
  const [guardando, setGuardando] = useState<Grado | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function guardar(grado: Grado) {
    setGuardando(grado);
    setError(null);
    try {
      alGuardar(
        await api<Prediccion>(`${RUTAS.ia}/predicciones/${prediccion.id}/resultado-real`, {
          metodo: "PUT",
          cuerpo: { nutriscore_real: grado },
        }),
      );
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setGuardando(null);
    }
  }

  if (prediccion.nutriscore_real) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className={cx(
          "flex items-center gap-3 rounded-2xl p-4 ring-1",
          prediccion.acierto ? "bg-menta ring-hoja/30" : "bg-peligro-suave ring-peligro/20",
        )}
      >
        {prediccion.acierto ? <CircleCheck className="size-6 text-bosque" /> : <CircleX className="size-6 text-peligro" />}
        <div className="text-sm">
          <p className="font-semibold">
            {prediccion.acierto ? "¡El modelo acertó!" : "El modelo se equivocó"} · real{" "}
            <ChipGrado grado={prediccion.nutriscore_real} tamano="sm" className="align-middle" />
          </p>
          <p className="text-tinta-suave">Guardado. Esta fila entra en los entrenamientos que usan predicciones (la opción por defecto).</p>
        </div>
      </motion.div>
    );
  }

  return (
    <div className="rounded-2xl bg-crema p-4">
      <p className="text-sm font-semibold">¿Conoces el Nutri-Score real de este producto?</p>
      <p className="mt-0.5 text-xs text-tinta-suave">Elegirlo guarda el resultado real junto a la predicción.</p>
      <div className="mt-3 flex gap-2">
        {GRADOS.map((g) => (
          <button
            key={g}
            onClick={() => guardar(g)}
            disabled={guardando !== null}
            className="rounded-xl transition hover:-translate-y-0.5 hover:shadow-elevada disabled:opacity-50"
            aria-label={`El real es ${g}`}
          >
            <ChipGrado grado={g} tamano="md" className={cx(guardando === g && "animate-pulse")} />
          </button>
        ))}
      </div>
      {error && <p className="mt-2 text-xs font-medium text-peligro">{error}</p>}
    </div>
  );
}

function TarjetaDeResultado({ prediccion, alCambiar }: { prediccion: Prediccion; alCambiar: (p: Prediccion) => void }) {
  return (
    <motion.div
      key={prediccion.id}
      initial={{ opacity: 0, y: 20, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -10 }}
      transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
      className="rounded-3xl bg-white p-6 shadow-elevada ring-1 ring-linea/70"
    >
      <div className="flex items-center justify-between text-xs text-tinta-tenue">
        <span>Predicción #{prediccion.id}</span>
        <span className="inline-flex items-center gap-1">
          <Clock className="size-3" /> {prediccion.tiempo_inferencia_ms?.toLocaleString("es-ES", { maximumFractionDigits: 1 })} ms
        </span>
      </div>
      <div className="mt-4 flex items-center gap-5">
        <motion.div
          initial={{ rotateY: 90, scale: 0.6 }}
          animate={{ rotateY: 0, scale: 1 }}
          transition={{ type: "spring", stiffness: 180, damping: 14, delay: 0.1 }}
        >
          <ChipGrado grado={prediccion.nutriscore_ia} tamano="xl" />
        </motion.div>
        <div className="min-w-0">
          <p className="text-sm text-tinta-suave">{prediccion.nombre ?? "Producto sin nombre"}</p>
          <p className="font-display text-xl leading-snug font-bold">{SIGNIFICADO_GRADO[prediccion.nutriscore_ia]}</p>
          <p className="mt-1 text-sm text-tinta-suave">
            Confianza <span className="font-semibold text-tinta">{porcentaje(prediccion.confianza)}</span>
          </p>
        </div>
      </div>
      <div className="mt-5">
        <EscalaDeGrados elegido={prediccion.nutriscore_ia} />
      </div>
      <div className="mt-6">
        <p className="mb-2 text-sm font-semibold">Probabilidad de cada grado</p>
        <BarrasDeProbabilidad probabilidades={prediccion.probabilidades} />
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <Insignia tono="info">
          <Cpu className="size-3" /> Modelo {prediccion.modelo.version}
        </Insignia>
        <Insignia>{NOMBRES_ALGORITMO[prediccion.modelo.algoritmo] ?? prediccion.modelo.algoritmo}</Insignia>
      </div>
      <div className="mt-5">
        <ResultadoReal prediccion={prediccion} alGuardar={alCambiar} />
      </div>
    </motion.div>
  );
}

export default function PaginaPredecir() {
  const esquema = useConsulta<EsquemaDeEntrada>(`${RUTAS.ia}/modelo/esquema`, { conToken: false });
  const salud = useConsulta<SaludIa>(`${RUTAS.ia}/health`, { conToken: false });
  const [valores, setValores] = useState<Valores>({});
  const [masDatos, setMasDatos] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [porCampo, setPorCampo] = useState<Record<string, string>>({});
  const [motivos, setMotivos] = useState<string[]>([]);
  const [prediccion, setPrediccion] = useState<Prediccion | null>(null);

  const obligatorios = useMemo(() => esquema.datos?.nutrientes.filter((n) => n.obligatorio) ?? [], [esquema.datos]);
  const opcionales = useMemo(() => esquema.datos?.nutrientes.filter((n) => !n.obligatorio) ?? [], [esquema.datos]);
  const subgrupos = esquema.datos?.grupos_alimento[valores.grupo_alimento ?? ""] ?? [];

  const poner = (campo: string, valor: string) => {
    setValores((v) => ({ ...v, [campo]: valor, ...(campo === "grupo_alimento" ? { subgrupo_alimento: "" } : {}) }));
    setPorCampo((p) => ({ ...p, [campo]: "" }));
  };

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (!esquema.datos) return;
    setEnviando(true);
    setError(null);
    setPorCampo({});
    setMotivos([]);
    try {
      setPrediccion(
        await api<Prediccion>(`${RUTAS.ia}/predicciones`, { metodo: "POST", cuerpo: armarCuerpo(valores, esquema.datos) }),
      );
    } catch (e) {
      setError(mensajeDeError(e));
      if (e instanceof ErrorApi) {
        const errores = e.erroresPorCampo();
        setPorCampo(errores);
        setMotivos(e.erroresSinCampo());
        if (opcionales.some((n) => errores[n.columna])) setMasDatos(true);
      }
    } finally {
      setEnviando(false);
    }
  }

  const campoNutriente = (n: EsquemaDeEntrada["nutrientes"][number]) => (
    <Campo
      key={n.columna}
      etiqueta={n.etiqueta}
      ayuda={`${n.unidad} · ${n.minimo}–${n.maximo}`}
      name={n.columna}
      type="number"
      inputMode="decimal"
      step="any"
      min={n.minimo}
      max={n.maximo}
      required={n.obligatorio}
      value={valores[n.columna] ?? ""}
      onChange={(e) => poner(n.columna, e.target.value)}
      error={porCampo[n.columna] || undefined}
    />
  );

  return (
    <>
      <Encabezado
        etiqueta="Predicción"
        titulo="¿Qué Nutri-Score tiene?"
        descripcion="Escribe los nutrientes por cada 100 g. Solo cinco son obligatorios; con más datos la predicción mejora."
      />

      {salud.datos?.estado === "sin_modelo" && (
        <Aviso tipo="aviso" titulo="Todavía no hay un modelo activo" className="mb-6">
          Primero hay que subir el CSV inicial y entrenar. <Link href="/panel" className="font-semibold underline">Ver los pasos</Link>
        </Aviso>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-5">
        <Tarjeta className="lg:col-span-3">
          {!esquema.datos ? (
            esquema.error ? <Aviso tipo="error">{mensajeDeError(esquema.error)}</Aviso> : <Cargando texto="Cargando el formulario…" />
          ) : (
            <form onSubmit={enviar} noValidate>
              <div className="mb-6 flex flex-wrap items-center gap-2">
                <span className="mr-1 inline-flex items-center gap-1 text-xs font-semibold text-tinta-suave">
                  <Sparkles className="size-3.5" /> Probar con:
                </span>
                {EJEMPLOS.map((ej) => (
                  <button
                    type="button"
                    key={ej.nombre}
                    onClick={() => {
                      setValores({ nombre: ej.nombre, ...ej.valores });
                      setPorCampo({});
                      setError(null);
                    }}
                    className="rounded-full bg-crema px-3 py-1 text-xs font-semibold text-tinta-suave ring-1 ring-linea transition hover:bg-menta hover:text-bosque hover:ring-hoja/30"
                  >
                    {ej.nombre}
                  </button>
                ))}
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Campo etiqueta="Nombre del producto" ayuda="opcional" name="nombre" maxLength={200} value={valores.nombre ?? ""} onChange={(e) => poner("nombre", e.target.value)} error={porCampo.nombre || undefined} />
                <Campo etiqueta="Código de barras" ayuda="opcional, solo dígitos" name="codigo" inputMode="numeric" pattern="\d{1,32}" value={valores.codigo ?? ""} onChange={(e) => poner("codigo", e.target.value)} error={porCampo.codigo || undefined} />
              </div>

              <p className="mt-6 mb-3 text-sm font-semibold">Obligatorios</p>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{obligatorios.map(campoNutriente)}</div>

              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                <Selector etiqueta="Grupo de alimento (opcional)" name="grupo_alimento" value={valores.grupo_alimento ?? ""} onChange={(e) => poner("grupo_alimento", e.target.value)}>
                  <option value="">Sin indicar</option>
                  {Object.keys(esquema.datos.grupos_alimento).map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </Selector>
                <Selector etiqueta="Subgrupo (opcional)" name="subgrupo_alimento" value={valores.subgrupo_alimento ?? ""} onChange={(e) => poner("subgrupo_alimento", e.target.value)} disabled={subgrupos.length === 0}>
                  <option value="">Sin indicar</option>
                  {subgrupos.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </Selector>
              </div>

              <button
                type="button"
                onClick={() => setMasDatos((m) => !m)}
                className="mt-6 flex w-full items-center justify-between rounded-xl bg-crema px-4 py-3 text-sm font-semibold transition hover:bg-crema-oscura"
                aria-expanded={masDatos}
              >
                Más nutrientes ({opcionales.length}, opcionales)
                <ChevronDown className={cx("size-4 transition-transform", masDatos && "rotate-180")} />
              </button>
              <AnimatePresence initial={false}>
                {masDatos && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    className="overflow-hidden"
                  >
                    <div className="grid gap-4 pt-4 sm:grid-cols-2 lg:grid-cols-3">{opcionales.map(campoNutriente)}</div>
                  </motion.div>
                )}
              </AnimatePresence>

              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                <Selector etiqueta="Nutri-Score real (si ya lo conoces)" name="nutriscore_real" value={valores.nutriscore_real ?? ""} onChange={(e) => poner("nutriscore_real", e.target.value)}>
                  <option value="">No lo sé</option>
                  {GRADOS.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </Selector>
              </div>

              {error && (
                <Aviso tipo="error" className="mt-6" titulo={error}>
                  {motivos.length > 0 && (
                    <ul className="list-disc pl-5">
                      {motivos.map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  )}
                  {Object.values(porCampo).some(Boolean) && "Revisa los campos marcados en rojo."}
                </Aviso>
              )}

              <div className="mt-6 flex flex-wrap gap-3">
                <Boton type="submit" cargando={enviando} icono={!enviando && <BrainCircuit className="size-4" />} className="px-6 py-3">
                  Predecir Nutri-Score
                </Boton>
                <Boton
                  type="button"
                  variante="fantasma"
                  disabled={enviando}
                  onClick={() => {
                    setValores({});
                    setPorCampo({});
                    setMotivos([]);
                    setError(null);
                    setPrediccion(null);
                  }}
                >
                  Limpiar
                </Boton>
              </div>
            </form>
          )}
        </Tarjeta>

        <div className="lg:sticky lg:top-8 lg:col-span-2">
          <AnimatePresence mode="wait">
            {prediccion ? (
              <TarjetaDeResultado key={prediccion.id} prediccion={prediccion} alCambiar={(p) => setPrediccion((actual) => (actual?.id === p.id ? p : actual))} />
            ) : (
              <motion.div
                key="vacio"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="grano flex flex-col items-center rounded-3xl bg-bosque p-8 text-center text-crema"
              >
                <div className="flex gap-2">
                  {GRADOS.map((g, i) => (
                    <span key={g} className="animate-flotar" style={{ animationDelay: `${i * 0.3}s` }}>
                      <ChipGrado grado={g} tamano="md" />
                    </span>
                  ))}
                </div>
                <p className="mt-6 font-display text-xl font-bold">El resultado aparece aquí</p>
                <p className="mt-2 text-sm text-menta/75">
                  Verás el grado, qué tan seguro está el modelo y la probabilidad de cada letra.
                </p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
