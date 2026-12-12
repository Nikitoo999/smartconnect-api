
from datetime import date
from django.contrib.auth import get_user_model
from rest_framework import serializers
from .models import Persona, RelacionPersonal


def limpiar_texto(valor):
    """Elimina espacios innecesarios al inicio y al final."""
    if valor is None:
        return valor
    return str(valor).strip()


def validar_minimo_tres_caracteres(valor, campo):
    limpio = limpiar_texto(valor)
    if len(limpio) < 3:
        raise serializers.ValidationError(
            f"{campo} debe tener al menos tres caracteres."
        )
    return limpio


class PersonaSerializer(serializers.ModelSerializer):

    class Meta:
        model = Persona
        fields = [
            "id",
            "identificador",
            "nombre",
            "apellido",
            "fecha_nacimiento",
            "correo",
            "telefono",
            "activo",
            "fecha_registro",
            "usuario",
        ]
        read_only_fields = ["id", "fecha_registro"]

    def validate_identificador(self, value):
        limpio = limpiar_texto(value)
        if not limpio:
            raise serializers.ValidationError(
                "El identificador no puede estar vacío."
            )
        qs = Persona.objects.filter(identificador=limpio)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ya existe una persona con ese identificador."
            )
        return limpio

    def validate_nombre(self, value):
        return validar_minimo_tres_caracteres(value, "nombre")

    def validate_apellido(self, value):
        return validar_minimo_tres_caracteres(value, "apellido")

    def validate_fecha_nacimiento(self, value):
        if value > date.today():
            raise serializers.ValidationError(
                "La fecha de nacimiento no puede ser futura."
            )
        return value

    def validate(self, data):
        usuario_entrante = data.get("usuario", None)
        usuario_actual = getattr(self.instance, "usuario", None)

        if self.instance is not None and usuario_entrante is not None:
            # En actualización (PUT/PATCH) no se puede cambiar el usuario vinculado.
            if usuario_entrante.pk != usuario_actual.pk:
                raise serializers.ValidationError(
                    {"usuario": "No se puede cambiar el usuario de una persona existente."}
                )

        if usuario_entrante is not None:
            User = get_user_model()
            if not User.objects.filter(pk=usuario_entrante.pk).exists():
                raise serializers.ValidationError(
                    {"usuario": "El usuario indicado no existe."}
                )
            persona_existente = Persona.objects.filter(usuario=usuario_entrante)
            if self.instance is not None:
                persona_existente = persona_existente.exclude(pk=self.instance.pk)
            if persona_existente.exists():
                raise serializers.ValidationError(
                    {"usuario": "El usuario ya está vinculado a otra persona."}
                )
        return data


class RelacionPersonalSerializer(serializers.ModelSerializer):

    class Meta:
        model = RelacionPersonal
        fields = [
            "id",
            "persona_origen",
            "persona_destino",
            "tipo_relacion",
            "activa"
        ]

        read_only_fields = ["id"]

    def validate(self, data):
        origen = data.get(
            "persona_origen",
            getattr(self.instance, "persona_origen", None)
        )

        destino = data.get(
            "persona_destino",
            getattr(self.instance, "persona_destino", None)
        )

        if origen == destino:
            raise serializers.ValidationError(
                "Una persona no puede relacionarse consigo misma."
            )

        return data
