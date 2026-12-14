from collections.abc import Mapping
import re

from rest_framework import serializers

from .models import IntentoAcceso, Credencial, DispositivoAcceso


class EntradaEstricta(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            extras = set(data) - self.fields.keys()
            if extras:
                raise serializers.ValidationError({k: "Campo no permitido." for k in sorted(extras)})
        return super().to_internal_value(data)


class FechaFiltro(serializers.DateField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise serializers.ValidationError("Use AAAA-MM-DD.")
        return super().to_internal_value(value)


class FiltrosHistorial(EntradaEstricta):
    persona = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    acceso = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    medio = serializers.ChoiceField(required=False, choices=IntentoAcceso.Medio.choices)
    resultado = serializers.ChoiceField(required=False, choices=IntentoAcceso.Resultado.choices)
    fecha_desde = FechaFiltro(required=False)
    fecha_hasta = FechaFiltro(required=False)

    def validate(self, datos):
        if "fecha_desde" in datos and "fecha_hasta" in datos and datos["fecha_desde"] > datos["fecha_hasta"]:
            raise serializers.ValidationError({"fecha_hasta": "Debe ser igual o posterior a fecha_desde."})
        return datos


class IntentoSerializer(serializers.ModelSerializer):
    invitacion = serializers.SerializerMethodField()

    def get_invitacion(self, intento):
        return intento.invitacion_id if intento.persona_id else None

    class Meta:
        model = IntentoAcceso
        fields = [
            "id",
            "persona",
            "acceso",
            "terreno",
            "fecha",
            "medio",
            "resultado",
            "motivo",
            "invitado",
            "solicitante",
            "invitacion",
        ]
        read_only_fields = fields


class IDAcceso(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            raise serializers.ValidationError("Usa un número entero.")
        return super().to_internal_value(data)


class SolicitudAcceso(EntradaEstricta):
    acceso = IDAcceso(min_value=1, max_value=2**63 - 1)


class SolicitudQR(SolicitudAcceso):
    codigo_qr = serializers.RegexField(r"\A[A-Za-z0-9_-]+\Z", max_length=64, trim_whitespace=False)


class SolicitudUID(SolicitudAcceso):
    uid = serializers.CharField()

    def to_internal_value(self, data):
        if isinstance(data, Mapping) and "uid" in data and not isinstance(data["uid"], str):
            raise serializers.ValidationError({"uid": "Usa una cadena de texto."})
        return super().to_internal_value(data)

    def validate_uid(self, value):
        limpio = Credencial.normalizar_uid(value)
        if not limpio or len(limpio) > 100:
            raise serializers.ValidationError("El UID debe tener entre 1 y 100 caracteres.")
        return limpio


class CredencialSerializer(serializers.ModelSerializer):
    persona_nombre = serializers.CharField(
        source="persona.nombre", read_only=True
    )
    persona_apellido = serializers.CharField(
        source="persona.apellido", read_only=True
    )

    class Meta:
        model = Credencial
        fields = [
            "id",
            "persona",
            "persona_nombre",
            "persona_apellido",
            "uid",
            "estado",
            "fecha_creacion",
            "fecha_actualizacion",
        ]
        read_only_fields = ["id", "fecha_creacion", "fecha_actualizacion"]

    def validate_uid(self, value):
        limpio = Credencial.normalizar_uid(value)
        if not limpio or len(limpio) > 100:
            raise serializers.ValidationError("El UID debe tener entre 1 y 100 caracteres.")
        qs = Credencial.objects.filter(uid=limpio)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ya existe una credencial con ese UID."
            )
        return limpio

    def validate_estado(self, value):
        validos = [Credencial.Estado.ACTIVA, Credencial.Estado.BLOQUEADA]
        if value not in validos:
            raise serializers.ValidationError(
                f"Estado no válido. Use: {', '.join(validos)}."
            )
        return value


class DispositivoAccesoSerializer(serializers.ModelSerializer):
    acceso_nombre = serializers.CharField(
        source="acceso.nombre", read_only=True
    )
    acceso_terreno = serializers.CharField(
        source="acceso.terreno.nombre", read_only=True
    )
    clave = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = DispositivoAcceso
        fields = [
            "id",
            "nombre",
            "identificador",
            "acceso",
            "acceso_nombre",
            "acceso_terreno",
            "clave",
            "activo",
            "fecha_creacion",
            "fecha_actualizacion",
        ]
        read_only_fields = ["id", "fecha_creacion", "fecha_actualizacion"]

    def validate_nombre(self, value):
        limpio = value.strip() if value else value
        if not limpio or len(limpio) < 3:
            raise serializers.ValidationError(
                "El nombre debe tener al menos tres caracteres."
            )
        return limpio

    def validate_identificador(self, value):
        limpio = value.strip() if value else value
        if not limpio:
            raise serializers.ValidationError(
                "El identificador no puede estar vacío."
            )
        qs = DispositivoAcceso.objects.filter(identificador=limpio)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ya existe un dispositivo con ese identificador."
            )
        return limpio

    def validate_clave(self, value):
        if not value.strip():
            raise serializers.ValidationError("La clave no puede estar vacía.")
        return value

    def validate(self, datos):
        if "clave_hash" in self.initial_data:
            raise serializers.ValidationError({"clave_hash": "Campo no permitido."})
        if self.instance is None and "clave" not in datos:
            raise serializers.ValidationError({"clave": "La clave es obligatoria."})
        return datos

    def create(self, validated_data):
        clave = validated_data.pop("clave")
        dispositivo = DispositivoAcceso(**validated_data)
        dispositivo.set_clave(clave)
        dispositivo.save()
        return dispositivo

    def update(self, instance, validated_data):
        clave = validated_data.pop("clave", None)
        if clave is not None:
            instance.set_clave(clave)
        return super().update(instance, validated_data)
