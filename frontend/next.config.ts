import type { NextConfig } from "next";

/**
 * El frontend es el ÚNICO punto expuesto: el navegador habla solo con localhost:3000 y este
 * servidor reenvía rutas EXPLÍCITAS a cada servicio por la red interna de Docker.
 *
 *   /api/autenticacion/...  → auth_service      (cuentas y sesión)
 *   /api/ia/...             → ia_backend        (predicciones y modelos)
 *   /api/entrenamiento/...  → retrain_api       (cargas de CSV y entrenamientos)
 *
 * - Un solo origen: no hace falta CORS y la cookie de sesión es de primera parte.
 * - Lista blanca: nunca se reenvían /interno/* (activación entre servicios) ni
 *   /auth/token-servicio (credenciales de servicio), aunque el navegador las pida.
 * - Cada servicio publica su Swagger en <prefijo>/docs.
 */
const AUTENTICACION = process.env.URL_AUTENTICACION ?? "http://auth_service:8000";
const IA = process.env.URL_IA ?? "http://ia_backend:8000";
const ENTRENAMIENTO = process.env.URL_ENTRENAMIENTO ?? "http://retrain_api:8000";

const DOCUMENTACION = ["docs", "openapi.json", "health"];

function reenviar(prefijo: string, destino: string, rutas: string[]) {
  return rutas.map((ruta) => ({
    source: `${prefijo}/${ruta}`,
    destination: `${destino}/${ruta}`,
  }));
}

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  experimental: {
    // Subir y validar un CSV de 250.000 filas puede tardar más que los 30 s por defecto.
    proxyTimeout: 300_000,
    // Sin esto, el proxy corta el cuerpo en 10 MB y el CSV inicial (31 MB) llega incompleto.
    // Coincide con TAMANO_MAXIMO_CSV_MB de retrain_api.
    proxyClientMaxBodySize: "64mb",
  },
  async rewrites() {
    return [
      ...reenviar("/api/autenticacion", AUTENTICACION, [
        ...DOCUMENTACION,
        "auth/registro",
        "auth/iniciar-sesion",
        "auth/renovar-sesion",
        "auth/cerrar-sesion",
        "auth/usuario-actual",
      ]),
      ...reenviar("/api/ia", IA, [
        ...DOCUMENTACION,
        "predicciones",
        "predicciones/resumen",
        "predicciones/:id(\\d+)",
        "predicciones/:id(\\d+)/resultado-real",
        "modelo/esquema",
        "modelo/activo",
        "admin/modelos",
        "admin/modelos/:id(\\d+)",
        "admin/modelos/:id(\\d+)/activar",
      ]),
      ...reenviar("/api/entrenamiento", ENTRENAMIENTO, [
        ...DOCUMENTACION,
        "cargas",
        "cargas/:id(\\d+)",
        "cargas/:id(\\d+)/rechazadas",
        "datos/resumen",
        "entrenamientos",
        "entrenamientos/opciones",
        "entrenamientos/:id(\\d+)",
      ]),
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
