from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import BasePermission

from personas.models import Persona
from propiedades.models import AsignacionTerreno, AsignacionVivienda, PuntoAcceso, Terreno
from propiedades.permissions import obtener_persona, terrenos_administrados


def terrenos_de(usuario):
    if usuario.is_superuser:
        return Terreno.objects.all()
    persona = obtener_persona(usuario)
    return terrenos_administrados(persona) if persona else Terreno.objects.none()


def titulares_gestionables(usuario):
    if usuario.is_superuser:
        return Persona.objects.all()
    hoy = timezone.localdate()
    terrenos = terrenos_de(usuario)
    vigente = Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)
    viviendas = AsignacionVivienda.objects.filter(
        vigente, vivienda__terreno__in=terrenos, activa=True, fecha_inicio__lte=hoy,
    )
    trabajadores = AsignacionTerreno.objects.filter(
        vigente, terreno__in=terrenos, activa=True, fecha_inicio__lte=hoy,
    )
    return Persona.objects.filter(
        Q(pk__in=viviendas.values("persona_id")) | Q(pk__in=trabajadores.values("persona_id")),
    )


def puntos_gestionables(usuario):
    return PuntoAcceso.objects.filter(terreno__in=terrenos_de(usuario))


class PermisoGestionLectores(BasePermission):
    message = "No tienes permisos para gestionar credenciales o dispositivos."

    def has_permission(self, request, view):
        return request.user.is_superuser or terrenos_de(request.user).exists()
