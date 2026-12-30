"""Training dummies: they teach every skill, hit back, and are never destroyed."""

import json
from collections import Counter

import pytest

from apps.world import sync
from apps.world.views import guide
from game import protocol as p
from game import rules, training
from game.tilemap import TileMap
from tests.helpers import ARCHER, MAGE, SHIELD, SWORD, VocationDef, add_monster, events, item_kind, make_player, make_world, run, spell

UNIT = rules.PROGRESS_UNIT


def yard(player, *others, gap=1, hp=1000, safe=(), **more):
    world = make_world(safe=safe, **more)
    for one in (player, *others):
        world.add(one)
    dummy = add_monster(world, player.x + gap, player.y, hp=hp, xp=0, aggro_range=0, dummy=True)
    return world, dummy


def train(world, dummy, *players, seconds=20):
    for player in players:
        world.set_target(player, dummy.id)
    run(world, seconds)


FISTS = item_kind("wraps", "MAIN_HAND", attack=10, weapon_skill="MELEE")
MONK = VocationDef("monk", 12, 12, 12, 12, 1000, {"MELEE": 1.1, "MAGIC": 1.5})


@pytest.mark.parametrize(
    "vocation, wearing, gap, skill, each",
    [
        (None, (SWORD,), 1, "SWORD", 1), (MONK, (FISTS,), 1, "MELEE", 1), (ARCHER, None, 5, "DISTANCE", 1), (MAGE, None, 4, "MAGIC", training.WAND),
    ],
)  # fmt: skip
def test_every_kind_of_weapon_trains_its_skill_and_shielding(vocation, wearing, gap, skill, each):
    me = make_player(x=10, y=10, **({"vocation": vocation} if vocation else {}), wearing=wearing)
    world, dummy = yard(me, gap=gap)
    before = {key: known.level for key, known in me.skills.items()}
    train(world, dummy, me, seconds=20)
    assert me.skills[skill].progress == 10 * each * UNIT
    assert me.skills["SHIELDING"].progress in (9 * UNIT, 10 * UNIT)  # nobody here carries a shield
    assert all(me.skills[key].progress == 0 for key in before if key not in (skill, "SHIELDING"))


def test_only_monks_learn_to_use_their_fists():
    knight, monk = make_player(x=10, y=10, wearing=()), make_player(2, 11, 11, MONK, wearing=())
    monk.skills["MELEE"].progress = 49 * UNIT
    world, dummy = yard(knight, monk)
    train(world, dummy, knight, monk, seconds=10)
    assert knight.skills["MELEE"].progress == 0 and knight.skills["SHIELDING"].progress
    assert monk.skills["MELEE"].level == 11 and any(event[-1] == "Fist 11" for event in events(knight, p.E_TEXT))


def test_it_teaches_shielding_with_a_shield_as_well():
    me = make_player(x=10, y=10, wearing=(SWORD, SHIELD))
    world, dummy = yard(me)
    train(world, dummy, me, seconds=20)
    assert me.skills["SHIELDING"].progress >= 9 * UNIT


def test_nobody_can_destroy_it():
    me = make_player(x=10, y=10)
    me.modes = {"slayer"}
    world, dummy = yard(me, hp=5, spells=[spell(power=10_000.0, mana=0)])
    world.set_target(me, dummy.id)
    healed = set()

    def look():
        assert dummy.id in world.monsters and dummy.hp >= 1
        world.cast(me, 1, None)
        healed.add(dummy.hp == dummy.max_hp)

    run(world, 30, each=look)
    assert healed == {True, False}
    run(world, 8)
    assert events(me, p.E_HIT) and not events(me, p.E_DEATH) and not events(me, p.E_XP) and me.xp == 0
    assert max(hit[2] for hit in events(me, p.E_HIT) if hit[0] == dummy.x) > dummy.max_hp  # the number tells what the blow was worth


def test_its_blows_never_bring_anybody_into_danger():
    me = make_player(x=10, y=10)
    world, dummy = yard(me)
    least = []
    train(world, dummy, me, seconds=1)
    run(world, 300, each=lambda: least.append(me.hp))
    assert me.max_hp * training.SPARES - 1 <= min(least) < me.max_hp
    me.hp = 5
    run(world, 3)
    assert me.hp >= 5


