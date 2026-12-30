"""What somebody reads who looks at others or at things: both mouse buttons at once."""

import dataclasses

from game import look, party
from game import protocol as p
from game.creatures import Echo
from game.gear import Item
from tests.helpers import FIGHTER, GEM, SWORD, add_monster, events, kind, make_player, make_world


def seen(world, me, *what):
    me.events.clear()
    problem = look.creature(world, me, *what) if len(what) == 1 else look.pile(world, me, *what)
    texts = events(me, p.E_SEEN)
    assert bool(texts) != bool(problem)
    return texts[0][0] if texts else problem


def test_players():
    vanguard = dataclasses.replace(FIGHTER, name="Vanguard")
    me, other, far = (make_player(n, x, x, vocation=vanguard) for n, x in ((1, 10), (2, 12), (3, 50)))
    world = make_world()
    for player in (me, other, far):
        world.add(player)
    other.gold, other.level, other.ascension, other.title = 10**9, 50, 2, "GM"
    assert seen(world, me, other.id) == "You see P2 (level 50). They are a Vanguard. They belong to the staff (GM). They have ascended 2 times."
    other.level = 100
    assert world.guilds.act(other, "found", "Iron Wolves", "IW") is None
    assert "They are leader of Iron Wolves, which has 1 member, 1 of them online." in seen(world, me, other.id)
    party.join(party.Party(world, me), other)
    assert seen(world, me, other.id).endswith("They are in your group.")
    assert seen(world, me, me.id).startswith("You see yourself (level 1). You are a")
    assert seen(world, me, far.id) == seen(world, me, 999) == "There is nobody any more."
    other.modes.add("ghost")
    assert other.invisible and seen(world, me, other.id) == "There is nobody any more."


def test_monsters_and_echoes():
    me, world = make_player(1, 10, 10), make_world()
    world.add(me)
    wolf = add_monster(world, 12, 10, name="Wolf", hp=100, level=7)
    assert seen(world, me, wolf.id) == "You see a Wolf (level 7). It is unharmed."
    wolf.hp = 40
    assert seen(world, me, wolf.id).endswith("It is at 40% of its health.")
    boss = add_monster(world, 12, 12, name="Orsabal", boss=True)
    assert seen(world, me, boss.id).startswith("You see Orsabal, a boss (level")
    dummy = add_monster(world, 9, 10, name="Exercise Dummy", dummy=True, exercise=True)
    assert seen(world, me, dummy.id) == "You see an Exercise Dummy. Use an exercise weapon on it. It cannot be destroyed."
    echo = Echo(77, kind(name="Wolf"), 11, 11, 99)
    me.known.add(echo)
    assert seen(world, me, 77).startswith("You see an Echo of Wolf (level 1). Step on it")


def test_things_on_the_ground():
    me, world = make_player(1, 10, 10), make_world()
    world.add(me)
    sword = Item(5, SWORD, 1)
    sword.plus = 3
    world.ground.add(12, 10, sword, 1, 60)
    assert seen(world, me, 12, 10) == f"You see {SWORD.name} +3."
    world.ground.add(12, 10, Item(6, GEM, 5), 5, 60)
    world.ground.add(12, 10, None, 120, 60)
    assert f"5x {GEM.name}" in seen(world, me, 12, 10) and "and" not in seen(world, me, 12, 10).split("gold")[0]
    world.ground.add(12, 10, Item(7, GEM, 1), 1, 60, owner=9, private=True)
    assert "more" not in seen(world, me, 12, 10), "what somebody else won is their secret"
    assert "Nothing" in seen(world, me, 13, 10) and "Nothing" in seen(world, me, 500, 500)
