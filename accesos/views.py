from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from propiedades.models import PuntoAcceso
from propiedades.permissions import obtener_persona, persona_vinculada
from .models import IntentoAcceso, Credencial, DispositivoAcceso
from .serializers import (
    FiltrosHistorial,
    IntentoSerializer,
    CredencialSerializer,
    DispositivoAccesoSerializer,
    SolicitudAcceso,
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
    pagination_class = PaginaEstandar
    ordering_fields = ("fecha", "id", "medio", "resultado")
    ordering = ("-fecha", "-id")

    def get_queryset(self):
        historial = super().get_queryset()
        params = self.request.query_params
        if any(len(params.getlist(k)) != 1 for k in params):
            raise ValidationError("Cada parámetro debe aparecer una sola vez.")
        parametros_listado = (PaginaEstandar.page_query_param, PaginaEstandar.ordering_param, "format")
        filtros = FiltrosHistorial(data={k: v for k, v in params.items() if k not in parametros_listado})
        filtros.is_valid(raise_exception=True)
        datos = filtros.validated_data.copy()
        if "fecha_desde" in datos:
            historial = historial.filter(fecha__date__gte=datos.pop("fecha_desde"))
        if "fecha_hasta" in datos:
            historial = historial.filter(fecha__date__lte=datos.pop("fecha_hasta"))
        return historial.filter(**datos)


class DetalleHistorialView(HistorialBase, generics.RetrieveAPIView):
    pass


class CredencialViewSet(viewsets.ModelViewSet):
    queryset = Credencial.objects.all()
    serializer_class = CredencialSerializer
    pagination_class = PaginaEstandar
    ordering_fields = ("id", "uid", "estado", "fecha_creacion", "fecha_actualizacion")
    ordering = ("-fecha_creacion", "-id")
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
    queryset = DispositivoAcceso.objects.all()
    serializer_class = DispositivoAccesoSerializer
    pagination_class = PaginaEstandar
    ordering_fields = ("id", "nombre", "identificador", "activo", "fecha_creacion", "fecha_actualizacion")
    ordering = ("-fecha_creacion", "-id")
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


def respuesta_intento(intento):
    persona = intento.persona
    acceso = intento.acceso
    return Response(
        {
            "intento_id": intento.pk,
            "resultado": intento.resultado,
            "motivo": intento.motivo,
            "persona": (
                {"id": persona.pk, "nombre": str(persona)}
                if intento.resultado == IntentoAcceso.Resultado.PERMITIDO
                else None
            ),
            "acceso": {"id": acceso.pk, "nombre": acceso.nombre},
        },
        status=status.HTTP_201_CREATED,
    )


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
        return respuesta_intento(intento)


class AccesoMovilView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request):
        persona = persona_vinculada(request.user)
        if persona is None:
            raise PermissionDenied("Se requiere una persona vinculada.")

        entrada = SolicitudAcceso(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso = get_object_or_404(PuntoAcceso, pk=entrada.validated_data["acceso"])
        # En la simulación, un punto registrado y activo representa una zona cercana.
        # puede_acceder comprueba el estado del punto y la autorización personal.
        decision = puede_acceder(persona, acceso)
        resultado = (
            IntentoAcceso.Resultado.PERMITIDO if decision["permitido"] else IntentoAcceso.Resultado.DENEGADO
        )
        intento = registrar_intento(
            persona,
            acceso,
            medio=IntentoAcceso.Medio.MOVIL,
            resultado=resultado,
            motivo=decision["motivo"],
        )
        return respuesta_intento(intento)
