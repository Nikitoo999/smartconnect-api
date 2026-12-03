from django.contrib import admin

from propiedades.permissions import obtener_persona
from .models import AutorizacionAcceso, IntentoAcceso


@admin.register(AutorizacionAcceso)
class AutorizacionAdmin(admin.ModelAdmin):
    list_display = ("persona", "acceso", "activa", "fecha_inicio", "fecha_fin")
    list_filter = ("activa",)
    search_fields = ("persona__identificador", "acceso__nombre")


@admin.register(IntentoAcceso)
class IntentoAdmin(admin.ModelAdmin):
    list_display = ("persona", "acceso", "terreno", "fecha", "resultado", "motivo")
    list_filter = ("resultado", "fecha")
    search_fields = ("persona__identificador", "acceso__nombre", "motivo")

    def get_queryset(self, request):
        historial = super().get_queryset(request)
        if request.user.is_superuser:
            return historial
        persona = obtener_persona(request.user)
        return historial.visible_para(persona) if persona else historial.none()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
