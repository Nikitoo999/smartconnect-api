from rest_framework.routers import DefaultRouter

from .views import (
    AsignacionTerrenoViewSet,
    AsignacionViviendaViewSet,
    PermisoAccesoViewSet,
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
router.register(
    "asignaciones-terrenos", AsignacionTerrenoViewSet, basename="asignacion-terreno"
)
router.register(
    "permisos-acceso", PermisoAccesoViewSet, basename="permiso-acceso"
)

urlpatterns = router.urls