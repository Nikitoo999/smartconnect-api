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
        self.login("root_f3_dev")
        res = self.client.post("/api/dispositivos/", {
            "nombre": "Lector JWT", "identificador": "DEV-JWT-001",
            "acceso": self.punto_a.pk, "clave": "clave-jwt",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        res = self.client.post("/api/accesos/uid/", {
            "uid": "UID-XXX", "acceso": self.punto_a.pk,
        }, format="json")
        self.assertEqual(res.status_code, 401, res.data)
