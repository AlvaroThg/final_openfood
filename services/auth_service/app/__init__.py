"""auth_service: cuentas, inicio de sesión y emisión de tokens JWT (RS256).

Cómo está organizado (de adentro hacia afuera; cada capa solo conoce a las de adentro):

    dominio/        qué es un usuario y una sesión, y sus reglas (sin base de datos ni HTTP)
    interfaces/     lo que los casos de uso necesitan del exterior, como clases abstractas
    casos_de_uso/   registrar, iniciar sesión, renovar, cerrar sesión, token de servicio
    repositorios/   implementación de las interfaces de datos con PostgreSQL
    adaptadores/    implementación de las otras interfaces: argon2id y firma RS256
    esquemas/       forma exacta de lo que entra y sale por HTTP (Pydantic)
    rutas/          endpoints de FastAPI: traducen HTTP ↔ casos de uso
    contenedor.py   arma las piezas concretas (el único que conoce todas las capas)
    main.py         crea la aplicación FastAPI
"""
