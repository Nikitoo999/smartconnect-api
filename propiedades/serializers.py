from rest_framework import serializers

from .models import AsignacionVivienda, PuntoAcceso, Terreno, Vivienda


class TerrenoSerializer(serializers.ModelSerializer):
    administrador_nombre = serializers.CharField(
        source="administrador.nombre", read_only=True
    )
    administrador_apellido = serializers.CharField(
        source="administrador.apellido", read_only=True
    )

    class Meta:
        model = Terreno
        fields = [
            "id",
            "nombre",
            "direccion",
            "administrador",
            "administrador_nombre",
            "administrador_apellido",
        ]
        read_only_fields = ["id"]


class ViviendaSerializer(serializers.ModelSerializer):
    terreno_nombre = serializers.CharField(source="terreno.nombre", read_only=True)
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = Vivienda
        fields = [
            "id",
            "terreno",
            "terreno_nombre",
            "tipo",
            "tipo_display",
            "identificador",
            "descripcion",
        ]
        # Mensaje propio para el UniqueConstraint (terreno + identificador)
        validators = [
            serializers.UniqueTogetherValidator(
                queryset=Vivienda.objects.all(),
                fields=["terreno", "identificador"],
                message="Ya existe una vivienda con ese identificador en este terreno.",
            )
        ]

    def validate_identificador(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("El identificador no puede estar vacío.")
        return value

class PuntoAccesoSerializer(serializers.ModelSerializer):
    terreno_nombre = serializers.CharField(source="terreno.nombre", read_only=True)
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = PuntoAcceso
        fields = [
            "id",
            "terreno",
            "terreno_nombre",
            "nombre",
            "tipo",
            "tipo_display",
            "activo",
        ]
        validators = [
            serializers.UniqueTogetherValidator(
                queryset=PuntoAcceso.objects.all(),
                fields=["terreno", "nombre"],
                message="Ya existe un punto de acceso con ese nombre en este terreno.",
            )
        ]

    def validate_nombre(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("El nombre no puede estar vacío.")
        return value


class AsignacionViviendaSerializer(serializers.ModelSerializer):
    persona_nombre = serializers.CharField(source="persona.nombre", read_only=True)
    persona_apellido = serializers.CharField(source="persona.apellido", read_only=True)
    vivienda_identificador = serializers.CharField(
        source="vivienda.identificador", read_only=True
    )
    tipo_participacion_display = serializers.CharField(
        source="get_tipo_participacion_display", read_only=True
    )

    class Meta:
        model = AsignacionVivienda
        fields = [
            "id",
            "persona",
            "vivienda",
            "tipo_participacion",
            "tipo_participacion_display",
            "fecha_inicio",
            "fecha_fin",
            "activa",
            "persona_nombre",
            "persona_apellido",
            "vivienda_identificador",
        ]
        read_only_fields = ["id"]

    def validate(self, data):
        # Evitar crear/actualizar una asignación activa duplicada para la misma
        # combinación (persona, vivienda, tipo_participacion).
        instance = self.instance
        persona = data.get("persona", getattr(instance, "persona", None))
        vivienda = data.get("vivienda", getattr(instance, "vivienda", None))
        tipo = data.get(
            "tipo_participacion", getattr(instance, "tipo_participacion", None)
        )

        if persona is None or vivienda is None or tipo is None:
            return data

        qs = AsignacionVivienda.objects.filter(
            persona=persona,
            vivienda=vivienda,
            tipo_participacion=tipo,
            activa=True,
        )
        if instance is not None:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ya existe una asignación activa para esta persona, vivienda y "
                "tipo de participación."
            )
        return data