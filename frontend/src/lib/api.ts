// Cliente HTTP centralizado: TODA llamada al backend pasa por aquí (AGENTS.md §9).
//
// - El token de acceso vive solo en memoria, nunca en localStorage. La sesión larga es una
//   cookie httpOnly ("sesion") que JavaScript no puede leer: el navegador la manda sola a
//   /api/autenticacion/auth/*.
// - Si una llamada responde 401 por token vencido o ausente, se renueva la sesión UNA vez y se
//   reintenta. Las renovaciones simultáneas comparten una sola petición: dos renovaciones con
//   la misma cookie se verían como reutilización y el backend cerraría la sesión por seguridad.
// - El backend es quien decide: este archivo no valida reglas de negocio.
import type { DetalleDeErrorApi, Token } from "./tipos";

export const RUTAS = {
  autenticacion: "/api/autenticacion",
  ia: "/api/ia",
  entrenamiento: "/api/entrenamiento",
} as const;

export class ErrorApi extends Error {
  constructor(
    readonly estado: number,
    readonly codigo: string,
    mensaje: string,
    readonly detalles: Array<Record<string, unknown>> = [],
    readonly solicitudId: string | null = null,
  ) {
    super(mensaje);
  }

  /** Errores de validación por campo: { energia_kj: "Debe ser mayor o igual a 0." }. */
  erroresPorCampo(): Record<string, string> {
    const porCampo: Record<string, string> = {};
    for (const detalle of this.detalles) {
      const campo = detalle.campo;
      if (Array.isArray(campo) && campo.length > 0) {
        porCampo[String(campo[campo.length - 1])] = String(detalle.mensaje ?? "");
      }
    }
    return porCampo;
  }

  /** Motivos que no apuntan a un campo, como "Las grasas saturadas superan a las grasas totales". */
  erroresSinCampo(): string[] {
    return this.detalles
      .filter((detalle) => !Array.isArray(detalle.campo) || detalle.campo.length === 0)
      .map((detalle) => String(detalle.mensaje ?? ""))
      .filter(Boolean);
  }
}

const CODIGOS_PARA_RENOVAR = new Set(["TOKEN_EXPIRADO", "FALTA_TOKEN"]);

let tokenDeAcceso: string | null = null;
let renovando: Promise<boolean> | null = null;

export function guardarToken(token: string | null): void {
  tokenDeAcceso = token;
}

/** Pide un token nuevo con la cookie de sesión. Devuelve si la sesión sigue viva. */
export function renovarSesion(): Promise<boolean> {
  renovando ??= (async () => {
    try {
      const respuesta = await fetch(`${RUTAS.autenticacion}/auth/renovar-sesion`, {
        method: "POST",
      });
      if (!respuesta.ok) {
        tokenDeAcceso = null;
        return false;
      }
      tokenDeAcceso = ((await respuesta.json()) as Token).token_acceso;
      return true;
    } catch {
      tokenDeAcceso = null;
      return false;
    }
  })().finally(() => {
    renovando = null;
  });
  return renovando;
}

async function aErrorApi(respuesta: Response): Promise<ErrorApi> {
  try {
    const cuerpo = (await respuesta.json()) as { error?: DetalleDeErrorApi };
    if (cuerpo.error) {
      return new ErrorApi(
        respuesta.status,
        cuerpo.error.codigo,
        cuerpo.error.mensaje,
        cuerpo.error.detalles ?? [],
        cuerpo.error.solicitud_id,
      );
    }
  } catch {
    // cuerpo vacío o que no es JSON: se informa el estado HTTP
  }
  if (respuesta.status === 504 || respuesta.status === 502) {
    return new ErrorApi(respuesta.status, "SERVICIO_NO_DISPONIBLE", "El servicio no respondió.");
  }
  return new ErrorApi(respuesta.status, "ERROR_HTTP", `Error ${respuesta.status}.`);
}

interface Opciones {
  metodo?: "GET" | "POST" | "PUT";
  cuerpo?: unknown;
  /** false para rutas públicas (iniciar sesión, registro, salud). */
  conToken?: boolean;
  senal?: AbortSignal;
}

export async function api<T>(ruta: string, opciones: Opciones = {}): Promise<T> {
  const { metodo = "GET", cuerpo, conToken = true, senal } = opciones;
  const enviar = () =>
    fetch(ruta, {
      method: metodo,
      signal: senal,
      headers: {
        ...(cuerpo !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(conToken && tokenDeAcceso ? { Authorization: `Bearer ${tokenDeAcceso}` } : {}),
      },
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
    });

  let respuesta: Response;
  try {
    respuesta = await enviar();
    if (respuesta.status === 401 && conToken) {
      const error = await aErrorApi(respuesta.clone());
      if (CODIGOS_PARA_RENOVAR.has(error.codigo) && (await renovarSesion())) {
        respuesta = await enviar();
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ErrorApi(0, "SIN_CONEXION", "No se pudo conectar con el servidor.");
  }
  if (!respuesta.ok) throw await aErrorApi(respuesta);
  if (respuesta.status === 204) return undefined as T;
  return (await respuesta.json()) as T;
}

/**
 * Sube un CSV como cuerpo crudo (text/csv). Usa XMLHttpRequest porque fetch no informa el
 * avance de la subida, y con 31 MB conviene mostrarlo.
 */
export function subirCsv<T>(
  archivo: File,
  alAvanzar: (fraccion: number) => void,
): Promise<T> {
  const ruta = `${RUTAS.entrenamiento}/cargas?nombre_archivo=${encodeURIComponent(archivo.name)}`;
  const intentar = () =>
    new Promise<{ estado: number; texto: string }>((resolver, rechazar) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", ruta);
      xhr.setRequestHeader("Content-Type", "text/csv");
      if (tokenDeAcceso) xhr.setRequestHeader("Authorization", `Bearer ${tokenDeAcceso}`);
      xhr.upload.onprogress = (evento) => {
        if (evento.lengthComputable) alAvanzar(evento.loaded / evento.total);
      };
      xhr.onload = () => resolver({ estado: xhr.status, texto: xhr.responseText });
      xhr.onerror = () =>
        rechazar(new ErrorApi(0, "SIN_CONEXION", "No se pudo conectar con el servidor."));
      xhr.send(archivo);
    });

  const aRespuesta = (r: { estado: number; texto: string }) =>
    new Response(r.texto || null, {
      status: r.estado,
      headers: { "Content-Type": "application/json" },
    });

  return (async () => {
    let r = await intentar();
    if (r.estado === 401) {
      const error = await aErrorApi(aRespuesta(r));
      if (CODIGOS_PARA_RENOVAR.has(error.codigo) && (await renovarSesion())) {
        alAvanzar(0);
        r = await intentar();
      }
    }
    if (r.estado < 200 || r.estado >= 300) throw await aErrorApi(aRespuesta(r));
    return JSON.parse(r.texto) as T;
  })();
}

/** Mensaje legible para la interfaz, venga de donde venga el error. */
export function mensajeDeError(error: unknown): string {
  if (error instanceof ErrorApi) return error.message;
  return "Algo salió mal. Intenta de nuevo.";
}
