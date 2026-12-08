"""Implementación de las interfaces de datos con PostgreSQL.

retrain_service se conecta como app_entrenamiento. La API fija el contexto del admin que pide;
el trabajador usa el rol 'servicio'. Las políticas de seguridad por filas de `productos` y
`entrenamientos` solo dejan pasar esos dos contextos.
"""
