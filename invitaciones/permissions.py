from django.db.models import Q
from rest_framework.permissions import BasePermission

from propiedades.permissions import viviendas_administradas
from propiedades.services.autorizacion import puede_gestionar


class PermisoInvitacion(BasePermission):
    message = "No tienes permisos para gestionar esta invitación."

    def has_permission(self, request, view):
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        persona = getattr(request.user, "persona", None)
        if persona is None or not persona.activo:
            return False
        return (
            obj.solicitante_id == persona.pk
            or puede_gestionar(
                request.user,
                terreno=obj.punto_acceso.terreno,
            )
        )


def invitaciones_visibles(persona):
    from .models import Invitacion

    return Invitacion.objects.filter(
        Q(solicitante=persona)
        | Q(punto_acceso__terreno__administrador=persona)
        | Q(
            punto_acceso__terreno_id__in=viviendas_administradas(
                persona
            ).values("terreno_id")
        )
    ).distinct()
