from django.db import migrations

from apps import append_only


class Migration(migrations.Migration):
    dependencies = [("items", "0001_items")]
    operations = [
        migrations.RunPython(
            lambda apps, editor: append_only.install(editor.connection, append_only.LEDGERS),
            lambda apps, editor: append_only.remove(editor.connection, append_only.LEDGERS),
        )
    ]
