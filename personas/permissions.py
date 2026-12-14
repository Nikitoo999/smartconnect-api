
from rest_framework.permissions import BasePermission, SAFE_METHODS


def es_operador(usuario):
    """Devuelve True si el usuario pertenece al grupo Django 'Operador'.

    El Operador es un rol de consulta delimitado: no otorga acceso global
    ni permite gestionar propiedades ajenas. Se implementa con el mecanismo
    de grupos de Django para evitar convertir roles contextuales en roles
    globales.
    """
    if not usuario or not usuario.is_authenticated:
        return False
    return usuario.groups.filter(name="Operador").exists()


class PermisoPersona(BasePermission):

    message = "No tienes permisos para realizar esta operacion."

    def has_permission(self, request, view):

        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        if request.method in SAFE_METHODS:
            # Superusuario puede listar y consultar cualquier detalle.
            # El Operador solo consulta su propio detalle (sin alcance global).
            # Cualquier usuario autenticado puede consultar su propio detalle.
            if view.action == "list":
                return request.user.is_superuser
            if view.action == "retrieve":
                return True
            return False

        return False

    def has_object_permission(self, request, view, obj):

        if request.user.is_superuser:
            return True

        if request.method in SAFE_METHODS:
            # El Operador solo consulta su propio perfil activo, sin alcance global.
            if es_operador(request.user):
                return obj.activo and obj.usuario_id == request.user.id
            return (
                obj.activo
                and obj.usuario_id == request.user.id
            )

        return False


class PermisoRelacionPersonal(BasePermission):

    message = "No tienes permisos para gestionar relaciones personales."

    def has_permission(self, request, view):

        return (
            request.user.is_authenticated
            and request.user.is_superuser
        )
