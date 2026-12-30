"""Bonuses, gems and enchantments only help with what whoever uses the item is good at."""

import json
import random
from types import SimpleNamespace

import pytest
from django.conf import settings

from apps.items.models import Item as ItemRow, ItemLedger
from game import anvil, forge, gear
from game.content import AffixDef, EnchantDef, EnchantLevel, RaritiesDef, RarityDef
from game.persistence import Persistence, mend
from tests.helpers import item_kind

OWN = {"SWORD": {"SWORD", "STRENGTH"}, "AXE": {"AXE", "STRENGTH"}, "CLUB": {"CLUB", "STRENGTH"}, "MELEE": {"MELEE", "STRENGTH", "DEXTERITY"}, "DISTANCE": {"DISTANCE", "DEXTERITY"}, "MAGIC": {"MAGIC", "INTELLIGENCE"}}
CLASSES = {"vanguard": {"SWORD", "AXE", "CLUB", "SHIELDING", "STRENGTH"}, "ranger": OWN["DISTANCE"], "arcanist": OWN["MAGIC"], "warden": OWN["MAGIC"], "monk": OWN["MELEE"], "necromancer": OWN["MAGIC"]}
FIGHTER, MAGE = frozenset(CLASSES["vanguard"]), frozenset(CLASSES["arcanist"])


@pytest.fixture
def game(content):
    return Persistence._published_since(None).content


def specials(game, entries):
    affixes = game.workshop.rarity.affixes
    return {wanted for key, _ in entries if (wanted := gear.special(affixes[key].effect, affixes[key].target))}


def test_every_item_of_the_game(game):
    """Rolls bonuses for all equipment there is, as rare as it gets, and looks at what every one of a kind adds."""
    world, checked = SimpleNamespace(content=game, rng=random.Random(4)), 0
    assert {v.key: gear.good_at(v) for v in game.vocations.values() if v.tier == 1} == CLASSES
    for kind in game.items.values():
        if not anvil.can_be_rare(kind):
            continue
        allowed = OWN[kind.weapon_skill] if kind.slot == "MAIN_HAND" else set().union(*(CLASSES[key] for key in kind.vocations or CLASSES))
        assert {key for key in kind.bonuses if gear.special("ATTRIBUTE", key)} <= allowed, kind.key
        for _ in range(60):
            found = anvil._bonuses(world, kind, 5, 300)
            wanted = specials(game, found)
            assert len(found) == 5 and wanted <= allowed, (kind.key, found)
            assert any(wanted <= good for good in CLASSES.values()), (kind.key, found)  # they go together
            assert anvil.mended(game.workshop.rarity, kind, 5, 300, found) == found
        checked += 1
    assert checked > 80


def test_wrong_bonuses_of_old_items_are_replaced(game, make_account, make_character):
    """The two that were reported, and one that is fine."""
    who, kinds = make_character(make_account()), game.items
    rows = [
        ItemRow.objects.create(character=who, item_def_id=kinds[key].id, quantity=1, place=0, slot=n, rarity=4, level=level, affixes=affixes)
        for n, (key, level, affixes) in enumerate(
            [
                ("riven_fists", 366, [["intelligence", 75], ["axes", 3], ["defense", 37], ["fists", 3]]),
                ("bloodroot_blade", 337, [["vitality", 104], ["aim", 2], ["arcane_strike", 4], ["blades", 2]]),
                ("riven_ring", 300, [["strength", 62], ["blades", 3]]),
            ]
        )
    ]
    assert mend(game) == 2 and mend(game) == 0
    fists, blade, ring = (ItemRow.objects.get(pk=row.pk).affixes for row in rows)
    assert fists[0] == ["strength", 75] and fists[2:] == [["defense", 37], ["fists", 3]] and len(fists) == 4
    assert blade[0] == ["vitality", 104] and blade[2:] == [["arcane_strike", 4], ["blades", 2]] and len(blade) == 4
    assert specials(game, fists) <= OWN["MELEE"] and specials(game, blade) <= OWN["SWORD"] and ring == rows[2].affixes
    log = ItemLedger.objects.filter(kind="REFORGE")
    assert log.count() == 2 and log.first().detail["before"] == rows[0].affixes and log.first().quantity_delta == 0


def test_what_goes_together():
    every = frozenset({"RING"})
    affixes = {key: AffixDef(key, key, "ATTRIBUTE", key.upper(), every, 1, 10, 20, 0, 100) for key in ("strength", "intelligence", "luck")}
    rules = RaritiesDef((RarityDef(0, 1, 0, 0, 0, (), 0), RarityDef(3, 1, 0, 0, 0, (), 0)), affixes)
    ring = item_kind("ring", "RING", made_for=(FIGHTER, MAGE))
    world = SimpleNamespace(content=SimpleNamespace(workshop=SimpleNamespace(rarity=rules)), rng=random.Random(2))
    seen = {frozenset(key for key, _ in anvil._bonuses(world, ring, 1, 1)) for _ in range(50)}
    assert seen == {frozenset({"strength", "luck"}), frozenset({"intelligence", "luck"})}
    assert anvil.mended(rules, ring, 1, 1, [["strength", 12], ["intelligence", 17]]) == [["strength", 12], ["luck", 17]]
    assert anvil.mended(rules, ring, 1, 1, [["gone", 1], ["luck", 11]]) == [["gone", 1], ["luck", 11]]  # not in the game any more


def test_enchantments_and_gems():
    axe_hand, vigor = (EnchantDef(key, key, frozenset({"HEAD"}), *what, 10, (EnchantLevel(1, 0, ()),)) for key, what in (("axe", ("SKILL", "AXE")), ("vigor", ("ATTRIBUTE", "VITALITY"))))
    hood = item_kind("hood", "HEAD", enchant_slots=1, vocations=frozenset({"arcanist"}), made_for=(MAGE,))
    cap = item_kind("cap", "HEAD", enchant_slots=1, made_for=(FIGHTER, MAGE))
    assert [forge.suits(axe_hand, kind) for kind in (hood, cap)] == [False, True] and forge.suits(vigor, hood)
    bow = item_kind("bow", "MAIN_HAND", weapon_skill="DISTANCE")
    assert not gear.serves(bow, "ATTRIBUTE", "STRENGTH") and gear.serves(bow, "ATTRIBUTE", "DEXTERITY") and gear.serves(bow, "DAMAGE", "FIRE")


def test_the_table_of_bonuses_has_something_for_everything():
    """Else a rare item would have fewer bonuses than its rarity promises."""
    slots = {slot for affix in json.loads((settings.CONTENT_DIR / "rarities.json").read_text("utf-8"))["affixes"] for slot in affix["slots"]}
    assert slots == {"HEAD", "NECK", "MAIN_HAND", "CHEST", "OFF_HAND", "RING", "LEGS", "FEET"}
