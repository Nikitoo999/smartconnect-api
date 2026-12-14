from django.db.models import Q
from django.utils import timezone

from .models import AutorizacionAcceso, IntentoAcceso


def puede_acceder(persona, acceso):
    """Evalúa una autorización explícita y vigente para la persona y el punto."""
    if persona is None:
        return {"permitido": False, "motivo": "Persona inexistente"}
    if not persona.activo:
        return {"permitido": False, "motivo": "Persona inactiva"}
    if acceso is None or not acceso.activo:
        return {"permitido": False, "motivo": "Punto de acceso deshabilitado"}

    hoy = timezone.localdate()
    vigente = AutorizacionAcceso.objects.filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy),
        persona=persona,
        acceso=acceso,
        activa=True,
        fecha_inicio__lte=hoy,
    ).exists()
    if vigente:
        return {"permitido": True, "motivo": "Persona autorizada"}
    return {"permitido": False, "motivo": "No existe una autorización vigente"}


def registrar_intento(
    persona=None,
    acceso=None,
    *,
    medio=None,
    resultado=None,
    motivo=None,
    invitado="",
    solicitante=None,
):
    """Persiste una decisión interna. La firma de dos argumentos admite usos legados."""
    if acceso is None:
        raise ValueError("acceso es requerido.")

    if medio is None and resultado is None and motivo is None and invitado == "" and solicitante is None:
        decision = puede_acceder(persona, acceso)
        medio = IntentoAcceso.Medio.LEGADO
        resultado = (
            IntentoAcceso.Resultado.PERMITIDO
            if decision["permitido"]
            else IntentoAcceso.Resultado.DENEGADO
        )
        motivo = decision["motivo"]
    else:
        if medio not in (IntentoAcceso.Medio.UID, IntentoAcceso.Medio.MOVIL, IntentoAcceso.Medio.QR):
            raise ValueError("El medio debe ser uid, movil o qr.")
        if resultado not in IntentoAcceso.Resultado.values:
            raise ValueError("El resultado debe ser permitido o denegado.")
        if not isinstance(motivo, str) or not motivo.strip() or len(motivo) > 100:
            raise ValueError("El motivo debe tener entre 1 y 100 caracteres.")
        if not isinstance(invitado, str) or len(invitado) > 200:
            raise ValueError("El nombre del invitado admite hasta 200 caracteres.")

    return IntentoAcceso.objects.create(
        persona=persona,
        acceso=acceso,
        terreno_id=acceso.terreno_id,
        medio=medio,
        resultado=resultado,
        motivo=motivo,
        invitado=invitado,
        solicitante=solicitante,
    )
