from secrets import token_urlsafe

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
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
    )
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
        return f"{self.solicitante} -> {self.invitado} ({self.codigo_qr[:8]})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            anterior = (
                Invitacion.objects.filter(pk=self.pk)
                .values("estado")
                .first()
            )
            if anterior and anterior["estado"] == self.Estado.USADA:
                raise ValidationError(
                    "Una invitación utilizada no puede modificarse ni reactivarse."
                )
        if not self.codigo_qr:
            self.codigo_qr = self.generar_codigo_unico()
        super().save(*args, **kwargs)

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
        anterior = Invitacion.objects.filter(pk=self.pk).values("estado").first()
        if anterior and anterior["estado"] == self.Estado.USADA:
            raise ValidationError(
                "Una invitación utilizada no puede modificarse ni reactivarse."
            )


class HistorialDuracionTerreno(models.Model):
    terreno = models.ForeignKey(
        Terreno,
        on_delete=models.PROTECT,
        related_name="historial_duracion_invitaciones",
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
