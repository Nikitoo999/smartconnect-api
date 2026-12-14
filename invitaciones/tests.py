from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno

from .models import HistorialDuracionTerreno, Invitacion
from .services import canjear_invitacion


class InvitacionesAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.admin = Persona.objects.create(
            usuario=usuarios.create_user("admin-invitaciones"),
            identificador="INV-ADMIN",
            nombre="Admin",
            apellido="Invitaciones",
            fecha_nacimiento="1985-01-01",
        )
        cls.otro_admin = Persona.objects.create(
            usuario=usuarios.create_user("otro-admin-invitaciones"),
            identificador="INV-OTRO",
            nombre="Otro",
            apellido="Admin",
            fecha_nacimiento="1985-01-01",
        )
        cls.invitado = Persona.objects.create(
            usuario=usuarios.create_user("invitado"),
            identificador="INV-INVITADO",
            nombre="Invitado",
            apellido="Prueba",
            fecha_nacimiento="1990-01-01",
        )
        cls.terreno = Terreno.objects.create(
            nombre="Terreno invitaciones",
            administrador=cls.admin,
        )
        cls.otro_terreno = Terreno.objects.create(
            nombre="Otro terreno",
            administrador=cls.otro_admin,
        )
        cls.punto = PuntoAcceso.objects.create(
            terreno=cls.terreno,
            nombre="Puerta principal",
            tipo=PuntoAcceso.Tipo.PUERTA,
        )
        cls.otro_punto = PuntoAcceso.objects.create(
            terreno=cls.otro_terreno,
            nombre="Puerta secundaria",
            tipo=PuntoAcceso.Tipo.PUERTA,
        )

    def como(self, persona):
        self.client.force_authenticate(persona.usuario)

    def crear(self):
        self.como(self.admin)
        respuesta = self.client.post(
            "/api/invitaciones/crear/",
            {"invitado": self.invitado.pk, "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        return respuesta.data

    def test_creacion_codigo_qr_descarga_y_duracion(self):
        datos = self.crear()
        invitacion = Invitacion.objects.get(pk=datos["id"])
        self.assertGreaterEqual(len(datos["codigo_qr"]), 43)
        self.assertEqual(datos["codigo_qr"], invitacion.codigo_qr)
        self.assertTrue(datos["link_qr"].endswith(f"/api/invitaciones/{invitacion.pk}/qr/"))
        self.assertEqual(
            invitacion.expira_en - invitacion.emitida_en,
            timedelta(minutes=30),
        )

        respuesta = self.client.get(datos["link_qr"])
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], "image/png")
        self.assertGreater(len(respuesta.content), 100)

        self.como(self.invitado)
        self.assertEqual(self.client.get(datos["link_qr"]).status_code, 403)

    def test_creacion_sin_permiso_y_puerta_incorrecta_no_consumen(self):
        self.como(self.otro_admin)
        respuesta = self.client.post(
            "/api/invitaciones/crear/",
            {"invitado": self.invitado.pk, "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 403)

        datos = self.crear()
        invitacion = Invitacion.objects.get(pk=datos["id"])
        self.client.force_authenticate(user=None)
        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": datos["codigo_qr"], "punto_acceso": self.otro_punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado, Invitacion.Estado.PENDIENTE)

    def test_canje_exitoso_reuso_y_reactivacion_bloqueada(self):
        datos = self.crear()
        self.client.force_authenticate(user=None)
        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": datos["codigo_qr"], "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        invitacion = Invitacion.objects.get(pk=datos["id"])
        self.assertEqual(invitacion.estado, Invitacion.Estado.USADA)
        self.assertIsNotNone(invitacion.usada_en)

        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": datos["codigo_qr"], "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 409)

        invitacion.estado = Invitacion.Estado.PENDIENTE
        with self.assertRaises(ValidationError):
            invitacion.full_clean()
        with self.assertRaises(ValidationError):
            invitacion.save()

    def test_canje_vencido_y_revocado(self):
        datos = self.crear()
        invitacion = Invitacion.objects.get(pk=datos["id"])
        invitacion.expira_en = timezone.now() - timedelta(seconds=1)
        invitacion.save(update_fields=["expira_en"])
        self.client.force_authenticate(user=None)
        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": datos["codigo_qr"], "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 410)

        datos = self.crear()
        self.como(self.admin)
        respuesta = self.client.post(
            f"/api/invitaciones/{datos['id']}/revocar/",
            {},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        self.client.force_authenticate(user=None)
        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": datos["codigo_qr"], "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 409)

    def test_cambio_duracion_recalcula_vigentes_y_audita(self):
        datos = self.crear()
        invitacion = Invitacion.objects.get(pk=datos["id"])
        emitida_en = invitacion.emitida_en

        self.como(self.admin)
        respuesta = self.client.patch(
            f"/api/terrenos/{self.terreno.pk}/",
            {"duracion_invitacion_minutos": 60},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        invitacion.refresh_from_db()
        self.assertEqual(
            invitacion.expira_en - invitacion.emitida_en,
            timedelta(minutes=60),
        )
        self.assertEqual(invitacion.emitida_en, emitida_en)
        historial = HistorialDuracionTerreno.objects.get()
        self.assertEqual(historial.duracion_anterior_minutos, 30)
        self.assertEqual(historial.duracion_nueva_minutos, 60)
        self.assertEqual(historial.cambiado_por, self.admin.usuario)

    def test_codigo_desconocido_responde_404(self):
        self.client.force_authenticate(user=None)
        respuesta = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": "codigo-inexistente", "punto_acceso": self.punto.pk},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 404)


class InvitacionesConcurrenciaTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        usuarios = get_user_model().objects
        self.admin = Persona.objects.create(
            usuario=usuarios.create_user("admin-concurrente"),
            identificador="INV-CONCURRENT",
            nombre="Admin",
            apellido="Concurrente",
            fecha_nacimiento="1985-01-01",
        )
        self.invitado = Persona.objects.create(
            identificador="INV-GUEST-CONCURRENT",
            nombre="Invitado",
            apellido="Concurrente",
            fecha_nacimiento="1990-01-01",
        )
        terreno = Terreno.objects.create(
            nombre="Terreno concurrente",
            administrador=self.admin,
        )
        self.punto = PuntoAcceso.objects.create(
            terreno=terreno,
            nombre="Puerta concurrente",
            tipo=PuntoAcceso.Tipo.PUERTA,
        )
        ahora = timezone.now()
        self.invitacion = Invitacion.objects.create(
            solicitante=self.admin,
            invitado=self.invitado,
            punto_acceso=self.punto,
            codigo_qr=Invitacion.generar_codigo_unico(),
            emitida_en=ahora,
            expira_en=ahora + timedelta(minutes=30),
        )

    def test_dos_canjes_simultaneos_solo_permiten_uno(self):
        barrera = Barrier(2)

        def intentar_canje():
            close_old_connections()
            barrera.wait(timeout=5)
            try:
                return canjear_invitacion(
                    codigo=self.invitacion.codigo_qr,
                    punto_acceso=self.punto,
                )
            except Exception as exc:
                return exc
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futuros = [executor.submit(intentar_canje) for _ in range(2)]
            resultados = [futuro.result(timeout=10) for futuro in futuros]

        self.assertEqual(
            sum(isinstance(resultado, Invitacion) for resultado in resultados),
            1,
        )
        self.invitacion.refresh_from_db()
        self.assertEqual(self.invitacion.estado, Invitacion.Estado.USADA)
