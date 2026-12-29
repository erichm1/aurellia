"""Staff powers inside the simulation, without a database."""

import time

import pytest

from game import items, staff
from game import protocol as p
from game.content import VocationDef
from game.gear import BAG, DEPOT, WORN
from game.staff import Refused
from tests.helpers import GEM, PACK, SWORD, ability, add_monster, events, kind, make_player, make_world, run, spell


def pair(**extra):
    world = make_world(**extra)
    a, b = make_player(1, 5, 5), make_player(2, 7, 5)
    for player in (a, b):
        world.add(player)
        world.take_update(player)
    return world, a, b


def test_nobody_can_tell_that_a_ghost_is_there():
    world, ghost, b = pair()
    wolf = add_monster(world, 9, 5)
    world.set_target(b, ghost.id)
    run(world, 1)
    wolf.target = ghost
    world.set_mode(ghost, "ghost", True)
    update = world.take_update(b)
    assert update["g"] == [ghost.id] and update["t"] == 0 and b.target is None
    assert ghost.id not in wolf.threat

    for step in range(12):  # walking, turning, being healed, leaving and coming back
        world.queue_move(ghost, step + 1, 2 if step < 6 else 6)
        run(world, 0.25)
        world.turn(ghost, 0)
        world.health_changed(ghost)
        update = world.take_update(b) or {}
        told = [entry[0] for key in "mdh" for entry in update.get(key, [])] + [s["id"] for s in update.get("s", [])] + update.get("g", [])
        assert ghost.id not in told
    world.teleport(ghost, 50, 50)
    world.teleport(ghost, 8, 5)
    b.resend_view()
    update = world.take_update(b)
    assert ghost.id not in [s["id"] for s in update["s"]] and not update.get("g")
    world.set_target(b, ghost.id)
    assert b.target is None
    run(world, 8)
    assert ghost.hp == ghost.max_hp and wolf.target is not ghost

    assert any(other is b for other in ghost.known)  # but the ghost sees everybody
    world.set_mode(ghost, "ghost", False)
    assert ghost.id in [s["id"] for s in world.take_update(b)["s"]]


def test_a_ghost_cannot_be_asked_to_trade():
    from game import trade

    world, a, b = pair()
    trade.ask(world, a, b.id)
    trade.ask(world, b, a.id)
    assert a.trade
    world.set_mode(a, "ghost", True)
    assert a.trade is None and b.trade is None
    assert trade.ask(world, b, a.id) == "They are gone."


def test_walls_do_not_stop_noclip():
    world = make_world(*["." * 8, "########", "########"] + ["." * 8] * 5)
    me = make_player(1, 3, 0)
    world.add(me)
    world.queue_move(me, 1, 4)
    run(world, 0.3)
    assert (me.x, me.y) == (3, 0)
    world.set_mode(me, "noclip", True)
    world.queue_move(me, 2, 4)
    run(world, 0.3)
    assert (me.x, me.y) == (3, 1)
    world.queue_move(me, 3, 0)
    world.queue_move(me, 4, 0)  # the edge of the world still does
    run(world, 0.8)
    assert (me.x, me.y) == (3, 0)
    world.queue_move(me, 5, 4)
    run(world, 0.3)
    world.set_mode(me, "noclip", False)  # inside the wall: put on solid ground
    assert world.tiles.walkable(me.x, me.y)


def test_god_mode():
    world = make_world(spells=[spell(mana=10)])
    me = make_player(1, 5, 5, mp=0)
    world.add(me)
    dragon = add_monster(world, 6, 5, hp=10**6, abilities=(ability(power=(500, 500)),))
    world.set_mode(me, "god", True)
    world.set_target(me, dragon.id)
    assert world.cast(me, 1, None) is None  # without any mana
    run(world, 5)
    assert me.hp == me.max_hp and dragon.hp > 0
    world.set_mode(me, "slayer", True)
    run(world, 3)
    assert dragon.id not in world.monsters


def test_conjured_monsters_do_not_come_back_but_survive_an_edit():
    world, a, _ = pair()
    wolf = kind(key="wolf", name="Wolf", hp=1)
    world.content.monsters["wolf"] = wolf
    assert world.conjure(wolf, 20, 20, 3) == 3
    world.reload(world.tiles, world.content)
    assert len(world.monsters) == 3
    for monster in list(world.monsters.values()):
        world.schedule_respawn(monster)
        world.remove(monster)
    run(world, 30)
    assert not world.monsters


def test_jail():
    world, a, b = pair()
    world.content.jails = [(30, 30, 31, 31)]
    world._set_zones()
    world.set_mode(a, "noclip", True)
    a.town = (10, 10)
    world.lock_up(a, time.time() + 1000)
    assert (a.x, a.y) in world.jail and not a.modes and world.is_safe(a.x, a.y)
    for step in range(60):
        world.queue_move(a, step + 1, step % 8)
        run(world, 0.3)
        assert (a.x, a.y) in world.jail
    with pytest.raises(Refused, match="in jail"):
        staff.move(world, a, 5, 5)
    a.jailed = time.time() - 1
    run(world, 1.1)
    assert (a.x, a.y) == (10, 10) and not a.jailed
    assert ("Your time in jail is over.",) in events(a, p.E_NOTE)


