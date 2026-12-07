from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('productos', '0003_tipos_de_producto'),
    ]

    operations = [
        # Las altas anteriores al registro de fechas conservan un valor nulo.
        migrations.AddField(
            model_name='producto',
            name='fecha_carga',
            field=models.DateTimeField('fecha de carga', null=True),
        ),
        # auto_now_add se aplica desde Django y no requiere reconstruir la tabla.
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name='producto',
                    name='fecha_carga',
                    field=models.DateTimeField('fecha de carga', auto_now_add=True, null=True),
                ),
            ],
        ),
    ]
