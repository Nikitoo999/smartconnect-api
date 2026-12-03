import os
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accesos.models import AutorizacionAcceso
from accesos.services import registrar_intento
from personas.models import Persona
from propiedades.models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda


CUENTAS = ("admin_a", "admin_b", "residente", "residente_sin", "trabajador",
           "propietario", "sin_permiso", "sin_persona")
LOTE = "SmartConnect / semillas Clase 4 v1"


class Command(BaseCommand):
    help = "Carga una demostración local completa en una sola transacción."

    @transaction.atomic
    def handle(self, *args, **options):
        if Path(connection.settings_dict["NAME"]).resolve() == (settings.BASE_DIR / "db.sqlite3").resolve():
            raise CommandError("Selecciona una base independiente con SMARTCONNECT_SQLITE_PATH.")
        # El grupo, sin permisos, marca un lote confirmado junto con todas sus filas.
        grupo, nuevo = Group.objects.get_or_create(name=LOTE)
        nombres = ["sc4_" + rol for rol in CUENTAS]
        if not nuevo:
            if set(grupo.user_set.values_list("username", flat=True)) != set(nombres):
                raise CommandError("El grupo de demostración ya existe con otras cuentas.")
            self.stdout.write("Lote ya cargado. Se conservan los datos y claves existentes.")
            self.mostrar_ids()
            return

        clave = os.environ.get("SMARTCONNECT_DEMO_PASSWORD")
        if not clave:
            raise CommandError("Define SMARTCONNECT_DEMO_PASSWORD para las cuentas locales.")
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

        hoy = timezone.localdate()
        for indice in (2, 4):
            AutorizacionAcceso.objects.create(persona=personas[indice], acceso=puntos[0], fecha_inicio=hoy)
        AutorizacionAcceso.objects.create(persona=personas[3], acceso=puntos[0],
                                          fecha_inicio=hoy-timedelta(days=5), fecha_fin=hoy-timedelta(days=1))
        AutorizacionAcceso.objects.create(persona=personas[3], acceso=puntos[2], activa=False)
        for numero in range(24):
            registrar_intento(personas[(2, 3, 4)[numero % 3]], puntos[0])
        registrar_intento(personas[6], puntos[1])
        self.stdout.write(self.style.SUCCESS("Lote cargado."))
        self.mostrar_ids()

    def mostrar_ids(self):
        for numero, parcela in ((1, 1), (2, 2), (3, 1)):
            nombre = f"Entrada SC4-{numero:03d}"
            punto = PuntoAcceso.objects.get(nombre=nombre, terreno__nombre=f"SC4 Parcela {parcela:03d}")
            self.stdout.write(f"{nombre}: acceso={punto.pk}, terreno={punto.terreno_id}")
        residente = Persona.objects.get(identificador="SC4-003")
        self.stdout.write(f"Persona residente={residente.pk}")
