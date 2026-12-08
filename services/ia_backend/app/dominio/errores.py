"""Errores de negocio de ia_backend. La capa rutas/ los traduce a respuestas HTTP."""


class ErrorDeIa(Exception):
    """Base de los errores de negocio de ia_backend."""


class SinModeloActivoError(ErrorDeIa):
    """Todavía no hay un modelo activo cargado (por ejemplo, la base recién creada)."""


class EntradaInvalidaError(ErrorDeIa):
    """Los datos del producto no pasan las reglas de validación."""

    def __init__(self, motivos: list[str]) -> None:
        super().__init__("; ".join(motivos))
        self.motivos = motivos


class PrediccionNoEncontradaError(ErrorDeIa):
    """No existe, o pertenece a otra persona (no se distingue a propósito)."""


class ResultadoRealYaRegistradoError(ErrorDeIa):
    """El resultado real de esa predicción ya se había registrado (se escribe una sola vez)."""


class ModeloNoEncontradoError(ErrorDeIa):
    """No existe un modelo con ese número."""


class ModeloNoActivableError(ErrorDeIa):
    """El modelo no está aprobado ni archivado, así que no se puede activar."""
