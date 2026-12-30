"""Reading, checking and saving hotkeys and the action bar. The same JSON is used for export and import."""

from django.db import transaction
from django.db.models import F
from rest_framework import serializers

from apps.world.models import ItemDef

from .models import ACTION_BUTTONS, HOTKEY_KEYS, Character, CharacterHotkey, Spell

MAX_MACRO_STEPS = 5


class StepSerializer(serializers.Serializer):
    """Cast a spell, or use an item: drink it, aim it, or put it on or take it off."""

    spell = serializers.CharField(max_length=50, required=False)
    item = serializers.CharField(max_length=50, required=False)
    aim = serializers.ChoiceField(CharacterHotkey.Aim.choices, default=CharacterHotkey.Aim.CURRENT_TARGET)

    def validate(self, step):
        if ("spell" in step) == ("item" in step):
            raise serializers.ValidationError("Each step is one spell or one item.")
        return step


class HotkeySerializer(serializers.Serializer):
    """
    `steps` holds one spell or item, or several. With `first`, only the first that is ready is done, otherwise
    each that is. They cannot wait, loop or check anything else. `place` is the button on the action bar.
    """

    ctrl = serializers.BooleanField(default=False)
    shift = serializers.BooleanField(default=False)
    key = serializers.ChoiceField(HOTKEY_KEYS, allow_blank=True, default="")
    place = serializers.IntegerField(min_value=0, max_value=ACTION_BUTTONS - 1, allow_null=True, required=False)
    first = serializers.BooleanField(default=False)
    steps = StepSerializer(many=True, allow_empty=False, max_length=MAX_MACRO_STEPS)

    def validate(self, hotkey):
        if not hotkey["key"]:
            if hotkey.get("place") is None:
                raise serializers.ValidationError("It needs a key, or a button on the action bar.")
            hotkey["ctrl"] = hotkey["shift"] = False
        elif hotkey["key"] in "WASD" and not (hotkey["ctrl"] or hotkey["shift"]):
            raise serializers.ValidationError("W, A, S and D are for walking. Add Shift or Ctrl.")
        if hotkey["ctrl"] and hotkey["key"] in ("N", "T", "W"):
            raise serializers.ValidationError(f"Browsers keep Ctrl+{hotkey['key']} for themselves.")
        for step in hotkey["steps"]:
            if "spell" in step and step["spell"] not in self.context["spells"]:
                raise serializers.ValidationError(f"This class has no spell called {step['spell']}.")
            if "item" in step and step["item"] not in self.context["items"]:
                raise serializers.ValidationError(f"There is no item called {step['item']}.")
        return hotkey


def class_spells(character: Character) -> dict[str, Spell]:
    """Those of the class and of every class it was promoted from."""
    line, vocation = [], character.vocation
    while vocation:
        line.append(vocation.pk)
        vocation = vocation.promotes_from
    # The ultimate spells of the wheel of destiny come last.
    return {s.key: s for s in sorted(Spell.objects.filter(vocations__in=line).distinct().order_by("level_required", "id"), key=lambda s: s.mastery != "")}


def defaults(character: Character, spells: dict[str, Spell]) -> list[dict]:
    """Spells from 1 up, the potions the class starts with on 9 and 0, and further spells on buttons without a key."""
    mine = [key for key, spell in spells.items() if not spell.mastery or key in character.learned]
    steps = {str(i): {"spell": key} for i, key in enumerate(mine[:8], start=1)}
    potions = set(ItemDef.objects.filter(kind="POTION").values_list("key", flat=True))
    first = character.vocation
    while first.promotes_from:
        first = first.promotes_from
    carried = [start["item"] for start in first.starting_items if start["item"] in potions]
    steps |= {number: {"item": key} for number, key in zip("90", carried)}
    return [
        {"ctrl": False, "shift": False, "key": key, "place": "1234567890".index(key), "first": True, "steps": [step | {"aim": "CURRENT_TARGET"}]}
        for key, step in steps.items()
    ] + [
        {"ctrl": False, "shift": False, "key": "", "place": place, "first": True, "steps": [{"spell": key, "aim": "CURRENT_TARGET"}]}
        for place, key in zip(range(10, ACTION_BUTTONS), mine[8:])
    ]


