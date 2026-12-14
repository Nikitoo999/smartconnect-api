from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from accesos.models import AutorizacionAcceso, IntentoAcceso
from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno


@override_settings(
    DEBUG=False,
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=False,
    SMARTCONNECT_AUTOR_CARLOS="Carlos (nombre completo pendiente de confirmación)",
)
class ContratoAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cuentas = get_user_model().objects
        cls.usuario = cuentas.create_user("contrato_persona")
        cls.sin_persona = cuentas.create_user("contrato_sin_persona")
        cls.root = cuentas.create_superuser("contrato_root")
        cls.persona = Persona.objects.create(
            usuario=cls.usuario, identificador="CONFIG-001", nombre="Persona", apellido="Contratos",
            fecha_nacimiento="1990-01-01",
        )
        terreno = Terreno.objects.create(nombre="Terreno contrato")
        cls.acceso = PuntoAcceso.objects.create(terreno=terreno, nombre="Entrada", tipo="puerta")
        AutorizacionAcceso.objects.create(persona=cls.persona, acceso=cls.acceso, estado=AutorizacionAcceso.Estado.REVOCADO)

    def jwt(self, usuario):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(usuario)}")

    def verificar_json(self, respuesta, estado):
        self.assertEqual(respuesta.status_code, estado, respuesta.content)
        self.assertEqual(respuesta.headers["Content-Type"], "application/json")
        self.assertIsInstance(respuesta.json(), dict)

    def test_info_publica_directa(self):
        respuesta = self.client.get("/api/info/")
        self.verificar_json(respuesta, 200)
        self.assertEqual(respuesta.json(), {
            "autor": ["Nicolás Saavedra", "Carlos (nombre completo pendiente de confirmación)"],
            "asignatura": "Programación Back End",
            "proyecto": "SmartConnect",
            "descripcion": "API de gestión y control de acceso residencial",
            "version": "1.0",
        })
        respuesta = self.client.get("/api/info/", HTTP_AUTHORIZATION="Bearer invalido")
        self.verificar_json(respuesta, 200)

    @override_settings(SMARTCONNECT_AUTOR_CARLOS="Nombre de autor de prueba")
    def test_info_admite_el_nombre_confirmado_en_configuracion(self):
        self.assertEqual(self.client.get("/api/info/").json()["autor"][1], "Nombre de autor de prueba")

    def test_errores_json_sin_debug(self):
        movil = "/api/accesos/movil/"
        cuerpo = {"acceso": self.acceso.pk}
        self.verificar_json(self.client.post(movil, cuerpo, format="json"), 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalido")
        self.verificar_json(self.client.post(movil, cuerpo, format="json"), 401)
        self.jwt(self.sin_persona)
        self.verificar_json(self.client.post(movil, cuerpo, format="json"), 403)
        self.jwt(self.usuario)
        self.verificar_json(self.client.post(movil, "{", content_type="application/json"), 400)
        self.verificar_json(self.client.post(movil, {"acceso": self.acceso.pk + 1}, format="json"), 404)
        self.verificar_json(self.client.get("/api/ruta-inexistente/"), 404)
        self.verificar_json(self.client.post("/api/intentos-acceso/", cuerpo, format="json"), 405)
        self.assertFalse(IntentoAcceso.objects.exists())
        self.jwt(self.root)
        self.verificar_json(self.client.delete(f"/api/personas/{self.persona.pk}/"), 409)

    def test_denegacion_de_negocio_es_un_intento_y_no_un_error(self):
        self.jwt(self.usuario)
        respuesta = self.client.post("/api/accesos/movil/", {"acceso": self.acceso.pk}, format="json")
        self.verificar_json(respuesta, 201)
        self.assertEqual(respuesta.json()["resultado"], "denegado")
        self.assertEqual(IntentoAcceso.objects.get(pk=respuesta.json()["intento_id"]).persona, self.persona)
