"""Necromancers: corpses, the servants that rise from them, and corpses that burst."""

from dataclasses import replace

import pytest

from game import combat, legion
from game import protocol as p
from game.content import VocationDef
from tests.helpers import FIGHTER, WAND, add_monster, events, make_player, make_world, run, spell

NECROMANCER = VocationDef("necromancer", 6, 30, 7, 20, 1000, {"MAGIC": 1.1})
MINE = frozenset({"necromancer"})
RAISE = spell(1, effect="RAISE", raises="BONES", target="SELF", group="SUPPORT", range=7, power=5.0, duration=60.0, vocations=MINE, cooldown=1.0)
BURST = spell(2, effect="BURST", target="SELF", range=7, size=2, power=40.0, vocations=MINE)
FLAY = spell(3, raises="CORPSE", vocations=MINE)
REVIVE = spell(4, effect="RAISE", raises="REVIVED", target="SELF", group="SUPPORT", range=7, power=9.0, duration=30.0, vocations=MINE)
MAGES = spell(5, effect="RAISE", raises="MAGE", target="SELF", group="SUPPORT", range=7, power=6.0, duration=60.0, vocations=MINE)
LEGION = spell(6, target="AROUND", size=2, raises="BONES", vocations=MINE)
TILES = [(x, y) for x in range(8, 14) for y in range(8, 14)]


def necromancer(id=1, x=10, y=10, level=1, **extra):
    me = make_player(id, x, y, NECROMANCER, wearing=(WAND,), **extra)
    me.level = me.peak_level = level
    me.recompute()
    me.hp, me.mp = me.max_hp, 100_000
    return me


def graveyard(*players, corpses=0, rows=(), kind=None, **more):
    world = make_world(*rows, spells=(RAISE, BURST, FLAY, REVIVE, MAGES, LEGION), **more)
    for player in players:
        world.add(player)
    dead = kind or add_monster(world, 40, 40).kind
    for spot in TILES[:corpses]:
        world.legion.leave(dead, *spot)
    return world


def test_only_necromancers_see_a_use_in_the_dead():
    me, other = necromancer(), make_player(2, 11, 10)
    world = graveyard(me)
    combat._monster_dies(world, add_monster(world, 12, 10))
    assert (12, 10) in world.legion.corpses and events(me, p.E_CORPSE)[0][:2] == (12, 10)
    lonely = graveyard(other)
    combat._monster_dies(lonely, add_monster(lonely, 12, 10))
    assert not lonely.legion.corpses and legion.limit(other) == 0


def test_a_corpse_stands_up_and_is_gone_as_a_corpse():
    me = necromancer()
    world = graveyard(me, corpses=1)
    assert world.cast(me, 1, None) is None and not world.legion.corpses
    [servant] = world.legion.of(me)
    assert servant.describe()["servant"] == me.id and servant.describe()["monster"] is False and servant in me.known
    assert events(me, p.E_CORPSE)[-1][-1] == 0
    world.tick(5)
    mana = me.mp
    assert world.cast(me, 1, None) == "There is no corpse near." and me.mp == mana


def test_corpses_do_not_last():
    me = necromancer()
    world = graveyard(me, corpses=1)
    run(world, legion.LASTS - 1)
    assert world.legion.corpses
    run(world, 4)
    assert not world.legion.corpses


def test_there_are_more_servants_with_every_few_levels_and_the_oldest_make_room():
    me = necromancer()
    world = graveyard(me, corpses=6)
    seen = []
    for i in range(4):
        world.tick(i * 5.0)
        assert world.cast(me, 1, None) is None
        seen.append(max(world.legion.servants.values(), key=lambda s: s.until))
        assert len(world.legion.of(me)) == min(i + 1, 2)
    assert world.legion.of(me) == seen[-2:]
    assert [legion.limit(necromancer(level=level)) for level in (1, 10, 20, 35, 55, 80, 500)] == [2, 3, 4, 5, 6, 7, 7]


def test_servants_fight_what_their_owner_attacks_and_the_owner_gets_the_credit():
    me = necromancer(level=20)
    world = graveyard(me, corpses=2)
    foe = add_monster(world, 15, 10, hp=100_000, abilities=(), step_ms=10**6)
    me.places[1].clear()
    me.recompute()  # without a wand only the servants can reach it
    for i in range(2):
        world.tick(world.now + 3)
        assert world.cast(me, 1, None) is None
    world.set_target(me, foe.id)
    run(world, 8)
    assert foe.hp < foe.max_hp and set(foe.threat) == {me.id}
    assert all(abs(s.x - foe.x) <= 1 and abs(s.y - foe.y) <= 1 for s in world.legion.of(me))


def test_mages_stay_away_and_shoot():
    me = necromancer(level=20)
    world = graveyard(me, corpses=1)
    assert world.cast(me, 5, None) is None
    foe = add_monster(world, 14, 12, hp=100_000, abilities=(), step_ms=10**6)
    world.set_target(me, foe.id)
    run(world, 4)
    [mage] = world.legion.of(me)
    assert max(abs(mage.x - foe.x), abs(mage.y - foe.y)) > 1 and foe.hp < foe.max_hp
    assert any(event[:2] == (mage.x, mage.y) for event in events(me, p.E_PROJECTILE))


