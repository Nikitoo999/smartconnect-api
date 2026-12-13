from secrets import token_urlsafe

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from personas.models import Persona
from propiedades.models import PuntoAcceso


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
