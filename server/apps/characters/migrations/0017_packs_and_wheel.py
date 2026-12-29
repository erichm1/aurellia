from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('characters', '0016_endurance'),
    ]

    operations = [
        migrations.AddField(
            model_name='character',
            name='packs',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='character',
            name='wheel',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
