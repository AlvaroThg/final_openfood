"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import type { FormEvent } from "react";

import { Logo } from "@/components/marca";
import { Aviso, Boton, Campo } from "@/components/ui";
import { mensajeDeError } from "@/lib/api";
import { useSesion } from "@/lib/sesion";

/** Solo se aceptan rutas internas, para que ?siguiente= no pueda llevar a otro sitio. La ruta
 * se resuelve con las reglas de URL del navegador (que convierten "/\otro.com" en
 * "//otro.com", otro sitio) contra un origen fijo, y se rechaza si sale de ese origen. */
const ORIGEN = "http://nutriscore.local";
function destinoSeguro(valor: string | null): string {
  if (!valor?.startsWith("/")) return "/panel";
  const destino = new URL(valor, ORIGEN);
  return destino.origin === ORIGEN ? destino.pathname + destino.search + destino.hash : "/panel";
}

function Formulario() {
  const { usuario, iniciarSesion } = useSesion();
  const router = useRouter();
  const siguiente = destinoSeguro(useSearchParams().get("siguiente"));
  const [email, setEmail] = useState("");
  const [contrasena, setContrasena] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (usuario) router.replace(siguiente);
  }, [usuario, router, siguiente]);

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      await iniciarSesion(email, contrasena);
      router.replace(siguiente);
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <div className="mb-10 lg:hidden">
        <Logo />
      </div>
      <h1 className="text-3xl font-bold">Ingresar</h1>
      <p className="mt-2 text-tinta-suave">Bienvenido de nuevo. Entra para predecir y ver tu historial.</p>
      <form onSubmit={enviar} className="mt-8 space-y-4">
        <Campo etiqueta="Email" name="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Campo etiqueta="Contraseña" name="contrasena" type="password" autoComplete="current-password" required value={contrasena} onChange={(e) => setContrasena(e.target.value)} />
        {error && <Aviso tipo="error">{error}</Aviso>}
        <Boton type="submit" cargando={enviando} className="w-full py-3" icono={!enviando && <ArrowRight className="size-4" />}>
          Ingresar
        </Boton>
      </form>
      <p className="mt-6 text-center text-sm text-tinta-suave">
        ¿No tienes cuenta?{" "}
        <Link href="/registro" className="font-semibold text-bosque-claro hover:underline">
          Crear una cuenta
        </Link>
      </p>
    </>
  );
}

export default function PaginaIngresar() {
  return (
    <Suspense>
      <Formulario />
    </Suspense>
  );
}
