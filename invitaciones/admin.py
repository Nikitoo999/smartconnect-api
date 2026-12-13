from django.contrib import admin

from .models import Invitacion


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
