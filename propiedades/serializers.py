from django.db import models
from django.utils import timezone
from rest_framework import serializers

from .models import (
    AsignacionTerreno,
    AsignacionVivienda,
    PermisoAcceso,
    PuntoAcceso,
    Terreno,
    Vivienda,
)


class PropiedadSerializer(serializers.ModelSerializer):
    def run_validators(self, value):
        # Autorizar las FK ya convertidas antes de consultar duplicados.
        vista = self.context.get("view")
        if vista is not None:
            vista.verificar_datos(self.instance, value)
        super().run_validators(value)


class TerrenoSerializer(PropiedadSerializer):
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
            "duracion_invitacion_minutos",
        ]
        read_only_fields = ["id"]

    def validate(self, data):
        administrador = data.get("administrador", getattr(self.instance, "administrador", None))
        if administrador is None or not administrador.activo:
            raise serializers.ValidationError({"administrador": "Se requiere una persona activa."})
        if data.get("duracion_invitacion_minutos", getattr(
            self.instance, "duracion_invitacion_minutos", 30
        )) < 1:
            raise serializers.ValidationError(
                {"duracion_invitacion_minutos": "Debe ser al menos 1 minuto."}
            )
        return data


class ViviendaSerializer(PropiedadSerializer):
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

class PuntoAccesoSerializer(PropiedadSerializer):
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


class AsignacionViviendaSerializer(PropiedadSerializer):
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
        # La unicidad condicional se comprueba con los valores efectivos de PATCH.
        validators = []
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

        if not persona.activo:
            raise serializers.ValidationError({"persona": "La persona debe estar activa."})
        inicio = data.get("fecha_inicio", getattr(instance, "fecha_inicio", timezone.localdate()))
        fin = data.get("fecha_fin", getattr(instance, "fecha_fin", None))
        if fin is not None and fin < inicio:
            raise serializers.ValidationError({"fecha_fin": "Debe ser igual o posterior al inicio."})
        if not data.get("activa", getattr(instance, "activa", True)):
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


class AsignacionTerrenoSerializer(PropiedadSerializer):
    persona_nombre = serializers.CharField(source="persona.nombre", read_only=True)
    persona_apellido = serializers.CharField(source="persona.apellido", read_only=True)
    terreno_nombre = serializers.CharField(source="terreno.nombre", read_only=True)

    class Meta:
        model = AsignacionTerreno
        fields = [
            "id",
            "persona",
            "persona_nombre",
            "persona_apellido",
            "terreno",
            "terreno_nombre",
            "fecha_inicio",
            "fecha_fin",
            "activa",
        ]
        read_only_fields = ["id"]
        validators = []

    def validate(self, data):
        instance = self.instance
        persona = data.get("persona", getattr(instance, "persona", None))
        terreno = data.get("terreno", getattr(instance, "terreno", None))
        inicio = data.get(
            "fecha_inicio", getattr(instance, "fecha_inicio", timezone.localdate())
        )
        fin = data.get("fecha_fin", getattr(instance, "fecha_fin", None))
        if persona is None or not persona.activo:
            raise serializers.ValidationError(
                {"persona": "La persona debe estar activa."}
            )
        if fin is not None and fin < inicio:
            raise serializers.ValidationError(
                {"fecha_fin": "Debe ser igual o posterior al inicio."}
            )
        if not data.get("activa", getattr(instance, "activa", True)):
            return data
        solapadas = AsignacionTerreno.objects.filter(
            persona=persona,
            terreno=terreno,
            activa=True,
        )
        if instance is not None:
            solapadas = solapadas.exclude(pk=instance.pk)
        solapadas = solapadas.filter(
            models.Q(fecha_fin__isnull=True) | models.Q(fecha_fin__gte=inicio)
        )
        if fin is not None:
            solapadas = solapadas.filter(fecha_inicio__lte=fin)
        if solapadas.exists():
            raise serializers.ValidationError(
                "Ya existe una asignación activa y solapada para esta persona "
                "y terreno."
            )
        return data


class PermisoAccesoSerializer(PropiedadSerializer):
    persona_nombre = serializers.CharField(source="persona.nombre", read_only=True)
    persona_apellido = serializers.CharField(source="persona.apellido", read_only=True)
    punto_acceso_nombre = serializers.CharField(
        source="punto_acceso.nombre",
        read_only=True,
    )
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)

    class Meta:
        model = PermisoAcceso
        fields = [
            "id",
            "persona",
            "persona_nombre",
            "persona_apellido",
            "punto_acceso",
            "punto_acceso_nombre",
            "estado",
            "estado_display",
            "vigente_desde",
            "vigente_hasta",
        ]
        read_only_fields = ["id"]
        validators = []

    def validate(self, data):
        instance = self.instance
        persona = data.get("persona", getattr(instance, "persona", None))
        punto_acceso = data.get(
            "punto_acceso",
            getattr(instance, "punto_acceso", None),
        )
        estado = data.get("estado", getattr(instance, "estado", None))
        desde = data.get(
            "vigente_desde",
            getattr(instance, "vigente_desde", timezone.now()),
        )
        hasta = data.get(
            "vigente_hasta",
            getattr(instance, "vigente_hasta", None),
        )
        if persona is None or not persona.activo:
            raise serializers.ValidationError(
                {"persona": "La persona debe estar activa."}
            )
        if hasta is not None and hasta < desde:
            raise serializers.ValidationError(
                {"vigente_hasta": "Debe ser igual o posterior al inicio."}
            )
        if estado != PermisoAcceso.Estado.ACTIVO:
            return data
        solapados = PermisoAcceso.objects.filter(
            persona=persona,
            punto_acceso=punto_acceso,
            estado=PermisoAcceso.Estado.ACTIVO,
        )
        if instance is not None:
            solapados = solapados.exclude(pk=instance.pk)
        solapados = solapados.filter(
            models.Q(vigente_hasta__isnull=True)
            | models.Q(vigente_hasta__gte=desde)
        )
        if hasta is not None:
            solapados = solapados.filter(vigente_desde__lte=hasta)
        if solapados.exists():
            raise serializers.ValidationError(
                "Ya existe un permiso activo y solapado para esta persona "
                "y punto de acceso."
            )
        return data
