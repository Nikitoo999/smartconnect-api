from rest_framework.routers import DefaultRouter

from .views import InvitacionViewSet


router = DefaultRouter()
router.register("invitaciones", InvitacionViewSet, basename="invitacion")

urlpatterns = router.urls
