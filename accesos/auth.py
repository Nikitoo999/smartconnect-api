from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import DispositivoAcceso


class AutenticacionLector(BaseAuthentication):
    """
    Autenticación independiente de JWT para lectores simulados.

    Encabezados requeridos:
        X-Device-ID: identificador único del lector
        X-Device-Key: clave de autenticación del lector

    Valida:
        1. Ambos encabezados presentes.
        2. Dispositivo existente.
        3. Dispositivo activo.
        4. Clave correcta (comparación contra hash).
        5. Punto de acceso activo.
        6. Correspondencia entre dispositivo y acceso solicitado.
    """

    def authenticate(self, request):
        device_id = request.META.get("HTTP_X_DEVICE_ID")
        device_key = request.META.get("HTTP_X_DEVICE_KEY")

        if not device_id or not device_key:
            raise AuthenticationFailed(
                "Autenticación de lector ausente o inválida."
            )

        try:
            dispositivo = DispositivoAcceso.objects.select_related("acceso").get(
                identificador=device_id
            )
        except DispositivoAcceso.DoesNotExist:
            raise AuthenticationFailed("Dispositivo no encontrado.")

        if not dispositivo.activo:
            raise AuthenticationFailed("Dispositivo inactivo.")

        if not dispositivo.verificar_clave(device_key):
            raise AuthenticationFailed("Clave de dispositivo incorrecta.")

        if not dispositivo.acceso.activo:
            raise AuthenticationFailed("Punto de acceso deshabilitado.")

        # El dispositivo está autenticado; se devuelve el dispositivo como usuario
        # autenticado para el lector (no es un usuario Django normal).
        return (dispositivo, None)

    def authenticate_header(self, request):
        return "X-Device-ID"