from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from accesos.models import AutorizacionAcceso
from personas.models import Persona
from propiedades.models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PuntoAcceso,
    Terreno,
    Vivienda,
)


class Command(BaseCommand):
    help = "Crea datos reproducibles de propiedades sin duplicarlos."

    def add_arguments(self, parser):
        parser.add_argument(
            "--count",
            type=int,
            default=100,
            help="Cantidad de registros de cada recurso principal (predeterminado: 100).",
        )

    def handle(self, *args, **options):
        count = options["count"]
        if count < 1:
            self.stderr.write(self.style.ERROR("--count debe ser al menos 1."))
            return

        usuarios = get_user_model().objects
        with transaction.atomic():
            for indice in range(1, count + 1):
                sufijo = f"{indice:03d}"
                administrador = self._persona(
                    usuarios,
                    identificador=f"SEED-ADMIN-{sufijo}",
                    username=f"seed_admin_{sufijo}",
                    nombre=f"Administrador {sufijo}",
                )
                trabajador = self._persona(
                    usuarios,
                    identificador=f"SEED-WORKER-{sufijo}",
                    username=f"seed_worker_{sufijo}",
                    nombre=f"Trabajador {sufijo}",
                )

                terreno, _ = Terreno.objects.get_or_create(
                    nombre=f"Terreno semilla {sufijo}",
                    defaults={
                        "direccion": f"Calle Semilla {sufijo}",
                        "administrador": administrador,
                    },
                )
                if terreno.administrador_id != administrador.pk:
                    terreno.administrador = administrador
                    terreno.save(update_fields=["administrador"])

                vivienda, _ = Vivienda.objects.get_or_create(
                    terreno=terreno,
                    identificador=f"Vivienda {sufijo}",
                    defaults={
                        "tipo": Vivienda.Tipo.CASA,
                        "descripcion": "Vivienda creada por seed_propiedades.",
                    },
                )
                punto_acceso, _ = PuntoAcceso.objects.get_or_create(
                    terreno=terreno,
                    nombre=f"Acceso {sufijo}",
                    defaults={
                        "tipo": PuntoAcceso.Tipo.PUERTA,
                        "activo": True,
                    },
                )

                AsignacionVivienda.objects.get_or_create(
                    persona=administrador,
                    vivienda=vivienda,
                    tipo_participacion=(
                        AsignacionVivienda.TipoParticipacion.PROPIETARIO_ADMIN
                    ),
                    activa=True,
                    defaults={
                        "fecha_inicio": "2020-01-01",
                    },
                )
                AsignacionTerreno.objects.get_or_create(
                    persona=trabajador,
                    terreno=terreno,
                    activa=True,
                    defaults={
                        "fecha_inicio": "2020-01-01",
                    },
                )
                AutorizacionAcceso.objects.get_or_create(
                    persona=administrador,
                    acceso=punto_acceso,
                    estado=AutorizacionAcceso.Estado.ACTIVO,
                    requiere_asignacion=True,
                )
                AutorizacionAcceso.objects.get_or_create(
                    persona=trabajador,
                    acceso=punto_acceso,
                    estado=AutorizacionAcceso.Estado.ACTIVO,
                    requiere_asignacion=True,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed idempotente completado para {count} conjuntos de propiedades."
            )
        )

    @staticmethod
    def _persona(usuarios, *, identificador, username, nombre):
        usuario, _ = usuarios.get_or_create(username=username)
        if not usuario.has_usable_password():
            usuario.set_unusable_password()
            usuario.save(update_fields=["password"])
        persona, _ = Persona.objects.update_or_create(
            identificador=identificador,
            defaults={
                "usuario": usuario,
                "nombre": nombre,
                "apellido": "Semilla",
                "fecha_nacimiento": "1990-01-01",
                "activo": True,
            },
        )
        return persona
