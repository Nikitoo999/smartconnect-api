from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone

from personas.models import Persona


class Terreno(models.Model):
    nombre = models.CharField(max_length=120)
    direccion = models.CharField(max_length=255, blank=True)
    duracion_invitacion_minutos = models.PositiveIntegerField(default=30)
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

    def clean(self):
        super().clean()
        if self.duracion_invitacion_minutos < 1:
            raise ValidationError(
                {"duracion_invitacion_minutos": "Debe ser al menos 1 minuto."}
            )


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

    def clean(self):
        super().clean()
        if not self.persona_id or not self.vivienda_id:
            return
        if not self.persona.activo:
            raise ValidationError({"persona": "La persona debe estar activa."})
        if self.fecha_fin is not None and self.fecha_fin < self.fecha_inicio:
            raise ValidationError(
                {"fecha_fin": "Debe ser igual o posterior al inicio."}
            )
        if not self.activa:
            return
        solapadas = AsignacionVivienda.objects.filter(
            persona_id=self.persona_id,
            vivienda_id=self.vivienda_id,
            tipo_participacion=self.tipo_participacion,
            activa=True,
        ).exclude(pk=self.pk)
        solapadas = solapadas.filter(
            models.Q(fecha_fin__isnull=True)
            | models.Q(fecha_fin__gte=self.fecha_inicio)
        )
        if self.fecha_fin is not None:
            solapadas = solapadas.filter(fecha_inicio__lte=self.fecha_fin)
        if solapadas.exists():
            raise ValidationError(
                "Ya existe una asignación activa y solapada para esta persona, "
                "vivienda y tipo de participación."
            )


class AsignacionTerreno(models.Model):
    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="asignaciones_terreno",
    )
    terreno = models.ForeignKey(
        Terreno,
        on_delete=models.PROTECT,
        related_name="asignaciones",
    )
    fecha_inicio = models.DateField(default=timezone.localdate)
    fecha_fin = models.DateField(null=True, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["-fecha_inicio", "id"]
        verbose_name = "asignación de terreno"
        verbose_name_plural = "asignaciones de terreno"
        constraints = [
            models.UniqueConstraint(
                fields=["persona", "terreno"],
                condition=models.Q(activa=True),
                name="asignacion_terreno_activa_unica",
            )
        ]

    def __str__(self):
        return f"{self.persona} -> {self.terreno}"

    def clean(self):
        super().clean()
        if not self.persona_id or not self.terreno_id:
            return
        if not self.persona.activo:
            raise ValidationError({"persona": "La persona debe estar activa."})
        if self.fecha_fin is not None and self.fecha_fin < self.fecha_inicio:
            raise ValidationError(
                {"fecha_fin": "Debe ser igual o posterior al inicio."}
            )
        if not self.activa:
            return
        solapadas = AsignacionTerreno.objects.filter(
            persona_id=self.persona_id,
            terreno_id=self.terreno_id,
            activa=True,
        ).exclude(pk=self.pk)
        solapadas = solapadas.filter(
            models.Q(fecha_fin__isnull=True)
            | models.Q(fecha_fin__gte=self.fecha_inicio)
        )
        if self.fecha_fin is not None:
            solapadas = solapadas.filter(fecha_inicio__lte=self.fecha_fin)
        if solapadas.exists():
            raise ValidationError(
                "Ya existe una asignación activa y solapada para esta persona "
                "y terreno."
            )


class PermisoAcceso(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        REVOCADO = "revocado", "Revocado"
        SUSPENDIDO = "suspendido", "Suspendido"

    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="permisos_acceso",
    )
    punto_acceso = models.ForeignKey(
        PuntoAcceso,
        on_delete=models.PROTECT,
        related_name="permisos",
    )
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.ACTIVO,
    )
    vigente_desde = models.DateTimeField(default=timezone.now)
    vigente_hasta = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-vigente_desde", "id"]
        verbose_name = "permiso de acceso"
        verbose_name_plural = "permisos de acceso"
        constraints = [
            models.UniqueConstraint(
                fields=["persona", "punto_acceso"],
                condition=models.Q(estado="activo"),
                name="permiso_acceso_activo_unico",
            ),
            models.CheckConstraint(
                check=models.Q(vigente_hasta__isnull=True)
                | models.Q(vigente_hasta__gte=models.F("vigente_desde")),
                name="permiso_acceso_vigencia_valida",
            ),
        ]

    def __str__(self):
        return f"{self.persona} -> {self.punto_acceso} ({self.estado})"

    def clean(self):
        super().clean()
        if not self.persona_id or not self.punto_acceso_id:
            return
        if not self.persona.activo:
            raise ValidationError({"persona": "La persona debe estar activa."})
        if (
            self.vigente_hasta is not None
            and self.vigente_hasta < self.vigente_desde
        ):
            raise ValidationError(
                {"vigente_hasta": "Debe ser igual o posterior al inicio."}
            )
        if self.estado != self.Estado.ACTIVO:
            return
        solapados = PermisoAcceso.objects.filter(
            persona_id=self.persona_id,
            punto_acceso_id=self.punto_acceso_id,
            estado=self.Estado.ACTIVO,
        ).exclude(pk=self.pk)
        solapados = solapados.filter(
            models.Q(vigente_hasta__isnull=True)
            | models.Q(vigente_hasta__gte=self.vigente_desde)
        )
        if self.vigente_hasta is not None:
            solapados = solapados.filter(vigente_desde__lte=self.vigente_hasta)
        if solapados.exists():
            raise ValidationError(
                "Ya existe un permiso activo y solapado para esta persona "
                "y punto de acceso."
            )