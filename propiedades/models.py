from django.db import models
from django.utils import timezone

from personas.models import Persona


class Terreno(models.Model):
    nombre = models.CharField(max_length=120)
    direccion = models.CharField(max_length=255, blank=True)
    # Cada terreno tiene un administrador responsable (Persona).
    # null=True, blank=True se mantiene para migrar adecuadamente terrenos
    # existentes; el negocio espera que todo terreno tenga un administrador.
    administrador = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="terrenos_administrados",
        null=True,
        blank=True,
    )

    def __str__(self):
        return self.nombre


class Vivienda(models.Model):
    class Tipo(models.TextChoices):
        CASA = "casa", "Casa"
        DEPARTAMENTO = "departamento", "Departamento"

    # PROTECT: no se puede borrar un terreno que todavía tiene viviendas.
    terreno = models.ForeignKey(
        Terreno, on_delete=models.PROTECT, related_name="viviendas"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    # Número o nombre dentro del terreno: "Casa 12", "Depto 301"
    identificador = models.CharField(max_length=50)
    descripcion = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["terreno", "identificador"]
        constraints = [
            # Una vivienda no puede repetirse dentro del mismo terreno
            models.UniqueConstraint(
                fields=["terreno", "identificador"],
                name="vivienda_unica_por_terreno",
            )
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} {self.identificador} - {self.terreno}"

class PuntoAcceso(models.Model):
    class Tipo(models.TextChoices):
        PUERTA = "puerta", "Puerta"
        PORTON = "porton", "Portón"

    # PROTECT: no se puede borrar un terreno que todavía tiene puntos de acceso.
    terreno = models.ForeignKey(
        Terreno, on_delete=models.PROTECT, related_name="puntos_acceso"
    )
    nombre = models.CharField(max_length=100)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["terreno", "nombre"]
        verbose_name_plural = "puntos de acceso"
        constraints = [
            models.UniqueConstraint(
                fields=["terreno", "nombre"],
                name="punto_acceso_unico_por_terreno",
            )
        ]

    def __str__(self):
        return f"{self.nombre} - {self.terreno}"


class AsignacionVivienda(models.Model):
    class TipoParticipacion(models.TextChoices):
        PROPIETARIO_ADMIN = "propietario_admin", "Propietario administrador"
        PROPIETARIO = "propietario", "Propietario"
        ARRENDATARIO = "arrendatario", "Arrendatario"
        RESIDENTE = "residente", "Residente"

    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="asignaciones_vivienda",
    )
    vivienda = models.ForeignKey(
        Vivienda,
        on_delete=models.PROTECT,
        related_name="asignaciones",
    )
    tipo_participacion = models.CharField(
        max_length=20,
        choices=TipoParticipacion.choices,
    )
    fecha_inicio = models.DateField(default=timezone.localdate)
    fecha_fin = models.DateField(null=True, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["-fecha_inicio", "id"]
        verbose_name = "asignación de vivienda"
        verbose_name_plural = "asignaciones de vivienda"
        constraints = [
            # Una misma persona no puede tener dos asignaciones activas con el
            # mismo tipo de participación sobre una misma vivienda.
            models.UniqueConstraint(
                fields=["persona", "vivienda", "tipo_participacion"],
                condition=models.Q(activa=True),
                name="asignacion_vivienda_activa_unica",
            )
        ]

    def __str__(self):
        return (
            f"{self.persona} -> {self.vivienda} "
            f"({self.get_tipo_participacion_display()})"
        )