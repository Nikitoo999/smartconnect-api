from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda
from .permissions import (
    PermisoAsignacionVivienda, PermisoPuntoAcceso, PermisoTerreno, PermisoVivienda,
    obtener_persona,
)
from .serializers import (
    AsignacionViviendaSerializer, PuntoAccesoSerializer, TerrenoSerializer, ViviendaSerializer,
)


class PropiedadViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action != "list":
            # DRF busca primero por PK y después verifica el permiso del objeto.
            return qs
        if not self.request.user.is_superuser:
            alcance = self.politica().visibles(obtener_persona(self.request.user))
            qs = qs.filter(pk__in=alcance)
        for campo in self.filtros:
            valor = self.request.query_params.get(campo)
            if valor is None or valor == "":
                continue
            if campo in ("activo", "activa"):
                if valor.lower() not in ("true", "false"):
                    raise ValidationError({campo: "Indique true o false."})
                valor = valor.lower() == "true"
            elif qs.model._meta.get_field(campo).is_relation:
                try:
                    valor = int(valor)
                except ValueError:
                    raise ValidationError({campo: "Indique un identificador entero."})
            qs = qs.filter(**{campo: valor})
        return qs

    def verificar_datos(self, instancia, datos):
        usuario = self.request.user
        if not usuario.is_superuser and not self.politica().permite_datos(
            obtener_persona(usuario), instancia, datos
        ):
            raise PermissionDenied("No tienes permisos para estos cambios.")

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError("Los datos entran en conflicto con un registro existente.") from exc

    perform_update = perform_create

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response({"detail": "No se puede eliminar: tiene relaciones asociadas."},
                            status=status.HTTP_409_CONFLICT)


class ViviendaViewSet(PropiedadViewSet):
    queryset = Vivienda.objects.select_related("terreno").all()
    serializer_class = ViviendaSerializer
    politica = PermisoVivienda
    permission_classes = [IsAuthenticated, politica]
    filtros = ("terreno", "tipo")


class PuntoAccesoViewSet(PropiedadViewSet):
    queryset = PuntoAcceso.objects.select_related("terreno").all()
    serializer_class = PuntoAccesoSerializer
    politica = PermisoPuntoAcceso
    permission_classes = [IsAuthenticated, politica]
    filtros = ("terreno", "tipo", "activo")


class TerrenoViewSet(PropiedadViewSet):
    queryset = Terreno.objects.select_related("administrador").all()
    serializer_class = TerrenoSerializer
    politica = PermisoTerreno
    permission_classes = [IsAuthenticated, politica]
    filtros = ("administrador",)


class AsignacionViviendaViewSet(PropiedadViewSet):
    queryset = AsignacionVivienda.objects.select_related("persona", "vivienda").all()
    serializer_class = AsignacionViviendaSerializer
    politica = PermisoAsignacionVivienda
    permission_classes = [IsAuthenticated, politica]
    filtros = ("persona", "vivienda", "tipo_participacion", "activa")
