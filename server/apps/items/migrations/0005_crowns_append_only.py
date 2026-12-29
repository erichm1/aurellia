from django.db import migrations

from apps import append_only


class Migration(migrations.Migration):
    dependencies = [("items", "0004_tiers_market_store")]
    operations = [
        migrations.RunPython(
            lambda apps, editor: append_only.install(editor.connection, append_only.CROWNS),
            lambda apps, editor: append_only.remove(editor.connection, append_only.CROWNS),
        )
    ]