def load(character: Character, spells: dict[str, Spell]) -> list[dict]:
    rows = character.hotkeys.select_related("spell", "item_def").order_by(F("place").asc(nulls_last=True), "id")
    return [
        {
            "ctrl": row.ctrl,
            "shift": row.shift,
            "key": row.key,
            "place": row.place,
            "first": row.first,
            "steps": row.macro or [({"spell": row.spell.key} if row.spell else {"item": row.item_def.key}) | {"aim": row.aim}],
        }
        for row in rows
    ] or defaults(character, spells)


def save(character: Character, data, spells: dict[str, Spell]) -> None:
    items = dict(ItemDef.objects.exclude(kind="GOODS", exercise="").values_list("key", "id"))
    serializer = HotkeySerializer(data=data, many=True, max_length=200, context={"spells": spells, "items": items})
    serializer.is_valid(raise_exception=True)
    rows, used, places = [], set(), [hotkey["place"] for hotkey in serializer.validated_data if hotkey.get("place") is not None]
    if len(places) != len(set(places)):
        raise serializers.ValidationError({"detail": "A button cannot be used twice."})
    free = [place for place in range(ACTION_BUTTONS) if place not in places]
    for hotkey in serializer.validated_data:
        combo = hotkey["ctrl"], hotkey["shift"], hotkey["key"]
        if combo in used:
            raise serializers.ValidationError({"detail": f"{hotkey['key']} is assigned twice."})
        if hotkey["key"]:
            used.add(combo)
        if "place" not in hotkey:  # exported before there was an action bar
            hotkey["place"] = free.pop(0) if free else None
        steps = [dict(step) for step in hotkey["steps"]]
        single = steps[0] if len(steps) == 1 else {}
        rows.append(
            CharacterHotkey(
                character=character, ctrl=combo[0], shift=combo[1], key=combo[2], place=hotkey["place"], first=hotkey["first"],
                action="SPELL" if "spell" in single else "ITEM" if single else "MACRO",
                spell=spells[single["spell"]] if "spell" in single else None,
                item_def_id=items[single["item"]] if "item" in single else None,
                aim=single.get("aim", "CURRENT_TARGET"),
                macro=None if single else steps,
            )
        )  # fmt: skip
    with transaction.atomic():
        character.hotkeys.all().delete()
        CharacterHotkey.objects.bulk_create(rows)


@transaction.atomic
def learn(character: Character, keys: list[str], spells: dict[str, Spell]) -> None:
    """Puts spells they have just learned onto free buttons. Each only once: whoever takes one off does not get it back."""
    character = Character.objects.select_for_update().get(pk=character.pk)
    fresh = [key for key in spells if key in keys and key not in character.learned]
    if not fresh:
        return
    character.learned = [*character.learned, *fresh]
    character.save(update_fields=["learned"])
    rows = list(character.hotkeys.select_related("spell"))
    if not rows:
        return  # the defaults have them already
    there = {row.spell.key for row in rows if row.spell} | {step.get("spell") for row in rows for step in row.macro or ()}
    places, used = {row.place for row in rows}, {row.key for row in rows if not (row.ctrl or row.shift)}
    buttons = (place for place in range(ACTION_BUTTONS) if place not in places)
    numbers = (key for key in "1234567890" if key not in used)
    CharacterHotkey.objects.bulk_create(
        CharacterHotkey(character=character, key=next(numbers, ""), place=place, first=True, action="SPELL", spell=spells[key])
        for key, place in zip([key for key in fresh if key not in there], buttons)
    )
