from django.db import migrations

LIMIT = 3000  # of points in all attributes together, from now on


def give_back(apps, editor):
    """Whoever has more than that starts over with what their class begins with, and can spend their points again."""
    characters, attributes = apps.get_model("characters", "Character"), apps.get_model("characters", "CharacterAttribute")
    for character in characters.objects.select_related("vocation").prefetch_related("attributes"):
        rows = [row for row in character.attributes.all() if not row.cap_override]
        if sum(row.base_value for row in rows) <= LIMIT:
            continue
        for row in rows:
            start = min(row.base_value, character.vocation.base_attributes.get(row.key, 10))
            character.attribute_points += row.base_value - start
            row.base_value = start
        attributes.objects.bulk_update(rows, ["base_value"])
        character.save(update_fields=["attribute_points"])


class Migration(migrations.Migration):
    dependencies = [("characters", "0021_deaths")]

    operations = [migrations.RunPython(give_back, migrations.RunPython.noop)]
