from django.contrib import admin

from propiedades.permissions import obtener_persona
from .models import AutorizacionAcceso, IntentoAcceso, Credencial, DispositivoAcceso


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


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
    list_display = ("uid", "persona", "estado", "fecha_creacion")
    list_filter = ("estado", "fecha_creacion")
    search_fields = ("uid", "persona__identificador", "persona__nombre", "persona__apellido")
    ordering = ("-fecha_creacion",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        persona = obtener_persona(request.user)
        if persona is None:
            return qs.none()
        try:
            from propiedades.models import AsignacionVivienda
            personas_en_alcance = AsignacionVivienda.objects.filter(
                activa=True,
            ).values_list("persona_id", flat=True).distinct()
            return qs.filter(persona_id__in=personas_en_alcance)
        except ImportError:
            return qs.none()

    def has_delete_permission(self, request, obj=None):
        # Preferir desactivación sobre eliminación
        return False


@admin.register(DispositivoAcceso)
class DispositivoAccesoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "identificador", "acceso", "activo", "fecha_creacion")
    list_filter = ("activo", "fecha_creacion")
    search_fields = ("nombre", "identificador", "acceso__nombre")
    ordering = ("-fecha_creacion",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        persona = obtener_persona(request.user)
        if persona is None:
            return qs.none()
        try:
            from propiedades.models import AsignacionVivienda
            terrenos_en_alcance = AsignacionVivienda.objects.filter(
                activa=True,
            ).values_list("vivienda__terreno_id", flat=True).distinct()
            return qs.filter(acceso__terreno_id__in=terrenos_en_alcance)
        except ImportError:
            return qs.none()

    def has_delete_permission(self, request, obj=None):
        # Preferir desactivación sobre eliminación
        return False
