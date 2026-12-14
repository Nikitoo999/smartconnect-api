from io import BytesIO

import qrcode
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from config.pagination import PaginaEstandar
from propiedades.permissions import obtener_persona

from .permissions import PermisoInvitacion, invitaciones_visibles
from .serializers import (
    AjustarDuracionSerializer,
    CrearInvitacionAnteriorSerializer,
    CrearInvitacionSerializer,
    InvitacionSerializer,
)
from .services import (
    InvitacionExpirada,
    InvitacionInvalida,
    InvitacionNoAutorizada,
    InvitacionUsada,
    ajustar_duracion,
    crear_invitacion,
    revocar_invitacion,
)


class InvitacionViewSet(viewsets.ReadOnlyModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, PermisoInvitacion]
    serializer_class = InvitacionSerializer
    pagination_class = PaginaEstandar
    ordering = ("-emitida_en", "id")
    ordering_fields = ("id", "emitida_en", "expira_en", "estado", "punto_acceso", "acceso", "vence_en")
    ordering_aliases = {"acceso": "punto_acceso", "vence_en": "expira_en"}

    def get_queryset(self):
        return invitaciones_visibles(self.request.user).select_related("solicitante", "invitado", "punto_acceso")

    def finalize_response(self, request, response, *args, **kwargs):
        respuesta = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(respuesta)
        return respuesta

    def emitir(self, request, clase_entrada):
        persona = obtener_persona(request.user)
        if persona is None:
            raise PermissionDenied("Se requiere una persona activa.")
        entrada = clase_entrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            invitacion = crear_invitacion(solicitante=persona, **entrada.validated_data)
        except InvitacionNoAutorizada as exc:
            raise PermissionDenied("No puedes crear invitaciones para este punto de acceso.") from exc
        except InvitacionInvalida as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(self.get_serializer(invitacion).data, status=status.HTTP_201_CREATED)

    def create(self, request):
        return self.emitir(request, CrearInvitacionSerializer)

    @action(detail=False, methods=["post"], url_path="crear")
    def crear(self, request):
        return self.emitir(request, CrearInvitacionAnteriorSerializer)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        invitacion = self.get_object()
        imagen = qrcode.make(invitacion.codigo_qr)
        buffer = BytesIO()
        imagen.save(buffer, format="PNG")
        return HttpResponse(buffer.getvalue(), content_type="image/png")

    def cambiar_invitacion(self, operacion, *args):
        invitacion = self.get_object()
        try:
            actualizada = operacion(invitacion, *args, usuario=self.request.user)
        except InvitacionNoAutorizada as exc:
            raise NotFound() from exc
        except InvitacionUsada as exc:
            raise ValidationError({"detail": "La invitación ya fue utilizada."}) from exc
        except InvitacionInvalida as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except InvitacionExpirada:
            return Response({"detail": "La invitación está vencida."}, status=status.HTTP_410_GONE)
        return Response(self.get_serializer(actualizada).data)

    @action(detail=True, methods=["post"])
    def revocar(self, request, pk=None):
        return self.cambiar_invitacion(revocar_invitacion)

    @action(detail=True, methods=["patch"], url_path="duracion")
    def duracion(self, request, pk=None):
        entrada = AjustarDuracionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return self.cambiar_invitacion(ajustar_duracion, entrada.validated_data["duracion_minutos"])