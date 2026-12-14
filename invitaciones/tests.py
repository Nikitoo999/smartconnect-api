from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from personas.models import Persona
from accesos.models import AutorizacionAcceso, IntentoAcceso
from propiedades.models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda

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
        self.assertEqual(self.client.get(datos["link_qr"]).status_code, 404)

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

    def test_duracion_del_terreno_solo_afecta_nuevas_y_audita(self):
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
            timedelta(minutes=30),
        )
        self.assertEqual(invitacion.emitida_en, emitida_en)
        self.assertEqual(self.crear()["duracion_minutos"], 60)
        historial = HistorialDuracionTerreno.objects.get()
        self.assertEqual(historial.duracion_anterior_minutos, 30)
        self.assertEqual(historial.duracion_nueva_minutos, 60)
        self.assertEqual(historial.cambiado_por, self.admin.usuario)
        self.assertIsNone(historial.invitacion_id)

    def emitir_por_nombre(self, nombre="Invitado sin Persona", **extras):
        return self.client.post(
            "/api/invitaciones/", {"acceso": self.punto.pk, "nombre_invitado": nombre, **extras}, format="json",
        )

    def test_creacion_por_nombre_y_canje_sin_cuenta_ni_persona(self):
        self.como(self.admin)
        personas_antes = Persona.objects.count()
        usuarios_antes = get_user_model().objects.count()
        self.assertEqual(self.emitir_por_nombre("  ").status_code, 400)
        self.assertEqual(self.emitir_por_nombre(42).status_code, 400)
        self.assertEqual(self.emitir_por_nombre(duracion_minutos=120).status_code, 400)
        emitida = self.emitir_por_nombre("  Invitado sin Persona  ")
        self.assertEqual(emitida.status_code, 201, emitida.data)
        datos = emitida.data
        self.assertEqual(datos["nombre_invitado"], "Invitado sin Persona")
        self.assertEqual(datos["duracion_minutos"], 30)
        self.assertEqual(datos["acceso"], self.punto.pk)
        self.assertEqual(datos["vence_en"], datos["expira_en"])
        self.assertIsNone(datos["invitado"])
        self.assertIn("no-store", emitida["Cache-Control"])
        self.assertEqual(Persona.objects.count(), personas_antes)
        self.assertEqual(get_user_model().objects.count(), usuarios_antes)

        self.client.force_authenticate(user=None)
        for esperado in ("permitido", "denegado"):
            respuesta = self.client.post(
                "/api/accesos/invitacion/", {"acceso": self.punto.pk, "codigo_qr": datos["codigo_qr"]}, format="json",
            )
            self.assertEqual(respuesta.status_code, 201)
            self.assertEqual(respuesta.data["resultado"], esperado)
            self.assertIsNone(respuesta.data["persona"])
            self.assertNotIn("Invitado sin Persona", str(respuesta.data))
            intento = IntentoAcceso.objects.get(pk=respuesta.data["intento_id"])
            self.assertEqual(intento.invitado, "Invitado sin Persona")
            self.assertEqual(intento.invitacion_id, datos["id"])
            self.assertIsNone(intento.persona_id)
        self.como(self.admin)
        detalle = self.client.get(f"/api/intentos-acceso/{intento.pk}/")
        self.assertEqual(detalle.data["invitacion"], datos["id"])

    def test_ajuste_individual_conserva_qr_y_audita_transaccionalmente(self):
        origen, otra = self.crear(), self.crear()
        ruta = f"/api/invitaciones/{origen['id']}/duracion/"
        for duracion in (0, 1441, "60", True):
            self.assertEqual(self.client.patch(ruta, {"duracion_minutos": duracion}, format="json").status_code, 400)
        with patch("invitaciones.services.HistorialDuracionTerreno.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.patch(ruta, {"duracion_minutos": 60}, format="json")
        self.assertEqual(Invitacion.objects.get(pk=origen["id"]).duracion_minutos, 30)

        for _ in range(2):
            respuesta = self.client.patch(ruta, {"duracion_minutos": 60}, format="json")
            self.assertEqual(respuesta.status_code, 200, respuesta.data)
            self.assertEqual(respuesta.data["codigo_qr"], origen["codigo_qr"])
        original = Invitacion.objects.get(pk=origen["id"])
        self.assertEqual(original.expira_en - original.emitida_en, timedelta(minutes=60))
        self.assertEqual(Invitacion.objects.get(pk=otra["id"]).duracion_minutos, 30)
        historial = HistorialDuracionTerreno.objects.get(invitacion=original)
        self.assertEqual((historial.duracion_anterior_minutos, historial.duracion_nueva_minutos), (30, 60))
        self.assertEqual(historial.cambiado_por, self.admin.usuario)
        self.assertLessEqual(historial.cambiado_en, timezone.now())

        revocada = self.client.post(f"/api/invitaciones/{original.pk}/revocar/", {}, format="json")
        self.assertEqual(revocada.status_code, 200)
        self.assertEqual(revocada.data["revocada_por"], self.admin.usuario_id)
        self.assertIsNotNone(revocada.data["revocada_en"])
        self.assertEqual(self.client.patch(ruta, {"duracion_minutos": 90}, format="json").status_code, 400)
        original.refresh_from_db()
        original.estado = Invitacion.Estado.PENDIENTE
        with self.assertRaises(ValidationError):
            original.save()

    def test_vencida_no_se_puede_extender_y_muestra_estado_efectivo(self):
        datos = self.crear()
        ahora = timezone.now()
        Invitacion.objects.filter(pk=datos["id"]).update(
            emitida_en=ahora - timedelta(hours=2), expira_en=ahora - timedelta(hours=1),
        )
        ruta = f"/api/invitaciones/{datos['id']}/"
        self.assertEqual(self.client.get(ruta).data["estado"], "expirada")
        self.assertEqual(
            self.client.patch(ruta + "duracion/", {"duracion_minutos": 150}, format="json").status_code, 410,
        )

    def test_visibilidad_limitada_a_solicitante_y_administrador_territorial(self):
        ajena = self.crear()
        vivienda = Vivienda.objects.create(terreno=self.terreno, identificador="Casa QR", tipo=Vivienda.Tipo.CASA)
        AsignacionVivienda.objects.create(
            persona=self.invitado, vivienda=vivienda,
            tipo_participacion=AsignacionVivienda.TipoParticipacion.PROPIETARIO_ADMIN,
        )
        self.como(self.invitado)
        self.assertEqual(self.emitir_por_nombre().status_code, 403)
        AutorizacionAcceso.objects.create(persona=self.invitado, acceso=self.punto)
        propia = self.emitir_por_nombre().data
        self.assertEqual([fila["id"] for fila in self.client.get("/api/invitaciones/").data["results"]], [propia["id"]])
        self.assertEqual(self.client.get(ajena["link_qr"]).status_code, 404)
        self.assertEqual(self.client.get(propia["link_qr"]).status_code, 200)
        self.assertEqual(
            self.client.post(f"/api/invitaciones/{ajena['id']}/revocar/", {}, format="json").status_code, 404,
        )
        self.como(self.otro_admin)
        self.assertEqual(self.client.get("/api/invitaciones/").data["count"], 0)
        self.assertEqual(self.client.get(propia["link_qr"]).status_code, 404)
        self.como(self.admin)
        self.assertEqual(self.client.get("/api/invitaciones/?ordering=acceso").data["count"], 2)
        self.assertEqual(self.client.get(propia["link_qr"]).status_code, 200)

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
