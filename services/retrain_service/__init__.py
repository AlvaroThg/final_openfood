"""retrain_service: datos de entrenamiento y entrenamiento de modelos. Dos procesos, una imagen:

    app/          API de administración (solo admin): subir CSV, ver cargas, pedir entrenamientos
    trabajador/   proceso aparte que toma los entrenamientos de la cola y los ejecuta

La API nunca entrena: solo deja el pedido en la tabla `entrenamientos`. Así un entrenamiento de
varios minutos no depende de que una petición HTTP siga abierta.
Este servicio NUNCA responde predicciones (eso es ia_backend).
"""
