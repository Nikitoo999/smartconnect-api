from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    HistorialView,
    CredencialViewSet,
    DispositivoAccesoViewSet,
    AccesoUIDView,
)

router = DefaultRouter()
router.register(
    r"credenciales",
    CredencialViewSet,
    basename="credencial",
)
router.register(
    r"dispositivos",
    DispositivoAccesoViewSet,
    basename="dispositivo-acceso",
)

urlpatterns = [
    path("intentos-acceso/", HistorialView.as_view(), name="intentos-acceso"),
    path("accesos/uid/", AccesoUIDView.as_view(), name="acceso-uid"),
    path("", include(router.urls)),
]
