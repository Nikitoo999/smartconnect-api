from collections.abc import Mapping
import re

from rest_framework import serializers

from .models import IntentoAcceso, Credencial, DispositivoAcceso
from personas.models import Persona


class EntradaEstricta(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            extras = set(data) - self.fields.keys()
            if extras:
                raise serializers.ValidationError({k: "Campo no permitido." for k in sorted(extras)})
        return super().to_internal_value(data)


class SolicitudIntento(EntradaEstricta):
    acceso = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class FechaFiltro(serializers.DateField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise serializers.ValidationError("Use AAAA-MM-DD.")
        return super().to_internal_value(value)


class FiltrosHistorial(EntradaEstricta):
    persona = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    acceso = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    resultado = serializers.ChoiceField(required=False, choices=IntentoAcceso.Resultado.choices)
    fecha_desde = FechaFiltro(required=False)
    fecha_hasta = FechaFiltro(required=False)

    def validate(self, datos):
        if "fecha_desde" in datos and "fecha_hasta" in datos and datos["fecha_desde"] > datos["fecha_hasta"]:
            raise serializers.ValidationError({"fecha_hasta": "Debe ser igual o posterior a fecha_desde."})
        return datos


class IntentoSerializer(serializers.ModelSerializer):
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
        ]
        read_only_fields = fields


class SolicitudUID(serializers.Serializer):
    uid = serializers.CharField(max_length=100)
    acceso = serializers.IntegerField(min_value=1, max_value=2**63 - 1)

    def validate_uid(self, value):
        limpio = value.strip().upper() if value else value
        if not limpio:
            raise serializers.ValidationError("El UID no puede estar vacío.")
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
        limpio = value.strip().upper() if value else value
        if not limpio:
            raise serializers.ValidationError("El UID no puede estar vacío.")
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
    clave = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = DispositivoAcceso
        fields = [
            "id",
            "nombre",
            "identificador",
            "acceso",
            "acceso_nombre",
            "acceso_terreno",
            "clave_hash",
            "clave",
            "activo",
            "fecha_creacion",
            "fecha_actualizacion",
        ]
        read_only_fields = ["id", "clave_hash", "fecha_creacion", "fecha_actualizacion"]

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

    def validate_clave_hash(self, value):
        if value:
            raise serializers.ValidationError(
                "No se puede proporcionar el hash de la clave directamente."
            )
        return value

    def create(self, validated_data):
        clave_raw = validated_data.pop("clave", None)
        dispositivo = DispositivoAcceso(**validated_data)
        if clave_raw:
            dispositivo.set_clave(clave_raw)
        else:
            dispositivo.set_clave(DispositivoAcceso._meta.get_field("clave_hash").default)
        dispositivo.save()
        return dispositivo

    def update(self, instance, validated_data):
        clave_raw = validated_data.pop("clave", None)
        dispositivo = super().update(instance, validated_data)
        if clave_raw is not None:
            dispositivo.set_clave(clave_raw)
            dispositivo.save(update_fields=["clave_hash", "fecha_actualizacion"])
        return dispositivo

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.pop("clave_hash", None)
        return data
