from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accesos", "0007_unificar_autorizaciones")]

    operations = [
        migrations.AlterModelOptions(
            name='autorizacionacceso',
            options={'ordering': ['-vigente_desde', 'id']},
        ),
        migrations.RemoveConstraint(
            model_name='autorizacionacceso',
            name='autorizacion_periodo_valido',
        ),
        migrations.RemoveConstraint(
            model_name='autorizacionacceso',
            name='autorizacion_activa_unica',
        ),
        migrations.RemoveField(
            model_name='autorizacionacceso',
            name='activa',
        ),
        migrations.RemoveField(
            model_name='autorizacionacceso',
            name='fecha_fin',
        ),
        migrations.RemoveField(
            model_name='autorizacionacceso',
            name='fecha_inicio',
        ),
        migrations.AddConstraint(
            model_name='autorizacionacceso',
            constraint=models.CheckConstraint(condition=models.Q(('vigente_hasta__isnull', True), ('vigente_hasta__gte', models.F('vigente_desde')), _connector='OR'), name='autorizacion_vigencia_valida'),
        ),
        migrations.AddConstraint(
            model_name='autorizacionacceso',
            constraint=models.UniqueConstraint(condition=models.Q(('estado', 'activo')), fields=('persona', 'acceso', 'requiere_asignacion'), name='autorizacion_activa_por_requisito'),
        ),
    ]
