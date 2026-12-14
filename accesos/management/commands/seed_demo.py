import os
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command, get_commands
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accesos.models import AutorizacionAcceso, Credencial, DispositivoAcceso, IntentoAcceso
from accesos.qr import registrar_canje
from accesos.services import evaluar_uid, puede_acceder, registrar_intento
from invitaciones.services import crear_invitacion
from personas.models import Persona, RelacionPersonal
from propiedades.models import AsignacionTerreno, AsignacionVivienda, PuntoAcceso, Terreno, Vivienda


CUENTAS = ("admin_a", "admin_b", "residente", "residente_sin", "trabajador",
           "propietario", "sin_permiso", "sin_persona")
LOTE = "SmartConnect / semillas Clase 4 v1"
LOTE_ACCESOS = "SmartConnect / semillas accesos v2"
LOTE_QR = "SmartConnect / semillas QR v1"
CUENTAS_ACCESOS = {
    "sc4_superusuario": "SC4-008",
    "sc4_dueno": "SC4-009",
    "sc4_arrendatario": "SC4-010",
    "sc4_operador": "SC4-011",
}


class Command(BaseCommand):
    help = "Carga una demostración en una sola transacción. PostgreSQL requiere autorización explícita."

    def add_arguments(self, parser):
        parser.add_argument(
            "--permitir-postgresql", action="store_true",
            help="Autoriza la carga en el PostgreSQL configurado. El superusuario demo queda deshabilitado.",
        )
        parser.add_argument(
            "--con-semillas-carlos", action="store_true",
            help="Ejecuta seed_propiedades después de las semillas base, cuando esté integrado.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        permitir_postgresql = options["permitir_postgresql"]
        if connection.vendor == "postgresql":
            if not permitir_postgresql:
                raise CommandError("Para cargar semillas en PostgreSQL, indica --permitir-postgresql.")
            # Serializa las cargas concurrentes de seed_demo en esta base hasta confirmar o revertir.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [0x53434F4E, 1])
        elif connection.vendor == "sqlite":
            if permitir_postgresql:
                raise CommandError("--permitir-postgresql requiere que la base configurada sea PostgreSQL.")
            ruta = Path(connection.settings_dict["NAME"]).resolve()
            originales = ("db.sqlite3", "db_clase4.sqlite3")
            if any(ruta == (settings.BASE_DIR / nombre).resolve() for nombre in originales):
                raise CommandError("Selecciona una base independiente con SMARTCONNECT_SQLITE_PATH.")
        else:
            raise CommandError("seed_demo requiere SQLite independiente o PostgreSQL autorizado explícitamente.")
        con_extension = options["con_semillas_carlos"]
        if con_extension and "seed_propiedades" not in get_commands():
            raise CommandError("El comando seed_propiedades aún no está integrado.")

        base_nueva = self.cargar_base()
        accesos_nuevos = self.cargar_accesos()
        self.asignar_trabajador_demo()
        if con_extension:
            call_command("seed_propiedades", count=1, stdout=self.stdout, stderr=self.stderr)
            self.cargar_qr_demo()
        if base_nueva or accesos_nuevos:
            self.stdout.write(self.style.SUCCESS("Lote cargado."))
        else:
            self.stdout.write("Lote ya cargado. Se conservan los datos y claves existentes.")
        self.mostrar_ids()

    def asignar_trabajador_demo(self):
        persona = Persona.objects.get(identificador="SC4-005")
        terreno = Terreno.objects.get(nombre="SC4 Parcela 001")
        if not AsignacionTerreno.objects.filter(persona=persona, terreno=terreno).exists():
            AsignacionTerreno.objects.create(persona=persona, terreno=terreno)

    def cargar_qr_demo(self):
        _, nuevo = Group.objects.get_or_create(name=LOTE_QR)
        if not nuevo:
            return
        entrada = PuntoAcceso.objects.get(nombre="Entrada SC4-001", terreno__nombre="SC4 Parcela 001")
        invitacion = crear_invitacion(
            solicitante=entrada.terreno.administrador,
            nombre_invitado="Invitado de demostración",
            punto_acceso=entrada,
        )
        registrar_canje(invitacion.codigo_qr, entrada)
        registrar_canje(invitacion.codigo_qr, entrada)

    def cargar_base(self):
        # El grupo, sin permisos, marca un lote confirmado junto con todas sus filas.
        grupo, nuevo = Group.objects.get_or_create(name=LOTE)
        nombres = ["sc4_" + rol for rol in CUENTAS]
        if not nuevo:
            if set(grupo.user_set.values_list("username", flat=True)) != set(nombres):
                raise CommandError("El grupo de demostración ya existe con otras cuentas.")
            return False

        clave = self.clave_demo("SMARTCONNECT_DEMO_PASSWORD")
        User = get_user_model()
        if (User.objects.filter(username__in=nombres).exists()
                or Persona.objects.filter(identificador__startswith="SC4-").exists()
                or Terreno.objects.filter(nombre__startswith="SC4 Parcela ").exists()):
            raise CommandError("Hay registros previos con identificadores de demostración. Carga cancelada.")

        cuentas = []
        for nombre in nombres:
            usuario = User(username=nombre)
            usuario.set_password(clave)
            usuario.save()
            grupo.user_set.add(usuario)
            cuentas.append(usuario)

        personas = []
        viviendas = []
        terrenos = []
        puntos = []
        for numero in range(1, 101):
            codigo = f"{numero:03d}"
            persona = Persona.objects.create(
                identificador=f"SC4-{codigo}", nombre=("Ana", "Luis", "Elena", "Jorge")[(numero-1) % 4],
                apellido=f"Demo {codigo}", fecha_nacimiento=date(1985, 1, 1),
                usuario=cuentas[numero-1] if numero <= 7 else None,
            )
            personas.append(persona)
            administrador = personas[1] if numero % 2 == 0 else personas[0]
            terreno = Terreno.objects.create(nombre=f"SC4 Parcela {codigo}", administrador=administrador,
                                             direccion=f"Camino de prueba {numero}")
            terrenos.append(terreno)
            viviendas.append(Vivienda.objects.create(terreno=terreno, tipo=Vivienda.Tipo.CASA,
                                                      identificador=f"Casa {codigo}"))
            # La parcela A cuenta con dos entradas para probar permisos por punto.
            puntos.append(PuntoAcceso.objects.create(
                terreno=terrenos[0] if numero == 3 else terreno, nombre=f"Entrada SC4-{codigo}",
                tipo=PuntoAcceso.Tipo.PORTON, activo=numero != 100,
            ))

        tipos = AsignacionVivienda.TipoParticipacion
        for indice, tipo in ((2, tipos.RESIDENTE), (3, tipos.RESIDENTE), (5, tipos.PROPIETARIO_ADMIN)):
            AsignacionVivienda.objects.create(persona=personas[indice], vivienda=viviendas[0],
                                              tipo_participacion=tipo)

        ahora = timezone.now()
        for indice in (2, 4):
            AutorizacionAcceso.objects.create(persona=personas[indice], acceso=puntos[0], vigente_desde=ahora)
        AutorizacionAcceso.objects.create(persona=personas[3], acceso=puntos[0],
                                          vigente_desde=ahora-timedelta(days=5), vigente_hasta=ahora-timedelta(days=1))
        AutorizacionAcceso.objects.create(persona=personas[3], acceso=puntos[2], estado=AutorizacionAcceso.Estado.REVOCADO)
        for numero in range(24):
            registrar_intento(personas[(2, 3, 4)[numero % 3]], puntos[0])
        registrar_intento(personas[6], puntos[1])
        return True

    def cargar_accesos(self):
        grupo, nuevo = Group.objects.get_or_create(name=LOTE_ACCESOS)
        if not nuevo:
            if set(grupo.user_set.values_list("username", flat=True)) != set(CUENTAS_ACCESOS):
                raise CommandError("El lote de accesos ya existe con otras cuentas.")
            return False

        clave_usuario = self.clave_demo("SMARTCONNECT_DEMO_PASSWORD")
        clave_lector = self.clave_demo("SMARTCONNECT_DEMO_DEVICE_KEY")
        usuarios = get_user_model().objects
        if (usuarios.filter(username__in=CUENTAS_ACCESOS).exists()
                or Credencial.objects.filter(uid__startswith="SC4-UID-").exists()
                or DispositivoAcceso.objects.filter(identificador__startswith="sc4_lector_").exists()):
            raise CommandError("Hay cuentas o recursos RFID con identificadores de demostración.")

        try:
            personas = [Persona.objects.get(identificador=f"SC4-{n:03d}") for n in (3, 4, 5)]
            casa = Vivienda.objects.get(terreno__nombre="SC4 Parcela 001", identificador="Casa 001")
            entrada, lateral = [
                casa.terreno.puntos_acceso.get(nombre=f"Entrada SC4-{n:03d}") for n in (1, 3)
            ]
            vinculadas = {
                nombre: Persona.objects.get(identificador=codigo, usuario__isnull=True)
                for nombre, codigo in CUENTAS_ACCESOS.items()
            }
        except (Persona.DoesNotExist, Vivienda.DoesNotExist, PuntoAcceso.DoesNotExist) as error:
            raise CommandError("El lote base no tiene libres las personas o los recursos esperados.") from error

        for nombre, persona in vinculadas.items():
            superusuario = nombre == "sc4_superusuario"
            deshabilitado = superusuario and connection.vendor == "postgresql"
            usuario = usuarios.create_user(
                username=nombre,
                password=None if deshabilitado else clave_usuario,
                is_superuser=superusuario and not deshabilitado,
                is_staff=superusuario and not deshabilitado,
                is_active=not deshabilitado,
            )
            grupo.user_set.add(usuario)
            persona.usuario = usuario
            persona.save(update_fields=["usuario"])
            if nombre == "sc4_operador":
                operador, _ = Group.objects.get_or_create(name="Operador")
                usuario.groups.add(operador)

        dueno, arrendatario = vinculadas["sc4_dueno"], vinculadas["sc4_arrendatario"]
        tipo = AsignacionVivienda.TipoParticipacion
        for persona, rol in ((dueno, tipo.PROPIETARIO), (arrendatario, tipo.ARRENDATARIO)):
            AsignacionVivienda.objects.get_or_create(persona=persona, vivienda=casa, tipo_participacion=rol, activa=True)

        residente, vencido, trabajador = personas
        for origen, destino in ((residente, dueno), (vencido, arrendatario), (trabajador, vinculadas["sc4_operador"])):
            RelacionPersonal.objects.get_or_create(
                persona_origen=origen, persona_destino=destino, tipo_relacion=RelacionPersonal.TipoRelacion.HERMANO,
            )
        for uid, titular, estado in (
            ("SC4-UID-RES", residente, Credencial.Estado.ACTIVA),
            ("SC4-UID-BLOQ", vencido, Credencial.Estado.BLOQUEADA),
            ("SC4-UID-TRAB", trabajador, Credencial.Estado.ACTIVA),
        ):
            Credencial.objects.create(uid=uid, persona=titular, estado=estado)
        for sufijo, acceso, activo in (
            ("entrada", entrada, True), ("lateral", lateral, True), ("inactivo", entrada, False),
        ):
            lector = DispositivoAcceso(
                nombre=f"Lector demo {sufijo}", identificador=f"sc4_lector_{sufijo}", acceso=acceso, activo=activo,
            )
            lector.set_clave(clave_lector)
            lector.save()

        for uid, acceso in (
            ("SC4-UID-RES", entrada), ("SC4-UID-RES", lateral), ("SC4-UID-BLOQ", entrada),
            ("SC4-UID-TRAB", entrada), ("SC4-UID-DESCONOCIDO", entrada),
        ):
            persona, decision = evaluar_uid(uid, acceso)
            self.registrar_demo(persona, acceso, IntentoAcceso.Medio.UID, decision)
        for persona, acceso in ((residente, entrada), (residente, lateral), (trabajador, entrada), (vencido, entrada)):
            self.registrar_demo(persona, acceso, IntentoAcceso.Medio.MOVIL, puede_acceder(persona, acceso))
        return True

    @staticmethod
    def clave_demo(variable):
        clave = os.environ.get(variable)
        if not clave or not clave.strip():
            raise CommandError(f"Define {variable} para cargar la demostración.")
        return clave

    @staticmethod
    def registrar_demo(persona, acceso, medio, decision):
        registrar_intento(
            persona, acceso, medio=medio, motivo=decision["motivo"],
            resultado=IntentoAcceso.Resultado.PERMITIDO if decision["permitido"] else IntentoAcceso.Resultado.DENEGADO,
        )

    def mostrar_ids(self):
        for numero, parcela in ((1, 1), (2, 2), (3, 1)):
            nombre = f"Entrada SC4-{numero:03d}"
            punto = PuntoAcceso.objects.get(nombre=nombre, terreno__nombre=f"SC4 Parcela {parcela:03d}")
            self.stdout.write(f"{nombre}: acceso={punto.pk}, terreno={punto.terreno_id}")
        residente = Persona.objects.get(identificador="SC4-003")
        self.stdout.write(f"Persona residente={residente.pk}")