def test_they_defend_whoever_does_nothing_but_not_in_town():
    for safe in ((), [(0, 0, 30, 30)]):
        me = necromancer(level=20)
        world = graveyard(me, corpses=1, safe=safe)
        world.cast(me, 1, None)
        foe = add_monster(world, 11, 11, hp=100_000)
        foe.target = me
        run(world, 5)
        assert (foe.hp < foe.max_hp) is (not safe)


def test_they_take_a_part_of_the_blows_until_they_fall():
    me = necromancer(level=50)
    world = graveyard(me, corpses=1)
    world.cast(me, 1, None)
    [servant] = world.legion.of(me)
    before = me.hp
    combat.hurt_player(world, me, 100, "FIRE", add_monster(world, 11, 11))
    lost, taken = before - me.hp, servant.max_hp - servant.hp
    assert taken > 0 and lost > 0 and taken / (lost + taken) == pytest.approx(legion.SHARE, abs=0.02)
    servant.hp = 1
    combat.hurt_player(world, me, 100, "FIRE", add_monster(world, 12, 11))
    assert not world.legion.of(me) and servant not in me.known


def test_a_corpse_bursts_only_beside_an_enemy():
    me = necromancer()
    world = graveyard(me, corpses=1)
    assert world.cast(me, 2, None) == "There is no enemy near a corpse." and world.legion.corpses
    near, far = add_monster(world, 9, 9, hp=500, abilities=()), add_monster(world, 12, 12, hp=500, abilities=())
    assert world.cast(me, 2, None) is None
    assert near.hp < 500 and far.hp == 500 and not world.legion.corpses


def test_the_dead_come_back_as_what_they_were_but_no_bosses():
    me = necromancer(level=50)
    world = graveyard(me)
    boar = replace(add_monster(world, 40, 41).kind, name="Boar", look={"sprite": "boar", "aura": "#fff", "scale": 200})
    world.legion.leave(replace(boar, boss=True), 9, 9)
    assert world.cast(me, 4, None) == "What lies here does not obey anybody."
    world.legion.leave(boar, 9, 10)
    assert world.cast(me, 4, None) is None
    [servant] = world.legion.of(me)
    assert servant.name == "Risen Boar" and servant.look["sprite"] == "boar" and "aura" not in servant.look and servant.look["scale"] == 120


def test_a_whole_legion():
    me = necromancer()
    world = graveyard(me, corpses=20)
    assert world.cast(me, 6, None) is None
    assert len(world.legion.of(me)) == legion.FIRST + legion.OVER
    assert {s.power for s in world.legion.of(me)} == {RAISE.power}  # not as strong as the blow itself


def test_flaying_somebody_leaves_a_corpse():
    me = necromancer()
    world = graveyard(me)
    foe = add_monster(world, 12, 10, hp=10_000, abilities=())
    world.set_target(me, foe.id)
    assert world.cast(me, 3, None) is None and (12, 10) in world.legion.corpses


def test_they_follow_everywhere_and_leave_with_their_owner():
    me = necromancer()
    world = graveyard(me, corpses=2)
    for _ in range(2):
        world.cast(me, 1, None)
        world.tick(world.now + 3)
    world.teleport(me, 40, 30)
    run(world, 2)
    assert all(abs(s.x - 40) <= 3 and abs(s.y - 30) <= 3 for s in world.legion.of(me)) and len(world.legion.of(me)) == 2
    combat._player_dies(world, me, add_monster(world, 41, 41))
    assert not world.legion.of(me)
    world.legion.leave(add_monster(world, 42, 41).kind, me.x, me.y)
    world.tick(world.now + 3)
    world.cast(me, 1, None)
    assert world.legion.of(me)
    world.remove(me)
    assert not world.legion.servants


def test_they_walk_around_walls():
    rows = ["." * 30] * 8 + ["." * 5 + "#" * 12 + "." * 13] + ["." * 30] * 12
    me = necromancer(x=10, y=7)
    world = graveyard(me, rows=rows, kind=1)
    world.legion.leave(add_monster(world, 25, 18).kind, 10, 6)
    world.cast(me, 1, None)
    [servant] = world.legion.of(me)
    world._place(me, 10, 10)
    run(world, 12)
    assert abs(servant.x - 10) <= 2 and abs(servant.y - 10) <= 2


def test_nobody_is_blocked_by_them_or_can_attack_them():
    me, friend = necromancer(), make_player(2, 9, 10, FIGHTER)
    world = graveyard(me, friend, corpses=1)
    world.cast(me, 1, None)
    [servant] = world.legion.of(me)
    world.set_target(friend, servant.id)
    assert friend.target is None and (servant.x, servant.y) not in world.monster_at


def test_the_tree_makes_them_more_and_stronger():
    me = necromancer()
    me.powers |= {"LEGION": 100, "SERVANTS": 1}
    world = graveyard(me, corpses=3)
    world.cast(me, 1, None)
    [servant] = world.legion.of(me)
    assert legion.limit(me) == 3 and servant.power == RAISE.power * 2 and servant.max_hp == me.max_hp


def test_the_computer_wakes_corpses_too():
    world = graveyard()
    world.content.vocations["necromancer"] = NECROMANCER
    me = necromancer(town=(5, 5))
    me.cpu = True
    world.add(me)
    dead = add_monster(world, 40, 40).kind
    for spot in TILES[:4]:
        world.legion.leave(dead, *spot)
    run(world, 8)
    assert len(world.legion.of(me)) == legion.limit(me) == 2
