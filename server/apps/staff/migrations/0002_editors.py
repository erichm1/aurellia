from django.db import migrations

from apps import append_only


def move_editors(apps, editor):
    """Whoever could use the studio keeps that right, now as a role."""
    Account, AccountRole = apps.get_model("accounts", "Account"), apps.get_model("staff", "AccountRole")
    AccountRole.objects.bulk_create(AccountRole(account=account, role="EDITOR") for account in Account.objects.filter(is_editor=True))


class Migration(migrations.Migration):
    dependencies = [("staff", "0001_initial"), ("accounts", "0002_editor")]
    operations = [
        migrations.RunPython(move_editors, migrations.RunPython.noop),
        migrations.RunPython(
            lambda apps, editor: append_only.install(editor.connection, append_only.AUDIT),
            lambda apps, editor: append_only.remove(editor.connection, append_only.AUDIT),
        ),
    ]
