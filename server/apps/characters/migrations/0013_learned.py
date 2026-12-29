from django.db import migrations, models


def those_they_know(apps, schema_editor):
    """Spells people have already seen are not put on their action bar again, only those that come from now on."""
    Vocation = apps.get_model("characters", "Vocation")
    before = {row.pk: row.promotes_from_id for row in Vocation.objects.all()}
    spells = [(s.key, s.level_required, {v.pk for v in s.vocations.all()}) for s in apps.get_model("characters", "Spell").objects.filter(mastery="").prefetch_related("vocations")]
    for row in apps.get_model("characters", "Character").objects.only("vocation_id", "peak_level"):
        line, vocation = set(), row.vocation_id
        while vocation:
            line.add(vocation)
            vocation = before[vocation]
        row.learned = [key for key, level, classes in spells if level <= row.peak_level and classes & line]
        row.save(update_fields=["learned"])


class Migration(migrations.Migration):

    dependencies = [
        ('characters', '0012_action_bar'),
    ]

    operations = [
        migrations.AddField(
            model_name='character',
            name='learned',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(those_they_know, migrations.RunPython.noop),
    ]
