from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework.permissions import BasePermission, SAFE_METHODS

from accesos.models import AutorizacionAcceso

from .models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PuntoAcceso,
    Terreno,
    Vivienda,
)


Tipo = AsignacionVivienda.TipoParticipacion
PARTICIPANTES = (Tipo.ARRENDATARIO, Tipo.RESIDENTE)


def persona_vinculada(usuario):
    return getattr(usuario, "persona", None) if usuario.is_authenticated else None


def obtener_persona(usuario):
    persona = persona_vinculada(usuario)
    return persona if persona and persona.activo else None


def asignaciones_vigentes(persona):
    hoy = timezone.localdate()
    return persona.asignaciones_vivienda.filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy),
        activa=True, fecha_inicio__lte=hoy,
    )


def terrenos_administrados(persona):
    return persona.terrenos_administrados.all()


def asignaciones_terreno_vigentes(persona):
    hoy = timezone.localdate()
    return persona.asignaciones_terreno.filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy),
        activa=True,
        fecha_inicio__lte=hoy,
    )


def viviendas_administradas(persona):
    asignaciones = asignaciones_vigentes(persona).filter(tipo_participacion=Tipo.PROPIETARIO_ADMIN)
    return Vivienda.objects.filter(pk__in=asignaciones.values("vivienda_id"))


def viviendas_asociadas(persona):
    return Vivienda.objects.filter(pk__in=asignaciones_vigentes(persona).values("vivienda_id"))


def terrenos_visibles(persona):
    return Terreno.objects.filter(
        Q(administrador=persona)
        | Q(pk__in=viviendas_asociadas(persona).values("terreno_id"))
        | Q(pk__in=asignaciones_terreno_vigentes(persona).values("terreno_id"))
    )


class PermisoPropiedadesBase(BasePermission):
    message = "No tienes permisos sobre este recurso."
    alcance_creacion = None

    def has_permission(self, request, view):
        if request.user.is_authenticated and request.user.is_superuser:
            return True
        persona = obtener_persona(request.user)
        if persona is None:
            return False
        if view.action == "create":
            return self.alcance_creacion is not None and self.alcance_creacion(persona).exists()
        return True

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        persona = obtener_persona(request.user)
        if request.method in SAFE_METHODS:
            return self.visibles(persona).filter(pk=obj.pk).exists()
        return self.puede_modificar(persona, obj, view.action)


class PermisoTerreno(PermisoPropiedadesBase):
    visibles = staticmethod(terrenos_visibles)

    def puede_modificar(self, persona, obj, action):
        return action != "destroy" and obj.administrador_id == persona.pk

    def permite_datos(self, persona, obj, datos):
        return obj is not None and datos.get("administrador", persona) == persona


class PermisoVivienda(PermisoPropiedadesBase):
    alcance_creacion = staticmethod(terrenos_administrados)

    def visibles(self, persona):
        return Vivienda.objects.filter(
            Q(terreno__administrador=persona) | Q(pk__in=viviendas_asociadas(persona))
        )

    def puede_modificar(self, persona, obj, action):
        return obj.terreno.administrador_id == persona.pk or (
            action != "destroy" and viviendas_administradas(persona).filter(pk=obj.pk).exists()
        )

    def permite_datos(self, persona, obj, datos):
        destino = datos.get("terreno", obj.terreno if obj else None)
        if obj is None or obj.terreno.administrador_id == persona.pk:
            return destino is not None and destino.administrador_id == persona.pk
        return all(valor == getattr(obj, campo) for campo, valor in datos.items() if campo != "descripcion")


class PermisoPuntoAcceso(PermisoPropiedadesBase):
    alcance_creacion = staticmethod(terrenos_administrados)

    def visibles(self, persona):
        return PuntoAcceso.objects.filter(terreno__in=terrenos_visibles(persona))

    def puede_modificar(self, persona, obj, action):
        return obj.terreno.administrador_id == persona.pk

    def permite_datos(self, persona, obj, datos):
        terreno = datos.get("terreno", obj.terreno if obj else None)
        return terreno is not None and terreno.administrador_id == persona.pk


class PermisoAsignacionVivienda(PermisoPropiedadesBase):
    alcance_creacion = staticmethod(viviendas_administradas)

    def visibles(self, persona):
        return AsignacionVivienda.objects.filter(
            Q(pk__in=asignaciones_vigentes(persona)) |
            Q(vivienda__in=viviendas_administradas(persona), tipo_participacion__in=PARTICIPANTES)
        )

    def puede_modificar(self, persona, obj, action):
        return obj.tipo_participacion in PARTICIPANTES and viviendas_administradas(persona).filter(
            pk=obj.vivienda_id
        ).exists()

    def permite_datos(self, persona, obj, datos):
        vivienda = datos.get("vivienda", obj.vivienda if obj else None)
        tipo = datos.get("tipo_participacion", obj.tipo_participacion if obj else None)
        return tipo in PARTICIPANTES and vivienda is not None and viviendas_administradas(persona).filter(
            pk=vivienda.pk
        ).exists()


class PermisoAsignacionTerreno(PermisoPropiedadesBase):
    alcance_creacion = staticmethod(terrenos_administrados)

    def visibles(self, persona):
        return AsignacionTerreno.objects.filter(
            Q(persona=persona)
            | Q(terreno__administrador=persona)
        )

    def puede_modificar(self, persona, obj, action):
        return obj.terreno.administrador_id == persona.pk

    def permite_datos(self, persona, obj, datos):
        terreno = datos.get("terreno", obj.terreno if obj else None)
        return terreno is not None and terreno.administrador_id == persona.pk


class PermisoPermisoAcceso(PermisoPropiedadesBase):
    def has_permission(self, request, view):
        return request.user.is_superuser or obtener_persona(request.user) is not None

    def permisos_en_viviendas(self, persona):
        hoy = timezone.localdate()
        return AsignacionVivienda.objects.filter(
            vivienda__in=viviendas_administradas(persona),
            activa=True,
            fecha_inicio__lte=hoy,
        ).filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy))

    def visibles(self, persona):
        asignaciones = self.permisos_en_viviendas(persona)
        return AutorizacionAcceso.objects.filter(
            Q(persona=persona) | Q(acceso__terreno__administrador=persona)
            | Q(requiere_asignacion=True) & Q(Exists(asignaciones.filter(
                persona_id=OuterRef("persona_id"), vivienda__terreno_id=OuterRef("acceso__terreno_id"),
            ))),
        )

    def puede_modificar(self, persona, obj, action):
        return self.permite_datos(persona, obj, {})

    def permite_datos(self, persona, obj, datos):
        acceso = datos.get("acceso", obj.acceso if obj else None)
        if acceso is None:
            return False
        if acceso.terreno.administrador_id == persona.pk:
            return True
        titular = datos.get("persona", obj.persona if obj else None)
        return (
            titular is not None and titular.pk != persona.pk
            and (obj is None or obj.requiere_asignacion)
            and self.permisos_en_viviendas(persona).filter(
                persona=titular, vivienda__terreno_id=acceso.terreno_id,
            ).exists()
        )
