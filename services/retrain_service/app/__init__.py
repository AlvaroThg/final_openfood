"""API de retrain_service.

dominio/        cargas de CSV y entrenamientos: estados, entidades y errores
interfaces/     lo que los casos de uso necesitan de la base de datos (clases abstractas)
casos_de_uso/   cargar un CSV fila por fila, pedir y consultar entrenamientos
repositorios/   implementación de las interfaces con PostgreSQL
esquemas/       forma exacta de lo que entra y sale por HTTP
rutas/          endpoints de FastAPI
contenedor.py   arma las piezas concretas
main.py         crea la aplicación
"""
