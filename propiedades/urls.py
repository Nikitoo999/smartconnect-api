from rest_framework.routers import DefaultRouter

from .views import (
    AsignacionViviendaViewSet,
    PuntoAccesoViewSet,
    TerrenoViewSet,
    ViviendaViewSet,
)

router = DefaultRouter()
router.register("viviendas", ViviendaViewSet, basename="vivienda")
router.register("puntos-acceso", PuntoAccesoViewSet, basename="punto-acceso")
router.register("terrenos", TerrenoViewSet, basename="terreno")
router.register(
    "asignaciones-viviendas", AsignacionViviendaViewSet, basename="asignacion-vivienda"
)

urlpatterns = router.urls