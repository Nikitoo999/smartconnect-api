from django.db.models import Q
from django.utils import timezone

from propiedades.models import (
    AsignacionVivienda,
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
    from accesos.services import puede_acceder

    return puede_acceder(persona, punto_acceso, ahora=ahora)["permitido"]
