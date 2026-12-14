from django.contrib import admin

from .models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PermisoAcceso,
    PuntoAcceso,
    Terreno,
    Vivienda,
)


@admin.register(Terreno)
class TerrenoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nombre",
        "direccion",
        "administrador",
        "duracion_invitacion_minutos",
    )
    list_filter = ("administrador",)
    search_fields = (
        "nombre",
        "direccion",
        "administrador__nombre",
        "administrador__apellido",
    )
    ordering = ("id",)


@admin.register(Vivienda)
class ViviendaAdmin(admin.ModelAdmin):
    list_display = ("id", "terreno", "tipo", "identificador")
    list_filter = ("terreno", "tipo")
    search_fields = ("identificador",)

@admin.register(PuntoAcceso)
class PuntoAccesoAdmin(admin.ModelAdmin):
    list_display = ("id", "terreno", "nombre", "tipo", "activo")
    list_filter = ("terreno", "tipo", "activo")
    search_fields = ("nombre",)


@admin.register(AsignacionVivienda)
class AsignacionViviendaAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "persona",
        "vivienda",
        "tipo_participacion",
        "fecha_inicio",
        "fecha_fin",
        "activa",
    )
    list_filter = ("tipo_participacion", "activa", "vivienda__terreno")
    search_fields = (
        "persona__nombre",
        "persona__apellido",
        "vivienda__identificador",
    )
    ordering = ("-fecha_inicio", "id")


@admin.register(AsignacionTerreno)
class AsignacionTerrenoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "persona",
        "terreno",
        "fecha_inicio",
        "fecha_fin",
        "activa",
    )
    list_filter = ("activa", "terreno")
    search_fields = ("persona__nombre", "persona__apellido", "terreno__nombre")
    ordering = ("-fecha_inicio", "id")


@admin.register(PermisoAcceso)
class PermisoAccesoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "persona",
        "punto_acceso",
        "estado",
        "vigente_desde",
        "vigente_hasta",
    )
    list_filter = ("estado", "punto_acceso__terreno")
    search_fields = (
        "persona__nombre",
        "persona__apellido",
        "punto_acceso__nombre",
    )
    ordering = ("-vigente_desde", "id")
