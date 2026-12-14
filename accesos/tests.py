import os
from datetime import timedelta
from io import StringIO
from secrets import token_urlsafe
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from personas.models import Persona, RelacionPersonal
from propiedades.models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda
from .models import AutorizacionAcceso, Credencial, DispositivoAcceso, IntentoAcceso
from .services import puede_acceder, registrar_intento


def ejecutar_seed_demo(**opciones):
    call_command("seed_demo", permitir_postgresql=connection.vendor == "postgresql", stdout=StringIO(), **opciones)


def sembrar(clave, clave_lector, **opciones):
    with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=clave, SMARTCONNECT_DEMO_DEVICE_KEY=clave_lector):
        ejecutar_seed_demo(**opciones)


HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=HASHERS)
class SemillaTests(TestCase):
    def test_postgresql_requiere_permiso_explicito(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requiere PostgreSQL.")
        with self.assertRaisesMessage(CommandError, "--permitir-postgresql"):
            call_command("seed_demo", stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())

    def test_sqlite_protege_originales_y_rechaza_opcion_postgresql(self):
        if connection.vendor != "sqlite":
            self.skipTest("Requiere SQLite.")
        for nombre in ("db.sqlite3", "db_clase4.sqlite3"):
            with self.subTest(nombre=nombre), patch.dict(connection.settings_dict, NAME=settings.BASE_DIR / nombre):
                with self.assertRaisesMessage(CommandError, "SMARTCONNECT_SQLITE_PATH"):
                    ejecutar_seed_demo()
        with self.assertRaisesMessage(CommandError, "base configurada sea PostgreSQL"):
            call_command("seed_demo", permitir_postgresql=True, stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())

    def test_lote_repetible_y_relaciones(self):
        clave, clave_lector = token_urlsafe(), token_urlsafe()
        modelos = [Persona, Terreno, Vivienda, PuntoAcceso, AsignacionVivienda, AutorizacionAcceso,
                   IntentoAcceso, get_user_model(), RelacionPersonal, Credencial, DispositivoAcceso]
        sembrar(clave, clave_lector)
        antes = [list(m.objects.order_by("pk").values()) for m in modelos]
        sembrar(token_urlsafe(), token_urlsafe())
        self.assertEqual([len(filas) for filas in antes], [100, 100, 100, 100, 5, 4, 34, 12, 3, 3, 3])
        self.assertEqual(antes, [list(m.objects.order_by("pk").values()) for m in modelos])
        self.assertEqual(Terreno.objects.filter(administrador__activo=True).count(), 100)
        connection.check_constraints()
        usuarios = get_user_model().objects
        for usuario in usuarios.exclude(username="sc4_superusuario"):
            self.assertTrue(usuario.check_password(clave))
        cuenta_demo = usuarios.get(username="sc4_superusuario")
        privilegios_locales = connection.vendor == "sqlite"
        self.assertEqual(cuenta_demo.is_superuser, privilegios_locales)
        self.assertEqual(cuenta_demo.is_staff, privilegios_locales)
        self.assertEqual(cuenta_demo.is_active, privilegios_locales)
        self.assertEqual(cuenta_demo.has_usable_password(), privilegios_locales)
        self.assertEqual(Persona.objects.filter(usuario__isnull=False).count(), 11)
        self.assertEqual(DispositivoAcceso.objects.filter(activo=True).count(), 2)
        self.assertTrue(all(lector.verificar_clave(clave_lector) for lector in DispositivoAcceso.objects.all()))
        self.assertEqual(Credencial.objects.filter(estado="bloqueada").count(), 1)
        tablero = set(IntentoAcceso.objects.values_list("medio", "resultado"))
        self.assertEqual(tablero, {(medio, resultado) for medio in ("legado", "uid", "movil")
                                   for resultado in ("permitido", "denegado")})

    def test_amplia_lote_previo_y_preserva_datos_ajenos(self):
        from accesos.management.commands.seed_demo import Command

        existente = Persona.objects.create(
            identificador="AJENO", nombre="Dato", apellido="Previo", fecha_nacimiento="1990-01-01",
        )
        clave = token_urlsafe()
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=clave):
            Command().cargar_base()
        historial = list(IntentoAcceso.objects.filter(medio="legado").order_by("id").values())
        residente = Persona.objects.get(identificador="SC4-003")
        residente.usuario.set_password(clave)
        residente.usuario.save()
        hash_previo = residente.usuario.password
        sembrar(token_urlsafe(), token_urlsafe())
        self.assertEqual(historial, list(IntentoAcceso.objects.filter(medio="legado").order_by("id").values()))
        self.assertEqual(Persona.objects.get(pk=existente.pk).nombre, "Dato")
        residente.usuario.refresh_from_db()
        self.assertEqual(residente.usuario.password, hash_previo)
        self.assertEqual(Persona.objects.count(), 101)
        self.assertEqual(IntentoAcceso.objects.count(), 34)
        self.assertTrue(get_user_model().objects.get(username="sc4_operador").groups.filter(name="Operador").exists())
        self.assertFalse(Persona.objects.get(identificador="SC4-005").asignaciones_vivienda.exists())

    def test_falta_clave_lector_revierte_lote_nuevo(self):
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=token_urlsafe(), SMARTCONNECT_DEMO_DEVICE_KEY=""):
            with self.assertRaisesMessage(CommandError, "SMARTCONNECT_DEMO_DEVICE_KEY"):
                ejecutar_seed_demo()
        self.assertFalse(Persona.objects.exists())
        self.assertFalse(get_user_model().objects.exists())

    def test_colision_revierte_lote(self):
        usuario = get_user_model().objects.create_user(username="sc4_trabajador")
        with self.assertRaises(CommandError):
            sembrar(token_urlsafe(), token_urlsafe())
        self.assertEqual(get_user_model().objects.get().pk, usuario.pk)
        self.assertFalse(Persona.objects.exists())
        self.assertFalse(usuario.groups.model.objects.exists())

    def test_extension_se_invoca_despues_de_la_carga_y_comparte_transaccion(self):
        def extension(nombre, **kwargs):
            self.assertEqual(nombre, "seed_propiedades")
            self.assertEqual(Persona.objects.count(), 100)
            self.assertEqual(IntentoAcceso.objects.count(), 34)
            raise CommandError("Fallo de la extensión de prueba.")

        modulo = "accesos.management.commands.seed_demo"
        with (
            patch(f"{modulo}.get_commands", return_value={"seed_propiedades": "propiedades"}),
            patch(f"{modulo}.call_command", side_effect=extension) as ejecutar_extension,
            patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD=token_urlsafe(),
                       SMARTCONNECT_DEMO_DEVICE_KEY=token_urlsafe()),
            self.assertRaisesMessage(CommandError, "Fallo de la extensión"),
        ):
            ejecutar_seed_demo(con_semillas_carlos=True)
        self.assertEqual(ejecutar_extension.call_count, 1)
        self.assertFalse(Persona.objects.exists())
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_extension_y_qr_repetibles_sin_volver_a_configurar_claves(self):
        from invitaciones.models import Invitacion

        sembrar(token_urlsafe(), token_urlsafe(), con_semillas_carlos=True)
        with patch.dict(os.environ, SMARTCONNECT_DEMO_PASSWORD="", SMARTCONNECT_DEMO_DEVICE_KEY=""):
            ejecutar_seed_demo(con_semillas_carlos=True)
        self.assertEqual(Persona.objects.count(), 102)
        self.assertEqual(Invitacion.objects.count(), 1)
        self.assertEqual(IntentoAcceso.objects.filter(medio=IntentoAcceso.Medio.QR).count(), 2)


