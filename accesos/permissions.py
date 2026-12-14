from rest_framework.permissions import BasePermission, SAFE_METHODS

from propiedades.permissions import (
    obtener_persona,
    terrenos_administrados,
)


def es_administrador_terreno(usuario):
    """Devuelve True si el usuario es superusuario o administra al menos un terreno."""
    if not usuario or not usuario.is_authenticated:
        return False
    if usuario.is_superuser:
        return True
    persona = obtener_persona(usuario)
    if persona is None:
        return False
    return terrenos_administrados(persona).exists()


def terrenos_de(usuario):
    """Devuelve los terrenos que administra el usuario, o ninguno si no aplica."""
    if not usuario or not usuario.is_authenticated:
        from propiedades.models import Terreno
        return Terreno.objects.none()
    if usuario.is_superuser:
        from propiedades.models import Terreno
        return Terreno.objects.all()
    persona = obtener_persona(usuario)
    if persona is None:
        from propiedades.models import Terreno
        return Terreno.objects.none()
    return terrenos_administrados(persona)


class PermisoCredencial(BasePermission):
    message = "No tienes permisos para gestionar credenciales."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        if request.method in SAFE_METHODS:
            return es_administrador_terreno(request.user)
        return es_administrador_terreno(request.user)

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if not request.user.is_authenticated:
            return False
        persona = obtener_persona(request.user)
        if persona is None:
            return False
        # Administrador de terreno: solo credenciales de personas en sus terrenos
        # Si no hay AsignacionTerreno de Carlos, denegar por defecto (sin acceso global)
        try:
            from propiedades.models import AsignacionVivienda
            asignaciones = AsignacionVivienda.objects.filter(
                persona=obj.persona,
                activa=True,
            )
            terrenos_persona = set()
            for asignacion in asignaciones:
                terrenos_persona.add(asignacion.vivienda.terreno_id)
            terrenos_admin = set(terrenos_de(request.user).values_list("id", flat=True))
            return bool(terrenos_persona & terrenos_admin)
        except ImportError:
            # AsignacionTerreno no existe aún (pendiente de Carlos), denegar por defecto
            return False


class PermisoDispositivoAcceso(BasePermission):
    message = "No tienes permisos para gestionar dispositivos de acceso."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        if request.method in SAFE_METHODS:
            return es_administrador_terreno(request.user)
        # Para creación (POST), validar que el acceso esté en los terrenos del usuario
        if request.method == "POST":
            if not es_administrador_terreno(request.user):
                return False
            acceso_id = request.data.get("acceso")
            if acceso_id is None:
                return False
            try:
                from propiedades.models import PuntoAcceso
                acceso = PuntoAcceso.objects.filter(pk=acceso_id).first()
                if acceso is None:
                    return False
                return acceso.terreno_id in set(
                    terrenos_de(request.user).values_list("id", flat=True)
                )
            except (ValueError, TypeError):
                return False
        return es_administrador_terreno(request.user)

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if not request.user.is_authenticated:
            return False
        # Administrador de terreno: solo dispositivos de accesos en sus terrenos
        return obj.acceso.terreno_id in set(
            terrenos_de(request.user).values_list("id", flat=True)
        )