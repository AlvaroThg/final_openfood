"""Casos de uso: registrarse, iniciar, renovar y cerrar sesión, y token de servicio.

Sesión = una FAMILIA de tokens de renovación. Iniciar sesión crea la familia; cada renovación
entrega un token nuevo de la misma familia y revoca el anterior (rotación). Si alguien presenta
un token ya revocado, otra persona tiene una copia: se cierra toda la familia y ambos deben
volver a iniciar sesión.

Detalle importante: cuando se detecta un reuso, el cierre se CONFIRMA (commit) y recién después
se lanza el error. Si se lanzara dentro de la transacción, el rollback desharía el cierre justo
cuando más importa.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from uuid import UUID

from comun.tokens import Rol

from ..dominio.cuentas import (
    MotivoDeCierre,
    Sesion,
    Usuario,
    generar_token_opaco,
    hash_de_token,
    normalizar_email,
    normalizar_nombre,
    secreto_coincide,
    validar_contrasena,
)
from ..dominio.errores import (
    ClienteInvalidoError,
    ConflictoAdminInicialError,
    CredencialesInvalidasError,
    EmailInvalidoError,
    SesionInvalidaError,
    SesionReutilizadaError,
    UsuarioNoEncontradoError,
)
from ..interfaces.repositorios import UnidadDeTrabajo
from ..interfaces.servicios import CifradorDeContrasenas, EmisorDeTokens

logger = logging.getLogger(__name__)

Reloj = Callable[[], datetime]  # devuelve la hora actual con zona horaria (UTC)

# Hash de referencia para comparar cuando el cliente no existe (tiempo constante).
_SIN_SECRETO = "0" * 64


@dataclass(frozen=True)
class SesionEmitida:
    usuario: Usuario
    token_acceso: str = field(repr=False)
    expira_en_s: int
    token_renovacion: str = field(repr=False)
    renovacion_expira_en: datetime


@dataclass(frozen=True)
class TokenDeServicio:
    token_acceso: str = field(repr=False)
    expira_en_s: int


class _Resultado(Enum):
    ROTADA = auto()
    INVALIDA = auto()
    REUTILIZADA = auto()


class ServicioDeCuentas:
    def __init__(
        self,
        *,
        abrir_transaccion: Callable[[], UnidadDeTrabajo],
        cifrador: CifradorDeContrasenas,
        emisor: EmisorDeTokens,
        reloj: Reloj,
        duracion_sesion: timedelta,
        clientes_de_servicio: Mapping[str, str],
    ) -> None:
        self._transaccion = abrir_transaccion
        self._cifrador = cifrador
        self._emisor = emisor
        self._reloj = reloj
        self._duracion_sesion = duracion_sesion
        self._clientes = dict(clientes_de_servicio)  # cliente_id → sha256(secreto)

    # ---------------------------------------------------------------- registro e inicio
    def registrar(self, email: str, nombre: str, contrasena: str) -> Usuario:
        """normalizar → validar → hash (fuera de la transacción: es lento) → crear con rol
        usuario. EmailYaRegistradoError si ya existe."""
        email = normalizar_email(email)
        nombre = normalizar_nombre(nombre)
        validar_contrasena(contrasena)
        contrasena_hash = self._cifrador.cifrar(contrasena)
        with self._transaccion() as t:
            usuario = t.usuarios.crear(
                email=email, nombre=nombre, contrasena_hash=contrasena_hash, rol=Rol.USUARIO
            )
        logger.info("usuario_registrado", extra={"usuario_id": str(usuario.id)})
        return usuario

    def iniciar_sesion(self, email: str, contrasena: str) -> SesionEmitida:
        """Cualquier fallo → CredencialesInvalidasError, con el mismo costo de tiempo:
        email mal escrito o inexistente → verificación ficticia;
        contraseña incorrecta o cuenta desactivada → mismo error.
        Si el hash usa parámetros viejos, se reemplaza. Éxito → nueva familia de sesión."""
        try:
            email = normalizar_email(email)
        except EmailInvalidoError:
            self._cifrador.verificar_ficticio(contrasena)
            raise CredencialesInvalidasError from None

        with self._transaccion() as t:
            usuario = t.usuarios.buscar_por_email(email)
        if usuario is None:
            self._cifrador.verificar_ficticio(contrasena)
            raise CredencialesInvalidasError
        coincide, hash_nuevo = self._cifrador.verificar(contrasena, usuario.contrasena_hash)
        if not coincide or not usuario.activo:
            raise CredencialesInvalidasError

        with self._transaccion() as t:
            if hash_nuevo is not None:
                t.usuarios.cambiar_hash(usuario.id, hash_nuevo)
            sesion, _ = self._emitir_sesion(t, usuario, familia_id=uuid.uuid4())
        logger.info("sesion_iniciada", extra={"usuario_id": str(usuario.id)})
        return sesion

    # ---------------------------------------------------------------- sesiones
    def renovar_sesion(self, token: str | None) -> SesionEmitida:
        """En UNA transacción, con la fila del token bloqueada:
        no existe → inválida
        revocada por ROTACIÓN → REUSO (alguien tiene una copia vieja): cerrar toda la familia,
            confirmar y recién entonces lanzar el error (se revisa antes que el vencimiento
            para no perder esa señal)
        revocada por cierre de sesión o por un reuso anterior → inválida
        vencida, o usuario inexistente/desactivado → inválida
        vigente → crear la sucesora en la misma familia y revocar la actual como 'rotada'."""
        if not token:
            raise SesionInvalidaError
        ahora = self._reloj()
        resultado = _Resultado.INVALIDA
        emitida: SesionEmitida | None = None
        sesion: Sesion | None = None

        with self._transaccion() as t:
            sesion = t.sesiones.buscar_y_bloquear(hash_de_token(token))
            if sesion is None:
                resultado = _Resultado.INVALIDA
            elif sesion.revocada_en is not None:
                if sesion.motivo is MotivoDeCierre.ROTADA:
                    t.sesiones.revocar_familia(
                        sesion.familia_id, motivo=MotivoDeCierre.REUSO_DETECTADO, en=ahora
                    )
                    resultado = _Resultado.REUTILIZADA
            elif sesion.vencida(ahora):
                resultado = _Resultado.INVALIDA
            else:
                usuario = t.usuarios.buscar_por_id(sesion.usuario_id)
                if usuario is not None and usuario.activo:
                    emitida, sucesora_id = self._emitir_sesion(
                        t, usuario, familia_id=sesion.familia_id
                    )
                    t.sesiones.revocar(
                        sesion.id,
                        motivo=MotivoDeCierre.ROTADA,
                        en=ahora,
                        reemplazada_por=sucesora_id,
                    )
                    resultado = _Resultado.ROTADA

        if resultado is _Resultado.REUTILIZADA and sesion is not None:
            logger.warning(
                "reuso_de_sesion_detectado",
                extra={"usuario_id": str(sesion.usuario_id), "familia_id": str(sesion.familia_id)},
            )
            raise SesionReutilizadaError
        if resultado is _Resultado.INVALIDA or emitida is None:
            raise SesionInvalidaError
        return emitida

    def cerrar_sesion(self, token: str | None) -> None:
        """Idempotente: cierra la familia del token si sigue vigente; si no, no hace nada."""
        if not token:
            return
        ahora = self._reloj()
        with self._transaccion() as t:
            sesion = t.sesiones.buscar_y_bloquear(hash_de_token(token))
            if sesion is not None and sesion.revocada_en is None:
                t.sesiones.revocar_familia(
                    sesion.familia_id, motivo=MotivoDeCierre.CIERRE_SESION, en=ahora
                )
                logger.info("sesion_cerrada", extra={"usuario_id": str(sesion.usuario_id)})

    def usuario_actual(self, token_acceso: str) -> Usuario:
        """Verifica el token de acceso y devuelve el usuario. UsuarioNoEncontradoError si ya
        no existe o fue desactivado."""
        datos = self._emisor.verificar_acceso(token_acceso)
        with self._transaccion() as t:
            usuario = t.usuarios.buscar_por_id(UUID(datos.sujeto))
        if usuario is None or not usuario.activo:
            raise UsuarioNoEncontradoError
        return usuario

    # ---------------------------------------------------------------- servicios internos
    def emitir_token_de_servicio(self, cliente_id: str, secreto: str) -> TokenDeServicio:
        """Credenciales de cliente (client credentials). La comparación es en tiempo constante
        y se hace aunque el cliente no exista, para no revelar qué clientes hay."""
        esperado = self._clientes.get(cliente_id)
        coincide = secreto_coincide(secreto, esperado or _SIN_SECRETO)
        if esperado is None or not coincide:
            logger.warning("token_de_servicio_denegado", extra={"cliente_id": cliente_id})
            raise ClienteInvalidoError
        token = self._emisor.token_de_servicio(cliente_id)
        logger.info("token_de_servicio_emitido", extra={"cliente_id": cliente_id})
        return TokenDeServicio(token_acceso=token, expira_en_s=self._emisor.duracion_servicio_s)

    # ---------------------------------------------------------------- arranque
    def asegurar_admin_inicial(self, email: str, nombre: str, contrasena: str) -> bool:
        """Crea el primer administrador (el docente) si todavía no hay ninguno.

        Si ya existe algún admin, no hace nada. Si el email pertenece a un usuario normal,
        falla: promoverlo en silencio daría privilegios a una cuenta que otro pudo registrar.
        """
        email = normalizar_email(email)
        nombre = normalizar_nombre(nombre)
        validar_contrasena(contrasena)
        with self._transaccion() as t:
            if t.usuarios.hay_admin():
                return False
            if t.usuarios.buscar_por_email(email) is not None:
                raise ConflictoAdminInicialError
            usuario = t.usuarios.crear(
                email=email,
                nombre=nombre,
                contrasena_hash=self._cifrador.cifrar(contrasena),
                rol=Rol.ADMIN,
            )
        logger.info("admin_inicial_creado", extra={"usuario_id": str(usuario.id)})
        return True

    # ---------------------------------------------------------------- interno
    def _emitir_sesion(
        self, t: UnidadDeTrabajo, usuario: Usuario, *, familia_id: UUID
    ) -> tuple[SesionEmitida, UUID]:
        """Crea un token de renovación en la familia y un token de acceso. Devuelve la sesión
        y el id de la fila nueva (la rotación lo usa para enlazar el token anterior)."""
        token = generar_token_opaco()
        expira_en = self._reloj() + self._duracion_sesion
        sesion_id = t.sesiones.crear(
            usuario_id=usuario.id,
            familia_id=familia_id,
            token_hash=hash_de_token(token),
            expira_en=expira_en,
        )
        emitida = SesionEmitida(
            usuario=usuario,
            token_acceso=self._emisor.token_de_acceso(usuario),
            expira_en_s=self._emisor.duracion_acceso_s,
            token_renovacion=token,
            renovacion_expira_en=expira_en,
        )
        return emitida, sesion_id
