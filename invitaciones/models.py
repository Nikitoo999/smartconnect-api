from math import ceil
from secrets import token_urlsafe

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, router, transaction
from django.utils import timezone

from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno


class Invitacion(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        USADA = "usada", "Usada"
        REVOCADA = "revocada", "Revocada"
        EXPIRADA = "expirada", "Expirada"

    solicitante = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="invitaciones_creadas",
    )
    invitado = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="invitaciones_recibidas",
        null=True,
        blank=True,
    )
    nombre_invitado = models.CharField(max_length=200)
    punto_acceso = models.ForeignKey(
        PuntoAcceso,
        on_delete=models.PROTECT,
        related_name="invitaciones",
    )
    codigo_qr = models.CharField(max_length=64, unique=True, db_index=True)
    emitida_en = models.DateTimeField(default=timezone.now)
    expira_en = models.DateTimeField()
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )
    usada_en = models.DateTimeField(null=True, blank=True)
    revocada_en = models.DateTimeField(null=True, blank=True)
    revocada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="invitaciones_revocadas",
    )

    class Meta:
        ordering = ["-emitida_en", "id"]
        verbose_name = "invitación"
        verbose_name_plural = "invitaciones"
        indexes = [
            models.Index(
                fields=["estado", "expira_en"],
                name="invitacion_estado_expira_idx",
            )
        ]

    def __str__(self):
        return f"Invitación {self.pk}"

    @property
    def duracion_minutos(self):
        return ceil((self.expira_en - self.emitida_en).total_seconds() / 60)

    @property
    def estado_actual(self):
        if self.estado == self.Estado.PENDIENTE and self.expira_en <= timezone.now():
            return self.Estado.EXPIRADA
        return self.estado

    def save(self, *args, **kwargs):
        if not self.nombre_invitado and self.invitado_id:
            self.nombre_invitado = str(self.invitado)[:200]
        if not self.nombre_invitado.strip():
            raise ValidationError({"nombre_invitado": "Indica el nombre del invitado."})
        if not self.codigo_qr:
            self.codigo_qr = self.generar_codigo_unico()
        if self._state.adding and self.pk is None:
            return super().save(*args, **kwargs)
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            anterior = type(self).objects.using(using).select_for_update().filter(pk=self.pk).first()
            self.verificar_editable(anterior)
            return super().save(*args, **kwargs)

    @classmethod
    def generar_codigo_unico(cls):
        while True:
            codigo = token_urlsafe(32)
            if not cls.objects.filter(codigo_qr=codigo).exists():
                return codigo

    def clean(self):
        super().clean()
        if self.expira_en is not None and self.expira_en <= self.emitida_en:
            raise ValidationError(
                {"expira_en": "Debe ser posterior a la emisión."}
            )
        if self.pk is None:
            return
        self.verificar_editable(type(self).objects.filter(pk=self.pk).first())

    @classmethod
    def verificar_editable(cls, anterior):
        if anterior and anterior.estado_actual != cls.Estado.PENDIENTE:
            raise ValidationError("Una invitación terminal no puede modificarse ni reactivarse.")


class HistorialDuracionTerreno(models.Model):
    terreno = models.ForeignKey(
        Terreno,
        on_delete=models.PROTECT,
        related_name="historial_duracion_invitaciones",
    )
    invitacion = models.ForeignKey(
        Invitacion, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cambios_duracion",
    )
    duracion_anterior_minutos = models.PositiveIntegerField()
    duracion_nueva_minutos = models.PositiveIntegerField()
    cambiado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cambios_duracion_invitaciones",
    )
    cambiado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-cambiado_en", "id"]
        verbose_name = "historial de duración de invitaciones"
        verbose_name_plural = "historiales de duración de invitaciones"
        constraints = [
            models.CheckConstraint(
                check=models.Q(duracion_anterior_minutos__gte=1),
                name="duracion_anterior_minutos_valida",
            ),
            models.CheckConstraint(
                check=models.Q(duracion_nueva_minutos__gte=1),
                name="duracion_nueva_minutos_valida",
            ),
        ]
