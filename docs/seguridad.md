# Seguridad

## Activos y amenazas

| Activo | Amenaza | Controles |
|---|---|---|
| Cuentas | Fuerza bruta y enumeración | argon2id; límite de intentos de inicio de sesión (5 por minuto por email y 20 por IP) y de registro (10 por hora por IP); mismo error si el email no existe o la contraseña es incorrecta; se calcula un hash ficticio cuando el email no existe para que el tiempo de respuesta no lo delate |
| Sesiones | Robo del token (XSS, filtración) | Token de acceso de 15 minutos guardado solo en memoria; token de renovación opaco en una cookie `httpOnly; SameSite=Strict; Secure` limitada a la ruta de autenticación; cambia en cada renovación; si alguien reutiliza uno viejo se cierra toda la sesión |
| Clave de firma | Falsificar tokens | RSA de 3072 bits creada dentro del volumen `claves_jwt`, que solo monta `auth_service`; los demás servicios solo tienen la clave pública (JWKS) |
| Predicciones | Ver o cambiar las de otro usuario | Filtro explícito por usuario en el código y RLS forzada (`FORCE ROW LEVEL SECURITY`); un id ajeno responde 404, no 403, para no revelar que existe |
| Datos cargados | CSV malicioso o enorme | Solo un admin puede cargar; máximo 64 MB; cada celda se lee como texto y se valida; la base repite las reglas con `CHECK` |
| Modelos | Archivo manipulado (joblib ejecuta código al cargar) | SHA-256 verificado **antes** de deserializar, versiones exactas de las librerías y muestra de control; un modelo ya evaluado no se puede modificar (trigger) |
| Activación | Activar un modelo no aprobado | Solo `ia_backend` activa; un trigger impide a cualquier otro usuario de base pasar un modelo a `activo` o `archivado`; el endpoint interno exige un token de servicio con audiencia `nutriscore-interno` y un cliente permitido |
| Base de datos | Acceso directo o servicio comprometido | Sin puerto publicado (salvo `visor_bd`, opcional y solo en `127.0.0.1`); red interna; un usuario por servicio sin `SUPERUSER` ni `BYPASSRLS` y sin ser dueño de ninguna tabla; ningún servicio tiene `DELETE` sobre productos; la auditoría de modelos la escribe solo un trigger |
| Secretos | Filtración por Git o por los registros | `.env` generado por `init_env.py` y en `.gitignore`; los registros reemplazan cualquier campo con nombre de secreto (contraseña, token, cookie, clave privada); los errores no repiten lo que se recibió |

## JWT

| Tipo | Contenido | Duración |
|---|---|---|
| Token de acceso | `iss=nutriscore-autenticacion`, `aud=nutriscore-api`, `sub`, `rol` (`usuario` o `admin`), `iat`, `exp`, `jti`; cabecera con `kid` | 15 min |
| Token de servicio | `aud=nutriscore-interno`, `rol=servicio`, `sub=<cliente>` | 5 min |

**Verificación (`comun/tokens.py`, `verificar_token`, igual en todos los servicios):**

- **Algoritmo:** exactamente RS256. Se rechazan `alg=none` y HS256 firmado con la clave pública como secreto (ataque de confusión de algoritmo).
- **Firma y `kid`:** la firma se verifica con la clave del `kid` de la cabecera.
- **Campos obligatorios:** `iss`, `aud`, `sub`, `iat`, `exp` y `jti`; `iss` y `aud` deben coincidir.
- **Rol y audiencia:** el rol debe corresponder a la audiencia. Un token de persona no sirve en `/interno` y uno de servicio no sirve en la API pública.

Las pruebas de [tests/comun/test_tokens.py](../tests/comun/test_tokens.py) cubren cada uno de estos rechazos.

**JWKS (`comun/jwks.py`):**

- se guarda en caché 5 minutos;
- ante un `kid` desconocido se vuelve a pedir (rotación de claves), como máximo una vez cada 10 s;
- si `auth_service` está caído, se usan las claves guardadas hasta 1 hora; después se responde 503 `AUTENTICACION_NO_DISPONIBLE`. Nunca se acepta un token sin verificar su firma.

## RLS: modelo de amenazas

