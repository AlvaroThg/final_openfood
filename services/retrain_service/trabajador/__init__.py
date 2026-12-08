"""Trabajador de retrain_service: ejecuta los entrenamientos de la cola, uno a la vez.

bucle.py        el proceso: toma pedidos de la tabla entrenamientos y avisa que sigue vivo
entrenador.py   los pasos de UN entrenamiento (leer, entrenar, evaluar, guardar, activar)
activacion.py   cliente HTTP que le pide a ia_backend activar un modelo aprobado

python -m retrain_service.trabajador.bucle
"""
