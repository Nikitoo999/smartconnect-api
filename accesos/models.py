from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password

from personas.models import Persona
from propiedades.models import PuntoAcceso, Terreno


class AutorizacionAcceso(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        REVOCADO = "revocado", "Revocado"
        SUSPENDIDO = "suspendido", "Suspendido"

    persona = models.ForeignKey(Persona, on_delete=models.PROTECT)
    acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVO)
    vigente_desde = models.DateTimeField(default=timezone.now)
    vigente_hasta = models.DateTimeField(null=True, blank=True)
    requiere_asignacion = models.BooleanField(default=False)

    class Meta:
        ordering = ["-vigente_desde", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(vigente_hasta__isnull=True) | models.Q(vigente_hasta__gte=models.F("vigente_desde")),
                name="autorizacion_vigencia_valida",
            ),
            models.UniqueConstraint(
                fields=["persona", "acceso", "requiere_asignacion"],
                condition=models.Q(estado="activo"),
                name="autorizacion_activa_por_requisito",
            ),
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

    class Medio(models.TextChoices):
        UID = "uid", "UID"
        MOVIL = "movil", "Móvil"
        QR = "qr", "QR"
        LEGADO = "legado", "Medio sin determinar"

    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="intentos_acceso",
    )
    acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT)
    terreno = models.ForeignKey(Terreno, on_delete=models.PROTECT, editable=False)
    fecha = models.DateTimeField(default=timezone.now, editable=False)
    medio = models.CharField(max_length=10, choices=Medio.choices)
    resultado = models.CharField(max_length=9, choices=Resultado.choices)
    motivo = models.CharField(max_length=100)
    invitado = models.CharField(max_length=200, blank=True)
    invitacion = models.ForeignKey(
        "invitaciones.Invitacion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="intentos_acceso",
    )
    solicitante = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="intentos_solicitados",
    )

    class Meta:
        ordering = ["-fecha", "-id"]
        indexes = [
            models.Index(fields=["persona", "-fecha", "-id"]),
            models.Index(fields=["terreno", "-fecha", "-id"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(resultado__in=["permitido", "denegado"]),
                                   name="intento_resultado_valido"),
            models.CheckConstraint(condition=models.Q(medio__in=["uid", "movil", "qr", "legado"]),
                                   name="intento_medio_valido"),
        ]


class Credencial(models.Model):
    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        BLOQUEADA = "bloqueada", "Bloqueada"

    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        related_name="credenciales",
    )
    uid = models.CharField(max_length=100, unique=True)
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.ACTIVA,
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "credencial"
        verbose_name = "Credencial"
        verbose_name_plural = "Credenciales"
        constraints = [
            models.CheckConstraint(
                check=models.Q(estado__in=["activa", "bloqueada"]),
                name="credencial_estado_valido",
            ),
        ]
        indexes = [
            models.Index(fields=["uid"]),
            models.Index(fields=["persona", "estado"]),
        ]

    @staticmethod
    def normalizar_uid(uid):
        return uid.strip().upper()

    def save(self, *args, **kwargs):
        self.uid = self.normalizar_uid(self.uid or "")
        if not self.uid or len(self.uid) > 100:
            raise ValidationError({"uid": "El UID debe tener entre 1 y 100 caracteres."})
        super().save(*args, **kwargs)

    def clean(self):
        self.uid = self.normalizar_uid(self.uid or "")
        if not self.uid or len(self.uid) > 100:
            raise ValidationError({"uid": "El UID debe tener entre 1 y 100 caracteres."})
        super().clean()

    def __str__(self):
        return f"{self.uid} ({self.persona}) - {self.estado}"


class DispositivoAcceso(models.Model):
    nombre = models.CharField(max_length=100)
    identificador = models.CharField(max_length=100, unique=True)
    acceso = models.ForeignKey(
        PuntoAcceso,
        on_delete=models.PROTECT,
        related_name="dispositivos",
    )
    clave_hash = models.CharField(max_length=255)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "dispositivo_acceso"
        verbose_name = "Dispositivo de acceso"
        verbose_name_plural = "Dispositivos de acceso"
        indexes = [
            models.Index(fields=["identificador"]),
            models.Index(fields=["acceso", "activo"]),
        ]

    def set_clave(self, clave_raw):
        """Almacena la clave del dispositivo como hash (no texto plano)."""
        self.clave_hash = make_password(clave_raw)

    def verificar_clave(self, clave_raw):
        """Comprueba si la clave proporcionada coincide con el hash almacenado."""
        return check_password(clave_raw, self.clave_hash)

    def __str__(self):
        return f"{self.nombre} ({self.identificador})"
