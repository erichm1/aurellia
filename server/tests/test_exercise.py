"""Exercise weapons: they teach one skill on dummies of their own until their charges are used up."""

from collections import Counter

import pytest

from apps.world import sync
from game import autosell, exercise, items, rules, training
from game import protocol as p
from game.gear import BAG, Item
from tests.helpers import SWORD, VocationDef, add_monster, events, item_kind, make_player, make_world, run

UNIT = rules.PROGRESS_UNIT


def tool(skill="SWORD", key="blade", **more):
    return item_kind(key, stack=5000, exercise=skill, value=1, kind="GOODS", **more)


def court(player, *kinds, gap=1, charges=100, **more):
    world = make_world(items=list(kinds), **more)
    world.add(player)
    for slot, kind in enumerate(kinds):
        player.places[BAG][slot] = Item(900 + slot, kind, charges, BAG, slot)
    return world, add_monster(world, player.x + gap, player.y, hp=1000, xp=0, aggro_range=0, dummy=True, exercise=True)


def left(player):
    return sum(item.quantity for item in player.places[BAG].values())


@pytest.mark.parametrize("skill", rules.SKILLS)
def test_a_charge_teaches_as_much_as_seven_hits(skill):
    steady = VocationDef("steady", 12, 12, 12, 12, 1000, dict.fromkeys(rules.SKILLS, 1.1))
    me, kind = make_player(x=10, y=10, vocation=steady, wearing=()), tool(skill)
    for known in me.skills.values():
        known.level = 60
    world, dummy = court(me, kind)
    assert items.use(world, me, kind.key, None) is None
    hp = me.hp
    run(world, 20.5)
    assert left(me) == 90
    assert me.skills[skill].progress == pytest.approx(10 * exercise.TRIES * (training.WAND if skill == "MAGIC" else 1) * UNIT, abs=10)
    assert all(known.progress == 0 for key, known in me.skills.items() if key != skill), "and nothing else"
    assert me.hp == hp and dummy.hp == dummy.max_hp and world._sheet(me)["exercise"] == kind.key


@pytest.mark.parametrize("skill", ["SWORD", "MAGIC"])
def test_at_high_levels_it_is_a_share_of_the_level(skill):
    me, kind = make_player(x=10, y=10), tool(skill)
    me.skills[skill].level = 150
    world, _ = court(me, kind)
    items.use(world, me, kind.key, None)
    run(world, 20.5)
    needed = rules.progress_needed(skill, 150, me.vocation.skill_factors.get(skill, 2.0))
    assert me.skills[skill].progress == pytest.approx(needed * 10 / (exercise.LEAST * 150), rel=0.01)


def test_it_ends_with_the_last_charge_and_goes_on_with_the_next_weapon_only_if_it_is_the_same():
    me, kind, other = make_player(x=10, y=10), tool(), tool("AXE", "axe")
    world, _ = court(me, kind, other, charges=3)
    items.use(world, me, kind.key, None)
    run(world, 30)
    assert me.exercise is None and [item.kind for item in me.places[BAG].values()] == [other]
    assert any("last charge" in event[0] for event in events(me, p.E_NOTE)) and world._sheet(me)["exercise"] == ""


def test_walking_away_attacking_and_using_it_again_stop_it():
    me, kind = make_player(x=10, y=10), tool()
    world, dummy = court(me, kind)
    items.use(world, me, kind.key, None)
    items.use(world, me, kind.key, None)
    assert me.exercise is None
    items.use(world, me, kind.key, None)
    me.x -= 3
    run(world, 5)
    assert me.exercise is None and left(me) == 100
    me.x += 3
    items.use(world, me, kind.key, None)
    rat = add_monster(world, me.x, me.y + 1, hp=1000, aggro_range=0)
    world.set_target(me, rat.id)
    run(world, 5)
    assert me.exercise is None and left(me) == 100 and me.target is rat


def test_starting_again_and_again_is_no_faster():
    me, kind = make_player(x=10, y=10), tool()
    world, dummy = court(me, kind)
    items.use(world, me, kind.key, None)

    def again():
        if me.exercise is None:
            items.use(world, me, kind.key, None)
        elif round(world.now * 10) % 3 == 0:
            items.use(world, me, kind.key, None)

    run(world, 20, each=again)
    assert left(me) >= 90


