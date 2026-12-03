import os
from datetime import timedelta
from io import StringIO
from secrets import token_urlsafe
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from personas.models import Persona
from propiedades.models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda
from .models import AutorizacionAcceso, IntentoAcceso


def sembrar():
    call_command("seed_demo", stdout=StringIO())


HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=HASHERS)
class SemillaTests(TestCase):
    def test_lote_repetible_y_relaciones(self):
        clave = token_urlsafe()
        modelos = [Persona, Terreno, Vivienda, PuntoAcceso, AsignacionVivienda, AutorizacionAcceso,
                   IntentoAcceso, get_user_model()]
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=clave):
            sembrar()
            antes = [list(m.objects.order_by("pk").values()) for m in modelos]
            sembrar()
        self.assertEqual([len(filas) for filas in antes], [100, 100, 100, 100, 3, 4, 25, 8])
        self.assertEqual(antes, [list(m.objects.order_by("pk").values()) for m in modelos])
        self.assertEqual(Terreno.objects.filter(administrador__activo=True).count(), 100)
        connection.check_constraints()
        for usuario in get_user_model().objects.all():
            self.assertTrue(usuario.check_password(clave))
        self.assertEqual(Persona.objects.filter(usuario__isnull=False).count(), 7)

    def test_colision_revierte_lote(self):
        usuario = get_user_model().objects.create_user(username="sc4_trabajador")
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=token_urlsafe()), self.assertRaises(CommandError):
            sembrar()
        self.assertEqual(get_user_model().objects.get().pk, usuario.pk)
        self.assertFalse(Persona.objects.exists())
        self.assertFalse(usuario.groups.model.objects.exists())


