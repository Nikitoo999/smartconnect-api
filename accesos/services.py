from django.db.models import Q
from django.utils import timezone

from .models import AutorizacionAcceso, IntentoAcceso


def puede_acceder(persona, acceso):
    """
    Determina si una persona tiene autorización vigente para un punto de acceso.

    Retorna una decisión estructurada:
        {"permitido": bool, "motivo": str}

    Comprueba:
        1. Persona activa.
        2. Punto de acceso activo.
        3. Autorización vigente (fecha_inicio, fecha_fin).
        4. Relación persona-acceso específica.
    """
    if persona is None or not persona.activo:
        return {"permitido": False, "motivo": "Persona inactiva o inexistente"}

    if acceso is None or not acceso.activo:
        return {"permitido": False, "motivo": "Punto de acceso deshabilitado"}

    hoy = timezone.localdate()
    autorizacion = AutorizacionAcceso.objects.filter(
        persona=persona,
        acceso=acceso,
        activa=True,
        fecha_inicio__lte=hoy,
    ).filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)
    ).first()

    if autorizacion:
        return {"permitido": True, "motivo": "Autorización vigente"}

    return {"permitido": False, "motivo": "No existe una autorización vigente"}


def registrar_intento(
    persona=None,
    acceso=None,
    medio=IntentoAcceso.Medio.UID,
    resultado=IntentoAcceso.Resultado.DENEGADO,
    motivo="",
    invitacion=None,
    invitado=None,
    solicitante=None,
):
    """
    Registra un intento de acceso en el historial.

    Compatible con la firma anterior registrar_intento(persona, acceso).
    Cuando se usa la firma antigua, el resultado y motivo se calculan
    automáticamente mediante puede_acceder.

    La fecha es generada por el servidor. El terreno se obtiene del acceso.

    Parámetros:
        persona: Persona (opcional, para retrocompatibilidad es el primer parámetro)
        acceso: PuntoAcceso (requerido)
        medio: str ("uid", "movil", "qr")
        resultado: str ("permitido", "denegado")
        motivo: str (generado por el servidor)
        invitacion: referencia a invitación (opcional)
        invitado: datos del invitado (opcional)
        solicitante: usuario solicitante (opcional)
    """
    if acceso is None:
        raise ValueError("acceso es requerido.")

    # Si se usa la firma antigua (sin medio/resultado/motivo explícitos),
    # calcular automáticamente mediante puede_acceder.
    if (
        resultado == IntentoAcceso.Resultado.DENEGADO
        and motivo == ""
        and medio == IntentoAcceso.Medio.UID
    ):
        if persona is not None and persona.activo:
            decision = puede_acceder(persona, acceso)
            resultado = (
                IntentoAcceso.Resultado.PERMITIDO
                if decision["permitido"]
                else IntentoAcceso.Resultado.DENEGADO
            )
            motivo = decision["motivo"]
        elif persona is not None and not persona.activo:
            resultado = IntentoAcceso.Resultado.DENEGADO
            motivo = "Persona inactiva"
        else:
            resultado = IntentoAcceso.Resultado.DENEGADO
            motivo = "Persona inactiva o inexistente"

    instante = timezone.now()
    return IntentoAcceso.objects.create(
        persona=persona,
        acceso=acceso,
        terreno_id=acceso.terreno_id,
        fecha=instante,
        medio=medio,
        resultado=resultado,
        motivo=motivo,
    )
