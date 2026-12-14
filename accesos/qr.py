from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from invitaciones.models import Invitacion
from invitaciones.serializers import CanjeInvitacionSerializer
from invitaciones.services import (
    InvitacionExpirada,
    InvitacionInvalida,
    InvitacionUsada,
    PuntoAccesoIncorrecto,
    consumir_invitacion_bloqueada,
)
from propiedades.models import PuntoAcceso

from .models import IntentoAcceso
from .serializers import SolicitudQR
from .services import registrar_intento


PUNTO_INCORRECTO = "El punto de acceso no corresponde."
RECHAZOS = {
    PuntoAccesoIncorrecto: (400, PUNTO_INCORRECTO),
    InvitacionExpirada: (410, "La invitación está vencida."),
    InvitacionUsada: (409, "La invitación ya fue utilizada."),
    InvitacionInvalida: (409, "La invitación está revocada o no está disponible."),
}


@transaction.atomic
def registrar_canje(codigo, acceso):
    # El bloqueo exterior conserva la fila durante la decisión y el registro.
    invitacion = Invitacion.objects.select_for_update().filter(codigo_qr=codigo).first()
    estado_http = status.HTTP_404_NOT_FOUND
    motivo = "Código de invitación desconocido."
    persona = None
    solicitante = None
    nombre = ""
    if invitacion is not None:
        try:
            consumir_invitacion_bloqueada(invitacion, acceso)
        except tuple(RECHAZOS) as error:
            estado_http, motivo = RECHAZOS[type(error)]
        else:
            estado_http = status.HTTP_200_OK
            motivo = "Acceso autorizado."
        if invitacion.punto_acceso_id == acceso.pk:
            persona = invitacion.invitado
            solicitante = invitacion.solicitante.usuario
            nombre = invitacion.nombre_invitado

    intento = registrar_intento(
        persona=persona,
        acceso=acceso,
        medio=IntentoAcceso.Medio.QR,
        resultado=(IntentoAcceso.Resultado.PERMITIDO if estado_http == 200 else IntentoAcceso.Resultado.DENEGADO),
        motivo=motivo,
        invitado=nombre,
        solicitante=solicitante,
        invitacion=invitacion,
    )
    return intento, estado_http


class AccesoInvitacionView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "canje_qr"

    def post(self, request):
        entrada = SolicitudQR(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso = get_object_or_404(PuntoAcceso, pk=entrada.validated_data["acceso"])
        intento, _ = registrar_canje(entrada.validated_data["codigo_qr"], acceso)
        return Response(
            {
                "intento_id": intento.pk,
                "resultado": intento.resultado,
                "motivo": intento.motivo,
                "persona": None,
                "acceso": {"id": acceso.pk, "nombre": acceso.nombre},
            },
            status=status.HTTP_201_CREATED,
        )


class CanjeAnteriorView(AccesoInvitacionView):
    def post(self, request):
        entrada = CanjeInvitacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso = entrada.validated_data["punto_acceso"]
        intento, estado_http = registrar_canje(entrada.validated_data["codigo"], acceso)
        datos = {"detail": intento.motivo}
        if estado_http == status.HTTP_200_OK:
            datos.update(invitacion=intento.invitacion_id, punto_acceso=acceso.pk)
        return Response(datos, status=estado_http)
