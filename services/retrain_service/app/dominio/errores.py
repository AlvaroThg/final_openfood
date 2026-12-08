"""Errores de negocio de retrain_service. La capa rutas/ los traduce a respuestas HTTP."""


class ErrorDeEntrenamiento(Exception):
    """Base de los errores de negocio de retrain_service."""


class ArchivoRechazadoError(ErrorDeEntrenamiento):
    """El archivo completo no se pudo procesar (vacío, no es CSV, faltan columnas...).

    La carga queda registrada como 'rechazada' con este motivo.
    """

    def __init__(self, carga_id: int, motivo: str) -> None:
        super().__init__(motivo)
        self.carga_id = carga_id
        self.motivo = motivo


class ArchivoDemasiadoGrandeError(ErrorDeEntrenamiento):
    def __init__(self, maximo_mb: int) -> None:
        super().__init__(f"El archivo supera {maximo_mb} MB")
        self.maximo_mb = maximo_mb


class SubidaInterrumpidaError(ErrorDeEntrenamiento):
    """El navegador cortó la conexión antes de terminar de enviar el archivo."""


class NombreDeArchivoInvalidoError(ErrorDeEntrenamiento):
    """El nombre del archivo está vacío, es muy largo o no termina en .csv."""


class CargaNoEncontradaError(ErrorDeEntrenamiento):
    """No existe una carga con ese número."""


class EntrenamientoNoEncontradoError(ErrorDeEntrenamiento):
    """No existe un entrenamiento con ese número."""


class EntrenamientoEnCursoError(ErrorDeEntrenamiento):
    """Ya hay un entrenamiento en cola o entrenando: se ejecutan de a uno."""


class OpcionesInvalidasError(ErrorDeEntrenamiento):
    """Algoritmo o hiperparámetros fuera de lo permitido."""


class DatosInsuficientesParaEntrenarError(ErrorDeEntrenamiento):
    """No hay suficientes filas con Nutri-Score real para entrenar."""
