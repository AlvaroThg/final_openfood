"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import { Logo } from "@/components/marca";
import { Aviso, Boton, Campo } from "@/components/ui";
import { ErrorApi, mensajeDeError } from "@/lib/api";
import { useSesion } from "@/lib/sesion";

export default function PaginaRegistro() {
  const { registrarse } = useSesion();
  const router = useRouter();
  const [datos, setDatos] = useState({ nombre: "", email: "", contrasena: "" });
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [porCampo, setPorCampo] = useState<Record<string, string>>({});

  const cambiar = (campo: keyof typeof datos) => (e: ChangeEvent<HTMLInputElement>) =>
    setDatos((d) => ({ ...d, [campo]: e.target.value }));

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setError(null);
    setPorCampo({});
    try {
      await registrarse(datos.email, datos.nombre, datos.contrasena);
      router.replace("/panel");
    } catch (e) {
      setError(mensajeDeError(e));
      if (e instanceof ErrorApi) setPorCampo(e.erroresPorCampo());
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <div className="mb-10 lg:hidden">
        <Logo />
      </div>
      <h1 className="text-3xl font-bold">Crear una cuenta</h1>
      <p className="mt-2 text-tinta-suave">Gratis. Tus predicciones solo las ves tú.</p>
      <form onSubmit={enviar} className="mt-8 space-y-4">
        <Campo etiqueta="Nombre" name="nombre" autoComplete="name" required maxLength={80} value={datos.nombre} onChange={cambiar("nombre")} error={porCampo.nombre} />
        <Campo etiqueta="Email" name="email" type="email" autoComplete="email" required value={datos.email} onChange={cambiar("email")} error={porCampo.email} />
        <Campo
          etiqueta="Contraseña"
          ayuda="mínimo 12 caracteres"
          name="contrasena"
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={128}
          value={datos.contrasena}
          onChange={cambiar("contrasena")}
          error={porCampo.contrasena}
        />
        {error && <Aviso tipo="error">{error}</Aviso>}
        <Boton type="submit" cargando={enviando} className="w-full py-3" icono={!enviando && <ArrowRight className="size-4" />}>
          Crear cuenta
        </Boton>
      </form>
      <p className="mt-6 text-center text-sm text-tinta-suave">
        ¿Ya tienes cuenta?{" "}
        <Link href="/ingresar" className="font-semibold text-bosque-claro hover:underline">
          Ingresar
        </Link>
      </p>
    </>
  );
}
