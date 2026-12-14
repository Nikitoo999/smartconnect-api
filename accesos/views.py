from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from propiedades.models import PuntoAcceso
from propiedades.permissions import obtener_persona
from .models import IntentoAcceso, Credencial, DispositivoAcceso
from .serializers import (
    FiltrosHistorial,
    IntentoSerializer,
    CredencialSerializer,
    DispositivoAccesoSerializer,
    SolicitudUID,
)
from .services import registrar_intento, puede_acceder
from .auth import AutenticacionLector
from .permissions import (
    PermisoGestionLectores,
    puntos_gestionables,
    titulares_gestionables,
)
from rest_framework_simplejwt.authentication import JWTAuthentication
from config.pagination import PaginaEstandar


class PaginaHistorial(PageNumberPagination):
    page_size = 10


class HistorialBase(generics.GenericAPIView):
    serializer_class = IntentoSerializer

    def get_queryset(self):
        usuario = self.request.user
        historial = IntentoAcceso.objects.all()
        if usuario.is_superuser:
            return historial
        persona = obtener_persona(usuario)
        if persona is None:
            raise PermissionDenied("Se requiere una persona activa vinculada.")
        return historial.visible_para(persona)


class HistorialView(HistorialBase, generics.ListAPIView):
    pagination_class = PaginaHistorial

    def get_queryset(self):
        historial = super().get_queryset()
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


class DetalleHistorialView(HistorialBase, generics.RetrieveAPIView):
    pass


class CredencialViewSet(viewsets.ModelViewSet):
    queryset = Credencial.objects.all().order_by("-fecha_creacion", "-id")
    serializer_class = CredencialSerializer
    pagination_class = PaginaEstandar
    authentication_classes = [JWTAuthentication]
    permission_classes = [
        IsAuthenticated,
        PermisoGestionLectores,
    ]

    def get_queryset(self):
        return self.queryset.filter(persona__in=titulares_gestionables(self.request.user))

    def perform_create(self, serializer):
        self.guardar_credencial(serializer)

    def perform_update(self, serializer):
        self.guardar_credencial(serializer)

    def guardar_credencial(self, serializer):
        persona = serializer.validated_data.get("persona")
        if persona and not titulares_gestionables(self.request.user).filter(pk=persona.pk).exists():
            raise PermissionDenied("La persona está fuera de los terrenos administrados.")
        serializer.save()

    def perform_destroy(self, instance):
        # Preferir desactivación sobre eliminación para preservar trazabilidad
        instance.estado = Credencial.Estado.BLOQUEADA
        instance.save()


class DispositivoAccesoViewSet(viewsets.ModelViewSet):
    queryset = DispositivoAcceso.objects.all().order_by("-fecha_creacion", "-id")
    serializer_class = DispositivoAccesoSerializer
    pagination_class = PaginaEstandar
    authentication_classes = [JWTAuthentication]
    permission_classes = [
        IsAuthenticated,
        PermisoGestionLectores,
    ]

    def get_queryset(self):
        return self.queryset.filter(acceso__in=puntos_gestionables(self.request.user))

    def perform_create(self, serializer):
        self.guardar_dispositivo(serializer)

    def perform_update(self, serializer):
        self.guardar_dispositivo(serializer)

    def guardar_dispositivo(self, serializer):
        acceso = serializer.validated_data.get("acceso")
        if acceso and not puntos_gestionables(self.request.user).filter(pk=acceso.pk).exists():
            raise PermissionDenied("El acceso está fuera de los terrenos administrados.")
        serializer.save()

    def perform_destroy(self, instance):
        # Preferir desactivación sobre eliminación para preservar trazabilidad
        instance.activo = False
        instance.save()


class AccesoUIDView(APIView):
    authentication_classes = [AutenticacionLector]
    permission_classes = []
    parser_classes = [JSONParser]

    def post(self, request):
        entrada = SolicitudUID(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso = get_object_or_404(PuntoAcceso, pk=entrada.validated_data["acceso"])
        if request.user.acceso_id != acceso.pk:
            raise PermissionDenied("El dispositivo no corresponde al acceso solicitado.")

        credencial = Credencial.objects.select_related("persona").filter(
            uid=entrada.validated_data["uid"],
        ).first()
        persona = credencial.persona if credencial else None
        resultado = IntentoAcceso.Resultado.DENEGADO
        if not acceso.activo:
            motivo = "Punto de acceso deshabilitado"
        elif credencial is None:
            motivo = "UID desconocido"
        elif credencial.estado == Credencial.Estado.BLOQUEADA:
            motivo = "Credencial bloqueada"
        else:
            decision = puede_acceder(persona, acceso)
            motivo = decision["motivo"]
            if decision["permitido"]:
                resultado = IntentoAcceso.Resultado.PERMITIDO

        intento = registrar_intento(
            persona,
            acceso,
            medio=IntentoAcceso.Medio.UID,
            resultado=resultado,
            motivo=motivo,
        )
        return Response(
            {
                "intento_id": intento.pk,
                "resultado": intento.resultado,
                "motivo": intento.motivo,
                "persona": (
                    {"id": persona.pk, "nombre": f"{persona.nombre} {persona.apellido}"}
                    if resultado == IntentoAcceso.Resultado.PERMITIDO
                    else None
                ),
                "acceso": {"id": acceso.pk, "nombre": acceso.nombre},
            },
            status=status.HTTP_201_CREATED,
        )
