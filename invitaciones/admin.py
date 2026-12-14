from django.contrib import admin

from .models import HistorialDuracionTerreno, Invitacion


@admin.register(Invitacion)
class InvitacionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "solicitante",
        "invitado",
        "punto_acceso",
        "estado",
        "emitida_en",
        "expira_en",
        "usada_en",
    )
    list_filter = ("estado", "punto_acceso__terreno")
    search_fields = (
        "codigo_qr",
        "solicitante__nombre",
        "invitado__nombre",
        "punto_acceso__nombre",
    )
    ordering = ("-emitida_en", "id")


@admin.register(HistorialDuracionTerreno)
class HistorialDuracionTerrenoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "terreno",
        "duracion_anterior_minutos",
        "duracion_nueva_minutos",
        "cambiado_por",
        "cambiado_en",
    )
    list_filter = ("terreno",)
    ordering = ("-cambiado_en", "id")
