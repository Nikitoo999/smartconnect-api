from collections.abc import Mapping
import re

from rest_framework import serializers

from .models import IntentoAcceso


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
        fields = ["id", "persona", "acceso", "terreno", "fecha", "resultado", "motivo"]
        read_only_fields = fields
