from rest_framework.pagination import PageNumberPagination


class PaginaEstandar(PageNumberPagination):
    """
    Configuración compartida de paginación para Personas y Accesos.

    - 10 registros por página.
    - Parámetro page (comenzando en 1).
    - Parámetro ordering para orden ascendente/descendente.
    - Desempate estable mediante ID.
    """

    page_size = 10
    page_query_param = "page"
    page_size_query_param = None  # No permitir al cliente cambiar el tamaño de página
    max_page_size = 10

    def get_ordering(self, request, queryset, view):
        """
        Orden predeterminado: fecha descendente (si existe el campo) o -id,
        con desempate estable por -id. Permite orden ascendente y descendente
        mediante el parámetro ordering.
        """
        ordering = request.query_params.get("ordering")
        if ordering:
            campos = [c.strip() for c in ordering.split(",")]
            return campos
        # Orden por defecto: -fecha_hora (si existe), -id como desempate estable
        nombre_fecha = "fecha_hora"
        if nombre_fecha in [f.name for f in queryset.model._meta.fields]:
            return ["-fecha_hora", "-id"]
        if "fecha" in [f.name for f in queryset.model._meta.fields]:
            return ["-fecha", "-id"]
        return ["-id"]