def test_everybody_who_trains_is_struck_and_nobody_else():
    me, archer, idle = make_player(x=10, y=10), make_player(2, 14, 10, ARCHER), make_player(3, 11, 11)
    world, dummy = yard(me, archer, idle)
    train(world, dummy, me, archer, seconds=20)
    assert me.skills["SHIELDING"].progress >= 9 * UNIT and archer.skills["SHIELDING"].progress >= 9 * UNIT
    assert idle.skills["SHIELDING"].progress == 0 and idle.hp == idle.max_hp
    world.set_target(me, 0)
    run(world, training.PATIENCE + 1)
    before = me.skills["SHIELDING"].progress
    run(world, 10)
    assert me.skills["SHIELDING"].progress == before and archer.skills["SHIELDING"].progress > before


def test_it_costs_no_arrows_and_is_no_fight():
    me = make_player(x=10, y=10, vocation=ARCHER)
    world, dummy = yard(me, gap=5)
    arrows = lambda: sum(item.quantity for place in me.places for item in place.values() if item.kind.slot == "AMMO")  # noqa: E731
    before = arrows()
    train(world, dummy, me, seconds=30)
    assert me.skills["DISTANCE"].progress and arrows() == before > 0
    assert me.combat_until == 0 and (dummy.x, dummy.y) == (15, 10)


def test_leaving_in_the_middle_breaks_nothing():
    me = make_player(x=10, y=10)
    world, dummy = yard(me)
    train(world, dummy, me, seconds=5)
    world.remove(me)
    run(world, 10)
    assert dummy.hp == dummy.max_hp and not dummy.partners


# --------------------------------------------------------------- the yard


def test_the_yard_of_rivermeet(content):
    town = next(entry for entry in sync.read("world.json")["maps"] if entry["key"] == "starter")
    tiles = TileMap.parse(sync.read("maps/starter.json"), sync.read("tileset.json"))
    dummies = [(spawn["x"], spawn["y"]) for spawn in town["spawns"] if spawn["monster"] == "training_dummy"]
    safe = [zone for zone in town["zones"] if zone["kind"] == "SAFE"]
    assert len(set(dummies)) == 9
    for x, y in dummies:
        around = [(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
        assert all(tiles.walkable(*spot) for spot in around)
        assert not any(zone["x1"] <= a <= zone["x2"] and zone["y1"] <= b <= zone["y2"] for zone in safe for a, b in around)  # or nobody could fight
    # The only way in leads through the town, so monsters stay outside.
    start, seen = dummies[0], set()
    edge = [start]
    while edge:
        x, y = edge.pop()
        for spot in ((x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)):
            inside = any(zone["x1"] <= spot[0] <= zone["x2"] and zone["y1"] <= spot[1] <= zone["y2"] for zone in safe)
            if spot not in seen and tiles.walkable(*spot) and not inside:
                seen.add(spot)
                edge.append(spot)
    court = {(x, y) for x, y in seen if y >= 78}  # for exercise weapons
    assert Counter(51 < x < 67 and 66 < y < 78 for x, y in seen - court) == {True: len(seen - court)}
    assert all(59 < x < 67 and y < 85 for x, y in court)
    blue = [(spawn["x"], spawn["y"]) for spawn in town["spawns"] if spawn["monster"] == "exercise_dummy"]
    assert len(set(blue)) == 4 and all((x + a, y + b) in court for x, y in blue for a in (-1, 0, 1) for b in (-1, 0, 1))


def test_bots_do_not_look_for_dummies(content):
    book = guide(100)
    assert book["monsters"]["training_dummy"]["xp"] == 0
    assert not any(spawn["monster"] == "training_dummy" for spawn in book["spawns"])


def test_a_dummy_pays_nothing(own_content, content):
    monsters = sync.read("monsters.json")
    next(m for m in monsters if m["key"] == "training_dummy")["xp_reward"] = 5
    (own_content / "monsters.json").write_text(json.dumps(monsters), "utf-8")
    with pytest.raises(sync.ContentError, match="training dummy"):
        sync.publish()
