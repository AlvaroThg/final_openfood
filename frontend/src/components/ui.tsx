"use client";

// Piezas básicas de la interfaz. Todas comparten la misma identidad: bordes suaves, sombras
// cálidas, foco visible y animaciones cortas que respetan "reducir movimiento".
import { animate, motion, useInView, useReducedMotion } from "motion/react";
import { CircleAlert, CircleCheck, Info, LoaderCircle, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { ButtonHTMLAttributes, ComponentProps, ReactNode } from "react";

const cx = (...clases: Array<string | false | null | undefined>) => clases.filter(Boolean).join(" ");
export { cx };

// ---------- Botones ----------
type Variante = "primario" | "secundario" | "fantasma" | "peligro";
const VARIANTES: Record<Variante, string> = {
  primario:
    "bg-bosque text-crema shadow-suave hover:bg-bosque-claro active:translate-y-px disabled:bg-tinta-tenue",
  secundario:
    "bg-white text-tinta ring-1 ring-linea hover:ring-tinta-tenue hover:bg-crema active:translate-y-px",
  fantasma: "text-tinta-suave hover:bg-crema-oscura hover:text-tinta",
  peligro: "bg-peligro text-white hover:brightness-110",
};
const BASE_BOTON =
  "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-60";

export function Boton({
  variante = "primario",
  cargando = false,
  icono,
  className,
  children,
  ...resto
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: Variante;
  cargando?: boolean;
  icono?: ReactNode;
}) {
  return (
    <button
      {...resto}
      disabled={resto.disabled || cargando}
      className={cx(BASE_BOTON, VARIANTES[variante], className)}
    >
      {cargando ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : icono}
      {children}
    </button>
  );
}

export function BotonEnlace({
  variante = "primario",
  icono,
  className,
  children,
  ...resto
}: ComponentProps<typeof Link> & { variante?: Variante; icono?: ReactNode }) {
  return (
    <Link {...resto} className={cx(BASE_BOTON, VARIANTES[variante], className)}>
      {children}
      {icono}
    </Link>
  );
}

// ---------- Superficies ----------
export function Tarjeta({
  className,
  children,
  retraso = 0,
}: {
  className?: string;
  children: ReactNode;
  retraso?: number;
}) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, delay: retraso, ease: [0.22, 1, 0.36, 1] }}
      className={cx("rounded-2xl bg-white p-5 shadow-suave ring-1 ring-linea/70 sm:p-6", className)}
    >
      {children}
    </motion.section>
  );
}

export function TituloDeSeccion({
  titulo,
  descripcion,
  accion,
}: {
  titulo: string;
  descripcion?: ReactNode;
  accion?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-lg font-semibold">{titulo}</h2>
        {descripcion && <p className="mt-0.5 text-sm text-tinta-suave">{descripcion}</p>}
      </div>
      {accion}
    </div>
  );
}

export function Encabezado({
  etiqueta,
  titulo,
  descripcion,
  accion,
}: {
  etiqueta?: string;
  titulo: string;
  descripcion?: ReactNode;
  accion?: ReactNode;
}) {
  return (
    <motion.header
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="mb-6 flex flex-wrap items-end justify-between gap-4"
    >
      <div>
        {etiqueta && (
          <p className="mb-1 text-xs font-semibold tracking-[0.16em] text-bosque-claro uppercase">
            {etiqueta}
          </p>
        )}
        <h1 className="text-3xl font-bold sm:text-4xl">{titulo}</h1>
        {descripcion && <p className="mt-2 max-w-2xl text-tinta-suave">{descripcion}</p>}
      </div>
      {accion}
    </motion.header>
  );
}

// ---------- Mensajes ----------
type TipoAviso = "info" | "exito" | "aviso" | "error";
const AVISOS: Record<TipoAviso, { clase: string; icono: ReactNode }> = {
  info: { clase: "bg-menta/60 text-bosque ring-hoja/20", icono: <Info className="size-5" /> },
  exito: { clase: "bg-menta text-bosque ring-hoja/30", icono: <CircleCheck className="size-5" /> },
  aviso: {
    clase: "bg-aviso-suave text-aviso ring-aviso/20",
    icono: <TriangleAlert className="size-5" />,
  },
  error: {
    clase: "bg-peligro-suave text-peligro ring-peligro/20",
    icono: <CircleAlert className="size-5" />,
  },
};

export function Aviso({
  tipo = "info",
  titulo,
  children,
  className,
}: {
  tipo?: TipoAviso;
  titulo?: string;
  children?: ReactNode;
  className?: string;
}) {
  const { clase, icono } = AVISOS[tipo];
  return (
    <motion.div
      role={tipo === "error" ? "alert" : "status"}
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      className={cx("flex gap-3 rounded-xl p-4 text-sm ring-1", clase, className)}
    >
      <span className="mt-0.5 shrink-0">{icono}</span>
      <div className="min-w-0">
        {titulo && <p className="font-semibold">{titulo}</p>}
        {children && <div className={cx(titulo && "mt-0.5", "opacity-90")}>{children}</div>}
      </div>
    </motion.div>
  );
}

export function Insignia({
  children,
  tono = "neutro",
  className,
}: {
  children: ReactNode;
  tono?: "neutro" | "exito" | "aviso" | "error" | "info" | "acento";
  className?: string;
}) {
  const tonos = {
    neutro: "bg-crema-oscura text-tinta-suave",
    exito: "bg-menta text-bosque",
    aviso: "bg-aviso-suave text-aviso",
    error: "bg-peligro-suave text-peligro",
    info: "bg-sky-50 text-sky-800",
    acento: "bg-mandarina-suave text-[#9a4d05]",
  };
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        tonos[tono],
        className,
      )}
    >
      {children}
    </span>
  );
}

