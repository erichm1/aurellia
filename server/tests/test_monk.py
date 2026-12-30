"""What every class gets by itself, the monk, and coins."""

from dataclasses import replace

import pytest

from apps.characters.models import Spell, Vocation
from apps.world.models import ItemDef
from apps.world.sync import ContentError, _spells
from game import combat, rules
from game import protocol as p
from game.content import SliceDef, WheelDef
from game.words import coins
from tests.helpers import FIGHTER, add_monster, events, item_kind, make_player, make_world, spell


@pytest.mark.parametrize(
    ("gold", "words"),
    [
        (0, "0 gold"), (99, "99 gold"), (100, "1 platinum"), (10_000, "1 crystal"), (1_000_000, "1 purple"),
        (2_345_678, "2 purple, 34 crystal, 56 platinum, 78 gold"), (10**15, "1,000,000,000 purple"),
    ],
)  # fmt: skip
def test_coins(gold, words):
    assert coins(gold) == words


@pytest.mark.django_db
@pytest.mark.parametrize("key", ["vanguard", "ranger", "arcanist", "warden", "monk", "necromancer"])
def test_every_class_learns_to_run_heal_and_an_ultimate(content, key):
    known = Spell.objects.filter(vocations__key=key, mastery="")
    assert known.filter(effect="HASTE").count() == 2 and known.filter(effect="HEAL").count() >= 2
    assert known.filter(effect="DAMAGE", level_required=30, cooldown_ms=30_000).count() == 1
    assert known.filter(level_required=1).exists() and Spell.objects.filter(vocations__key=key).exclude(mastery="").count() == 4


@pytest.mark.django_db
def test_the_monk_rises_twice_and_has_weapons(content):
    top = Vocation.objects.get(key="transcendent")
    assert (top.promotes_from.key, top.promotes_from.promotes_from.key) == ("zen_master", "monk")
    fists = ItemDef.objects.filter(weapon_skill="MELEE", retired=False)
    assert fists.count() == 11 and Vocation.objects.get(key="monk").starting_items[0]["item"] == "hand_wraps"


def test_fists_train_their_own_skill_and_work_with_spells():
    wraps = item_kind("wraps", "MAIN_HAND", attack=17, weapon_skill="MELEE", two_handed=True)
    world = make_world(items=(wraps,), spells=[spell(1, scaling="WEAPON", range=1, power=1.6, element="PHYSICAL", vocations=frozenset({"monk"}))])
    me = make_player(x=5, y=5, vocation=replace(FIGHTER, key="monk", skill_factors={"MELEE": 1.1, "SWORD": 1.4, "MAGIC": 1.5}), wearing=(wraps,))
    world.add(me)
    rat = add_monster(world, 6, 5, hp=10_000, abilities=())
    world.set_target(me, rat.id)
    world.tick(2.0)
    assert me.skills["MELEE"].progress > 0 and rat.hp < 10_000
    before = rat.hp
    assert world.cast(me, 1, None) is None and rat.hp < before


def test_levels_bring_spells_and_say_so():
    spells = [spell(1, name="Jab"), spell(2, name="Heal", level=3), spell(3, name="Run", level=4), spell(4, name="Far", level=40)]
    spells += [spell(5, name="Wheel", level=3, mastery="LUCK"), spell(6, name="Other", level=3, vocations=frozenset({"monk"}))]
    world = make_world(spells=spells)
    me = make_player(vocation=FIGHTER)
    world.add(me)
    combat.gain_xp(world, me, rules.xp_for_level(5))
    assert events(me, p.E_NOTE) == [("You have learned Heal and Run.",)]
    me.events.clear()
    me.xp, me.level = 0, 1  # after dying, or to ascend
    combat.gain_xp(world, me, rules.xp_for_level(5))
    assert not events(me, p.E_NOTE)


def test_mastering_an_attribute_brings_its_ultimate():
    world = make_world(spells=[spell(1, name="Meteor", mastery="LUCK"), spell(2, name="Other", mastery="DEFENSE")])
    wheel = WheelDef(100, {}, {"vanguard": (SliceDef("LUCK", "s1"), SliceDef("DEFENSE", "s2"))})
    me = make_player(vocation=replace(FIGHTER, line=frozenset({"vanguard"})), wheel=wheel, peak_level=100)
    world.add(me)
    world.fill_slice(me, "LUCK", 99)
    assert not events(me, p.E_NOTE)
    world.fill_slice(me, "LUCK", 1)
    assert events(me, p.E_NOTE) == [("You have learned Meteor.",)]
    world.fill_slice(me, "LUCK", 1)
    assert len(events(me, p.E_NOTE)) == 1


def test_words_belong_to_who_knows_them():
    world = make_world(spells=[spell(1, words="pyra orbis"), spell(2, words="chi", vocations=frozenset({"monk"})), spell(3)])
    me = make_player()
    world.add(me)
    assert combat.spoken(world, me, "Pyra ORBIS").id == 1
    assert not any(combat.spoken(world, me, text) for text in ("pyra", "pyra orbis!", "chi", ""))


@pytest.mark.django_db
def test_every_spell_has_words_of_its_own(content):
    words = list(Spell.objects.values_list("words", flat=True))
    assert len(words) == 83 and all(words) and len(set(words)) == len(words)
    entry = {
        "name": "New", "key": "new", "description": "New.", "vocations": [], "mana_cost": 1, "cooldown_ms": 1000, "group": "ATTACK",
        "effect": "DAMAGE", "target": "SELF", "power": 1.0, "element": "FIRE",
    }  # fmt: skip
    for wrong in ("Pyra", "a  b", "/kick", "x" * 51, "vash"):
        entries = [entry | {"words": wrong}] + [entry | {"key": "newer", "words": "vash"}]
        with pytest.raises(ContentError, match="words"):
            _spells(entries)
    _spells([entry | {"words": " novum "}])
    assert Spell.objects.get(key="new").words == "novum"
