from django.urls import reverse
from rest_framework import serializers

from accesos.serializers import EntradaEstricta, IDAcceso
from personas.models import Persona
from propiedades.models import (
    DURACION_INVITACION_MAXIMA,
    DURACION_INVITACION_MINIMA,
    PuntoAcceso,
)

from .models import Invitacion


class InvitacionSerializer(serializers.ModelSerializer):
    solicitante_nombre = serializers.CharField(source="solicitante.nombre", read_only=True)
    invitado_nombre = serializers.CharField(source="invitado.nombre", read_only=True, allow_null=True)
    punto_acceso_nombre = serializers.CharField(source="punto_acceso.nombre", read_only=True)
    acceso = serializers.IntegerField(source="punto_acceso_id", read_only=True)
    vence_en = serializers.DateTimeField(source="expira_en", read_only=True)
    estado = serializers.CharField(source="estado_actual", read_only=True)
    duracion_minutos = serializers.IntegerField(read_only=True)
    link_qr = serializers.SerializerMethodField()

    class Meta:
        model = Invitacion
        fields = [
            "id", "solicitante", "solicitante_nombre", "invitado", "invitado_nombre",
            "nombre_invitado", "acceso", "punto_acceso", "punto_acceso_nombre",
            "codigo_qr", "link_qr", "emitida_en", "expira_en", "vence_en",
            "duracion_minutos", "estado", "usada_en", "revocada_en", "revocada_por",
        ]
        read_only_fields = fields

    def get_link_qr(self, obj):
        request = self.context.get("request")
        url = reverse("invitacion-qr", kwargs={"pk": obj.pk})
        return request.build_absolute_uri(url) if request else url


class CrearInvitacionSerializer(EntradaEstricta):
    nombre_invitado = serializers.CharField(min_length=1, max_length=200)
    acceso = serializers.PrimaryKeyRelatedField(
        source="punto_acceso", queryset=PuntoAcceso.objects.all(),
        pk_field=IDAcceso(min_value=1, max_value=2**63 - 1),
    )

    def to_internal_value(self, data):
        if isinstance(data, dict) and "nombre_invitado" in data and not isinstance(data["nombre_invitado"], str):
            raise serializers.ValidationError({"nombre_invitado": "Usa una cadena de texto."})
        return super().to_internal_value(data)


class CrearInvitacionAnteriorSerializer(serializers.Serializer):
    invitado = serializers.PrimaryKeyRelatedField(queryset=Persona.objects.all())
    punto_acceso = serializers.PrimaryKeyRelatedField(queryset=PuntoAcceso.objects.all())


class AjustarDuracionSerializer(EntradaEstricta):
    duracion_minutos = IDAcceso(
        min_value=DURACION_INVITACION_MINIMA, max_value=DURACION_INVITACION_MAXIMA,
    )


class CanjeInvitacionSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=64)
    punto_acceso = serializers.PrimaryKeyRelatedField(queryset=PuntoAcceso.objects.all())