@override_settings(PASSWORD_HASHERS=HASHERS)
class AccesoTests(APITestCase):
    ruta = "/api/intentos-acceso/"

    @classmethod
    def setUpTestData(cls):
        cls.clave = token_urlsafe()
        sembrar(cls.clave, token_urlsafe())
        cls.a, cls.b, cls.lateral = list(PuntoAcceso.objects.order_by("pk")[:3])

    def login(self, rol):
        self.client.credentials()
        respuesta = self.client.post("/api/token/", {"username": "sc4_" + rol, "password": self.clave})
        self.assertEqual(respuesta.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + respuesta.data["access"])
        return get_user_model().objects.get(username="sc4_" + rol)

    def intento(self, persona, acceso, resultado):
        fila = registrar_intento(persona, acceso)
        self.assertEqual(fila.resultado, resultado)
        self.assertEqual(fila.acceso, acceso)
        self.assertEqual(fila.medio, "legado")
        return fila

    def test_residente_y_trabajador(self):
        for rol in ("residente", "trabajador"):
            persona = self.login(rol).persona
            self.assertEqual(self.intento(persona, self.a, "permitido").persona, persona)
            self.intento(persona, self.lateral, "denegado")
        self.assertFalse(persona.asignaciones_vivienda.exists())

    def test_vigencia_y_punto_deshabilitado(self):
        persona = self.login("residente_sin").persona
        self.intento(persona, self.a, "denegado")
        self.intento(persona, self.lateral, "denegado")
        ahora = timezone.now()
        permiso = AutorizacionAcceso.objects.create(persona=persona, acceso=self.b,
                                                   vigente_desde=ahora + timedelta(days=1))
        self.intento(persona, self.b, "denegado")
        permiso.vigente_desde = ahora
        permiso.vigente_hasta = ahora + timedelta(minutes=1)
        permiso.save()
        self.intento(persona, self.b, "permitido")
        self.b.activo = False
        self.b.save()
        self.assertIn("deshabilitado", self.intento(persona, self.b, "denegado").motivo)

    def test_identidad_e_intentos_de_escritura(self):
        antes = IntentoAcceso.objects.count()
        for cabecera in ("", "Bearer invalido"):
            self.client.credentials(HTTP_AUTHORIZATION=cabecera)
            self.assertEqual(self.client.get(self.ruta).status_code, 401)
        self.login("sin_persona")
        self.assertEqual(self.client.get(self.ruta).status_code, 403)
        persona = self.login("residente").persona
        cuerpo = {"acceso": self.a.pk, "persona": persona.pk, "resultado": "permitido", "medio": "uid"}
        self.assertEqual(self.client.post(self.ruta, cuerpo, format="json").status_code, 405)
        persona.activo = False
        persona.save()
        self.assertEqual(self.client.get(self.ruta).status_code, 403)
        self.assertEqual(IntentoAcceso.objects.count(), antes)

    def test_roles_y_alcance(self):
        for rol in ("residente", "trabajador", "propietario", "sin_permiso"):
            persona = self.login(rol).persona
            fila = self.intento(persona, self.a, "permitido" if rol in ("residente", "trabajador") else "denegado")
            datos = self.client.get(self.ruta).data
            self.assertEqual(datos["count"], IntentoAcceso.objects.filter(persona=persona).count())
            self.assertEqual({r["persona"] for r in datos["results"]}, {persona.pk})
            self.assertEqual(datos["results"][0]["id"], fila.pk)
            self.assertEqual(self.client.get(self.ruta, {"persona": persona.pk+1}).data["count"], 0)
            self.assertEqual(self.client.get(f"{self.ruta}{fila.pk}/").status_code, 200)

        admin_a = self.login("admin_a").persona
        fila_a = self.intento(admin_a, self.a, "denegado")
        fila_b = self.intento(admin_a, self.b, "denegado")
        self.assertEqual(self.client.get(self.ruta, {"acceso": self.b.pk}).data["count"], 0)
        self.assertEqual(self.client.get(f"{self.ruta}{fila_a.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"{self.ruta}{fila_b.pk}/").status_code, 404)
        otro = PuntoAcceso.objects.get(nombre="Entrada SC4-005")
        residente = self.login("residente").persona
        self.intento(residente, otro, "denegado")
        self.assertEqual(self.client.get(f"{self.ruta}{fila_a.pk}/").status_code, 404)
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
        self.assertEqual(self.client.get(self.ruta).data["count"], 34)
        fila = IntentoAcceso.objects.first()
        self.assertEqual(self.client.get(f"{self.ruta}{fila.pk}/").status_code, 200)
        self.assertEqual(self.client.post(self.ruta, {"acceso": self.a.pk}, format="json").status_code, 405)

    def test_filtros_paginacion_y_orden(self):
        self.login("admin_a")
        hoy = timezone.localdate().isoformat()
        filas = IntentoAcceso.objects.filter(acceso=self.a, medio="legado")
        instante = timezone.now()
        filas.update(fecha=instante)
        mas_antiguo = filas.order_by("-pk").first()
        filas.filter(pk=mas_antiguo.pk).update(fecha=instante-timedelta(days=1))
        filtros = {"acceso": self.a.pk, "medio": "legado"}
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
        self.assertEqual(self.client.get(self.ruta, {"fecha_desde": hoy, "medio": "legado"}).data["count"], 23)
        self.assertEqual(self.client.get(self.ruta, {"fecha_hasta": str(timezone.localdate()-timedelta(days=1)),
                                                    "medio": "legado"}
                                         ).data["count"], 1)

    def test_orden_explicito_con_desempate_y_alcance_en_dos_paginas(self):
        self.login("admin_a")
        filas = IntentoAcceso.objects.filter(acceso=self.a, medio="legado")
        filas.update(fecha=timezone.now())
        for orden, campos in (
            ("fecha", ("fecha", "id")),
            ("-fecha", ("-fecha", "-id")),
            ("-fecha,id", ("-fecha", "id")),
        ):
            with self.subTest(orden=orden):
                primera = self.client.get(self.ruta, {"ordering": orden, "medio": "legado"})
                self.assertEqual(primera.status_code, 200, primera.data)
                segunda = self.client.get(primera.data["next"])
                self.assertEqual(segunda.status_code, 200, segunda.data)
                self.assertEqual(segunda.data["count"], 24)
                self.assertEqual(parse_qs(urlsplit(primera.data["next"]).query)["ordering"], [orden])
                ids = [fila["id"] for pagina in (primera, segunda) for fila in pagina.data["results"]]
                self.assertEqual(ids, list(filas.order_by(*campos).values_list("id", flat=True)[:20]))
        ajeno = self.client.get(self.ruta, {"acceso": self.b.pk, "ordering": "fecha"})
        self.assertEqual(ajeno.data["count"], 0)

    def test_intento_sin_persona_solo_visible_por_alcance_administrativo(self):
        fila = registrar_intento(acceso=self.a, medio="uid", resultado="denegado", motivo="UID desconocido")
        detalle = f"{self.ruta}{fila.pk}/"
        for rol, codigo in (("admin_a", 200), ("admin_b", 404), ("residente", 404), ("propietario", 404)):
            with self.subTest(rol=rol):
                self.login(rol)
                self.assertEqual(self.client.get(detalle).status_code, codigo)
                listado = self.client.get(self.ruta, {"medio": "uid", "ordering": "id"})
                self.assertEqual(fila.pk in {r["id"] for r in listado.data["results"]}, codigo == 200)
        usuario = self.login("sin_persona")
        usuario.is_superuser = True
        usuario.save()
        self.assertIsNone(self.client.get(detalle).data["persona"])

    def test_filtros_invalidos_e_inmutabilidad(self):
        self.login("residente")
        for query in ("resultado=otro", "persona=x", "acceso=-1", "fecha_desde=2026-02-30", "fecha_desde=2026-2-1",
                      "fecha_hasta=hoy", "persona__gte=0", "persona=1&persona=2",
                      "fecha_desde=2026-02-02&fecha_hasta=2026-02-01", "ordering=persona__correo",
                      "ordering=fecha,-fecha", "ordering=fecha&ordering=id", "ordering=", "ordering=fecha,"):
            self.assertEqual(self.client.get(self.ruta+"?"+query).status_code, 400, query)
        fila = IntentoAcceso.objects.first()
        for metodo in (self.client.post, self.client.put, self.client.patch, self.client.delete):
            self.assertEqual(metodo(self.ruta).status_code, 405)
            self.assertEqual(metodo(f"{self.ruta}{fila.pk}/").status_code, 405)
        for obj in (fila.acceso, fila.persona, fila.terreno):
            with self.assertRaises(ProtectedError):
                obj.delete()
        panel = admin.site._registry[IntentoAcceso]
        for permiso in (panel.has_add_permission, panel.has_change_permission, panel.has_delete_permission):
            self.assertFalse(permiso(None))

    def test_admin_aplica_el_mismo_alcance(self):
        panel = admin.site._registry[IntentoAcceso]
        for rol, total in (("admin_a", 33), ("admin_b", 1), ("residente", 12), ("sin_persona", 0)):
            usuario = get_user_model().objects.get(username="sc4_" + rol)
            self.assertEqual(panel.get_queryset(SimpleNamespace(user=usuario)).count(), total)

    def test_filtros_individuales(self):
        persona = self.login("residente").persona
        self.login("admin_a")
        for filtro, total in (({"resultado": "permitido", "medio": "legado"}, 16),
                              ({"resultado": "denegado", "medio": "legado"}, 8),
                              ({"persona": persona.pk}, 12), ({"acceso": self.lateral.pk}, 2),
                              ({"medio": "legado"}, 24), ({"medio": "uid"}, 5), ({"medio": "movil"}, 4)):
            self.assertEqual(self.client.get(self.ruta, filtro).data["count"], total)

    def test_restricciones_de_autorizacion(self):
        permiso = AutorizacionAcceso.objects.filter(estado=AutorizacionAcceso.Estado.ACTIVO, vigente_hasta=None).first()
        for extra in ({}, {"estado": AutorizacionAcceso.Estado.REVOCADO, "vigente_hasta": permiso.vigente_desde-timedelta(days=1)}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                AutorizacionAcceso.objects.create(persona=permiso.persona, acceso=permiso.acceso,
                                                  vigente_desde=permiso.vigente_desde, **extra)

class CredencialesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        usuarios = get_user_model().objects
        cls.root = usuarios.create_superuser("root_f3")
        cls.admin_a = usuarios.create_user("admin_f3_a")
        cls.usuario_comun = usuarios.create_user("user_f3")

        from personas.models import Persona
        from propiedades.models import Terreno, PuntoAcceso, Vivienda, AsignacionVivienda
        from django.utils import timezone

        cls.persona1 = Persona.objects.create(
            identificador="F3-P01", nombre="Juan", apellido="Perez",
            fecha_nacimiento="1990-01-01", usuario=cls.root
        )
        cls.persona2 = Persona.objects.create(
            identificador="F3-P02", nombre="Maria", apellido="Garcia",
            fecha_nacimiento="1985-05-05", usuario=cls.admin_a
        )
        cls.terreno_a = Terreno.objects.create(
            nombre="Terreno F3-A", administrador=cls.persona1
        )
        cls.punto_a = PuntoAcceso.objects.create(
            terreno=cls.terreno_a, nombre="Entrada F3-A", tipo="porton", activo=True
        )
        cls.vivienda_a = Vivienda.objects.create(
            terreno=cls.terreno_a, identificador="Casa F3-A1", tipo="casa"
        )
        cls.asignacion = AsignacionVivienda.objects.create(
            persona=cls.persona1, vivienda=cls.vivienda_a,
            tipo_participacion=AsignacionVivienda.TipoParticipacion.PROPIETARIO_ADMIN,
            fecha_inicio=timezone.localdate(), activa=True
        )

    def login(self, username):
        self.client.credentials()
        User = __import__("django.contrib.auth", fromlist=["get_user_model"]).get_user_model()
        self.client.force_authenticate(User.objects.get(username=username))
        return User.objects.get(username=username)

    def test_creacion_credencial_valida(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona2.pk,
            "uid": "UID-TEST-001",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["uid"], "UID-TEST-001")

    def test_uid_duplicado(self):
        self.login("root_f3")
        self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "UID-DUP-001",
            "estado": "activa",
        }, format="json")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona2.pk,
            "uid": "UID-DUP-001",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("uid", res.data)

    def test_uid_duplicado_diferentes_mayusculas(self):
        self.login("root_f3")
        self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "uid-dup-002",
            "estado": "activa",
        }, format="json")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona2.pk,
            "uid": "UID-DUP-002",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("uid", res.data)

    def test_uid_vacio(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("uid", res.data)

    def test_credencial_vinculada_a_persona_existente(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "UID-LINK-001",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["persona"], self.persona1.pk)

    def test_estado_valido_e_invalido(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "UID-EST-001",
            "estado": "invalido",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("estado", res.data)

    def test_bloqueo_de_credencial(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "UID-BLOQ-001",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        cred_id = res.data["id"]
        res = self.client.patch(f"/api/credenciales/{cred_id}/", {
            "estado": "bloqueada",
        }, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["estado"], "bloqueada")

    def test_eliminacion_credencial_prefiere_bloqueo(self):
        self.login("root_f3")
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona1.pk,
            "uid": "UID-DEL-001",
            "estado": "activa",
        }, format="json")
        cred_id = res.data["id"]
        res = self.client.delete(f"/api/credenciales/{cred_id}/")
        self.assertEqual(res.status_code, 204, res.data)
        from .models import Credencial
        cred = Credencial.objects.get(pk=cred_id)
        self.assertEqual(cred.estado, "bloqueada")

class DispositivosTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        usuarios = get_user_model().objects
        cls.root = usuarios.create_superuser("root_f3_dev")
        cls.admin_a = usuarios.create_user("admin_f3_dev_a")
        cls.usuario_comun = usuarios.create_user("user_f3_dev")
        from personas.models import Persona
        from propiedades.models import Terreno, PuntoAcceso
        cls.persona_admin = Persona.objects.create(
            identificador="F3D-P01", nombre="Admin", apellido="Terreno",
            fecha_nacimiento="1980-01-01", usuario=cls.admin_a
        )
        cls.terreno_a = Terreno.objects.create(
            nombre="Terreno F3D-A", administrador=cls.persona_admin
        )
        cls.terreno_b = Terreno.objects.create(
            nombre="Terreno F3D-B", administrador=cls.persona_admin
        )
        cls.punto_a = PuntoAcceso.objects.create(
            terreno=cls.terreno_a, nombre="Entrada F3D-A", tipo="porton", activo=True
        )
        cls.punto_b = PuntoAcceso.objects.create(
            terreno=cls.terreno_b, nombre="Entrada F3D-B", tipo="puerta", activo=True
        )
    def login(self, username):
        self.client.credentials()
        User = __import__("django.contrib.auth", fromlist=["get_user_model"]).get_user_model()
        self.client.force_authenticate(User.objects.get(username=username))
        return User.objects.get(username=username)

    def test_dispositivo_creado_correctamente(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Principal",
            "identificador": "DEV-001",
            "acceso": self.punto_a.pk,
            "clave": "clave-secreta-123",
            "activo": True,
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["nombre"], "Lector Principal")
        self.assertEqual(res.data["identificador"], "DEV-001")
        self.assertNotIn("clave_hash", res.data)

    def test_identificador_dispositivo_duplicado(self):
        self.login("root_f3_dev")
        self.client.post("/api/dispositivos/", {
            "nombre": "Lector 1", "identificador": "DEV-DUP-001",
            "acceso": self.punto_a.pk, "clave": "clave-123",
        }, format="json")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector 2", "identificador": "DEV-DUP-001",
            "acceso": self.punto_b.pk, "clave": "clave-456",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("identificador", res.data)

    def test_clave_almacenada_como_hash(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Hash", "identificador": "DEV-HASH-001",
            "acceso": self.punto_a.pk, "clave": "clave-prueba-hash",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        from .models import DispositivoAcceso
        d = DispositivoAcceso.objects.get(identificador="DEV-HASH-001")
        self.assertNotEqual(d.clave_hash, "clave-prueba-hash")
        self.assertTrue(d.verificar_clave("clave-prueba-hash"))

    def test_clave_correcta_aceptada(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Clave", "identificador": "DEV-CLAVE-001",
            "acceso": self.punto_a.pk, "clave": "clave-correcta",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        from .models import DispositivoAcceso
        d = DispositivoAcceso.objects.get(identificador="DEV-CLAVE-001")
        self.assertTrue(d.verificar_clave("clave-correcta"))

    def test_clave_incorrecta_rechazada(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Mal", "identificador": "DEV-CLAVE-MAL-001",
            "acceso": self.punto_a.pk, "clave": "clave-correcta",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        from .models import DispositivoAcceso
        d = DispositivoAcceso.objects.get(identificador="DEV-CLAVE-MAL-001")
        self.assertFalse(d.verificar_clave("clave-incorrecta"))

    def test_dispositivo_inactivo_no_autentica(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Inactivo", "identificador": "DEV-INACT-001",
            "acceso": self.punto_a.pk, "clave": "clave-123", "activo": False,
        }, format="json")
        self.assertEqual(res.status_code, 201)
        from .models import DispositivoAcceso
        d = DispositivoAcceso.objects.get(identificador="DEV-INACT-001")
        self.assertFalse(d.activo)

    def test_serializer_no_expone_clave_hash(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector No Hash", "identificador": "DEV-NOHASH-001",
            "acceso": self.punto_a.pk, "clave": "clave-secreta",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertNotIn("clave_hash", res.data)
        self.assertNotIn("clave", res.data)

    def test_admin_gestion_dispositivo_otro_terreno(self):
        from django.contrib.auth import get_user_model
        from personas.models import Persona
        from propiedades.models import Terreno, PuntoAcceso
        otro_u = get_user_model().objects.create_user("otro_admin_f3d")
        otro_p = Persona.objects.create(
            identificador="F3D-P02", nombre="Otro", apellido="Admin",
            fecha_nacimiento="1980-01-01", usuario=otro_u
        )
        t_otro = Terreno.objects.create(
            nombre="Terreno F3D-Otro", administrador=otro_p
        )
        p_otro = PuntoAcceso.objects.create(
            terreno=t_otro, nombre="Entrada F3D-Otro", tipo="porton", activo=True
        )
        self.login("admin_f3_dev_a")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Ajeno", "identificador": "DEV-AJENO-001",
            "acceso": p_otro.pk, "clave": "clave-ajeno",
        }, format="json")
        self.assertEqual(res.status_code, 403, res.data)

    def test_usuario_comun_sin_permisos_gestion(self):
        self.login("user_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Comun", "identificador": "DEV-COMUN-001",
            "acceso": self.punto_a.pk, "clave": "clave-comun",
        }, format="json")
        self.assertEqual(res.status_code, 403, res.data)
        res = self.client.post("/api/credenciales/", {
            "persona": self.persona_admin.pk, "uid": "UID-COMUN-001",
            "estado": "activa",
        }, format="json")
        self.assertEqual(res.status_code, 403, res.data)

    def test_dispositivo_asociado_a_otro_acceso_rechazado(self):
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Acceso A", "identificador": "DEV-ACC-A-001",
            "acceso": self.punto_a.pk, "clave": "clave-acc-a",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        from .models import DispositivoAcceso
        d = DispositivoAcceso.objects.get(identificador="DEV-ACC-A-001")
        self.assertEqual(d.acceso_id, self.punto_a.pk)
        self.assertNotEqual(d.acceso_id, self.punto_b.pk)

    def test_credenciales_lector_ausentes_devuelven_401(self):
        from rest_framework.test import APIClient
        client = APIClient()
        res = client.post("/api/accesos/uid/", {
            "uid": "UID-XXX", "acceso": self.punto_a.pk,
        }, format="json")
        self.assertEqual(res.status_code, 401, res.data)

    def test_clave_lector_incorrecta_devuelven_401(self):
        from rest_framework.test import APIClient
        client = APIClient()
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector Auth", "identificador": "DEV-AUTH-001",
            "acceso": self.punto_a.pk, "clave": "clave-auth",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        client = APIClient()
        client.HTTP_X_DEVICE_ID = "DEV-AUTH-001"
        client.HTTP_X_DEVICE_KEY = "clave-incorrecta"
        res = client.post("/api/accesos/uid/", {
            "uid": "UID-XXX", "acceso": self.punto_a.pk,
        }, format="json", **{"HTTP_X_DEVICE_ID": "DEV-AUTH-001", "HTTP_X_DEVICE_KEY": "clave-incorrecta"})
        self.assertEqual(res.status_code, 401, res.data)

    def test_jwt_normal_insuficiente_para_autenticar_lector(self):
        token = AccessToken.for_user(self.usuario_comun)
        res = self.client.post("/api/accesos/uid/", {
            "uid": "UID-XXX", "acceso": self.punto_a.pk,
        }, format="json", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(res.status_code, 401, res.data)
        self.assertFalse(IntentoAcceso.objects.exists())


@override_settings(PASSWORD_HASHERS=HASHERS)
class AccesoUIDTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        usuarios = get_user_model().objects
        cls.root = usuarios.create_superuser("root_uid")
        from personas.models import Persona
        from propiedades.models import Terreno, PuntoAcceso
        from django.utils import timezone

        cls.persona_autorizada = Persona.objects.create(
            identificador="UID-P01", nombre="Autorizada", apellido="Persona",
            fecha_nacimiento="1990-01-01", usuario=cls.root, activo=True
        )
        cls.persona_sin_permiso = Persona.objects.create(
            identificador="UID-P02", nombre="Sin", apellido="Permiso",
            fecha_nacimiento="1990-01-01", activo=True
        )
        cls.persona_inactiva = Persona.objects.create(
            identificador="UID-P03", nombre="Inactiva", apellido="Persona",
            fecha_nacimiento="1985-01-01", activo=False
        )
        cls.terreno = Terreno.objects.create(
            nombre="Terreno UID", administrador=cls.persona_autorizada
        )
        cls.punto = PuntoAcceso.objects.create(
            terreno=cls.terreno, nombre="Entrada UID", tipo="porton", activo=True
        )
        cls.punto_inactivo = PuntoAcceso.objects.create(
            terreno=cls.terreno, nombre="Entrada Inactiva", tipo="puerta", activo=False
        )

        from .models import Credencial, DispositivoAcceso
        cls.dispositivo = DispositivoAcceso.objects.create(
            nombre="Lector UID", identificador="DEV-UID-001",
            acceso=cls.punto, activo=True
        )
        cls.clave = token_urlsafe()
        cls.dispositivo.set_clave(cls.clave)
        cls.dispositivo.save()

        cls.cred_activa = Credencial.objects.create(
            persona=cls.persona_autorizada, uid="UID-ACTIVA-001", estado="activa"
        )
        cls.cred_bloqueada = Credencial.objects.create(
            persona=cls.persona_autorizada, uid="UID-BLOQUEADA-001", estado="bloqueada"
        )
        cls.cred_persona_inactiva = Credencial.objects.create(
            persona=cls.persona_inactiva, uid="UID-PERSONA-INACTIVA", estado="activa"
        )
        cls.cred_sin_permiso = Credencial.objects.create(
            persona=cls.persona_sin_permiso, uid="UID-SIN-PERMISO", estado="activa"
        )

        cls.autorizacion = AutorizacionAcceso.objects.create(
            persona=cls.persona_autorizada, acceso=cls.punto,
            vigente_desde=timezone.now()
        )

    def enviar(self, uid="UID-ACTIVA-001", **campos):
        return self.client.post(
            "/api/accesos/uid/", {"uid": uid, "acceso": self.punto.pk, **campos},
            format="json", **self.headers(),
        )

    def headers(self):
        return {"HTTP_X_DEVICE_ID": self.dispositivo.identificador, "HTTP_X_DEVICE_KEY": self.clave}

    def verificar_intento(self, respuesta, resultado, motivo, persona):
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(set(respuesta.data), {"intento_id", "resultado", "motivo", "persona", "acceso"})
        self.assertEqual(respuesta.data["resultado"], resultado)
        self.assertEqual(respuesta.data["motivo"], motivo)
        self.assertEqual(respuesta.data["acceso"], {"id": self.punto.pk, "nombre": self.punto.nombre})
        esperado = {"id": persona.pk, "nombre": f"{persona.nombre} {persona.apellido}"} if resultado == "permitido" else None
        self.assertEqual(respuesta.data["persona"], esperado)
        self.assertEqual(IntentoAcceso.objects.count(), 1)
        intento = IntentoAcceso.objects.get(pk=respuesta.data["intento_id"])
        self.assertEqual((intento.resultado, intento.motivo, intento.medio), (resultado, motivo, "uid"))
        self.assertEqual((intento.persona, intento.acceso, intento.terreno), (persona, self.punto, self.terreno))
        return intento

    def test_uid_normalizado_y_autorizado(self):
        antes = timezone.now()
        intento = self.verificar_intento(
            self.enviar("  uid-activa-001  "), "permitido", "Persona autorizada", self.persona_autorizada,
        )
        self.assertLessEqual(antes, intento.fecha)
        self.assertLessEqual(intento.fecha, timezone.now())

    def test_credencial_bloqueada(self):
        self.verificar_intento(
            self.enviar("UID-BLOQUEADA-001"), "denegado", "Credencial bloqueada", self.persona_autorizada,
        )

    def test_asignacion_a_vivienda_sin_autorizacion(self):
        vivienda = Vivienda.objects.create(terreno=self.terreno, tipo="casa", identificador="Casa UID")
        AsignacionVivienda.objects.create(
            persona=self.persona_sin_permiso, vivienda=vivienda, tipo_participacion="residente",
        )
        self.verificar_intento(
            self.enviar("UID-SIN-PERMISO"), "denegado", "No existe una autorización vigente", self.persona_sin_permiso,
        )

    def test_persona_inactiva_con_autorizacion(self):
        AutorizacionAcceso.objects.create(persona=self.persona_inactiva, acceso=self.punto)
        self.verificar_intento(
            self.enviar("UID-PERSONA-INACTIVA"), "denegado", "Persona inactiva", self.persona_inactiva,
        )

    def test_lector_vinculado_a_otro_acceso(self):
        self.assertEqual(self.enviar(acceso=self.punto_inactivo.pk).status_code, 403)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_acceso_inexistente(self):
        self.assertEqual(self.enviar(acceso=99999).status_code, 404)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_cuerpo_invalido(self):
        ruta = "/api/accesos/uid/"
        res = self.client.post(ruta, "{", content_type="application/json", **self.headers())
        self.assertEqual(res.status_code, 400)
        for cuerpo in (
            {}, [], {"uid": "UID-ACTIVA-001"}, {"acceso": self.punto.pk},
            {"uid": "", "acceso": self.punto.pk}, {"uid": 12, "acceso": self.punto.pk},
            {"uid": "ß" * 51, "acceso": self.punto.pk},
            {"uid": "UID-ACTIVA-001", "acceso": "1"}, {"uid": "UID-ACTIVA-001", "acceso": -1},
        ):
            with self.subTest(cuerpo=cuerpo):
                res = self.client.post(ruta, cuerpo, format="json", **self.headers())
                self.assertEqual(res.status_code, 400, res.data)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_uid_desconocido_e_historial_sin_persona(self):
        intento = self.verificar_intento(self.enviar("UID-NO-EXISTE"), "denegado", "UID desconocido", None)
        ruta = f"/api/intentos-acceso/{intento.pk}/"
        self.client.force_authenticate(self.root)
        res = self.client.get(ruta)
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data["persona"])
        self.assertEqual(self.client.get("/api/intentos-acceso/").data["count"], 1)
        residente = get_user_model().objects.create_user("residente_uid")
        self.persona_sin_permiso.usuario = residente
        self.persona_sin_permiso.save()
        self.client.force_authenticate(residente)
        self.assertEqual(self.client.get(ruta).status_code, 404)
        self.assertEqual(self.client.get("/api/intentos-acceso/").data["count"], 0)

    def verificar_autorizacion_no_vigente(self):
        self.autorizacion.save()
        self.verificar_intento(
            self.enviar(), "denegado", "No existe una autorización vigente", self.persona_autorizada,
        )

    def test_autorizacion_vencida(self):
        self.autorizacion.vigente_desde = self.autorizacion.vigente_hasta = timezone.now() - timedelta(days=1)
        self.verificar_autorizacion_no_vigente()

    def test_autorizacion_futura(self):
        self.autorizacion.vigente_desde = timezone.now() + timedelta(days=1)
        self.verificar_autorizacion_no_vigente()

    def test_autorizacion_desactivada(self):
        self.autorizacion.estado = AutorizacionAcceso.Estado.REVOCADO
        self.verificar_autorizacion_no_vigente()

    def test_autorizacion_de_otro_punto(self):
        self.autorizacion.acceso = self.punto_inactivo
        self.verificar_autorizacion_no_vigente()

    def test_acceso_inactivo_se_registra_como_denegado(self):
        self.punto.activo = False
        self.punto.save()
        self.verificar_intento(
            self.enviar(), "denegado", "Punto de acceso deshabilitado", self.persona_autorizada,
        )

    def test_lector_inactivo_no_registra_intento(self):
        self.dispositivo.activo = False
        self.dispositivo.save()
        self.assertEqual(self.enviar().status_code, 401)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_suplantacion_y_manipulacion_no_registran_intento(self):
        for campo, valor in {
            "persona": self.persona_sin_permiso.pk, "resultado": "permitido", "medio": "movil",
            "motivo": "Inyectado", "terreno": self.terreno.pk, "fecha": "2026-01-01",
        }.items():
            with self.subTest(campo=campo):
                respuesta = self.enviar("UID-SIN-PERMISO", **{campo: valor})
                self.assertEqual(respuesta.status_code, 400, respuesta.data)
                self.assertIn(campo, respuesta.data)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_servicio_registra_decisiones_internas_y_comparte_transaccion(self):
        decision = puede_acceder(self.persona_autorizada, self.punto)
        self.assertEqual(decision, {"permitido": True, "motivo": "Persona autorizada"})
        movil = registrar_intento(
            self.persona_autorizada, self.punto, medio="movil", resultado="permitido", motivo=decision["motivo"],
        )
        with transaction.atomic():
            qr = registrar_intento(
                acceso=self.punto, medio="qr", resultado="denegado", motivo="Invitación desconocida",
                invitado="Invitada Demo", solicitante=self.root,
            )
            qr.refresh_from_db()
            self.assertIsNone(qr.persona)
            self.assertEqual((qr.invitado, qr.solicitante, qr.terreno), ("Invitada Demo", self.root, self.terreno))
            transaction.set_rollback(True)
        self.assertEqual(list(IntentoAcceso.objects.values_list("pk", "medio")), [(movil.pk, "movil")])

    def test_servicio_rechaza_decisiones_incompletas(self):
        with self.assertRaises(ValueError):
            registrar_intento(self.persona_autorizada, self.punto, medio="uid", resultado="permitido")
        self.assertFalse(IntentoAcceso.objects.exists())


class AccesoMovilTests(APITestCase):
    ruta = "/api/accesos/movil/"

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user("movil")
        cls.sin_persona = get_user_model().objects.create_user("movil_sin_persona")
        cls.persona = Persona.objects.create(
            usuario=cls.usuario, identificador="MOV-001", nombre="Persona", apellido="Móvil",
            fecha_nacimiento="1990-01-01",
        )
        cls.terreno = Terreno.objects.create(nombre="Terreno móvil")
        cls.acceso = PuntoAcceso.objects.create(terreno=cls.terreno, nombre="Entrada móvil", tipo="puerta")
        cls.autorizacion = AutorizacionAcceso.objects.create(persona=cls.persona, acceso=cls.acceso)

    def setUp(self):
        self.autenticar(self.usuario)

    def autenticar(self, usuario):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(usuario)}")

    def enviar(self, **campos):
        return self.client.post(self.ruta, {"acceso": self.acceso.pk, **campos}, format="json")

    def verificar_intento(self, respuesta, resultado, motivo):
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(IntentoAcceso.objects.count(), 1)
        intento = IntentoAcceso.objects.get()
        datos_persona = {"id": self.persona.pk, "nombre": str(self.persona)} if resultado == "permitido" else None
        self.assertEqual(respuesta.data, {
            "intento_id": intento.pk,
            "resultado": resultado,
            "motivo": motivo,
            "persona": datos_persona,
            "acceso": {"id": self.acceso.pk, "nombre": self.acceso.nombre},
        })
        self.assertEqual((intento.persona, intento.acceso, intento.terreno), (self.persona, self.acceso, self.terreno))
        self.assertEqual((intento.medio, intento.resultado, intento.motivo), ("movil", resultado, motivo))
        return intento

    def test_persona_autorizada_con_vivienda(self):
        vivienda = Vivienda.objects.create(terreno=self.terreno, tipo="casa", identificador="Casa móvil")
        AsignacionVivienda.objects.create(persona=self.persona, vivienda=vivienda, tipo_participacion="residente")
        antes = timezone.now()
        intento = self.verificar_intento(self.enviar(), "permitido", "Persona autorizada")
        self.assertLessEqual(antes, intento.fecha)
        self.assertLessEqual(intento.fecha, timezone.now())

    def test_persona_autorizada_sin_vivienda_aparece_en_historial(self):
        self.assertFalse(self.persona.asignaciones_vivienda.exists())
        self.assertFalse(Credencial.objects.exists())
        self.assertFalse(DispositivoAcceso.objects.exists())
        intento = self.verificar_intento(self.enviar(), "permitido", "Persona autorizada")
        legado = registrar_intento(self.persona, self.acceso)
        ruta = "/api/intentos-acceso/"
        res = self.client.get(f"{ruta}{intento.pk}/")
        self.assertEqual((res.status_code, res.data["medio"]), (200, "movil"))
        for medio, fila in (("movil", intento), ("legado", legado)):
            res = self.client.get(ruta, {"medio": medio})
            self.assertEqual([(r["id"], r["medio"]) for r in res.data["results"]], [(fila.pk, medio)])

    def test_persona_sin_autorizacion(self):
        self.autorizacion.delete()
        self.verificar_intento(self.enviar(), "denegado", "No existe una autorización vigente")

    def test_persona_inactiva(self):
        self.persona.activo = False
        self.persona.save(update_fields=["activo"])
        self.verificar_intento(self.enviar(), "denegado", "Persona inactiva")

    def test_autorizacion_vencida_futura_o_desactivada(self):
        ahora = timezone.now()
        for inicio, fin, activa in (
            (ahora - timedelta(days=1), ahora - timedelta(days=1), True),
            (ahora + timedelta(days=1), None, True),
            (ahora, None, False),
        ):
            with self.subTest(inicio=inicio, fin=fin, activa=activa), transaction.atomic():
                AutorizacionAcceso.objects.filter(pk=self.autorizacion.pk).update(
                    vigente_desde=inicio, vigente_hasta=fin,
                    estado=AutorizacionAcceso.Estado.ACTIVO if activa else AutorizacionAcceso.Estado.REVOCADO,
                )
                self.verificar_intento(self.enviar(), "denegado", "No existe una autorización vigente")
                transaction.set_rollback(True)

    def test_punto_inactivo(self):
        self.acceso.activo = False
        self.acceso.save(update_fields=["activo"])
        self.verificar_intento(self.enviar(), "denegado", "Punto de acceso deshabilitado")

    def test_punto_inexistente(self):
        self.assertEqual(self.enviar(acceso=self.acceso.pk + 100).status_code, 404)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_jwt_ausente_o_invalido(self):
        self.client.credentials()
        self.assertEqual(self.enviar().status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalido")
        self.assertEqual(self.enviar().status_code, 401)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_usuario_sin_persona_vinculada(self):
        self.autenticar(self.sin_persona)
        self.assertEqual(self.enviar().status_code, 403)
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_cuerpo_invalido_o_manipulado(self):
        for cuerpo in ({}, [], {"acceso": "1"}, {"acceso": True}, {"acceso": 1.0}, {"acceso": 0}):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(self.client.post(self.ruta, cuerpo, format="json").status_code, 400)
        for campo, valor in {
            "persona": self.persona.pk + 100, "resultado": "permitido", "motivo": "alterado",
            "fecha": "2026-01-01", "medio": "uid", "terreno": self.terreno.pk, "uid": "UID001",
        }.items():
            with self.subTest(campo=campo):
                res = self.enviar(**{campo: valor})
                self.assertEqual(res.status_code, 400, res.data)
                self.assertIn(campo, res.data)
        self.assertEqual(self.client.post(self.ruta, "{", content_type="application/json").status_code, 400)
        self.assertFalse(IntentoAcceso.objects.exists())
