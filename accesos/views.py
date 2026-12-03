from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from propiedades.models import PuntoAcceso
from propiedades.permissions import obtener_persona
from .models import IntentoAcceso
from .serializers import FiltrosHistorial, IntentoSerializer, SolicitudIntento
from .services import registrar_intento


class PaginaHistorial(PageNumberPagination):
    page_size = 10


def persona_activa(user):
    persona = obtener_persona(user)
    if persona is None:
        raise PermissionDenied("Se requiere una persona activa vinculada.")
    return persona


class HistorialView(generics.ListAPIView):
    serializer_class = IntentoSerializer
    pagination_class = PaginaHistorial
    parser_classes = [JSONParser]

    @transaction.atomic
    def post(self, request):
        persona = persona_activa(request.user)
        entrada = SolicitudIntento(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso = get_object_or_404(PuntoAcceso, pk=entrada.validated_data["acceso"])
        intento = registrar_intento(persona, acceso)
        return Response(IntentoSerializer(intento).data, status=status.HTTP_201_CREATED)

    def get_queryset(self):
        usuario = self.request.user
        historial = IntentoAcceso.objects.all()
        if not usuario.is_superuser:
            persona = persona_activa(usuario)
            historial = historial.visible_para(persona)

        params = self.request.query_params
        if any(len(params.getlist(k)) != 1 for k in params):
            raise ValidationError("Cada parámetro debe aparecer una sola vez.")
        filtros = FiltrosHistorial(data={k: v for k, v in params.items() if k not in ("page", "format")})
        filtros.is_valid(raise_exception=True)
        datos = filtros.validated_data.copy()
        if "fecha_desde" in datos:
            historial = historial.filter(fecha__date__gte=datos.pop("fecha_desde"))
        if "fecha_hasta" in datos:
            historial = historial.filter(fecha__date__lte=datos.pop("fecha_hasta"))
        return historial.filter(**datos).order_by("-fecha", "-id")
