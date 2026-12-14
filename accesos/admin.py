from django import forms
from django.contrib import admin

from propiedades.permissions import obtener_persona
from .models import AutorizacionAcceso, IntentoAcceso, Credencial, DispositivoAcceso
from .permissions import puntos_gestionables, titulares_gestionables


@admin.register(AutorizacionAcceso)
class AutorizacionAdmin(admin.ModelAdmin):
    list_display = ("persona", "acceso", "estado", "vigente_desde", "vigente_hasta", "requiere_asignacion")
    list_filter = ("estado", "requiere_asignacion", "acceso__terreno")
    search_fields = ("persona__identificador", "acceso__nombre")


@admin.register(IntentoAcceso)
class IntentoAdmin(admin.ModelAdmin):
    list_display = ("persona", "acceso", "terreno", "fecha", "medio", "resultado", "motivo")
    list_filter = ("medio", "resultado", "fecha")
    search_fields = ("persona__identificador", "acceso__nombre", "motivo")

    def get_queryset(self, request):
        historial = super().get_queryset(request)
        if request.user.is_superuser:
            return historial
        persona = obtener_persona(request.user)
        return historial.visible_para(persona) if persona else historial.none()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
    list_display = ("uid", "persona", "estado", "fecha_creacion")
    list_filter = ("estado", "fecha_creacion")
    search_fields = ("uid", "persona__identificador", "persona__nombre", "persona__apellido")
    ordering = ("-fecha_creacion",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(persona__in=titulares_gestionables(request.user))

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "persona":
            kwargs["queryset"] = titulares_gestionables(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_delete_permission(self, request, obj=None):
        # Preferir desactivación sobre eliminación
        return False


class DispositivoAccesoForm(forms.ModelForm):
    clave = forms.CharField(required=False, widget=forms.PasswordInput, strip=False)

    class Meta:
        model = DispositivoAcceso
        exclude = ("clave_hash",)

    def clean_clave(self):
        clave = self.cleaned_data["clave"]
        if not clave.strip() and (clave or self.instance._state.adding):
            raise forms.ValidationError("Introduce una clave para el dispositivo.")
        return clave

    def save(self, commit=True):
        clave = self.cleaned_data["clave"]
        if clave:
            self.instance.set_clave(clave)
        return super().save(commit=commit)


@admin.register(DispositivoAcceso)
class DispositivoAccesoAdmin(admin.ModelAdmin):
    form = DispositivoAccesoForm
    list_display = ("nombre", "identificador", "acceso", "activo", "fecha_creacion")
    list_filter = ("activo", "fecha_creacion")
    search_fields = ("nombre", "identificador", "acceso__nombre")
    ordering = ("-fecha_creacion",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(acceso__in=puntos_gestionables(request.user))

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "acceso":
            kwargs["queryset"] = puntos_gestionables(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_delete_permission(self, request, obj=None):
        # Preferir desactivación sobre eliminación
        return False
