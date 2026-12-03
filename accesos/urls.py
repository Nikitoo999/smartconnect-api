from django.urls import path

from .views import HistorialView

urlpatterns = [path("intentos-acceso/", HistorialView.as_view(), name="intentos-acceso")]
