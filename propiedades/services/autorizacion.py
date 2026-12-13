from django.db.models import Q
from django.utils import timezone

from propiedades.models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PermisoAcceso,
    Vivienda,
)


def puede_gestionar(usuario, *, terreno=None, vivienda=None):
    if not usuario.is_authenticated:
        return False
    if usuario.is_superuser:
        return True
    persona = getattr(usuario, "persona", None)
    if persona is None:
        return False
    if not persona.activo:
        return False
    if vivienda is not None:
        if vivienda.terreno.administrador_id == persona.pk:
            return True
        return AsignacionVivienda.objects.filter(
            persona=persona,
            vivienda=vivienda,
            tipo_participacion=(
                AsignacionVivienda.TipoParticipacion.PROPIETARIO_ADMIN
            ),
            activa=True,
            fecha_inicio__lte=timezone.localdate(),
        ).filter(
            Q(fecha_fin__isnull=True)
            | Q(fecha_fin__gte=timezone.localdate())
        ).exists()
    if terreno is not None:
        if terreno.administrador_id == persona.pk:
            return True
        return Vivienda.objects.filter(
            terreno=terreno,
            asignaciones__persona=persona,
            asignaciones__tipo_participacion=(
                AsignacionVivienda.TipoParticipacion.PROPIETARIO_ADMIN
            ),
            asignaciones__activa=True,
            asignaciones__fecha_inicio__lte=timezone.localdate(),
        ).filter(
            Q(asignaciones__fecha_fin__isnull=True)
            | Q(asignaciones__fecha_fin__gte=timezone.localdate())
        ).exists()
    return False


def persona_tiene_acceso(persona, punto_acceso, ahora=None):
    if persona is None or not persona.activo or not punto_acceso.activo:
        return False
    ahora = ahora or timezone.now()
    permiso = PermisoAcceso.objects.filter(
        persona=persona,
        punto_acceso=punto_acceso,
        estado=PermisoAcceso.Estado.ACTIVO,
        vigente_desde__lte=ahora,
    ).filter(Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gte=ahora))
    if not permiso.exists():
        return False
    hoy = timezone.localdate()
    tiene_asignacion = AsignacionTerreno.objects.filter(
        persona=persona,
        terreno_id=punto_acceso.terreno_id,
        activa=True,
        fecha_inicio__lte=hoy,
    ).filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)).exists()
    if tiene_asignacion:
        return True
    return AsignacionVivienda.objects.filter(
        persona=persona,
        vivienda__terreno_id=punto_acceso.terreno_id,
        activa=True,
        fecha_inicio__lte=hoy,
    ).filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)
    ).exists()
