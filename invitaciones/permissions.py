from django.db.models import Q
from rest_framework.permissions import BasePermission

from propiedades.permissions import obtener_persona

from .models import Invitacion


class PermisoInvitacion(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_superuser or obtener_persona(request.user) is not None


def invitaciones_visibles(usuario):
    queryset = Invitacion.objects.all()
    if usuario.is_superuser:
        return queryset
    persona = obtener_persona(usuario)
    if persona is None:
        return queryset.none()
    return queryset.filter(Q(solicitante=persona) | Q(punto_acceso__terreno__administrador=persona))


def puede_administrar_invitacion(usuario, invitacion):
    persona = obtener_persona(usuario)
    return usuario.is_superuser or persona is not None and (
        invitacion.solicitante_id == persona.pk
        or invitacion.punto_acceso.terreno.administrador_id == persona.pk
    )
