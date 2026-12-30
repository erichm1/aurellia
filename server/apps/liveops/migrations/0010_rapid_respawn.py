from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("liveops", "0009_monster_density")]

    operations = [
        migrations.AlterField(
            model_name="rateevent",
            name="kind",
            field=models.CharField(
                choices=[("XP", "Xp"), ("SKILL", "Skill"), ("MAGIC", "Magic"), ("LOOT", "Loot"), ("RESPAWN", "Respawn")], max_length=10
            ),
        ),
    ]
