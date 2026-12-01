from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Persona, RelacionPersonal


class PersonasAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.usuario = usuarios.create_user("persona")
        cls.root = usuarios.create_superuser("root")
        cls.origen = Persona.objects.create(usuario=cls.usuario, identificador="P1", nombre="Ana",
                                            apellido="Prueba", fecha_nacimiento="1990-01-01")
        cls.destino = Persona.objects.create(identificador="P2", nombre="Leo",
                                             apellido="Prueba", fecha_nacimiento="1991-01-01")

    def test_perfil_propio_y_proteccion_de_terceros(self):
        self.client.force_authenticate(self.usuario)
        self.assertEqual(self.client.get(f"/api/personas/{self.origen.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/personas/{self.destino.pk}/").status_code, 403)
        self.assertEqual(self.client.get("/api/personas/").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/personas/{self.origen.pk}/", {"activo": False}).status_code, 403)
        self.origen.refresh_from_db()
        self.assertTrue(self.origen.activo)

    def test_relaciones_personales_y_protect(self):
        ruta = "/api/relaciones-personales/"
        datos = {"persona_origen": self.origen.pk, "persona_destino": self.destino.pk, "tipo_relacion": "PAREJA"}
        self.client.force_authenticate(self.usuario)
        self.assertEqual(self.client.post(ruta, datos).status_code, 403)
        self.assertFalse(RelacionPersonal.objects.exists())
        self.client.force_authenticate(self.root)
        self.assertEqual(self.client.post(ruta, datos).status_code, 201)
        relacion = RelacionPersonal.objects.get()
        detalle = f"{ruta}{relacion.pk}/"
        self.assertEqual(self.client.patch(detalle, {"persona_destino": self.origen.pk}).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/personas/{self.origen.pk}/").status_code, 409)
        relacion.refresh_from_db()
        self.assertEqual(relacion.persona_destino_id, self.destino.pk)
        self.assertEqual(self.client.delete(detalle).status_code, 204)
