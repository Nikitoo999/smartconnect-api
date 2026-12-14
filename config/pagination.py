from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination


class PaginaEstandar(PageNumberPagination):
    """Pagina un queryset ya filtrado y aplica el orden permitido por la vista."""

    page_size = 10
    ordering_param = "ordering"

    def paginate_queryset(self, queryset, request, view=None):
        campos = self.get_ordering(request, view)
        aliases = getattr(view, "ordering_aliases", {})
        orden = [
            ("-" if campo.startswith("-") else "") + aliases.get(campo.removeprefix("-"), campo.removeprefix("-"))
            for campo in campos
        ]
        return super().paginate_queryset(queryset.order_by(*orden), request, view)

    def get_ordering(self, request, view):
        valores = request.query_params.getlist(self.ordering_param)
        if len(valores) > 1:
            raise ValidationError({self.ordering_param: "Indica ordering una sola vez."})
        if valores:
            campos = [campo.strip() for campo in valores[0].split(",")]
            nombres = [campo.removeprefix("-") for campo in campos]
            permitidos = getattr(view, "ordering_fields", ("id",))
            if not set(nombres).issubset(permitidos) or len(nombres) != len(set(nombres)):
                raise ValidationError({self.ordering_param: "Usa campos de ordenamiento válidos y sin repetir."})
        else:
            campos = list(getattr(view, "ordering", ("id",)))
            nombres = [campo.removeprefix("-") for campo in campos]
        if "id" not in nombres:
            campos.append("-id" if campos[-1].startswith("-") else "id")
        return campos
