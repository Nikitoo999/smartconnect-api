from django.contrib import admin
from django.db.models import Q

from propiedades.permissions import obtener_persona

from .models import HistorialDuracionTerreno, Invitacion
from .permissions import invitaciones_visibles


class AuditoriaSoloLectura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Invitacion)
class InvitacionAdmin(AuditoriaSoloLectura):
    list_display = (
        "id",
        "solicitante",
        "nombre_invitado",
        "punto_acceso",
        "estado",
        "emitida_en",
        "expira_en",
        "usada_en",
    )
    list_filter = ("estado", "punto_acceso__terreno")
    search_fields = (
        "solicitante__nombre",
        "nombre_invitado",
        "punto_acceso__nombre",
    )
    ordering = ("-emitida_en", "id")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(pk__in=invitaciones_visibles(request.user))


@admin.register(HistorialDuracionTerreno)
class HistorialDuracionTerrenoAdmin(AuditoriaSoloLectura):
    list_display = (
        "id",
        "terreno",
        "invitacion",
        "duracion_anterior_minutos",
        "duracion_nueva_minutos",
        "cambiado_por",
        "cambiado_en",
    )
    list_filter = ("terreno",)
    ordering = ("-cambiado_en", "id")

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        persona = obtener_persona(request.user)
        if persona is None:
            return queryset.none()
        return queryset.filter(
            Q(terreno__administrador=persona) | Q(invitacion__in=invitaciones_visibles(request.user)),
        )
