from django.db.models import Q
from django.utils import timezone

from .models import AutorizacionAcceso, IntentoAcceso


def registrar_intento(persona, acceso):
    instante = timezone.now()
    hoy = timezone.localdate(instante)
    resultado = IntentoAcceso.Resultado.DENEGADO
    if not acceso.activo:
        motivo = "Punto de acceso deshabilitado"
    elif AutorizacionAcceso.objects.filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy),
        persona=persona, acceso=acceso, activa=True, fecha_inicio__lte=hoy,
    ).exists():
        resultado = IntentoAcceso.Resultado.PERMITIDO
        motivo = "Autorización vigente"
    else:
        motivo = "No existe una autorización vigente"
    return IntentoAcceso.objects.create(persona=persona, acceso=acceso, terreno_id=acceso.terreno_id,
                                        fecha=instante, resultado=resultado, motivo=motivo)