// ---------- Formularios ----------
export function Campo({
  etiqueta,
  error,
  ayuda,
  className,
  ...resto
}: ComponentProps<"input"> & { etiqueta: string; error?: string; ayuda?: ReactNode }) {
  const id = resto.id ?? resto.name;
  return (
    <label htmlFor={id} className={cx("block", className)}>
      <span className="mb-1.5 flex items-baseline justify-between gap-2 text-sm font-medium">
        {etiqueta}
        {ayuda && <span className="text-xs font-normal text-tinta-tenue">{ayuda}</span>}
      </span>
      <input
        {...resto}
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        className={cx(
          "w-full rounded-xl border-0 bg-crema/60 px-3.5 py-2.5 text-sm ring-1 ring-linea transition placeholder:text-tinta-tenue focus:bg-white focus:ring-2 focus:ring-hoja focus:outline-none",
          error && "ring-peligro/60 focus:ring-peligro",
        )}
      />
      {error && (
        <span id={`${id}-error`} className="mt-1 block text-xs font-medium text-peligro">
          {error}
        </span>
      )}
    </label>
  );
}

export function Selector({
  etiqueta,
  children,
  className,
  ...resto
}: ComponentProps<"select"> & { etiqueta: string }) {
  const id = resto.id ?? resto.name;
  return (
    <label htmlFor={id} className={cx("block", className)}>
      <span className="mb-1.5 block text-sm font-medium">{etiqueta}</span>
      <select
        {...resto}
        id={id}
        className="w-full rounded-xl border-0 bg-crema/60 px-3 py-2.5 text-sm ring-1 ring-linea focus:bg-white focus:ring-2 focus:ring-hoja focus:outline-none disabled:opacity-60"
      >
        {children}
      </select>
    </label>
  );
}

// ---------- Estados ----------
export function Esqueleto({ className }: { className?: string }) {
  return <div className={cx("esqueleto", className)} aria-hidden />;
}

export function Cargando({ texto = "Cargando…" }: { texto?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-sm text-tinta-suave" role="status">
      <LoaderCircle className="size-4 animate-spin" aria-hidden /> {texto}
    </div>
  );
}

export function Vacio({
  icono,
  titulo,
  children,
}: {
  icono: ReactNode;
  titulo: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-linea px-6 py-12 text-center">
      <div className="mb-3 grid size-12 place-items-center rounded-2xl bg-menta text-bosque">
        {icono}
      </div>
      <p className="font-display text-lg font-semibold">{titulo}</p>
      {children && <div className="mt-1 max-w-md text-sm text-tinta-suave">{children}</div>}
    </div>
  );
}

// ---------- Números ----------
/** Número que sube hasta su valor cuando aparece en pantalla. */
export function Contador({
  valor,
  formato = (n) => Math.round(n).toLocaleString("es-ES", { useGrouping: "always" }),
  className,
}: {
  valor: number;
  formato?: (n: number) => string;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const visible = useInView(ref, { once: true });
  const reducir = useReducedMotion();
  const [mostrado, setMostrado] = useState(reducir ? valor : 0);

  useEffect(() => {
    if (!visible) return;
    if (reducir) {
      setMostrado(valor);
      return;
    }
    const control = animate(0, valor, {
      duration: 1.1,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: setMostrado,
    });
    return () => control.stop();
  }, [visible, valor, reducir]);

  return (
    <span ref={ref} className={cx("numeros", className)}>
      {formato(mostrado)}
    </span>
  );
}

export function Dato({
  etiqueta,
  valor,
  detalle,
  icono,
  tono = "neutro",
}: {
  etiqueta: string;
  valor: ReactNode;
  detalle?: ReactNode;
  icono?: ReactNode;
  tono?: "neutro" | "exito" | "aviso" | "error";
}) {
  const tonos = {
    neutro: "bg-crema-oscura text-tinta-suave",
    exito: "bg-menta text-bosque",
    aviso: "bg-aviso-suave text-aviso",
    error: "bg-peligro-suave text-peligro",
  };
  return (
    <div className="rounded-2xl bg-white p-4 shadow-suave ring-1 ring-linea/70">
      <div className="flex items-center gap-2 text-sm text-tinta-suave">
        {icono && <span className={cx("grid size-7 place-items-center rounded-lg", tonos[tono])}>{icono}</span>}
        {etiqueta}
      </div>
      <p className="mt-2 font-display text-2xl font-bold numeros">{valor}</p>
      {detalle && <p className="mt-0.5 text-xs text-tinta-tenue">{detalle}</p>}
    </div>
  );
}

// ---------- Paginación ----------
export function Paginacion({
  pagina,
  porPagina,
  total,
  alCambiar,
}: {
  pagina: number;
  porPagina: number;
  total: number;
  alCambiar: (pagina: number) => void;
}) {
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  if (paginas <= 1) return null;
  return (
    <nav className="mt-4 flex items-center justify-between gap-3 text-sm" aria-label="Paginación">
      <span className="text-tinta-suave numeros">
        Página {pagina} de {paginas.toLocaleString("es-ES")}
      </span>
      <div className="flex gap-2">
        <Boton variante="secundario" disabled={pagina <= 1} onClick={() => alCambiar(pagina - 1)}>
          Anterior
        </Boton>
        <Boton variante="secundario" disabled={pagina >= paginas} onClick={() => alCambiar(pagina + 1)}>
          Siguiente
        </Boton>
      </div>
    </nav>
  );
}
