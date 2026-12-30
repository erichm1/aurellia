from importlib import import_module
from io import StringIO

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction

from apps.characters.models import Character, CharacterAttribute, CharacterHotkey, Vocation
from apps.liveops.models import RateStage


@pytest.fixture
def mine(make_account, make_character, api_for):
    account = make_account()
    character = make_character(account)
    return api_for(account), f"/api/characters/{character.pk}/hotkeys", character


def hotkey(key="F1", *spells, **extra):
    return {"key": key, "steps": [{"spell": s} for s in spells or ["heavy_strike"]]} | extra


def test_defaults_follow_the_class(mine):
    client, url, _ = mine
    data = client.get(url).json()
    assert [s["key"] for s in data["spells"] if not s["mastery"]] == [
        "heavy_strike", "second_wind", "charge", "whirlwind", "iron_resolve", "battle_rush", "cataclysm",
    ]  # fmt: skip
    assert [(h["key"], h["steps"][0].get("spell")) for h in data["hotkeys"]][:2] == [("1", "heavy_strike"), ("2", "second_wind")]
    assert [s["mastery"] for s in data["spells"]][:7] == [""] * 7 and len({s["mastery"] for s in data["spells"][7:]}) == 4  # the ultimates come last
    assert data["hotkeys"][-1] == {"ctrl": False, "shift": False, "key": "9", "place": 8, "first": True, "steps": [{"item": "small_health_potion", "aim": "CURRENT_TARGET"}]}


def test_save_export_import_round_trip(mine):
    client, url, _ = mine
    keys = [hotkey("F1"), hotkey("Q", ctrl=True, shift=True), hotkey("W", "charge", "second_wind", "heavy_strike", shift=True)]
    saved = client.put(url, keys, format="json").json()["hotkeys"]
    assert len(saved) == 3 and len(saved[2]["steps"]) == 3
    assert client.put(url, saved, format="json").json()["hotkeys"] == saved == client.get(url).json()["hotkeys"]
    assert len(client.put(url, [], format="json").json()["hotkeys"]) == 8  # empty restores the defaults


def test_action_bar(mine):
    client, url, character = mine
    keys = [
        hotkey("Q", "charge", place=30), hotkey("", "heavy_strike", "second_wind", "charge", place=2, first=True), hotkey("", "charge", place=5, ctrl=True),
        hotkey("F7", place=None), hotkey("F8"), hotkey("F9"),
    ]  # fmt: skip
    saved = client.put(url, keys, format="json").json()["hotkeys"]
    # Those that name no button, as in older files, get the first free one.
    assert [(h["place"], h["key"], h["first"], len(h["steps"])) for h in saved] == [
        (0, "F8", False, 1), (1, "F9", False, 1), (2, "", True, 3), (5, "", False, 1), (30, "Q", False, 1), (None, "F7", False, 1),
    ]  # fmt: skip
    assert not saved[3]["ctrl"]
    assert client.put(url, saved, format="json").json()["hotkeys"] == saved
    full = [hotkey("", place=place) for place in range(36)] + [hotkey("F1")]
    assert client.put(url, full, format="json").json()["hotkeys"][-1]["place"] is None


def test_new_spells_go_onto_the_bar_once(mine):
    client, url, character = mine
    assert client.get(url).json()["learned"] == []
    client.put(url, [hotkey("1", place=0), hotkey("Q", "charge", "second_wind", place=2)], format="json")
    known = ["heavy_strike", "second_wind", "charge", "whirlwind", "ember_bolt", "nonsense"]
    data = client.post(url, known, format="json").json()
    assert data["learned"] == known[:4]  # not those of another class
    assert [(h["place"], h["key"], h["steps"][0]["spell"]) for h in data["hotkeys"]] == [(0, "1", "heavy_strike"), (1, "2", "whirlwind"), (2, "Q", "charge")]
    client.put(url, data["hotkeys"][:1], format="json")
    assert len(client.post(url, known, format="json").json()["hotkeys"]) == 1  # they took it off
    full = [hotkey("", place=place) for place in range(36)]
    client.put(url, full, format="json")
    assert len(client.post(url, ["iron_resolve"], format="json").json()["hotkeys"]) == 36
    for bad in ({"a": 1}, "x", [["x"]], ["x" * 51]):
        assert client.post(url, bad, format="json").status_code == 400


def test_whoever_never_changed_the_bar_keeps_the_defaults(mine):
    client, url, character = mine
    before = client.get(url).json()["hotkeys"]
    assert client.post(url, ["heavy_strike"], format="json").json()["hotkeys"] == before and not character.hotkeys.exists()


def test_ultimates_come_onto_the_bar_once_they_are_mastered(mine):
    client, url, character = mine
    before = client.get(url).json()["hotkeys"]
    after = client.post(url, ["world_cleaver"], format="json").json()["hotkeys"]
    assert len(after) == len(before) + 1 and "world_cleaver" in [h["steps"][0].get("spell") for h in after]
    client.put(url, before, format="json")
    after = client.post(url, ["undying_will"], format="json").json()["hotkeys"]
    assert "undying_will" in [h["steps"][0].get("spell") for h in after]


