# ADR 0002: JWT RS256 con JWKS y refresh tokens opacos rotados

- **Estado:** aceptada
- **Fecha:** 2026-11-18

## Contexto

Varios servicios deben verificar la identidad del usuario. Solo uno debería poder emitir tokens.

## Alternativas

| Alternativa | Problema |
|---|---|
| HS256 con un secreto compartido | Todo verificador también puede firmar |
| Sesiones en la base de datos consultadas por cada servicio | Acopla todos los servicios a la tabla de sesiones |
| Proveedor externo (Supabase, Keycloak) | Descartado por la consigna y por el costo de operarlo |

## Decisión

- **Firma:** `auth_service` firma con RS256 y publica la clave pública en el JWKS. Los demás servicios solo verifican.
- **Access token:** dura 15 min y el frontend lo guarda en memoria.
- **Refresh token:**
  - opaco, de 256 bits;
  - en la base de datos se guarda solo su SHA-256;
  - viaja en una cookie `httpOnly; SameSite=Strict; Path=/auth`;
  - se rota en cada uso;
  - si alguien reutiliza uno ya rotado, se revoca toda su familia.
- **Servicios:** usan client credentials y reciben un token con audiencia distinta (`nutriscore-internal`).

## Consecuencias

- Un servicio comprometido no puede fabricar tokens.
- El robo de un refresh token se detecta en el primer reuso.
- La rotación estricta cierra la sesión si dos pestañas refrescan a la vez. Dentro de una pestaña, el cliente lo evita con un único refresco en vuelo.
- Revocar un access token antes de que venza no es posible; por eso dura solo 15 minutos.

## Actualización (2026-12-08)

La decisión no cambió; cambiaron los nombres al pasar el código a español:

| Antes | Ahora |
|---|---|
| `POST /auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me` | `/auth/iniciar-sesion`, `/auth/renovar-sesion`, `/auth/cerrar-sesion`, `/auth/usuario-actual` |
| `POST /auth/token` (servicios) | `POST /auth/token-servicio` |
| Tabla `refresh_tokens` | Tabla `sesiones` |
| Claims `role`, `iss=nutriscore-auth`, `aud=nutriscore-internal` | `rol`, `iss=nutriscore-autenticacion`, `aud=nutriscore-interno` |

Las pruebas de [tests/comun/test_tokens.py](../../tests/comun/test_tokens.py) y [tests/auth/test_api_autenticacion.py](../../tests/auth/test_api_autenticacion.py) verifican la rotación, la detección de reuso y los rechazos del JWT.
