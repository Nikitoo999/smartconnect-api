from django.db import models
from django.utils import timezone

from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno


class AutorizacionAcceso(models.Model):
    persona = models.ForeignKey(Persona, on_delete=models.PROTECT)
    acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT)
    activa = models.BooleanField(default=True)
    fecha_inicio = models.DateField(default=timezone.localdate)
    fecha_fin = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fecha_fin__isnull=True) | models.Q(fecha_fin__gte=models.F("fecha_inicio")),
                name="autorizacion_periodo_valido",
            ),
            models.UniqueConstraint(fields=["persona", "acceso"], condition=models.Q(activa=True),
                                    name="autorizacion_activa_unica"),
        ]

    def __str__(self):
        return f"{self.persona} / {self.acceso}"


class HistorialQuerySet(models.QuerySet):
    def visible_para(self, persona):
        terrenos = persona.terrenos_administrados.all()
        if terrenos.exists():
            return self.filter(terreno__in=terrenos)
        return self.filter(persona=persona)


class IntentoAcceso(models.Model):
    objects = HistorialQuerySet.as_manager()

    class Resultado(models.TextChoices):
        PERMITIDO = "permitido", "Permitido"
        DENEGADO = "denegado", "Denegado"

    persona = models.ForeignKey(Persona, on_delete=models.PROTECT)
    acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT)
    terreno = models.ForeignKey(Terreno, on_delete=models.PROTECT, editable=False)
    fecha = models.DateTimeField(default=timezone.now, editable=False)
    resultado = models.CharField(max_length=9, choices=Resultado.choices)
    motivo = models.CharField(max_length=100)

    class Meta:
        ordering = ["-fecha", "-id"]
        indexes = [
            models.Index(fields=["persona", "-fecha", "-id"]),
            models.Index(fields=["terreno", "-fecha", "-id"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(resultado__in=["permitido", "denegado"]),
                                   name="intento_resultado_valido"),
        ]