def test_a_long_list_of_spells_goes_on_without_keys(mine):
    client, url, character = mine
    character.vocation = Vocation.objects.get(key="titan")
    character.save()
    data = client.get(url).json()
    spells = [h["steps"][0].get("spell") for h in data["hotkeys"]]
    assert {s["key"] for s in data["spells"] if not s["mastery"]} == set(spells) - {None}
    assert (data["hotkeys"][-1]["place"], data["hotkeys"][-1]["key"]) == (10, "")
    assert client.put(url, data["hotkeys"], format="json").json()["hotkeys"]  # they can be saved as they are


def test_items_on_hotkeys(mine):
    client, url, _ = mine
    keys = [
        {"key": "F2", "steps": [{"item": "iron_shield"}]}, {"key": "F3", "steps": [{"item": "fire_rune", "aim": "CROSSHAIR"}]},
        {"key": "F4", "steps": [{"item": "health_potion"}, {"spell": "charge"}]},
    ]  # fmt: skip
    saved = client.put(url, keys, format="json").json()["hotkeys"]
    assert [step for key in saved for step in key["steps"]] == [
        {"item": "iron_shield", "aim": "CURRENT_TARGET"}, {"item": "fire_rune", "aim": "CROSSHAIR"},
        {"item": "health_potion", "aim": "CURRENT_TARGET"}, {"spell": "charge", "aim": "CURRENT_TARGET"},
    ]  # fmt: skip
    assert client.get(url).json()["hotkeys"] == saved


@pytest.mark.parametrize(
    "bad",
    [
        [hotkey("W")], [hotkey("T", ctrl=True)], [hotkey("F13")], [hotkey("Enter")], [hotkey("F1"), hotkey("F1")],
        [hotkey("F1", "ember_bolt")], [hotkey("F1", *["charge"] * 6)], [{"key": "F1", "steps": []}], [{"key": "F1"}],
        {"key": "F1"}, "x", [hotkey("F1", ctrl="maybe")],
        [{"key": "F1", "steps": [{"item": "nope"}]}], [{"key": "F1", "steps": [{"item": "worm"}]}], [{"key": "F1", "steps": [{}]}],
        [{"key": "F1", "steps": [{"item": "mace", "spell": "charge"}]}],
        [hotkey("")], [hotkey("", place=None)], [hotkey("", place=36)], [hotkey("F1", place=-1)], [hotkey("F1", place=3), hotkey("F2", place=3)],
    ],
)  # fmt: skip
def test_bad_hotkeys_change_nothing(mine, bad):
    client, url, character = mine
    client.put(url, [hotkey("F5")], format="json")
    assert client.put(url, bad, format="json").status_code == 400
    assert [h.key for h in character.hotkeys.all()] == ["F5"]


def test_hotkeys_are_private(mine, make_account, api_for):
    _, url, _ = mine
    assert api_for(make_account("thief")).get(url).status_code == 404


def test_database_enforces_the_rules_too(mine):
    _, _, character = mine
    for row in (
        CharacterHotkey(character=character, key="W", action="MACRO", macro=[]),
        CharacterHotkey(character=character, key="F1", action="SPELL"),
        CharacterHotkey(character=character, key="", action="MACRO", macro=[]),
        CharacterHotkey(character=character, key="", place=36, action="MACRO", macro=[]),
        CharacterAttribute(character=character, key="LUCK", base_value=3001),
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            row.save()
    CharacterAttribute.objects.create(character=character, key="LUCK", base_value=3001, cap_override=True)
    assert Character.objects.count() == 1


def test_too_many_attribute_points_are_given_back(make_account, make_character):
    give_back = import_module("apps.characters.migrations.0022_attribute_limit").give_back
    many, few, staff = (make_character(make_account(name), name=name.capitalize()) for name in ("many", "few", "staff"))
    start = many.vocation.base_attributes
    for character in (many, few, staff):
        CharacterAttribute.objects.bulk_create(CharacterAttribute(character=character, key=key, base_value=value) for key, value in start.items())
    for character, values in ((many, {"LUCK": 3000, "VITALITY": 400}), (few, {"LUCK": 2000}), (staff, {"LUCK": 9000})):
        for key, value in values.items():
            character.attributes.filter(key=key).update(base_value=value, cap_override=character == staff)
        Character.objects.filter(pk=character.pk).update(attribute_points=7)
    give_back(apps, None)
    for character in (many, few, staff):
        character.refresh_from_db()
    assert dict(many.attributes.values_list("key", "base_value")) == start
    assert many.attribute_points == 7 + 3400 - start["LUCK"] - start["VITALITY"]
    assert few.attribute_points == staff.attribute_points == 7 and few.attributes.get(key="LUCK").base_value == 2000


def test_rates_command(content):
    def run(*args):
        out = StringIO()
        call_command("rates", *args, stdout=out)
        return out.getvalue()

    assert "XP     level 1-50: 10x" in run("show")
    assert "XP     level 21+: 1.5x" in run("set", "xp", "1-20=3", "21+=1.5")
    with pytest.raises(CommandError, match="overlap"):
        run("set", "xp", "1-20=3", "20-30=2")
    assert RateStage.objects.filter(kind="XP").count() == 2
    assert "Party: extra 2x" in run("event", "xp", "2", "--name", "Party")
    assert "Party" not in run("stop-events")
    call_command("sync_content", verbosity=0)
    assert "21+: 1.5x" in run("show")  # restarting never resets your rates
