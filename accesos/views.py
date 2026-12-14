from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError, AuthenticationFailed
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
    SolicitudIntento,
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
    """
    Endpoint para acceso mediante UID de credencial RFID.

    Autenticación: únicamente mediante credenciales de dispositivo
    (encabezados X-Device-ID y X-Device-Key). No se acepta JWT de usuario.

    Flujo:
        1. Autenticar dispositivo.
        2. Validar estructura del JSON.
        3. Comprobar existencia del acceso.
        4. Verificar que el dispositivo corresponde al acceso.
        5. Buscar la credencial UID.
        6. Identificar al titular.
        7. Comprobar estado de credencial y persona.
        8. Consultar autorización (puede_acceder).
        9. Determinar resultado y motivo.
        10. Registrar el intento.
        11. Devolver respuesta JSON.
    """

    authentication_classes = [AutenticacionLector]
    permission_classes = []

    def post(self, request):
        # 1. Autenticación del lector (ya realizada por la clase de autenticación)
        dispositivo = request.user
        if not isinstance(dispositivo, DispositivoAcceso):
            raise AuthenticationFailed("Autenticación de lector ausente o inválida.")

        # 2. Validar estructura del JSON
        entrada = SolicitudUID(data=request.data)
        if not entrada.is_valid():
            return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)

        uid = entrada.validated_data["uid"]
        acceso_id = entrada.validated_data["acceso"]

        # 3. Comprobar existencia del acceso
        acceso = get_object_or_404(PuntoAcceso, pk=acceso_id)

        # 4. Verificar que el dispositivo corresponde al acceso solicitado
        if dispositivo.acceso_id != acceso.id:
            return Response(
                {"error": "El dispositivo no corresponde al acceso solicitado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # 5. Buscar la credencial UID
        try:
            credencial = Credencial.objects.get(uid=uid)
        except Credencial.DoesNotExist:
            # UID desconocido: intento denegado sin persona identificada
            intento = registrar_intento(
                acceso=acceso,
                medio=IntentoAcceso.Medio.UID,
                resultado=IntentoAcceso.Resultado.DENEGADO,
                motivo="UID desconocido",
                persona=None,
            )
            return Response(
                IntentoSerializer(intento).data,
                status=status.HTTP_201_CREATED,
            )

        # 6. Identificar al titular
        persona = credencial.persona

        # 7. Comprobar estado de credencial y persona
        if credencial.estado != Credencial.Estado.ACTIVA:
            intento = registrar_intento(
                acceso=acceso,
                medio=IntentoAcceso.Medio.UID,
                resultado=IntentoAcceso.Resultado.DENEGADO,
                motivo="Credencial bloqueada",
                persona=persona,
            )
            return Response(
                IntentoSerializer(intento).data,
                status=status.HTTP_201_CREATED,
            )

        if not persona.activo:
            intento = registrar_intento(
                acceso=acceso,
                medio=IntentoAcceso.Medio.UID,
                resultado=IntentoAcceso.Resultado.DENEGADO,
                motivo="Persona inactiva",
                persona=persona,
            )
            return Response(
                IntentoSerializer(intento).data,
                status=status.HTTP_201_CREATED,
            )

        # 8. Consultar la autorización implementada por Carlos
        decision = puede_acceder(persona, acceso)

        # 9. Determinar resultado y motivo
        if decision["permitido"]:
            resultado = IntentoAcceso.Resultado.PERMITIDO
        else:
            resultado = IntentoAcceso.Resultado.DENEGADO
        motivo = decision["motivo"]

        # 10. Registrar el intento
        intento = registrar_intento(
            acceso=acceso,
            medio=IntentoAcceso.Medio.UID,
            resultado=resultado,
            motivo=motivo,
            persona=persona,
        )

        # 11. Devolver respuesta JSON
        return Response(
            IntentoSerializer(intento).data,
            status=status.HTTP_201_CREATED,
        )
