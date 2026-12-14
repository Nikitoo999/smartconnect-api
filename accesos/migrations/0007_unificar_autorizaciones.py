from datetime import UTC, datetime, time
from itertools import islice

from django.core.management.color import no_style
from django.db import migrations
from django.db.models import Max


def unificar(apps, schema_editor):
    alias = schema_editor.connection.alias
    modelo = apps.get_model("accesos", "AutorizacionAcceso")
    autorizaciones = modelo.objects.using(alias)
    permisos = apps.get_model("propiedades", "PermisoAcceso").objects.using(alias)
    logs = apps.get_model("admin", "LogEntry").objects.using(alias).filter(
        content_type__app_label="accesos", content_type__model="autorizacionacceso",
    )

    existentes = autorizaciones.order_by("pk").iterator(chunk_size=500)
    while lote := list(islice(existentes, 500)):
        for autorizacion in lote:
            autorizacion.estado = "activo" if autorizacion.activa else "revocado"
            autorizacion.vigente_desde = datetime.combine(autorizacion.fecha_inicio, time.min, UTC)
            if autorizacion.fecha_fin is not None:
                autorizacion.vigente_hasta = datetime.combine(autorizacion.fecha_fin, time.max, UTC)
        autorizaciones.bulk_update(lote, ["estado", "vigente_desde", "vigente_hasta"])

    ultimo_id = max(
        autorizaciones.aggregate(ultimo=Max("pk"))["ultimo"] or 0,
        permisos.aggregate(ultimo=Max("pk"))["ultimo"] or 0,
    )
    legados = permisos.order_by("pk").iterator(chunk_size=500)
    while lote := list(islice(legados, 500)):
        # Los identificadores publicados en /api/permisos-acceso/ conservan su significado.
        ids = [permiso.pk for permiso in lote]
        colisiones = list(autorizaciones.filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))
        for pk in colisiones:
            ultimo_id += 1
            autorizaciones.filter(pk=pk).update(id=ultimo_id)
            logs.filter(object_id=str(pk)).update(object_id=str(ultimo_id))
        autorizaciones.bulk_create([
            modelo(
                pk=permiso.pk,
                persona_id=permiso.persona_id,
                acceso_id=permiso.punto_acceso_id,
                estado=permiso.estado,
                vigente_desde=permiso.vigente_desde,
                vigente_hasta=permiso.vigente_hasta,
                requiere_asignacion=True,
                activa=False,  # Columna antigua. La decisión usa estado al completar la migración.
            )
            for permiso in lote
        ])

    for sql in schema_editor.connection.ops.sequence_reset_sql(no_style(), [modelo]):
        schema_editor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("accesos", "0006_campos_autorizacion_unificada"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("propiedades", "0005_permisoacceso"),
    ]

    operations = [migrations.RunPython(unificar)]