@override_settings(PASSWORD_HASHERS=HASHERS)
class AccesoTests(APITestCase):
    ruta = "/api/intentos-acceso/"

    @classmethod
    def setUpTestData(cls):
        cls.clave = token_urlsafe()
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=cls.clave):
            sembrar()
        cls.a, cls.b, cls.lateral = list(PuntoAcceso.objects.order_by("pk")[:3])

    def login(self, rol):
        self.client.credentials()
        respuesta = self.client.post("/api/token/", {"username": "sc4_" + rol, "password": self.clave})
        self.assertEqual(respuesta.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + respuesta.data["access"])
        return get_user_model().objects.get(username="sc4_" + rol)

    def intento(self, acceso, resultado):
        res = self.client.post(self.ruta, {"acceso": acceso.pk}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        fila = IntentoAcceso.objects.get(pk=res.data["id"])
        self.assertEqual((fila.resultado, fila.motivo), (resultado, res.data["motivo"]))
        self.assertEqual(fila.acceso, acceso)
        return fila

    def test_residente_y_trabajador(self):
        for rol in ("residente", "trabajador"):
            persona = self.login(rol).persona
            self.assertEqual(self.intento(self.a, "permitido").persona, persona)
            self.intento(self.lateral, "denegado")
        self.assertFalse(persona.asignaciones_vivienda.exists())

    def test_vigencia_y_punto_deshabilitado(self):
        persona = self.login("residente_sin").persona
        self.intento(self.a, "denegado")
        self.intento(self.lateral, "denegado")
        hoy = timezone.localdate()
        permiso = AutorizacionAcceso.objects.create(persona=persona, acceso=self.b,
                                                   fecha_inicio=hoy + timedelta(days=1))
        self.intento(self.b, "denegado")
        permiso.fecha_inicio = permiso.fecha_fin = hoy
        permiso.save()
        self.intento(self.b, "permitido")
        self.b.activo = False
        self.b.save()
        self.assertIn("deshabilitado", self.intento(self.b, "denegado").motivo)

    def test_identidad_y_entradas_invalidas(self):
        antes = IntentoAcceso.objects.count()
        for cabecera in ("", "Bearer invalido"):
            self.client.credentials(HTTP_AUTHORIZATION=cabecera)
            self.assertEqual(self.client.post(self.ruta, {}, format="json").status_code, 401)
        self.login("sin_persona")
        self.assertEqual(self.client.post(self.ruta, {}, format="json").status_code, 403)
        persona = self.login("residente").persona
        for campo in ("persona", "resultado", "fecha", "motivo", "id"):
            res = self.client.post(self.ruta, {"acceso": self.a.pk, campo: "1"}, format="json")
            self.assertEqual(res.status_code, 400)
        for cuerpo in ({}, {"acceso": -1}, [], {"acceso": None}):
            self.assertEqual(self.client.post(self.ruta, cuerpo, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.ruta, "{", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(self.ruta, {"acceso": 99999}, format="json").status_code, 404)
        persona.activo = False
        persona.save()
        self.assertEqual(self.client.post(self.ruta, {"acceso": self.a.pk}, format="json").status_code, 403)
        self.assertEqual(self.client.get(self.ruta).status_code, 403)
        self.assertEqual(IntentoAcceso.objects.count(), antes)

    def test_roles_y_alcance(self):
        for rol in ("residente", "trabajador", "propietario", "sin_permiso"):
            persona = self.login(rol).persona
            fila = self.intento(self.a, "permitido" if rol in ("residente", "trabajador") else "denegado")
            datos = self.client.get(self.ruta).data
            self.assertEqual(datos["count"], IntentoAcceso.objects.filter(persona=persona).count())
            self.assertEqual({r["persona"] for r in datos["results"]}, {persona.pk})
            self.assertEqual(datos["results"][0]["id"], fila.pk)
            self.assertEqual(self.client.get(self.ruta, {"persona": persona.pk+1}).data["count"], 0)

        self.login("admin_a")
        self.intento(self.a, "denegado")
        self.intento(self.b, "denegado")
        self.assertEqual(self.client.get(self.ruta, {"acceso": self.b.pk}).data["count"], 0)
        otro = PuntoAcceso.objects.get(nombre="Entrada SC4-005")
        self.login("residente")
        self.intento(otro, "denegado")
        self.login("admin_a")
        self.assertEqual(self.client.get(self.ruta, {"acceso": otro.pk}).data["count"], 1)
        self.a.terreno = self.b.terreno
        self.a.save()
        self.login("admin_b")
        self.assertEqual(self.client.get(self.ruta, {"acceso": self.a.pk}).data["count"], 0)

    def test_superusuario(self):
        usuario = self.login("sin_persona")
        usuario.is_superuser = True
        usuario.save()
        self.assertEqual(self.client.get(self.ruta).data["count"], 25)
        self.assertEqual(self.client.post(self.ruta, {"acceso": self.a.pk}, format="json").status_code, 403)
        persona = Persona.objects.get(identificador="SC4-100")
        persona.usuario = usuario
        persona.save()
        self.intento(self.a, "denegado")

    def test_filtros_paginacion_y_orden(self):
        self.login("admin_a")
        hoy = timezone.localdate().isoformat()
        filas = IntentoAcceso.objects.filter(acceso=self.a)
        instante = timezone.now()
        filas.update(fecha=instante)
        mas_antiguo = filas.order_by("-pk").first()
        filas.filter(pk=mas_antiguo.pk).update(fecha=instante-timedelta(days=1))
        filtros = {"acceso": self.a.pk}
        pag1 = self.client.get(self.ruta, filtros).data
        pag2 = self.client.get(pag1["next"]).data
        pag3 = self.client.get(pag2["next"]).data
        self.assertEqual(parse_qs(urlsplit(pag2["previous"]).query)["acceso"], [str(self.a.pk)])
        self.assertEqual(pag1["count"], 24)
        paginas = [p["results"] for p in (pag1, pag2, pag3)]
        self.assertEqual([len(p) for p in paginas], [10, 10, 4])
        self.assertEqual([r["id"] for p in paginas for r in p], list(filas.order_by("-fecha", "-id")
                                                                      .values_list("pk", flat=True)))
        persona = Persona.objects.get(identificador="SC4-004")
        filtros.update(resultado="denegado", persona=persona.pk, fecha_desde=hoy, fecha_hasta=hoy)
        combinada = self.client.get(self.ruta, filtros).data
        self.assertEqual(combinada["count"], 8)
        for r in combinada["results"]:
            self.assertEqual((r["persona"], r["resultado"], r["acceso"], r["fecha"][:10]),
                             (persona.pk, "denegado", self.a.pk, hoy))
        self.assertEqual(self.client.get(self.ruta, {"fecha_desde": hoy}).data["count"], 23)
        self.assertEqual(self.client.get(self.ruta, {"fecha_hasta": str(timezone.localdate()-timedelta(days=1))}
                                         ).data["count"], 1)

    def test_filtros_invalidos_e_inmutabilidad(self):
        self.login("residente")
        for query in ("resultado=otro", "persona=x", "acceso=-1", "fecha_desde=2026-02-30", "fecha_desde=2026-2-1",
                      "fecha_hasta=hoy", "persona__gte=0", "persona=1&persona=2",
                      "fecha_desde=2026-02-02&fecha_hasta=2026-02-01"):
            self.assertEqual(self.client.get(self.ruta+"?"+query).status_code, 400, query)
        fila = IntentoAcceso.objects.first()
        for metodo in (self.client.put, self.client.patch, self.client.delete):
            self.assertEqual(metodo(self.ruta).status_code, 405)
            self.assertEqual(metodo(f"{self.ruta}{fila.pk}/").status_code, 404)
        for obj in (fila.acceso, fila.persona, fila.terreno):
            with self.assertRaises(ProtectedError):
                obj.delete()
        panel = admin.site._registry[IntentoAcceso]
        for permiso in (panel.has_add_permission, panel.has_change_permission, panel.has_delete_permission):
            self.assertFalse(permiso(None))

    def test_admin_aplica_el_mismo_alcance(self):
        panel = admin.site._registry[IntentoAcceso]
        for rol, total in (("admin_a", 24), ("admin_b", 1), ("residente", 8), ("sin_persona", 0)):
            usuario = get_user_model().objects.get(username="sc4_" + rol)
            self.assertEqual(panel.get_queryset(SimpleNamespace(user=usuario)).count(), total)

    def test_filtros_individuales(self):
        persona = self.login("residente").persona
        self.login("admin_a")
        for filtro, total in (({"resultado": "permitido"}, 16), ({"resultado": "denegado"}, 8),
                              ({"persona": persona.pk}, 8), ({"acceso": self.lateral.pk}, 0)):
            self.assertEqual(self.client.get(self.ruta, filtro).data["count"], total)

    def test_restricciones_de_autorizacion(self):
        permiso = AutorizacionAcceso.objects.filter(activa=True, fecha_fin=None).first()
        for extra in ({}, {"activa": False, "fecha_fin": permiso.fecha_inicio-timedelta(days=1)}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                AutorizacionAcceso.objects.create(persona=permiso.persona, acceso=permiso.acceso,
                                                  fecha_inicio=permiso.fecha_inicio, **extra)
