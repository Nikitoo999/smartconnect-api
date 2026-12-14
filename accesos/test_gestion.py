from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from personas.models import Persona
from propiedades.models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda

from .admin import DispositivoAccesoForm
from .models import Credencial, DispositivoAcceso


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AlcanceGestionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user("admin_lectores")
        titular = Persona.objects.create(
            identificador="ALC-01", nombre="Titular", apellido="Local",
            fecha_nacimiento="1990-01-01", usuario=cls.usuario,
        )
        cls.ajena = Persona.objects.create(
            identificador="ALC-02", nombre="Titular", apellido="Externo",
            fecha_nacimiento="1990-01-01",
        )
        local = Terreno.objects.create(nombre="Local", administrador=titular)
        externo = Terreno.objects.create(nombre="Externo", administrador=cls.ajena)
        for persona, terreno in ((titular, local), (cls.ajena, externo)):
            vivienda = Vivienda.objects.create(terreno=terreno, tipo="casa", identificador="Casa")
            AsignacionVivienda.objects.create(persona=persona, vivienda=vivienda, tipo_participacion="residente")
        cls.entrada = PuntoAcceso.objects.create(terreno=local, nombre="Entrada", tipo="puerta")
        cls.entrada_ajena = PuntoAcceso.objects.create(terreno=externo, nombre="Entrada", tipo="puerta")
        cls.credencial = Credencial.objects.create(persona=titular, uid="LOCAL")
        cls.credencial_ajena = Credencial.objects.create(persona=cls.ajena, uid="EXTERNA")

    def setUp(self):
        self.client.force_authenticate(self.usuario)

    def test_gestion_de_credenciales_acotada_al_terreno(self):
        ruta = "/api/credenciales/"
        self.assertEqual(self.client.get(ruta).data["count"], 1)
        self.assertEqual(self.client.get(f"{ruta}{self.credencial_ajena.pk}/").status_code, 404)
        self.assertEqual(self.client.post(ruta, {"persona": self.ajena.pk, "uid": "NUEVA"}).status_code, 403)
        detalle = f"{ruta}{self.credencial.pk}/"
        self.assertEqual(self.client.patch(detalle, {"persona": self.ajena.pk}).status_code, 403)

    def test_creacion_y_reasignacion_de_lector(self):
        ruta = "/api/dispositivos/"
        datos = {"nombre": "Lector local", "identificador": "local", "acceso": self.entrada.pk}
        self.assertEqual(self.client.post(ruta, datos).status_code, 400)
        respuesta = self.client.post(ruta, {**datos, "clave": "clave-local-de-prueba"})
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        detalle = f"{ruta}{respuesta.data['id']}/"
        self.assertEqual(self.client.patch(detalle, {"acceso": self.entrada_ajena.pk}).status_code, 403)
        self.assertEqual(self.client.patch(detalle, {"clave_hash": "valor"}).status_code, 400)
        lector = DispositivoAcceso.objects.get(pk=respuesta.data["id"])
        self.assertEqual(lector.acceso, self.entrada)
        self.assertTrue(lector.verificar_clave("clave-local-de-prueba"))

    def test_formulario_admin_protege_la_clave(self):
        datos = {"nombre": "Lector admin", "identificador": "panel", "acceso": self.entrada.pk, "activo": True}
        formulario = DispositivoAccesoForm(data=datos)
        self.assertNotIn("clave_hash", formulario.fields)
        self.assertFalse(formulario.is_valid())
        formulario = DispositivoAccesoForm(data={**datos, "clave": "clave-de-prueba"})
        self.assertTrue(formulario.is_valid(), formulario.errors)
        lector = formulario.save()
        self.assertTrue(lector.verificar_clave("clave-de-prueba"))
        edicion = DispositivoAccesoForm(data=datos, instance=lector)
        self.assertTrue(edicion.is_valid(), edicion.errors)
        self.assertTrue(edicion.save().verificar_clave("clave-de-prueba"))

    def test_paginacion_y_orden_de_gestion_respetan_alcance(self):
        clave = "clave-de-prueba"
        ajeno = DispositivoAcceso(nombre="Ajeno", identificador="ajeno", acceso=self.entrada_ajena)
        ajeno.set_clave(clave)
        ajeno.save()
        for numero in range(11):
            Credencial.objects.create(persona=self.credencial.persona, uid=f"PAG-{numero:02d}")
            lector = DispositivoAcceso(nombre="Lector", identificador=f"pag-{numero:02d}", acceso=self.entrada)
            lector.set_clave(clave)
            lector.save()

        for ruta, filas, orden, total in (
            ("/api/credenciales/", Credencial.objects.filter(persona=self.credencial.persona), "uid", 12),
            ("/api/dispositivos/", DispositivoAcceso.objects.filter(acceso=self.entrada), "nombre", 11),
        ):
            with self.subTest(ruta=ruta):
                primera = self.client.get(ruta, {"ordering": orden})
                self.assertEqual(primera.status_code, 200, primera.data)
                segunda = self.client.get(primera.data["next"])
                self.assertEqual(segunda.status_code, 200, segunda.data)
                self.assertEqual(primera.data["count"], total)
                self.assertEqual(len(primera.data["results"]), 10)
                ids = [r["id"] for pagina in (primera, segunda) for r in pagina.data["results"]]
                self.assertEqual(ids, list(filas.order_by(orden, "id").values_list("id", flat=True)))
                self.assertEqual(self.client.get(ruta, {"ordering": "-clave_hash"}).status_code, 400)
