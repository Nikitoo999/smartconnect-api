from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accesos.services import puede_acceder
from propiedades.models import DURACION_INVITACION_MAXIMA, DURACION_INVITACION_MINIMA
from propiedades.permissions import viviendas_administradas

from .models import HistorialDuracionTerreno, Invitacion
from .permissions import puede_administrar_invitacion


class InvitacionNoAutorizada(Exception):
    pass


class InvitacionInvalida(Exception):
    pass


class InvitacionNoEncontrada(Exception):
    pass


class InvitacionUsada(Exception):
    pass


class InvitacionExpirada(Exception):
    pass


class PuntoAccesoIncorrecto(Exception):
    pass


def crear_invitacion(*, solicitante, punto_acceso, nombre_invitado=None, invitado=None, ahora=None):
    usuario = solicitante.usuario
    terreno = punto_acceso.terreno
    if usuario is None or not solicitante.activo:
        raise InvitacionNoAutorizada()
    if not (usuario.is_superuser or terreno.administrador_id == solicitante.pk):
        es_propietario_admin = viviendas_administradas(solicitante).filter(terreno=terreno).exists()
        if not es_propietario_admin or not puede_acceder(solicitante, punto_acceso)["permitido"]:
            raise InvitacionNoAutorizada()
    duracion = terreno.duracion_invitacion_minutos
    if not punto_acceso.activo or not DURACION_INVITACION_MINIMA <= duracion <= DURACION_INVITACION_MAXIMA:
        raise InvitacionInvalida("El punto o su duración predeterminada no están disponibles.")
    nombre = nombre_invitado if nombre_invitado is not None else (str(invitado)[:200] if invitado else "")
    if not nombre.strip():
        raise InvitacionInvalida("El nombre del invitado es obligatorio.")
    ahora = ahora or timezone.now()
    invitacion = Invitacion(
        solicitante=solicitante,
        invitado=invitado,
        nombre_invitado=nombre.strip(),
        punto_acceso=punto_acceso,
        codigo_qr=Invitacion.generar_codigo_unico(),
        emitida_en=ahora,
        expira_en=ahora + timedelta(minutes=duracion),
    )
    invitacion.full_clean()
    invitacion.save()
    return invitacion


def verificar_pendiente(invitacion, ahora):
    if invitacion.estado == Invitacion.Estado.USADA:
        raise InvitacionUsada()
    if invitacion.estado == Invitacion.Estado.REVOCADA:
        raise InvitacionInvalida("La invitación está revocada.")
    if invitacion.estado == Invitacion.Estado.EXPIRADA or invitacion.expira_en <= ahora:
        raise InvitacionExpirada()
    if invitacion.estado != Invitacion.Estado.PENDIENTE:
        raise InvitacionInvalida("La invitación no está disponible.")


@transaction.atomic
def revocar_invitacion(invitacion, usuario):
    bloqueada = Invitacion.objects.select_for_update().get(pk=invitacion.pk)
    if not puede_administrar_invitacion(usuario, bloqueada):
        raise InvitacionNoAutorizada()
    ahora = timezone.now()
    verificar_pendiente(bloqueada, ahora)
    bloqueada.estado = Invitacion.Estado.REVOCADA
    bloqueada.revocada_en = ahora
    bloqueada.revocada_por = usuario
    Invitacion.objects.filter(pk=bloqueada.pk).update(
        estado=bloqueada.estado, revocada_en=ahora, revocada_por=usuario,
    )
    return bloqueada


@transaction.atomic
def ajustar_duracion(invitacion, duracion, usuario):
    if type(duracion) is not int or not DURACION_INVITACION_MINIMA <= duracion <= DURACION_INVITACION_MAXIMA:
        raise InvitacionInvalida("Duración fuera del intervalo permitido.")
    bloqueada = Invitacion.objects.select_for_update().get(pk=invitacion.pk)
    if not puede_administrar_invitacion(usuario, bloqueada):
        raise InvitacionNoAutorizada()
    ahora = timezone.now()
    verificar_pendiente(bloqueada, ahora)
    vence = bloqueada.emitida_en + timedelta(minutes=duracion)
    if vence <= ahora:
        raise InvitacionInvalida("La nueva duración debe mantener la invitación vigente.")
    if vence == bloqueada.expira_en:
        return bloqueada
    duracion_anterior = bloqueada.duracion_minutos
    bloqueada.expira_en = vence
    Invitacion.objects.filter(pk=bloqueada.pk).update(expira_en=vence)
    HistorialDuracionTerreno.objects.create(
        terreno_id=bloqueada.punto_acceso.terreno_id,
        invitacion=bloqueada,
        duracion_anterior_minutos=duracion_anterior,
        duracion_nueva_minutos=duracion,
        cambiado_por=usuario,
        cambiado_en=ahora,
    )
    return bloqueada


def auditar_duracion_terreno(terreno, anterior, usuario):
    if anterior != terreno.duracion_invitacion_minutos:
        HistorialDuracionTerreno.objects.create(
            terreno=terreno,
            duracion_anterior_minutos=anterior,
            duracion_nueva_minutos=terreno.duracion_invitacion_minutos,
            cambiado_por=usuario,
        )


def consumir_invitacion_bloqueada(invitacion, punto_acceso, ahora=None):
    """Consume dentro de la transacción que ya bloqueó la invitación."""
    ahora = ahora or timezone.now()
    if invitacion.punto_acceso_id != punto_acceso.pk:
        raise PuntoAccesoIncorrecto()
    if not punto_acceso.activo:
        raise InvitacionInvalida("Punto de acceso deshabilitado.")
    verificar_pendiente(invitacion, ahora)
    actualizado = Invitacion.objects.filter(
        pk=invitacion.pk, estado=Invitacion.Estado.PENDIENTE, expira_en__gt=ahora,
    ).update(estado=Invitacion.Estado.USADA, usada_en=ahora)
    if actualizado != 1:
        raise InvitacionUsada()
    invitacion.estado = Invitacion.Estado.USADA
    invitacion.usada_en = ahora
    return invitacion


@transaction.atomic
def canjear_invitacion(*, codigo, punto_acceso, ahora=None):
    try:
        invitacion = Invitacion.objects.select_for_update().get(codigo_qr=codigo)
    except Invitacion.DoesNotExist as exc:
        raise InvitacionNoEncontrada() from exc
    return consumir_invitacion_bloqueada(invitacion, punto_acceso, ahora=ahora)