- **Contexto:** `comun/base_datos.py` lo fija al abrir cada transacción con `set_config('app.usuario_id' | 'app.rol' | 'app.solicitud_id', …, true)`. El `true` hace que desaparezca al terminar la transacción, así que una conexión reutilizada nunca hereda el usuario anterior.
- **Contra qué protege:** errores del código, como una consulta sin filtro o un id manipulado desde el navegador.
- **Contra qué no protege:** un servicio comprometido, que puede fijar cualquier `app.usuario_id`. Ahí protegen los permisos mínimos: por ejemplo, `app_ia` no puede leer contraseñas ni sesiones, ni borrar productos, ni cambiar los nutrientes de una predicción.
- **Primera capa:** la autorización en la aplicación. El historial filtra por usuario de forma explícita, y solo un admin puede pedir el de todos.

Las pruebas de [tests/db/test_rls.py](../tests/db/test_rls.py) y [tests/db/test_privilegios.py](../tests/db/test_privilegios.py) se conectan con el usuario real de cada servicio y comprueban este aislamiento. La prueba de punta a punta lo repite desde afuera: un usuario no ve la predicción de otro ni pidiéndola por su id ni con `todas=true`, y recibe `403 SIN_PERMISO` en las cinco rutas de administración que prueba: subir un CSV, pedir un entrenamiento, ver el resumen de datos, listar modelos y activar uno. No recorre las 12; todas declaran la misma dependencia `Admin` (`exigir_rol(Rol.ADMIN)`).

## Superficie expuesta

- **Puertos:** `127.0.0.1:3000` (frontend) y, solo si se activa el perfil `visor`, `127.0.0.1:5433` para TablePlus con el usuario `lector`.
- **Proxy:** reenvía una lista blanca de rutas (`frontend/next.config.ts`). `/interno/*`, `/auth/token-servicio` y el JWKS no son accesibles desde el navegador; [tests/e2e/](../tests/e2e/test_flujo_completo.py) lo comprueba contra el sistema levantado.
- **Red `interna`:** tiene `internal: true`, así que los servicios no tienen salida a internet.
- **Contenedores:** corren con un usuario sin privilegios (uid 10001 en Python, `node` en el frontend).

## Límites conocidos y aceptados

| Límite | Consecuencia o mitigación |
|---|---|
| Límite de peticiones en memoria | Se pierde al reiniciar y sirve para una sola réplica, que es como corre cada servicio |
| Rotación estricta del token de renovación | Dos **pestañas** que renuevan a la vez cierran la sesión; dentro de una pestaña, el cliente hace una sola renovación a la vez |
| `409 EMAIL_YA_REGISTRADO` en el registro | Revela qué emails existen; se acepta por usabilidad y lo acota el límite de registros |
| HTTP sin TLS en localhost | Aceptable en local; para exponerlo en una red habría que poner TLS delante del frontend |
| Sin rotación automática de la clave JWT | Manual: borrar el volumen `claves_jwt` y reiniciar. Eso invalida los tokens de acceso (duran 15 minutos), pero **no** las sesiones: renovar una sesión no usa la clave, solo busca el hash del token en `sesiones`. Para cerrarlas todas hay que revocarlas además en la base, con `auth_service` detenido (si no, una renovación en curso puede crear una sesión sucesora que el `UPDATE` no ve): `docker compose stop auth_service`, después `docker compose exec postgres psql -U postgres -d nutriscore -c "UPDATE sesiones SET revocada_en = now(), motivo_revocacion = 'cierre_sesion' WHERE revocada_en IS NULL"` y por último `docker compose start auth_service` |
| Límite de peticiones con otro proxy delante | Con `PROXIES_DE_CONFIANZA=1` la IP del cliente es la que agrega el proxy del frontend. Si se pusiera otro proxy delante (por ejemplo, al publicarlo), esa IP sería la del proxy y todos los clientes compartirían un mismo límite. Habría que poner en `PROXIES_DE_CONFIANZA` la cantidad de proxies que **agregan su IP** a `X-Forwarded-For`, ni uno más: con un número mayor, la IP elegida sale de lo que escribió el propio cliente y este podría esquivar el límite |
| Dos pedidos de entrenamiento en el mismo instante | La API comprueba que no haya uno pendiente antes de encolar; dos pedidos simultáneos pueden pasar ambos esa comprobación y quedar los dos en cola. El trabajador los ejecuta de a uno. Con un solo admin es improbable |
| Túnel `visor_bd` (perfil opcional) | Reenvía PostgreSQL a `127.0.0.1:5433` (o `PUERTO_VISOR_BD`) sin imponer el usuario `lector`: lo que se puede hacer depende de con qué usuario se conecte. Está apagado por defecto |
