"""ia_backend: predicciones, historial y modelo activo.

Cómo está organizado (cada capa solo conoce a las de adentro):

    dominio/        qué es un modelo y una predicción, sus estados y errores
    interfaces/     lo que los casos de uso necesitan de la base de datos (clases abstractas)
    casos_de_uso/   predecir, historial, resultado real, cargar y activar el modelo
    repositorios/   implementación de las interfaces con PostgreSQL
    esquemas/       forma exacta de lo que entra y sale por HTTP (Pydantic)
    rutas/          endpoints de FastAPI
    contenedor.py   arma las piezas concretas
    main.py         crea la aplicación

Este servicio NUNCA entrena: solo carga modelos ya aprobados (los entrena retrain_service).
"""
