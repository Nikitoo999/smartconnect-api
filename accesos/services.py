from django.db.models import Q
from django.utils import timezone

from propiedades.models import AsignacionTerreno, AsignacionVivienda

from .models import AutorizacionAcceso, Credencial, IntentoAcceso


def puede_acceder(persona, acceso, ahora=None):
    """Evalúa una autorización explícita y vigente para la persona y el punto."""
    if persona is None:
        return {"permitido": False, "motivo": "Persona inexistente"}
    if not persona.activo:
        return {"permitido": False, "motivo": "Persona inactiva"}
    if acceso is None or not acceso.activo:
        return {"permitido": False, "motivo": "Punto de acceso deshabilitado"}

    ahora = ahora or timezone.now()
    vigentes = AutorizacionAcceso.objects.filter(
        Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gte=ahora),
        persona=persona,
        acceso=acceso,
        estado=AutorizacionAcceso.Estado.ACTIVO,
        vigente_desde__lte=ahora,
    )
    if vigentes.filter(requiere_asignacion=False).exists():
        return {"permitido": True, "motivo": "Persona autorizada"}
    if vigentes.filter(requiere_asignacion=True).exists():
        hoy = timezone.localdate(ahora)
        vigente = Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)
        asignaciones = {"persona": persona, "activa": True, "fecha_inicio__lte": hoy}
        if (
            AsignacionTerreno.objects.filter(vigente, terreno_id=acceso.terreno_id, **asignaciones).exists()
            or AsignacionVivienda.objects.filter(vigente, vivienda__terreno_id=acceso.terreno_id, **asignaciones).exists()
        ):
            return {"permitido": True, "motivo": "Persona autorizada"}
    return {"permitido": False, "motivo": "No existe una autorización vigente"}


def evaluar_uid(uid, acceso):
    """Devuelve el titular identificado y la decisión para un UID normalizado."""
    credencial = Credencial.objects.select_related("persona").filter(uid=uid).first()
    persona = credencial.persona if credencial else None
    if not acceso.activo:
        return persona, {"permitido": False, "motivo": "Punto de acceso deshabilitado"}
    if credencial is None:
        return persona, {"permitido": False, "motivo": "UID desconocido"}
    if credencial.estado == Credencial.Estado.BLOQUEADA:
        return persona, {"permitido": False, "motivo": "Credencial bloqueada"}
    return persona, puede_acceder(persona, acceso)


def registrar_intento(
    persona=None,
    acceso=None,
    *,
    medio=None,
    resultado=None,
    motivo=None,
    invitado="",
    solicitante=None,
    invitacion=None,
):
    """Persiste una decisión interna. La firma de dos argumentos admite usos legados."""
    if acceso is None:
        raise ValueError("acceso es requerido.")

    if medio is None and resultado is None and motivo is None and invitado == "" and solicitante is None and invitacion is None:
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
        invitacion=invitacion,
    )
