"use client";

import {
  Activity,
  ArrowRight,
  BrainCircuit,
  CircleCheck,
  Database,
  ExternalLink,
  FlaskConical,
  Target,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { DistribucionDeGrados } from "@/components/grados";
import {
  Aviso,
  BotonEnlace,
  Contador,
  Dato,
  Encabezado,
  Esqueleto,
  Insignia,
  Tarjeta,
  TituloDeSeccion,
  cx,
} from "@/components/ui";
import { RUTAS, api, mensajeDeError } from "@/lib/api";
import { NOMBRES_ALGORITMO, decimal, fechaHora, numero, porcentaje } from "@/lib/formato";
import { useSesion } from "@/lib/sesion";
import type { Entrenamiento, ResumenDeDatos, ResumenDePredicciones, SaludIa } from "@/lib/tipos";
import { useConsulta } from "@/lib/useConsulta";

const SERVICIOS = [
  { nombre: "Autenticación", ruta: RUTAS.autenticacion, servicio: "auth_service" },
  { nombre: "Predicciones (IA)", ruta: RUTAS.ia, servicio: "ia_backend" },
  { nombre: "Datos y entrenamiento", ruta: RUTAS.entrenamiento, servicio: "retrain_service" },
];

type EstadoServicio = "revisando" | "ok" | "sin_modelo" | "caido";

function EstadoDelSistema() {
  const [estados, setEstados] = useState<Record<string, EstadoServicio>>({});

  useEffect(() => {
    let vigente = true;
    const revisar = () =>
      SERVICIOS.forEach(async ({ ruta }) => {
        let estado: EstadoServicio = "caido";
        try {
          const salud = await api<{ estado: string }>(`${ruta}/health`, { conToken: false });
          estado = salud.estado === "sin_modelo" ? "sin_modelo" : "ok";
        } catch {
          estado = "caido";
        }
        if (vigente) setEstados((e) => ({ ...e, [ruta]: estado }));
      });
    revisar();
    const intervalo = window.setInterval(revisar, 15000);
    return () => {
      vigente = false;
      window.clearInterval(intervalo);
    };
  }, []);

  return (
    <Tarjeta retraso={0.15}>
      <TituloDeSeccion
        titulo="Estado del sistema"
        descripcion="Cada servicio responde /health. Se revisa cada 15 segundos."
      />
      <ul className="divide-y divide-linea">
        {SERVICIOS.map(({ nombre, ruta, servicio }) => {
          const estado = estados[ruta] ?? "revisando";
          return (
            <li key={ruta} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="flex items-center gap-3">
                <span className="relative flex size-2.5">
                  {estado === "ok" && (
                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-hoja opacity-60" />
                  )}
                  <span
                    className={cx(
                      "relative inline-flex size-2.5 rounded-full",
                      estado === "ok" && "bg-hoja",
                      estado === "sin_modelo" && "bg-mandarina",
                      estado === "caido" && "bg-peligro",
                      estado === "revisando" && "bg-tinta-tenue",
                    )}
                  />
                </span>
                <div>
                  <p className="text-sm font-semibold">{nombre}</p>
                  <p className="text-xs text-tinta-tenue">{servicio}</p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Insignia
                  tono={estado === "ok" ? "exito" : estado === "caido" ? "error" : estado === "sin_modelo" ? "acento" : "neutro"}
                >
                  {{ ok: "Funcionando", sin_modelo: "Sin modelo todavía", caido: "Sin respuesta", revisando: "Revisando…" }[estado]}
                </Insignia>
                <a
                  href={`${ruta}/docs`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-bosque-claro hover:bg-menta"
                >
                  Swagger <ExternalLink className="size-3" />
                </a>
              </div>
            </li>
          );
        })}
      </ul>
    </Tarjeta>
  );
}

function PrimerosPasos({ datos, salud }: { datos: ResumenDeDatos | null; salud: SaludIa | null }) {
  const hayDatos = (datos?.productos_csv ?? 0) > 0;
  const hayModelo = Boolean(salud?.modelo_activo);
  const pasos = [
    {
      titulo: "Sube la primera parte",
      texto: "datos/01_parte_60.csv: el 60 % del dataset, 151.610 productos con su Nutri-Score real.",
      listo: hayDatos,
      href: "/datos",
      icono: <Upload className="size-5" />,
    },
    {
      titulo: "Entrena el primer modelo",
      texto: "LightGBM con los valores por defecto tarda menos de un minuto.",
      listo: hayModelo,
      href: "/entrenar",
      icono: <FlaskConical className="size-5" />,
    },
    {
      titulo: "Predice un producto",
      texto: "Escribe sus nutrientes y guarda el resultado real si lo conoces.",
      listo: false,
      href: "/predecir",
      icono: <BrainCircuit className="size-5" />,
    },
  ];
  const siguiente = pasos.findIndex((p) => !p.listo);
  return (
    <Tarjeta className="mb-6 bg-gradient-to-br from-white to-menta/40">
      <TituloDeSeccion
        titulo="La base de datos empieza vacía"
        descripcion="Así lo pide el proyecto: el primer modelo se entrena con un CSV subido desde aquí."
      />
      <ol className="grid gap-3 md:grid-cols-3">
        {pasos.map((p, i) => (
          <li key={p.titulo}>
            <Link
              href={p.href}
              className={cx(
                "group block h-full rounded-2xl p-4 ring-1 transition",
                p.listo ? "bg-menta/70 ring-hoja/30" : i === siguiente ? "bg-white shadow-suave ring-hoja hover:-translate-y-0.5" : "bg-white/60 ring-linea",
              )}
            >
              <div className="flex items-center justify-between">
                <span className={cx("grid size-9 place-items-center rounded-xl", p.listo ? "bg-hoja text-white" : "bg-crema-oscura text-bosque")}>
                  {p.listo ? <CircleCheck className="size-5" /> : p.icono}
                </span>
                <span className="font-display text-sm font-bold text-tinta-tenue">Paso {i + 1}</span>
              </div>
              <p className="mt-3 font-semibold">{p.titulo}</p>
              <p className="mt-1 text-sm text-tinta-suave">{p.texto}</p>
              {i === siguiente && (
                <span className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-bosque-claro">
                  Ir ahora <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
                </span>
              )}
            </Link>
          </li>
        ))}
      </ol>
    </Tarjeta>
  );
}

export default function PaginaPanel() {
  const { usuario, esAdmin } = useSesion();
  const salud = useConsulta<SaludIa>(`${RUTAS.ia}/health`, { conToken: false });
  const resumen = useConsulta<ResumenDePredicciones>(`${RUTAS.ia}/predicciones/resumen`);
  const datos = useConsulta<ResumenDeDatos>(esAdmin ? `${RUTAS.entrenamiento}/datos/resumen` : null);
  const entrenamientos = useConsulta<Entrenamiento[]>(esAdmin ? `${RUTAS.entrenamiento}/entrenamientos` : null);

  const modelo = salud.datos?.modelo_activo ?? null;
  const sinModelo = salud.datos?.estado === "sin_modelo";

  return (
    <>
      <Encabezado
        etiqueta={esAdmin ? "Panel del administrador" : "Tu panel"}
        titulo={`Hola, ${usuario?.nombre.split(" ")[0] ?? ""}`}
        descripcion="Un vistazo al modelo que responde, a tus predicciones y al estado de cada servicio."
        accion={
          <BotonEnlace href="/predecir" icono={<ArrowRight className="size-4" />}>
            Nueva predicción
          </BotonEnlace>
        }
      />

      {esAdmin && (sinModelo || datos.datos?.productos_csv === 0) && (
        <PrimerosPasos datos={datos.datos} salud={salud.datos} />
      )}
      {!esAdmin && sinModelo && (
        <Aviso tipo="aviso" titulo="Todavía no hay un modelo entrenado" className="mb-6">
          El administrador tiene que subir el CSV inicial y entrenar. Cuando lo haga, podrás predecir.
        </Aviso>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Dato
          etiqueta="Modelo activo"
          icono={<BrainCircuit className="size-4" />}
          tono={modelo ? "exito" : "aviso"}
          valor={salud.cargando && !salud.datos ? <Esqueleto className="h-7 w-20" /> : (modelo?.version ?? "Ninguno")}
          detalle={modelo ? `${NOMBRES_ALGORITMO[modelo.algoritmo] ?? modelo.algoritmo} · desde ${fechaHora(modelo.cargado_en)}` : "Falta entrenar"}
        />
        <Dato
          etiqueta="F1 macro del modelo"
          icono={<Target className="size-4" />}
          valor={modelo?.f1_macro ? decimal(modelo.f1_macro, 3) : "—"}
          detalle="En validación; 1 sería perfecto"
        />
        <Dato
          etiqueta={esAdmin ? "Predicciones (tuyas)" : "Tus predicciones"}
          icono={<Activity className="size-4" />}
          valor={resumen.datos ? <Contador valor={resumen.datos.total} /> : <Esqueleto className="h-7 w-14" />}
          detalle={resumen.datos ? `${numero(resumen.datos.con_resultado_real)} con resultado real` : undefined}
        />
        <Dato
          etiqueta="Aciertos contra el real"
          icono={<CircleCheck className="size-4" />}
          tono="exito"
          valor={resumen.datos ? porcentaje(resumen.datos.exactitud_real) : <Esqueleto className="h-7 w-14" />}
          detalle={resumen.datos ? `${numero(resumen.datos.aciertos)} de ${numero(resumen.datos.con_resultado_real)}` : undefined}
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        {esAdmin ? (
          <Tarjeta className="lg:col-span-3" retraso={0.05}>
            <TituloDeSeccion
              titulo="Datos para entrenar"
              descripcion="Filas de los CSV cargados más predicciones con resultado real, por grado."
              accion={
                <Link href="/datos" className="text-sm font-semibold text-bosque-claro hover:underline">
                  Ver datos
                </Link>
              }
            />
            {datos.datos ? (
              <>
                <div className="mb-5 grid grid-cols-3 gap-3 text-center">
                  {[
                    ["Desde CSV", datos.datos.productos_csv],
                    ["Predicciones con real", datos.datos.predicciones_con_real],
                    ["Total para entrenar", datos.datos.filas_para_entrenar],
                  ].map(([etiqueta, valor]) => (
                    <div key={etiqueta as string} className="rounded-xl bg-crema p-3">
                      <p className="font-display text-xl font-bold">
                        <Contador valor={valor as number} />
                      </p>
                      <p className="text-xs text-tinta-suave">{etiqueta}</p>
                    </div>
                  ))}
                </div>
                <DistribucionDeGrados conteos={datos.datos.por_grado} />
              </>
            ) : (
              <Esqueleto className="h-60" />
            )}
          </Tarjeta>
        ) : (
          <Tarjeta className="lg:col-span-3" retraso={0.05}>
            <TituloDeSeccion titulo="Tus predicciones por grado" descripcion="Lo que respondió el modelo para tus productos." />
            {resumen.error ? (
              <Aviso tipo="error">{mensajeDeError(resumen.error)}</Aviso>
            ) : resumen.datos && resumen.datos.total > 0 ? (
              <DistribucionDeGrados conteos={resumen.datos.por_grado_ia} />
            ) : (
              <p className="py-10 text-center text-sm text-tinta-suave">
                Aún no tienes predicciones. <Link href="/predecir" className="font-semibold text-bosque-claro">Haz la primera</Link>.
              </p>
            )}
          </Tarjeta>
        )}

        <div className="space-y-6 lg:col-span-2">
          {esAdmin && (
            <Tarjeta retraso={0.1}>
              <TituloDeSeccion
                titulo="Últimos entrenamientos"
                accion={
                  <Link href="/entrenar" className="text-sm font-semibold text-bosque-claro hover:underline">
                    Entrenar
                  </Link>
                }
              />
              {entrenamientos.datos && entrenamientos.datos.length > 0 ? (
                <ul className="space-y-2">
                  {entrenamientos.datos.slice(0, 4).map((e) => (
                    <li key={e.id} className="flex items-center justify-between gap-2 rounded-xl bg-crema px-3 py-2 text-sm">
                      <span>
                        <span className="font-semibold">#{e.id}</span> {NOMBRES_ALGORITMO[e.algoritmo]}
                      </span>
                      {e.modelo ? (
                        <Insignia tono={e.modelo.estado === "activo" ? "exito" : e.modelo.estado === "rechazado" ? "error" : "neutro"}>
                          {e.modelo.version} · {e.modelo.estado}
                        </Insignia>
                      ) : (
                        <Insignia tono={e.estado === "fallido" ? "error" : "acento"}>{e.estado.replace("_", " ")}</Insignia>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-tinta-suave">Todavía no se entrenó ningún modelo.</p>
              )}
            </Tarjeta>
          )}
          <EstadoDelSistema />
          {!esAdmin && (
            <Tarjeta retraso={0.2}>
              <div className="flex items-start gap-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-mandarina-suave text-[#9a4d05]">
                  <Database className="size-5" />
                </span>
                <p className="text-sm text-tinta-suave">
                  Cuando escribes el Nutri-Score real de un producto, esa fila entra en los
                  entrenamientos que usan predicciones (la opción por defecto). Así el modelo aprende
                  de los casos reales.
                </p>
              </div>
            </Tarjeta>
          )}
        </div>
      </div>
    </>
  );
}
