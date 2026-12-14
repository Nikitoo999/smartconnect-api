from django.conf import settings
from django.http import JsonResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def info(request):
    return Response({
        "autor": ["Nicolás Saavedra", settings.SMARTCONNECT_AUTOR_CARLOS],
        "asignatura": "Programación Back End",
        "proyecto": "SmartConnect",
        "descripcion": "API de gestión y control de acceso residencial",
        "version": "1.0",
    })


def error_404(request, exception):
    return JsonResponse({"detail": "Recurso no encontrado."}, status=404)


def error_400(request, exception):
    return JsonResponse({"detail": "Solicitud inválida."}, status=400)
