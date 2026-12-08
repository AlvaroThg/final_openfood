// Logo original de OpenFood NutriScore: una hoja cuya nervadura central es una escala de cinco
// tramos (A → E). No reproduce la etiqueta oficial del Nutri-Score.
import Link from "next/link";

export function Isotipo({ className = "size-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="hoja-fondo" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#134e32" />
          <stop offset="1" stopColor="#2f9e62" />
        </linearGradient>
      </defs>
      <path
        d="M8 40C8 20 20 7 41 7c0 21-13 33-33 33Z"
        fill="url(#hoja-fondo)"
      />
      <path d="M8 40 41 7" stroke="#fbf8f1" strokeOpacity=".35" strokeWidth="1.5" />
      {["#1a7f45", "#6db33f", "#d4a200", "#e8731c", "#c8321f"].map((color, i) => (
        <circle key={color} cx={14 + i * 5.2} cy={34 - i * 5.2} r="2.4" fill={color} stroke="#fbf8f1" strokeWidth="1.2" />
      ))}
    </svg>
  );
}

export function Logo({ href = "/", claro = false }: { href?: string; claro?: boolean }) {
  return (
    <Link href={href} className="group inline-flex items-center gap-2.5" aria-label="OpenFood NutriScore, inicio">
      <Isotipo className="size-9 transition-transform duration-500 group-hover:-rotate-12" />
      <span className="leading-none">
        <span className={`block font-display text-[1.05rem] font-bold ${claro ? "text-crema" : "text-tinta"}`}>
          OpenFood
        </span>
        <span className={`block text-[0.7rem] font-semibold tracking-[0.18em] uppercase ${claro ? "text-menta/80" : "text-bosque-claro"}`}>
          NutriScore
        </span>
      </span>
    </Link>
  );
}
