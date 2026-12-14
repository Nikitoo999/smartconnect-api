
from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from .views import info

handler400 = "config.views.error_400"
handler404 = "config.views.error_404"

urlpatterns = [
    path("admin/", admin.site.urls),

    path("api/token/", TokenObtainPairView.as_view()),
    path("api/token/refresh/", TokenRefreshView.as_view()),
    path("api/info/", info, name="api-info"),

    path("api/", include("propiedades.urls")),
    path("api/", include("personas.urls")),
    path("api/", include("accesos.urls")),
    path("api/", include("invitaciones.urls")),
]
