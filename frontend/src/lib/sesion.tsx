"use client";

// Estado de la sesión. Al abrir la página se intenta renovar con la cookie y se pregunta al
// backend quién es la persona. El rol que se muestra viene del servidor; los permisos de
// verdad los revisa cada servicio en cada petición, no esta pantalla.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { RUTAS, api, guardarToken, renovarSesion } from "./api";
import type { Token, Usuario } from "./tipos";

interface EstadoDeSesion {
  usuario: Usuario | null;
  cargando: boolean;
  esAdmin: boolean;
  iniciarSesion: (email: string, contrasena: string) => Promise<Usuario>;
  registrarse: (email: string, nombre: string, contrasena: string) => Promise<Usuario>;
  cerrarSesion: () => Promise<void>;
}

const ContextoDeSesion = createContext<EstadoDeSesion | null>(null);
const AUTH = `${RUTAS.autenticacion}/auth`;

export function ProveedorDeSesion({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [cargando, setCargando] = useState(true);

  const cargarUsuario = useCallback(async () => {
    const actual = await api<Usuario>(`${AUTH}/usuario-actual`);
    setUsuario(actual);
    return actual;
  }, []);

  useEffect(() => {
    (async () => {
      try {
        if (await renovarSesion()) await cargarUsuario();
      } catch {
        setUsuario(null);
      } finally {
        setCargando(false);
      }
    })();
  }, [cargarUsuario]);

  const iniciarSesion = useCallback(
    async (email: string, contrasena: string) => {
      const token = await api<Token>(`${AUTH}/iniciar-sesion`, {
        metodo: "POST",
        cuerpo: { email, contrasena },
        conToken: false,
      });
      guardarToken(token.token_acceso);
      return cargarUsuario();
    },
    [cargarUsuario],
  );

  const registrarse = useCallback(
    async (email: string, nombre: string, contrasena: string) => {
      await api<Usuario>(`${AUTH}/registro`, {
        metodo: "POST",
        cuerpo: { email, nombre, contrasena },
        conToken: false,
      });
      return iniciarSesion(email, contrasena);
    },
    [iniciarSesion],
  );

  const cerrarSesion = useCallback(async () => {
    try {
      await api<void>(`${AUTH}/cerrar-sesion`, { metodo: "POST", conToken: false });
    } finally {
      guardarToken(null);
      setUsuario(null);
    }
  }, []);

  const valor = useMemo(
    () => ({
      usuario,
      cargando,
      esAdmin: usuario?.rol === "admin",
      iniciarSesion,
      registrarse,
      cerrarSesion,
    }),
    [usuario, cargando, iniciarSesion, registrarse, cerrarSesion],
  );
  return <ContextoDeSesion.Provider value={valor}>{children}</ContextoDeSesion.Provider>;
}

export function useSesion(): EstadoDeSesion {
  const contexto = useContext(ContextoDeSesion);
  if (!contexto) throw new Error("useSesion debe usarse dentro de <ProveedorDeSesion>");
  return contexto;
}
