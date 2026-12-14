from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .qr import AccesoInvitacionView, CanjeAnteriorView
from .views import (
    DetalleHistorialView,
    HistorialView,
    CredencialViewSet,
    DispositivoAccesoViewSet,
    AccesoMovilView,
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
    path("intentos-acceso/<int:pk>/", DetalleHistorialView.as_view(), name="intento-acceso-detalle"),
    path("accesos/uid/", AccesoUIDView.as_view(), name="acceso-uid"),
    path("accesos/movil/", AccesoMovilView.as_view(), name="acceso-movil"),
    path("accesos/invitacion/", AccesoInvitacionView.as_view(), name="acceso-invitacion"),
    path("invitaciones/canjear/", CanjeAnteriorView.as_view(), name="invitacion-canjear"),
    path("", include(router.urls)),
]
