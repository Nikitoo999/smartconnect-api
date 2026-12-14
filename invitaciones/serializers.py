from rest_framework import serializers

from personas.models import Persona
from propiedades.models import PuntoAcceso

from .models import Invitacion


class InvitacionSerializer(serializers.ModelSerializer):
    solicitante_nombre = serializers.CharField(
        source="solicitante.nombre",
        read_only=True,
    )
    invitado_nombre = serializers.CharField(
        source="invitado.nombre",
        read_only=True,
    )
    punto_acceso_nombre = serializers.CharField(
        source="punto_acceso.nombre",
        read_only=True,
    )
    codigo_qr = serializers.CharField(read_only=True)
    link_qr = serializers.SerializerMethodField()

    class Meta:
        model = Invitacion
        fields = [
            "id",
            "solicitante",
            "solicitante_nombre",
            "invitado",
            "invitado_nombre",
            "punto_acceso",
            "punto_acceso_nombre",
            "codigo_qr",
            "link_qr",
            "emitida_en",
            "expira_en",
            "estado",
            "usada_en",
        ]
        read_only_fields = [
            "id",
            "solicitante",
            "codigo_qr",
            "emitida_en",
            "expira_en",
            "estado",
            "usada_en",
        ]

    def get_link_qr(self, obj):
        request = self.context.get("request")
        if request is None:
            return None
        return request.build_absolute_uri(
            f"/api/invitaciones/{obj.pk}/qr/"
        )


class CrearInvitacionSerializer(serializers.Serializer):
    invitado = serializers.PrimaryKeyRelatedField(
        queryset=Persona.objects.all()
    )
    punto_acceso = serializers.PrimaryKeyRelatedField(
        queryset=PuntoAcceso.objects.all()
    )


class CanjeInvitacionSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=64)
    punto_acceso = serializers.PrimaryKeyRelatedField(
        queryset=PuntoAcceso.objects.all()
    )
