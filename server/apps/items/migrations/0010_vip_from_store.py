from django.db import migrations
from django.db.models import Sum


def count_what_was_bought(apps, editor):
    """Crowns spent in the store before there were VIP levels count as well."""
    accounts, ledger = apps.get_model("accounts", "Account"), apps.get_model("items", "CrownLedger")
    for account_id, spent in ledger.objects.filter(reason="STORE", delta__lt=0).values_list("account_id").annotate(Sum("delta")):
        accounts.objects.filter(pk=account_id).update(vip_points=-spent)


class Migration(migrations.Migration):
    dependencies = [("items", "0009_totals"), ("accounts", "0006_vip_points")]

    operations = [migrations.RunPython(count_what_was_bought, migrations.RunPython.noop)]
