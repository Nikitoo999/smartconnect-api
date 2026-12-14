from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.filters import SearchFilter
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from accesos.models import AutorizacionAcceso
from config.pagination import PaginaEstandar

from .models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PuntoAcceso,
    Terreno,
    Vivienda,
)
from .permissions import (
    PermisoAsignacionTerreno,
    PermisoAsignacionVivienda,
    PermisoPermisoAcceso,
    PermisoPuntoAcceso,
    PermisoTerreno,
    PermisoVivienda,
    obtener_persona,
)
from .serializers import (
    AsignacionTerrenoSerializer,
    AsignacionViviendaSerializer,
    PermisoAccesoSerializer,
    PuntoAccesoSerializer,
    TerrenoSerializer,
    ViviendaSerializer,
)


class PropiedadViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    pagination_class = PaginaEstandar
    filter_backends = [SearchFilter]
    ordering = ["id"]
    aliases_filtros = {}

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
            campo_modelo = self.aliases_filtros.get(campo, campo)
            if campo in ("activo", "activa"):
                if valor.lower() not in ("true", "false"):
                    raise ValidationError({campo: "Indique true o false."})
                valor = valor.lower() == "true"
            elif qs.model._meta.get_field(campo_modelo).is_relation:
                try:
                    valor = int(valor)
                except ValueError:
                    raise ValidationError({campo: "Indique un identificador entero."})
            qs = qs.filter(**{campo_modelo: valor})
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
    search_fields = ("identificador", "descripcion", "terreno__nombre")
    ordering_fields = ("id", "terreno", "tipo", "identificador")


class PuntoAccesoViewSet(PropiedadViewSet):
    queryset = PuntoAcceso.objects.select_related("terreno").all()
    serializer_class = PuntoAccesoSerializer
    politica = PermisoPuntoAcceso
    permission_classes = [IsAuthenticated, politica]
    filtros = ("terreno", "tipo", "activo")
    search_fields = ("nombre", "terreno__nombre")
    ordering_fields = ("id", "terreno", "nombre", "tipo", "activo")


class TerrenoViewSet(PropiedadViewSet):
    queryset = Terreno.objects.select_related("administrador").all()
    serializer_class = TerrenoSerializer
    politica = PermisoTerreno
    permission_classes = [IsAuthenticated, politica]
    filtros = ("administrador",)
    search_fields = ("nombre", "direccion", "administrador__nombre", "administrador__apellido")
    ordering_fields = ("id", "nombre", "direccion", "administrador", "duracion_invitacion_minutos")

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action in {"update", "partial_update"}:
            return queryset.select_related(None).select_for_update()
        return queryset

    def perform_update(self, serializer):
        from invitaciones.services import auditar_duracion_terreno

        duracion_anterior = serializer.instance.duracion_invitacion_minutos
        super().perform_update(serializer)
        auditar_duracion_terreno(serializer.instance, duracion_anterior, self.request.user)


class AsignacionViviendaViewSet(PropiedadViewSet):
    queryset = AsignacionVivienda.objects.select_related("persona", "vivienda").all()
    serializer_class = AsignacionViviendaSerializer
    politica = PermisoAsignacionVivienda
    permission_classes = [IsAuthenticated, politica]
    filtros = ("persona", "vivienda", "tipo_participacion", "activa")
    search_fields = ("persona__nombre", "persona__apellido", "vivienda__identificador")
    ordering_fields = (
        "id",
        "persona",
        "vivienda",
        "tipo_participacion",
        "fecha_inicio",
        "fecha_fin",
        "activa",
    )


class AsignacionTerrenoViewSet(PropiedadViewSet):
    queryset = AsignacionTerreno.objects.select_related("persona", "terreno").all()
    serializer_class = AsignacionTerrenoSerializer
    politica = PermisoAsignacionTerreno
    permission_classes = [IsAuthenticated, politica]
    filtros = ("persona", "terreno", "activa")
    search_fields = ("persona__nombre", "persona__apellido", "terreno__nombre")
    ordering_fields = ("id", "persona", "terreno", "fecha_inicio", "fecha_fin", "activa")


class PermisoAccesoViewSet(PropiedadViewSet):
    queryset = AutorizacionAcceso.objects.select_related(
        "persona",
        "acceso",
        "acceso__terreno",
    ).all()
    serializer_class = PermisoAccesoSerializer
    politica = PermisoPermisoAcceso
    permission_classes = [IsAuthenticated, politica]
    filtros = ("persona", "punto_acceso", "estado")
    aliases_filtros = ordering_aliases = {"punto_acceso": "acceso"}
    search_fields = (
        "persona__nombre",
        "persona__apellido",
        "acceso__nombre",
        "acceso__terreno__nombre",
    )
    ordering_fields = (
        "id",
        "persona",
        "punto_acceso",
        "estado",
        "vigente_desde",
        "vigente_hasta",
    )
