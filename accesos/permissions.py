from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import BasePermission

from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno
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
    return Persona.objects.filter(
        Q(asignaciones_vivienda__fecha_fin__isnull=True)
        | Q(asignaciones_vivienda__fecha_fin__gte=hoy),
        asignaciones_vivienda__vivienda__terreno__in=terrenos_de(usuario),
        asignaciones_vivienda__activa=True,
        asignaciones_vivienda__fecha_inicio__lte=hoy,
    ).distinct()


def puntos_gestionables(usuario):
    return PuntoAcceso.objects.filter(terreno__in=terrenos_de(usuario))


class PermisoGestionLectores(BasePermission):
    message = "No tienes permisos para gestionar credenciales o dispositivos."

    def has_permission(self, request, view):
        return request.user.is_superuser or terrenos_de(request.user).exists()
