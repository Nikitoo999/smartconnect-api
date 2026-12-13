from io import BytesIO

import qrcode
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Invitacion
from .permissions import PermisoInvitacion, invitaciones_visibles
from .serializers import (
    CanjeInvitacionSerializer,
    CrearInvitacionSerializer,
    InvitacionSerializer,
)
from .services import (
    InvitacionExpirada,
    InvitacionInvalida,
    InvitacionNoAutorizada,
    InvitacionNoEncontrada,
    InvitacionUsada,
    PuntoAccesoIncorrecto,
    canjear_invitacion,
    crear_invitacion,
    revocar_invitacion,
)


class InvitacionViewSet(viewsets.ReadOnlyModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, PermisoInvitacion]
    serializer_class = InvitacionSerializer
    queryset = Invitacion.objects.select_related(
        "solicitante",
        "invitado",
        "punto_acceso",
        "punto_acceso__terreno",
    ).all()
    filter_backends = []
    ordering_fields = (
        "id",
        "emitida_en",
        "expira_en",
        "estado",
        "punto_acceso",
    )
    search_fields = (
        "codigo_qr",
        "invitado__nombre",
        "invitado__apellido",
        "punto_acceso__nombre",
    )

    def get_queryset(self):
        if self.request.user.is_superuser:
            return super().get_queryset()
        if self.action in {"retrieve", "qr", "revocar"}:
            return super().get_queryset()
        persona = getattr(self.request.user, "persona", None)
        if persona is None or not persona.activo:
            return self.queryset.none()
        return invitaciones_visibles(persona)

    @action(detail=False, methods=["post"], url_path="crear")
    def crear(self, request):
        serializer = CrearInvitacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        persona = getattr(request.user, "persona", None)
        if persona is None or not persona.activo:
            raise PermissionDenied("Se requiere una persona activa.")
        try:
            invitacion = crear_invitacion(
                solicitante=persona,
                invitado=serializer.validated_data["invitado"],
                punto_acceso=serializer.validated_data["punto_acceso"],
            )
        except InvitacionNoAutorizada as exc:
            raise PermissionDenied(
                "No puedes crear invitaciones para este punto de acceso."
            ) from exc
        return Response(
            InvitacionSerializer(
                invitacion,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        invitacion = self.get_object()
        imagen = qrcode.make(invitacion.codigo_qr)
        buffer = BytesIO()
        imagen.save(buffer, format="PNG")
        return HttpResponse(buffer.getvalue(), content_type="image/png")

    @action(detail=True, methods=["post"])
    def revocar(self, request, pk=None):
        invitacion = self.get_object()
        try:
            invitacion = revocar_invitacion(invitacion)
        except InvitacionUsada as exc:
            raise ValidationError({"detail": "La invitación ya fue utilizada."}) from exc
        except InvitacionInvalida as exc:
            raise ValidationError({"detail": "La invitación ya está revocada."}) from exc
        except InvitacionExpirada as exc:
            return Response(
                {"detail": "La invitación está vencida."},
                status=status.HTTP_410_GONE,
            )
        return Response(
            InvitacionSerializer(
                invitacion,
                context={"request": request},
            ).data
        )

    @action(
        detail=False,
        methods=["post"],
        url_path="canjear",
        authentication_classes=[],
        permission_classes=[AllowAny],
    )
    def canjear(self, request):
        serializer = CanjeInvitacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            invitacion = canjear_invitacion(
                codigo=serializer.validated_data["codigo"],
                punto_acceso=serializer.validated_data["punto_acceso"],
            )
        except InvitacionNoEncontrada as exc:
            raise ValidationError({"detail": "Código de invitación desconocido."}) from exc
        except PuntoAccesoIncorrecto as exc:
            raise ValidationError({"detail": "El punto de acceso no corresponde."}) from exc
        except InvitacionUsada as exc:
            return Response(
                {"detail": "La invitación ya fue utilizada."},
                status=status.HTTP_409_CONFLICT,
            )
        except InvitacionInvalida as exc:
            return Response(
                {"detail": "La invitación está revocada o no está disponible."},
                status=status.HTTP_409_CONFLICT,
            )
        except InvitacionExpirada as exc:
            return Response(
                {"detail": "La invitación está vencida."},
                status=status.HTTP_410_GONE,
            )
        return Response(
            {
                "detail": "Acceso autorizado.",
                "invitacion": invitacion.pk,
                "punto_acceso": invitacion.punto_acceso_id,
            }
        )