@pytest.mark.parametrize("skill, gap, works", [("SWORD", 1, True), ("SWORD", 2, False), ("SHIELDING", 2, False), ("DISTANCE", 7, True), ("MAGIC", 7, True), ("MAGIC", 8, False)])
def test_how_far_it_reaches(skill, gap, works):
    me, kind = make_player(x=10, y=10), tool(skill)
    world, _ = court(me, kind, gap=gap)
    assert (items.use(world, me, kind.key, None) is None) == works


def test_only_for_some_classes_and_only_on_its_own_dummy():
    me = make_player(x=10, y=10, wearing=(SWORD,))
    mine, foreign = tool(), tool("DISTANCE", "bow", vocations=frozenset({"somebody_else"}))
    world, dummy = court(me, mine, foreign)
    assert items.use(world, me, foreign.key, None)
    plain = make_player(2, 30, 10)  # beside an ordinary dummy
    empty = make_world(items=[mine])
    empty.add(plain)
    plain.places[BAG][0] = Item(1, mine, 10, BAG, 0)
    add_monster(empty, 31, 10, hp=1000, xp=0, aggro_range=0, dummy=True)
    assert "exercise dummy" in items.use(empty, plain, mine.key, None)


def test_a_click_on_the_dummy_starts_with_what_fits_and_nobody_can_fight_it():
    me, sword, shield = make_player(x=10, y=10, wearing=(SWORD,)), tool(), tool("SHIELDING", "shield")
    world, dummy = court(me, shield, sword)
    world.set_target(me, dummy.id)
    assert me.target is None and me.exercise.kind is sword
    world.set_target(me, dummy.id)
    assert me.exercise, "a second click does not stop it"
    bare = make_player(2, 10, 11, wearing=(SWORD,))
    world.add(bare)
    world.set_target(bare, dummy.id)
    run(world, 10)
    assert bare.exercise is None and bare.target is None and all(known.progress == 0 for known in bare.skills.values())
    assert any("store" in event[0] for event in events(bare, p.E_HINT))


def test_it_can_be_aimed_at_one_dummy():
    me, blade = make_player(x=10, y=10), tool()
    world, first = court(me, blade)
    second = add_monster(world, 9, 10, hp=1000, xp=0, aggro_range=0, dummy=True, exercise=True)
    assert "exercise dummy" in items.use(world, me, "blade", (10, 11)) and me.exercise is None
    for dummy in (second, first, first):  # the same one again does not stop it
        assert items.use(world, me, "blade", (dummy.x, dummy.y)) is None and me.exercise.dummy is dummy


def test_full_backpacks_never_sell_one():
    me = make_player(x=10, y=10)
    world, _ = court(me, tool())
    world.auto_sell_percent = 80
    junk = item_kind("junk", value=5, kind="GOODS")
    for slot in items.free_slots(me):
        me.places[BAG][slot] = Item(2000 + slot, junk, 1, BAG, slot)
    assert autosell.make_room(world, me)
    assert [item.kind.key for item in me.places[BAG].values()] == ["blade"]


def test_the_store_has_every_weapon_in_four_sizes(content):
    kinds = {row["key"]: row for row in sync.read("items.json") if row.get("exercise")}
    products = [row for row in sync.read("store.json") if row["category"] == "Exercise"]
    assert Counter(row["exercise"] for row in kinds.values()) == dict.fromkeys(rules.SKILLS, 4)
    for skill in rules.SKILLS:
        sizes = sorted((row["items"][0]["quantity"], row["price"]) for row in products if kinds[row["items"][0]["item"]]["exercise"] == skill)
        assert [charges for charges, _ in sizes] == [5000, 7500, 14_000, 25_000]
        prices = [price for _, price in sizes]
        assert prices == sorted(prices) and [price / charges for charges, price in sizes] == sorted((price / charges for charges, price in sizes), reverse=True)
    start = next(entry for entry in sync.read("world.json")["maps"] if entry["key"] == "starter")
    assert sum(spawn["monster"] == "exercise_dummy" for spawn in start["spawns"]) == 4
