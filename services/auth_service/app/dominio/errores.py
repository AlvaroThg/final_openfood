"""Errores de negocio de las cuentas. La capa rutas/ los traduce a respuestas HTTP."""


class ErrorDeCuenta(Exception):
    """Base de todos los errores de negocio de auth_service."""


class EmailInvalidoError(ErrorDeCuenta):
    """El email no tiene un formato válido."""


class NombreInvalidoError(ErrorDeCuenta):
    """El nombre está vacío o es demasiado largo."""


class ContrasenaDebilError(ErrorDeCuenta):
    """La contraseña no cumple la política de longitud."""


class EmailYaRegistradoError(ErrorDeCuenta):
    """Ya existe una cuenta con ese email."""


class CredencialesInvalidasError(ErrorDeCuenta):
    """Inicio de sesión fallido. Es el mismo error para email inexistente, contraseña
    incorrecta o cuenta desactivada: no se revela cuál fue la causa."""


class SesionInvalidaError(ErrorDeCuenta):
    """Token de renovación ausente, desconocido o vencido."""


class SesionReutilizadaError(ErrorDeCuenta):
    """Se presentó un token de renovación ya usado: posible robo. Se cerró toda la sesión."""


class ClienteInvalidoError(ErrorDeCuenta):
    """Credenciales de servicio inválidas."""


class UsuarioNoEncontradoError(ErrorDeCuenta):
    """El usuario del token ya no existe o fue desactivado."""


class ConflictoAdminInicialError(ErrorDeCuenta):
    """El email del admin inicial ya pertenece a una cuenta que no es de administrador."""
