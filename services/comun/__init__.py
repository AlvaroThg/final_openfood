"""Piezas que comparten los tres servicios Python (auth_service, ia_backend, retrain_service).

Solo vive aquí lo que los tres necesitan igual; ninguna regla de negocio.

    configuracion      leer variables de entorno y fallar al arrancar si falta algo
    registros          logs en JSON con el id de la solicitud; oculta campos sensibles
    http               id de solicitud, log de acceso y formato único de errores
    tokens             contrato del JWT (RS256, emisor, audiencias, roles) y su verificación
    jwks               cliente que descarga y guarda en caché las claves públicas
    autorizacion       dependencia de FastAPI que exige un token válido y un rol
    limite_peticiones  limitador de peticiones por clave (ventana deslizante)
    base_datos         pool de PostgreSQL y transacción con el contexto de seguridad por filas

No es un paquete instalable: cada Dockerfile copia esta carpeta junto al servicio y pytest la
agrega al path (pyproject.toml). Las versiones de sus dependencias están en
services/constraints.txt.
"""
