from datetime import timedelta
from secrets import token_urlsafe
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APITestCase

from personas.models import Persona
from accesos.models import AutorizacionAcceso

from .models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PuntoAcceso,
    Terreno,
    Vivienda,
)
from .services.autorizacion import persona_tiene_acceso, puede_gestionar


Tipo = AsignacionVivienda.TipoParticipacion


class PropiedadesAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.clave = token_urlsafe(24)
        cls.root = usuarios.create_superuser("root", password=cls.clave)
        cls.sin_persona = usuarios.create_user("sin-persona")
        cls.personas = {}
        for rol in ("admin_a", "admin_b", "dueno_a", "dueno_b", "propietario", "inquilino",
                    "residente", "vencido", "futuro", "inactivo", "baja"):
            cls.personas[rol] = Persona.objects.create(
                usuario=usuarios.create_user(rol), identificador=rol, activo=rol != "inactivo",
                nombre=rol, apellido="Prueba", fecha_nacimiento="1990-01-01",
            )
        cls.a, cls.b = [
            Terreno.objects.create(nombre=zona, administrador=cls.personas["admin_" + zona])
            for zona in ("a", "b")
        ]
        cls.va, cls.vb, cls.libre = [
            Vivienda.objects.create(terreno=t, identificador=i, tipo="casa")
            for t, i in ((cls.a, "1"), (cls.b, "1"), (cls.a, "2"))
        ]
        cls.pa, cls.pb = [
            PuntoAcceso.objects.create(terreno=t, nombre="Principal", tipo="porton")
            for t in (cls.a, cls.b)
        ]
        cls.hoy = timezone.localdate()
        ayer, manana = cls.hoy - timedelta(days=1), cls.hoy + timedelta(days=1)
        cls.asignaciones = {}
        for rol, casa, tipo in (
            ("dueno_a", cls.va, Tipo.PROPIETARIO_ADMIN), ("dueno_b", cls.vb, Tipo.PROPIETARIO_ADMIN),
            ("propietario", cls.va, Tipo.PROPIETARIO), ("inquilino", cls.va, Tipo.ARRENDATARIO),
            ("residente", cls.va, Tipo.RESIDENTE), ("futuro", cls.va, Tipo.RESIDENTE),
            ("vencido", cls.va, Tipo.RESIDENTE), ("baja", cls.va, Tipo.RESIDENTE),
            ("inactivo", cls.va, Tipo.PROPIETARIO_ADMIN),
        ):
            cls.asignaciones[rol] = AsignacionVivienda.objects.create(
                persona=cls.personas[rol], vivienda=casa, tipo_participacion=tipo,
                fecha_inicio=manana if rol == "futuro" else ayer,
                fecha_fin=ayer if rol == "vencido" else None, activa=rol != "baja",
            )

    def como(self, rol):
        self.client.force_authenticate(self.personas[rol].usuario)

    def estado(self):
        return [list(modelo.objects.order_by("pk").values()) for modelo in
                (Terreno, Vivienda, PuntoAcceso, AsignacionVivienda, Persona)]

    def solicitar(self, metodo, ruta, esperado, datos=None):
        anterior = self.estado() if esperado >= 400 else None
        respuesta = getattr(self.client, metodo)("/api/" + ruta, datos, format="json")
        self.assertEqual(respuesta.status_code, esperado, (metodo, ruta, respuesta.status_code))
        if anterior is not None:
            self.assertEqual(self.estado(), anterior)
        if isinstance(respuesta.data, dict) and "results" in respuesta.data:
            return respuesta.data["results"]
        return respuesta.data

    def datos(self, **cambios):
        return {"persona": self.personas["admin_b"].pk, "vivienda": self.va.pk,
                "tipo_participacion": Tipo.RESIDENTE, **cambios}

    def test_jwt_login_uso_y_renovacion(self):
        par = self.solicitar("post", "token/", 200, {"username": "root", "password": self.clave})
        nuevo = self.solicitar("post", "token/refresh/", 200, {"refresh": par["refresh"]})
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + nuevo["access"])
        self.solicitar("get", "terrenos/", 200)

    def test_jwt_ausente_e_invalido(self):
        self.solicitar("get", "terrenos/", 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalido")
        self.solicitar("get", "viviendas/", 401)

    def test_persona_requerida(self):
        for user in (self.sin_persona, self.personas["inactivo"].usuario):
            self.client.force_authenticate(user)
            for ruta in ("terrenos/", "viviendas/", "puntos-acceso/", "asignaciones-viviendas/"):
                self.solicitar("get", ruta, 403)

    def test_vigencia_y_limites_inclusivos(self):
        for rol in ("vencido", "futuro", "baja"):
            self.como(rol)
            self.solicitar("get", f"viviendas/{self.va.pk}/", 403)
            self.assertEqual(self.solicitar("get", "terrenos/", 200), [])
        self.como("residente")
        AsignacionVivienda.objects.filter(pk=self.asignaciones["residente"].pk).update(
            fecha_inicio=self.hoy, fecha_fin=self.hoy)
        self.solicitar("get", f"viviendas/{self.va.pk}/", 200)

    def test_listas_detalles_y_filtros(self):
        for rol in ("dueno_a", "propietario", "inquilino", "residente"):
            self.como(rol)
            for ruta, propio, ajeno, filtro in (
                ("terrenos", self.a, self.b, f"administrador={self.b.administrador_id}"),
                ("viviendas", self.va, self.vb, f"tipo=casa&terreno={self.b.pk}"),
                ("puntos-acceso", self.pa, self.pb, f"tipo=porton&activo=true&terreno={self.b.pk}"),
            ):
                self.assertEqual([r["id"] for r in self.solicitar("get", ruta + "/", 200)], [propio.pk])
                self.assertEqual(self.solicitar("get", f"{ruta}/?{filtro}", 200), [])
                self.solicitar("get", f"{ruta}/{ajeno.pk}/?{filtro}", 403)
                self.solicitar("get", f"{ruta}/99999/", 404)
            filas = self.solicitar("get", "asignaciones-viviendas/", 200)
            if rol != "dueno_a":
                self.assertEqual([r["id"] for r in filas], [self.asignaciones[rol].pk])
            self.assertEqual(self.solicitar("get", f"asignaciones-viviendas/?activa=true&vivienda={self.vb.pk}"
                                            "&tipo_participacion=residente", 200), [])

    def test_admin_terreno(self):
        self.como("admin_a")
        self.solicitar("patch", f"terrenos/{self.a.pk}/", 200, {"nombre": "Nuevo"})
        self.solicitar("patch", f"terrenos/{self.b.pk}/", 403, {"nombre": "Ajeno"})
        self.solicitar("patch", f"terrenos/{self.a.pk}/", 403, {"administrador": self.b.administrador_id})
        self.solicitar("post", "terrenos/", 403, {"nombre": "Otro"})
        self.solicitar("delete", f"terrenos/{self.a.pk}/", 403)
        self.solicitar("post", "asignaciones-viviendas/", 403, self.datos())
        self.assertEqual(self.solicitar("get", "asignaciones-viviendas/", 200), [])
        for ruta, campos in (("viviendas", {"identificador": "3", "tipo": "casa"}),
                             ("puntos-acceso", {"nombre": "Lateral", "tipo": "puerta"})):
            obj = self.solicitar("post", ruta + "/", 201, dict(campos, terreno=self.a.pk))
            detalle = f"{ruta}/{obj['id']}/"
            self.solicitar("patch", detalle, 403, {"terreno": self.b.pk})
            self.solicitar("post", ruta + "/", 403, dict(campos, terreno=self.b.pk))
            self.solicitar("delete", detalle, 204)

    def test_propietario_admin_solo_descripcion(self):
        self.como("dueno_a")
        ruta = f"viviendas/{self.va.pk}/"
        self.solicitar("patch", ruta, 200, {"descripcion": "Primer piso"})
        for datos in ({"terreno": self.b.pk}, {"identificador": "otro"}, {"tipo": "departamento"}):
            self.solicitar("patch", ruta, 403, datos)
        self.solicitar("delete", ruta, 403)
        self.solicitar("patch", f"viviendas/{self.libre.pk}/", 403, {"descripcion": "otra"})
        self.solicitar("patch", f"puntos-acceso/{self.pa.pk}/", 403, {"activo": False})

    def test_roles_de_consulta_no_escriben(self):
        for rol in ("inquilino", "residente", "propietario"):
            self.como(rol)
            self.solicitar("post", "asignaciones-viviendas/", 403, self.datos())
            self.solicitar("patch", f"asignaciones-viviendas/{self.asignaciones[rol].pk}/",
                           403, {"persona": self.personas["admin_b"].pk})
            self.solicitar("patch", f"viviendas/{self.va.pk}/", 403, {"descripcion": "Cambio"})
            self.solicitar("delete", f"puntos-acceso/{self.pa.pk}/", 403)

    def test_roles_se_combinan_solo_en_su_ambito(self):
        self.como("admin_a")
        AsignacionVivienda.objects.create(persona=self.personas["admin_a"], vivienda=self.vb,
                                           tipo_participacion=Tipo.PROPIETARIO_ADMIN)
        self.solicitar("post", "asignaciones-viviendas/", 201, self.datos(vivienda=self.vb.pk))
        self.solicitar("post", "asignaciones-viviendas/", 403, self.datos(vivienda=self.va.pk))
        self.solicitar("delete", f"puntos-acceso/{self.pb.pk}/", 403)

    def test_put_comprueba_recurso_original_y_destino(self):
        self.como("dueno_b")
        ruta = "asignaciones-viviendas/"
        datos = self.datos(vivienda=self.vb.pk)
        self.solicitar("put", ruta + str(self.asignaciones["inquilino"].pk) + "/", 403, datos)
        fila = self.solicitar("post", ruta, 201, datos)
        detalle = ruta + str(fila["id"]) + "/"
        self.solicitar("put", detalle, 403, self.datos())
        self.solicitar("put", detalle, 200, dict(datos, persona=self.personas["residente"].pk))

    def test_participantes_y_roles_protegidos(self):
        self.como("dueno_a")
        ruta = "asignaciones-viviendas/"
        fila = self.solicitar("post", ruta, 201, self.datos())
        detalle = ruta + str(fila["id"]) + "/"
        self.solicitar("patch", detalle, 200, {"tipo_participacion": Tipo.ARRENDATARIO})
        self.solicitar("patch", detalle, 403, {"vivienda": self.vb.pk})
        self.solicitar("post", ruta, 403, self.datos(vivienda=self.vb.pk))
        for tipo in (Tipo.PROPIETARIO, Tipo.PROPIETARIO_ADMIN):
            self.solicitar("post", ruta, 403, self.datos(tipo_participacion=tipo))
            self.solicitar("patch", detalle, 403, {"persona": self.personas["dueno_a"].pk,
                                                  "tipo_participacion": tipo})
        for rol in ("dueno_a", "propietario", "dueno_b"):
            protegida = ruta + str(self.asignaciones[rol].pk) + "/"
            self.solicitar("patch", protegida, 403, {"persona": self.personas["residente"].pk})
            self.solicitar("delete", protegida, 403)
        self.solicitar("delete", detalle, 204)

    def test_asignaciones_validaciones_y_patch(self):
        self.como("dueno_a")
        ruta = "asignaciones-viviendas/"
        fila = self.solicitar("post", ruta, 201, self.datos())
        self.solicitar("post", ruta, 400, self.datos())
        historica = self.solicitar("post", ruta, 201, self.datos(activa=False))
        self.solicitar("patch", ruta + str(historica["id"]) + "/", 400, {"activa": True})
        for cambio in ({"fecha_fin": str(self.hoy - timedelta(days=1))},
                       {"persona": self.personas["inactivo"].pk}, {"persona": 99999},
                       {"vivienda": 99999}, {"tipo_participacion": "otro"}):
            self.solicitar("patch", ruta + str(fila["id"]) + "/", 400, cambio)

    def test_integridad_rechazada_revierte_escritura(self):
        self.como("dueno_a")
        guardar = AsignacionVivienda.save

        def conflicto(instancia, *args, **kwargs):
            guardar(instancia, *args, **kwargs)
            raise IntegrityError()

        with patch.object(AsignacionVivienda, "save", conflicto):
            self.solicitar("post", "asignaciones-viviendas/", 400, self.datos())

    def test_superusuario_terrenos_historicos_y_protect(self):
        self.client.force_authenticate(self.root)
        historico = Terreno.objects.create(nombre="Histórico")
        ruta = f"terrenos/{historico.pk}/"
        self.solicitar("get", ruta, 200)
        self.solicitar("patch", ruta, 400, {"nombre": "Incompleto"})
        self.solicitar("patch", ruta, 200, {"administrador": self.a.administrador_id})
        self.solicitar("patch", ruta, 400, {"administrador": None})
        self.solicitar("post", "terrenos/", 400, {"nombre": "Sin administrador"})
        self.solicitar("post", "terrenos/", 400, {"nombre": "Inactivo", "administrador": self.personas["inactivo"].pk})
        self.solicitar("post", "terrenos/", 201, {"nombre": "Con administrador", "administrador": self.b.administrador_id})
        self.solicitar("delete", f"terrenos/{self.a.pk}/", 409)
        self.solicitar("delete", f"viviendas/{self.va.pk}/", 409)
        self.solicitar("delete", ruta, 204)
        self.solicitar("post", "asignaciones-viviendas/", 201, self.datos(tipo_participacion=Tipo.PROPIETARIO_ADMIN))

    def test_asignacion_terreno_permite_trabajador_sin_vivienda(self):
        self.como("admin_a")
        datos = {
            "persona": self.personas["residente"].pk,
            "terreno": self.a.pk,
        }
        fila = self.solicitar("post", "asignaciones-terrenos/", 201, datos)
        self.assertEqual(fila["terreno"], self.a.pk)

        self.como("residente")
        self.assertEqual(
            [item["id"] for item in self.solicitar("get", "terrenos/", 200)],
            [self.a.pk],
        )
        self.assertEqual(
            [item["id"] for item in self.solicitar("get", "puntos-acceso/", 200)],
            [self.pa.pk],
        )
        self.solicitar("patch", f"asignaciones-terrenos/{fila['id']}/", 403, {"activa": False})

        self.como("admin_a")
        self.solicitar("post", "asignaciones-terrenos/", 400, datos)
        self.solicitar(
            "patch",
            f"asignaciones-terrenos/{fila['id']}/",
            400,
            {"fecha_fin": str(self.hoy - timedelta(days=1))},
        )
        self.solicitar("delete", f"asignaciones-terrenos/{fila['id']}/", 204)

    def test_paginacion_busqueda_ordenamiento_y_duracion(self):
        self.client.force_authenticate(self.root)
        resultado = self.client.get(
            "/api/terrenos/?search=admin_a&ordering=-nombre"
        )
        self.assertEqual(resultado.status_code, 200)
        self.assertEqual(resultado.data["count"], 1)

        self.solicitar(
            "patch",
            f"terrenos/{self.a.pk}/",
            200,
            {"duracion_invitacion_minutos": 45},
        )
        self.assertEqual(
            self.solicitar("get", "terrenos/?ordering=-duracion_invitacion_minutos", 200)[0]["id"],
            self.a.pk,
        )
        self.solicitar(
            "patch",
            f"terrenos/{self.a.pk}/",
            400,
            {"duracion_invitacion_minutos": 0},
        )

    def test_asignacion_terreno_restringe_por_terreno(self):
        asignacion = AsignacionTerreno.objects.create(
            persona=self.personas["residente"],
            terreno=self.a,
        )
        self.como("admin_b")
        self.solicitar("get", f"asignaciones-terrenos/{asignacion.pk}/", 403)
        self.solicitar(
            "post",
            "asignaciones-terrenos/",
            403,
            {"persona": self.personas["residente"].pk, "terreno": self.a.pk},
        )

    def test_permiso_acceso_y_vigencia(self):
        asignacion = AsignacionTerreno.objects.create(
            persona=self.personas["baja"],
            terreno=self.a,
        )
        self.como("admin_a")
        permiso = self.solicitar(
            "post",
            "permisos-acceso/",
            201,
            {
                "persona": self.personas["baja"].pk,
                "punto_acceso": self.pa.pk,
            },
        )
        self.assertTrue(
            persona_tiene_acceso(self.personas["baja"], self.pa)
        )

        self.como("baja")
        self.assertEqual(
            self.solicitar("post", "accesos/movil/", 201, {"acceso": self.pa.pk})["resultado"],
            "permitido",
        )
        self.assertEqual(
            [item["id"] for item in self.solicitar("get", "permisos-acceso/", 200)],
            [permiso["id"]],
        )
        self.solicitar(
            "patch",
            f"permisos-acceso/{permiso['id']}/",
            403,
            {"estado": AutorizacionAcceso.Estado.REVOCADO},
        )

        registro = AutorizacionAcceso.objects.get(pk=permiso["id"])
        registro.estado = AutorizacionAcceso.Estado.REVOCADO
        registro.save(update_fields=["estado"])
        self.assertFalse(
            persona_tiene_acceso(self.personas["baja"], self.pa)
        )
        registro.estado = AutorizacionAcceso.Estado.ACTIVO
        registro.vigente_desde = timezone.now() - timedelta(hours=2)
        registro.vigente_hasta = timezone.now() - timedelta(hours=1)
        registro.save(update_fields=["estado", "vigente_desde", "vigente_hasta"])
        self.assertFalse(
            persona_tiene_acceso(self.personas["baja"], self.pa)
        )
        registro.vigente_hasta = None
        registro.save(update_fields=["vigente_hasta"])
        self.pa.activo = False
        self.pa.save(update_fields=["activo"])
        self.assertFalse(
            persona_tiene_acceso(self.personas["baja"], self.pa)
        )
        self.pa.activo = True
        self.pa.save(update_fields=["activo"])
        asignacion.activa = False
        asignacion.save(update_fields=["activa"])
        self.assertFalse(
            persona_tiene_acceso(self.personas["baja"], self.pa)
        )
        self.assertEqual(
            self.solicitar("post", "accesos/movil/", 201, {"acceso": self.pa.pk})["resultado"],
            "denegado",
        )

    def test_permiso_acceso_gestion_por_alcance(self):
        permiso = AutorizacionAcceso.objects.create(
            persona=self.personas["residente"],
            acceso=self.pa,
            requiere_asignacion=True,
        )
        self.assertTrue(
            puede_gestionar(self.personas["admin_a"].usuario, terreno=self.a)
        )
        self.assertTrue(
            puede_gestionar(self.personas["dueno_a"].usuario, vivienda=self.va)
        )
        self.assertFalse(
            puede_gestionar(self.personas["admin_b"].usuario, terreno=self.a)
        )

        self.como("dueno_a")
        self.solicitar(
            "patch",
            f"permisos-acceso/{permiso.pk}/",
            200,
            {"estado": AutorizacionAcceso.Estado.SUSPENDIDO},
        )
        self.como("admin_b")
        self.solicitar(
            "patch",
            f"permisos-acceso/{permiso.pk}/",
            403,
            {"estado": AutorizacionAcceso.Estado.ACTIVO},
        )

    def test_permiso_acceso_duplicado_y_vigencia_invalida(self):
        AutorizacionAcceso.objects.create(
            persona=self.personas["residente"],
            acceso=self.pa,
            requiere_asignacion=True,
        )
        self.como("admin_a")
        self.solicitar(
            "post",
            "permisos-acceso/",
            400,
            {
                "persona": self.personas["residente"].pk,
                "punto_acceso": self.pa.pk,
            },
        )
        ahora = timezone.now()
        self.solicitar(
            "post",
            "permisos-acceso/",
            400,
            {
                "persona": self.personas["inquilino"].pk,
                "punto_acceso": self.pa.pk,
                "vigente_desde": ahora.isoformat(),
                "vigente_hasta": (ahora - timedelta(minutes=1)).isoformat(),
            },
        )

    def test_seed_propiedades_es_idempotente(self):
        call_command("seed_propiedades", count=3, verbosity=0)
        conteos = [
            Terreno.objects.filter(nombre__startswith="Terreno semilla").count(),
            Vivienda.objects.filter(
                identificador__startswith="Vivienda "
            ).count(),
            PuntoAcceso.objects.filter(nombre__startswith="Acceso ").count(),
            AsignacionVivienda.objects.filter(
                persona__identificador__startswith="SEED-ADMIN"
            ).count(),
            AsignacionTerreno.objects.filter(
                persona__identificador__startswith="SEED-WORKER"
            ).count(),
            AutorizacionAcceso.objects.filter(
                persona__identificador__startswith="SEED-"
            ).count(),
        ]
        self.assertEqual(conteos, [3, 3, 3, 3, 3, 6])

        call_command("seed_propiedades", count=3, verbosity=0)
        siguientes = [
            Terreno.objects.filter(nombre__startswith="Terreno semilla").count(),
            Vivienda.objects.filter(
                identificador__startswith="Vivienda "
            ).count(),
            PuntoAcceso.objects.filter(nombre__startswith="Acceso ").count(),
            AsignacionVivienda.objects.filter(
                persona__identificador__startswith="SEED-ADMIN"
            ).count(),
            AsignacionTerreno.objects.filter(
                persona__identificador__startswith="SEED-WORKER"
            ).count(),
            AutorizacionAcceso.objects.filter(
                persona__identificador__startswith="SEED-"
            ).count(),
        ]
        self.assertEqual(siguientes, conteos)
