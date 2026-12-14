from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APITestCase

from invitaciones.models import Invitacion
from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno

from .models import IntentoAcceso
from .qr import registrar_canje


def crear_caso_qr():
    usuario = get_user_model().objects.create_user(username="admin-qr")
    administrador = Persona.objects.create(
        usuario=usuario, identificador="ADMIN-QR", nombre="Admin", apellido="Prueba",
        fecha_nacimiento="1990-01-01",
    )
    invitado = Persona.objects.create(
        identificador="INVITADO-QR", nombre="Invitado", apellido="Prueba",
        fecha_nacimiento="1990-01-01",
    )
    terreno = Terreno.objects.create(nombre="Terreno QR", administrador=administrador)
    entrada = PuntoAcceso.objects.create(terreno=terreno, nombre="Entrada", tipo=PuntoAcceso.Tipo.PUERTA)
    invitacion = Invitacion.objects.create(
        solicitante=administrador, invitado=invitado, punto_acceso=entrada,
        expira_en=timezone.now() + timedelta(minutes=30),
    )
    return invitacion, entrada


class HistorialQRTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.invitacion, cls.entrada = crear_caso_qr()
        otro = Terreno.objects.create(nombre="Otro terreno")
        cls.lateral = PuntoAcceso.objects.create(terreno=otro, nombre="Lateral", tipo=PuntoAcceso.Tipo.PUERTA)

    def canjear(self, acceso, codigo):
        return self.client.post(
            "/api/accesos/invitacion/", {"codigo_qr": codigo, "acceso": acceso.pk}, format="json",
        )

    def test_punto_incorrecto_no_consume_y_ambas_rutas_comparten_historial(self):
        incorrecto = self.canjear(self.lateral, self.invitacion.codigo_qr)
        desconocido = self.canjear(self.entrada, "codigo-desconocido")
        for respuesta in (incorrecto, desconocido):
            self.assertEqual(respuesta.status_code, 201)
            self.assertEqual(respuesta.data["resultado"], "denegado")
            self.assertIsNone(respuesta.data["persona"])
            intento = IntentoAcceso.objects.get(pk=respuesta.data["intento_id"])
            self.assertIsNone(intento.persona_id)
            self.assertFalse(intento.invitado)
        self.assertEqual(IntentoAcceso.objects.get(pk=incorrecto.data["intento_id"]).invitacion, self.invitacion)
        self.assertIsNone(IntentoAcceso.objects.get(pk=desconocido.data["intento_id"]).invitacion)

        permitido = self.client.post(
            "/api/invitaciones/canjear/",
            {"codigo": self.invitacion.codigo_qr, "punto_acceso": self.entrada.pk}, format="json",
        )
        self.assertEqual(permitido.status_code, 200)
        reusado = self.canjear(self.entrada, self.invitacion.codigo_qr)
        self.assertEqual(reusado.status_code, 201)
        self.assertEqual(reusado.data["resultado"], "denegado")
        self.assertIsNone(reusado.data["persona"])
        self.assertEqual(self.invitacion.intentos_acceso.filter(resultado="permitido").count(), 1)
        intento = self.invitacion.intentos_acceso.get(resultado="permitido")
        self.assertEqual(intento.persona, self.invitacion.invitado)
        self.assertEqual(intento.solicitante, self.invitacion.solicitante.usuario)

    def test_fallo_registrando_revierte_el_consumo(self):
        with patch("accesos.qr.registrar_intento", side_effect=RuntimeError("Fallo de prueba")):
            with self.assertRaises(RuntimeError):
                registrar_canje(self.invitacion.codigo_qr, self.entrada)
        self.invitacion.refresh_from_db()
        self.assertEqual(self.invitacion.estado, Invitacion.Estado.PENDIENTE)
        self.assertIsNone(self.invitacion.usada_en)
        self.assertFalse(IntentoAcceso.objects.exists())


class HistorialQRConcurrenciaTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_dos_canjes_generan_un_permitido_y_un_denegado(self):
        invitacion, entrada = crear_caso_qr()
        barrera = Barrier(2)

        def canjear():
            close_old_connections()
            try:
                barrera.wait(timeout=5)
                registrar_canje(invitacion.codigo_qr, entrada)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futuros = [executor.submit(canjear) for _ in range(2)]
            for futuro in futuros:
                futuro.result(timeout=10)

        self.assertCountEqual(
            invitacion.intentos_acceso.values_list("resultado", flat=True),
            ["permitido", "denegado"],
        )
