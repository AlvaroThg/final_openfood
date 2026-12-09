"use client";

// Lectura de datos con estados de carga y error explícitos. `ruta` en null = no consultar
// todavía (por ejemplo, mientras se sabe si hay sesión). Los datos quedan asociados a la ruta
// que los trajo: si la ruta cambia, no se muestran los de la anterior como si fueran actuales.
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "./api";

export interface Consulta<T> {
  datos: T | null;
  error: unknown;
  cargando: boolean;
  recargar: () => Promise<void>;
}

export function useConsulta<T>(
  ruta: string | null,
  opciones: { conToken?: boolean; cadaMs?: number } = {},
): Consulta<T> {
  const { conToken = true, cadaMs } = opciones;
  const [respuesta, setRespuesta] = useState<{ ruta: string; datos: T } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [cargando, setCargando] = useState(ruta !== null);
  const vigente = useRef(0);

  const recargar = useCallback(async () => {
    if (ruta === null) return;
    const turno = ++vigente.current;
    setCargando(true);
    try {
      const resultado = await api<T>(ruta, { conToken });
      if (turno === vigente.current) {
        setRespuesta({ ruta, datos: resultado });
        setError(null);
      }
    } catch (e) {
      if (turno === vigente.current) setError(e);
    } finally {
      if (turno === vigente.current) setCargando(false);
    }
  }, [ruta, conToken]);

  useEffect(() => {
    void recargar();
    if (!cadaMs || ruta === null) return;
    const intervalo = window.setInterval(() => void recargar(), cadaMs);
    return () => window.clearInterval(intervalo);
  }, [recargar, cadaMs, ruta]);

  const datos = respuesta !== null && respuesta.ruta === ruta ? respuesta.datos : null;
  return { datos, error, cargando, recargar };
}