def test_test_items_stay_with_their_owner():
    world = make_world()
    me = make_player(1, 5, 5, bag=[(GEM, 5)])
    world.add(me)
    assert staff.give(world, me, "gem", 12, True, "boss") == {"item": "Gem", "quantity": 12, "test": True}
    stacks = sorted((i.quantity, i.test) for i in me.places[BAG].values())
    assert stacks == [(2, True), (5, False), (10, True)]  # not merged with the real ones
    fake = next(i for i in me.places[BAG].values() if i.test)
    amount = fake.quantity
    assert "vanish" in world.ground.drop(me, fake.id, 1) and fake.quantity == amount - 1
    assert not world.ground.piles
    log = world.journal.take(0).item_log
    assert {(row[1], row[4], row[6]) for row in log if row[1] == "STAFF"} == {("STAFF", 10, 1), ("STAFF", 2, 1)}
    assert all(row[7]["by"] == "boss" and row[7]["test"] for row in log if row[1] == "STAFF")


def test_giving_fills_the_depot_once_the_backpack_is_full():
    world = make_world()
    me = make_player(1, 5, 5)
    world.add(me)
    assert staff.give(world, me, "sword", 30, False, "x")["quantity"] == 30
    assert len(me.places[BAG]) == 8 and len(me.places[DEPOT]) == 22
    assert staff.give(world, me, "sword", 500, False, "x")["quantity"] == 98
    with pytest.raises(Refused, match="no room"):
        staff.give(world, me, "sword", 1, False, "x")


def test_taking_items_away():
    world = make_world()
    me = make_player(1, 5, 5, wearing=[SWORD, PACK], bag=[(GEM, 5)] * 9)
    world.add(me)
    pack = next(i for i in me.places[WORN].values() if i.kind is PACK)
    with pytest.raises(Refused, match="something in it"):
        staff.take(world, me, pack.id, 0, "x")
    gem = me.places[BAG][8]
    assert staff.take(world, me, gem.id, 2, "x") == {"item": "Gem", "quantity": 2} and gem.quantity == 3
    staff.take(world, me, gem.id, 0, "x")
    for thing in list(me.places[BAG].values()):
        staff.take(world, me, thing.id, 0, "x")
    staff.take(world, me, pack.id, 0, "x")
    assert not me.places[BAG] and items.room(me) == 8
    sword = next(iter(me.places[WORN].values()))
    staff.take(world, me, sword.id, 0, "x")
    assert me.weapon.name == "Fists"
    with pytest.raises(Refused, match="no longer"):
        staff.take(world, me, sword.id, 0, "x")


def test_editing_a_character():
    world = make_world()
    me = make_player(1, 5, 5, gold=50)
    world.add(me)
    world.content.vocations["monk"] = VocationDef("monk", 20, 20, 1, 1, 0, {})
    done = staff.edit(
        world, me,
        {"class": "monk", "level": 30, "gold": 20, "bank": 9, "attributes": {"STRENGTH": 5000, "LUCK": 10}, "skills": {"SWORD": 40}},
    )  # fmt: skip
    assert done == {
        "class": ["vanguard", "monk"], "level": [1, 30], "points": [0, 145], "gold": [50, 20], "bank": [0, 9],
        "strength": [10, 5000], "sword skill": [10, 40],
    }  # fmt: skip
    assert me.attribute("STRENGTH") == 5000 and me.overrides == {"STRENGTH"} and me.hp == me.max_hp
    staff.edit(world, me, {"level": 10, "attributes": {"STRENGTH": 3000}})
    assert (me.level, me.points, me.overrides) == (10, 145, frozenset())
    staff.edit(world, me, {"level": 30})
    assert me.points == 145  # points come once for each level
    assert staff.edit(world, me, {"level": 30, "gold": 20}) == {}
    log = world.journal.take(0).gold_log
    assert [(row[2], row[3], row[4], row[5]) for row in log] == [("GOLD", -30, 20, "STAFF"), ("BANK", 9, 9, "STAFF")]


def test_finding_things_by_name():
    known = {"iron_sword": SWORD, "gem": GEM}
    assert staff.find(known, "Iron sword") is SWORD and staff.find(known, " GEM ") is GEM
    for text in ("", "axe"):
        with pytest.raises(Refused):
            staff.find(known, text)
    assert staff.leading_name("bob the great for spam", ["Bob", "Bob The Great"]) == ("Bob The Great", "for spam")
    with pytest.raises(Refused):
        staff.leading_name("bobby", ["Bob"])
