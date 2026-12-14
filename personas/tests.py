from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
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


    def test_nombre_minimo_tres_caracteres(self):
        self.client.force_authenticate(self.root)
        res = self.client.post("/api/personas/", {
            "identificador": "P3", "nombre": "An", "apellido": "Prueba",
            "fecha_nacimiento": "1990-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("nombre", res.data)

    def test_apellido_minimo_tres_caracteres(self):
        self.client.force_authenticate(self.root)
        res = self.client.post("/api/personas/", {
            "identificador": "P3", "nombre": "Ana", "apellido": "Pr",
            "fecha_nacimiento": "1990-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("apellido", res.data)

    def test_nombre_con_espacios_se_limpia(self):
        self.client.force_authenticate(self.root)
        res = self.client.post("/api/personas/", {
            "identificador": "P3", "nombre": "  Ana  ", "apellido": "  Prueba  ",
            "fecha_nacimiento": "1990-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        persona = Persona.objects.get(identificador="P3")
        self.assertEqual(persona.nombre, "Ana")
        self.assertEqual(persona.apellido, "Prueba")

    def test_fecha_nacimiento_futura_rechazada(self):
        self.client.force_authenticate(self.root)
        res = self.client.post("/api/personas/", {
            "identificador": "P3", "nombre": "Ana", "apellido": "Prueba",
            "fecha_nacimiento": "2099-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("fecha_nacimiento", res.data)

    def test_identificador_duplicado_rechazado(self):
        self.client.force_authenticate(self.root)
        res = self.client.post("/api/personas/", {
            "identificador": "P1", "nombre": "Ana", "apellido": "Dup",
            "fecha_nacimiento": "1990-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("identificador", res.data)

    def test_usuario_no_puede_vincularse_a_dos_personas(self):
        self.client.force_authenticate(self.root)
        otro_usuario = get_user_model().objects.create_user("otro")
        Persona.objects.create(usuario=otro_usuario, identificador="P9", nombre="X", apellido="Y",
                               fecha_nacimiento="1990-01-01")
        res = self.client.post("/api/personas/", {
            "identificador": "P10", "nombre": "Ana", "apellido": "Prueba",
            "fecha_nacimiento": "1990-01-01", "usuario": otro_usuario.pk
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("usuario", res.data)

    def test_operador_consulta_su_propio_perfil(self):
        usuarios = get_user_model().objects
        operador_usuario = usuarios.create_user("operador")
        grupo = Group.objects.create(name="Operador")
        operador_usuario.groups.add(grupo)
        persona_operador = Persona.objects.create(usuario=operador_usuario, identificador="OP1",
                                                   nombre="Oper", apellido="A", fecha_nacimiento="1980-01-01")

        self.client.force_authenticate(operador_usuario)
        self.assertEqual(self.client.get(f"/api/personas/{persona_operador.pk}/").status_code, 200)
        self.assertEqual(self.client.get("/api/personas/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/personas/{self.origen.pk}/").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/personas/{persona_operador.pk}/", {"activo": False}).status_code, 403)

    def test_operador_sin_persona_no_consulta(self):
        usuarios = get_user_model().objects
        operador_sin_persona = usuarios.create_user("operador_sin")
        grupo = Group.objects.create(name="Operador2")
        operador_sin_persona.groups.add(grupo)

        self.client.force_authenticate(operador_sin_persona)
        self.assertEqual(self.client.get("/api/personas/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/personas/{self.origen.pk}/").status_code, 403)

    def test_operador_persona_inactiva_no_accede(self):
        usuarios = get_user_model().objects
        operador_usuario = usuarios.create_user("operador_inactivo")
        grupo = Group.objects.create(name="Operador")
        operador_usuario.groups.add(grupo)
        persona_inactiva = Persona.objects.create(usuario=operador_usuario, identificador="OPI",
                                                   nombre="Inactivo", apellido="Operador",
                                                   fecha_nacimiento="1980-01-01", activo=False)

        self.client.force_authenticate(operador_usuario)
        self.assertEqual(self.client.get(f"/api/personas/{persona_inactiva.pk}/").status_code, 403)
        self.assertEqual(self.client.get("/api/personas/").status_code, 403)

    def test_usuario_solo_establece_en_creacion_superusuario(self):
        self.client.force_authenticate(self.root)
        nuevo_usuario = get_user_model().objects.create_user("nuevo_vinculado")
        res = self.client.post("/api/personas/", {
            "identificador": "P11", "nombre": "Nuevo", "apellido": "Vinculado",
            "fecha_nacimiento": "1990-01-01", "usuario": nuevo_usuario.pk
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)

        # Intento de cambiar el usuario en PATCH debe ser rechazado.
        persona = Persona.objects.get(identificador="P11")
        res = self.client.patch(f"/api/personas/{persona.pk}/", {
            "usuario": self.usuario.pk
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("usuario", res.data)

    def test_usuario_no_escribible_por_usuario_comun(self):
        # Un usuario no superusuario no puede crear ni modificar personas.
        self.client.force_authenticate(self.usuario)
        res = self.client.post("/api/personas/", {
            "identificador": "P12", "nombre": "Comun", "apellido": "Usuario",
            "fecha_nacimiento": "1990-01-01"
        }, format="json")
        self.assertEqual(res.status_code, 403)

    def test_paginacion_y_orden_en_personas_y_relaciones(self):
        self.client.force_authenticate(self.root)
        for numero in range(11):
            persona = Persona.objects.create(
                identificador=f"PAG-{numero}", nombre="Mismo", apellido="Nombre", fecha_nacimiento="1990-01-01",
            )
            RelacionPersonal.objects.create(persona_origen=self.origen, persona_destino=persona, tipo_relacion="OTRO")

        for ruta, modelo, campo in (
            ("/api/personas/", Persona, "nombre"),
            ("/api/relaciones-personales/", RelacionPersonal, "tipo_relacion"),
        ):
            with self.subTest(ruta=ruta):
                orden = self.client.get(ruta, {"ordering": f"-{campo}"})
                self.assertEqual(orden.status_code, 200, orden.data)
                segunda = self.client.get(orden.data["next"])
                self.assertEqual(segunda.status_code, 200, segunda.data)
                self.assertEqual(len(orden.data["results"]), 10)
                ids = [r["id"] for pagina in (orden, segunda) for r in pagina.data["results"]]
                self.assertEqual(ids, list(modelo.objects.order_by(f"-{campo}", "-id").values_list("id", flat=True)))
                self.assertEqual(orden.data["count"], modelo.objects.count())
                predeterminado = self.client.get(ruta)
                self.assertEqual([r["id"] for r in predeterminado.data["results"]],
                                 list(modelo.objects.order_by("id").values_list("id", flat=True)[:10]))
                self.assertEqual(self.client.get(ruta, {"ordering": "persona_origen__usuario"}).status_code, 400)
