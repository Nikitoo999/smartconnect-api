from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from propiedades.services.autorizacion import puede_gestionar

from .models import HistorialDuracionTerreno, Invitacion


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


def crear_invitacion(*, solicitante, invitado, punto_acceso, ahora=None):
    if not puede_gestionar(
        solicitante.usuario,
        terreno=punto_acceso.terreno,
    ):
        raise InvitacionNoAutorizada()
    ahora = ahora or timezone.now()
    expira_en = ahora + timedelta(
        minutes=punto_acceso.terreno.duracion_invitacion_minutos
    )
    invitacion = Invitacion(
        solicitante=solicitante,
        invitado=invitado,
        punto_acceso=punto_acceso,
        codigo_qr=Invitacion.generar_codigo_unico(),
        emitida_en=ahora,
        expira_en=expira_en,
    )
    invitacion.full_clean()
    invitacion.save()
    return invitacion


def revocar_invitacion(invitacion, ahora=None):
    ahora = ahora or timezone.now()
    with transaction.atomic():
        bloqueada = Invitacion.objects.select_for_update().get(pk=invitacion.pk)
        if bloqueada.estado == Invitacion.Estado.USADA:
            raise InvitacionUsada()
        if bloqueada.estado == Invitacion.Estado.REVOCADA:
            raise InvitacionInvalida()
        if bloqueada.expira_en <= ahora:
            bloqueada.estado = Invitacion.Estado.EXPIRADA
            bloqueada.save(update_fields=["estado"])
            raise InvitacionExpirada()
        bloqueada.estado = Invitacion.Estado.REVOCADA
        bloqueada.save(update_fields=["estado"])
        return bloqueada


def canjear_invitacion(*, codigo, punto_acceso, ahora=None):
    ahora = ahora or timezone.now()
    with transaction.atomic():
        try:
            invitacion = Invitacion.objects.select_for_update().get(
                codigo_qr=codigo
            )
        except Invitacion.DoesNotExist as exc:
            raise InvitacionNoEncontrada() from exc

        if invitacion.punto_acceso_id != punto_acceso.pk:
            raise PuntoAccesoIncorrecto()
        if not punto_acceso.activo:
            raise InvitacionInvalida()
        if invitacion.estado == Invitacion.Estado.USADA:
            raise InvitacionUsada()
        if invitacion.estado == Invitacion.Estado.REVOCADA:
            raise InvitacionInvalida()
        if invitacion.expira_en <= ahora:
            invitacion.estado = Invitacion.Estado.EXPIRADA
            invitacion.save(update_fields=["estado"])
            raise InvitacionExpirada()
        if invitacion.estado != Invitacion.Estado.PENDIENTE:
            raise InvitacionInvalida()

        actualizado = Invitacion.objects.filter(
            pk=invitacion.pk,
            estado=Invitacion.Estado.PENDIENTE,
        ).update(
            estado=Invitacion.Estado.USADA,
            usada_en=ahora,
        )
        if actualizado != 1:
            raise InvitacionUsada()
        invitacion.estado = Invitacion.Estado.USADA
        invitacion.usada_en = ahora
        return invitacion


def actualizar_duracion_terreno(
    *,
    terreno,
    duracion_anterior,
    cambiado_por,
    ahora=None,
):
    ahora = ahora or timezone.now()
    duracion_nueva = terreno.duracion_invitacion_minutos
    if duracion_anterior == duracion_nueva:
        return
    with transaction.atomic():
        terreno_bloqueado = type(terreno).objects.select_for_update().get(pk=terreno.pk)
        Invitacion.objects.filter(
            punto_acceso__terreno=terreno_bloqueado,
            estado=Invitacion.Estado.PENDIENTE,
            expira_en__gt=ahora,
        ).update(
            expira_en=F("emitida_en")
            + timedelta(minutes=duracion_nueva)
        )
        HistorialDuracionTerreno.objects.create(
            terreno=terreno_bloqueado,
            duracion_anterior_minutos=duracion_anterior,
            duracion_nueva_minutos=duracion_nueva,
            cambiado_por=cambiado_por,
            cambiado_en=ahora,
        )
