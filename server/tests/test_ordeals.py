"""The great quests: bosses that open the way to the last one, and the taints they leave."""

import time
from dataclasses import replace

import pytest

from game import combat, ordeals
from game import protocol as p
from game.content import LinkDef, OrdealDef, SpawnDef, TaintDef
from game.journal import Journal
from game.tilemap import SPAN
from tests.helpers import DUNGEON, add_monster, events, kind, make_plane, make_player, run

GATE = LinkDef("PORTAL", (SPAN + 10, 10), (2 * SPAN + 20, 20))
TAINTS = tuple(TaintDef(f"Taint {n}", "It hurts.", effect, percent) for n, (effect, percent) in enumerate((("FRAIL", 50), ("SNARE", 100))))
WAR = OrdealDef(
    key="war", name="War", text="", opened="It is open.", level=1, days=14, keeps=False, loot=10, maps=frozenset({1, 2}), throne=2,
    bosses=("one", "two"), final="last", stalker="hound", taints=TAINTS,
)  # fmt: skip
KINDS = {key: kind(key=key, name=key.title(), boss=key != "hound") for key in ("one", "two", "last", "hound")}


def battlefield(effect=None, percent=100, **changed):
    if effect:
        changed["taints"] = (TaintDef("Taint", "It hurts.", effect, percent),)
    return make_plane(None, None, DUNGEON, links=[GATE], monsters=KINDS, spawns=[SpawnDef(KINDS["last"], 2 * SPAN + 5, 5, 0, 1, 60)], ordeals={"war": replace(WAR, **changed)})


def fighter(world, *done, x=SPAN + 10, y=11, **extra):
    me = make_player(1, x, y, **extra)
    if done:
        me.trials["war"] = ordeals.Trial(list(done), time.time())
    world.add(me)
    return me


def test_every_boss_counts_once_and_the_last_door_opens():
    world = battlefield()
    me = fighter(world)
    assert "2 of the 2" in world.travel.follow(me, GATE)
    ordeals.killed(world, me, add_monster(world, SPAN + 20, 20, key="two", boss=True))
    ordeals.killed(world, me, add_monster(world, SPAN + 22, 20, key="two", boss=True))
    assert ordeals.beaten(me, WAR) == ["two"] and "1 of the 2" in world.travel.follow(me, GATE)
    assert [taint.name for taint in ordeals.taints(me, WAR)] == ["Taint 0"]  # always in the same order
    ordeals.killed(world, me, add_monster(world, SPAN + 24, 20, key="one", boss=True))
    assert ("It is open.",) in events(me, p.E_HINT) and world.travel.follow(me, GATE) is None and me.x // SPAN == 2


def test_only_what_is_part_of_it_counts():
    world = battlefield()
    me = fighter(world)
    ordeals.killed(world, me, add_monster(world, SPAN + 20, 20, key="three", boss=True))
    assert ordeals.beaten(me, WAR) == []


@pytest.mark.parametrize(("keeps", "left"), [(False, []), (True, ["one", "two"])])
def test_the_last_boss_washes_the_taints_off_unless_it_is_kept(keeps, left):
    world = battlefield(keeps=keeps)
    me = fighter(world, "one", "two")
    ordeals.killed(world, me, add_monster(world, 2 * SPAN + 20, 20, key="last", boss=True))
    assert me.trials["war"].beaten == left and me.trials["war"].wins == 1


def test_it_is_forgotten_after_its_days():
    world = battlefield()
    me = fighter(world, "one", "two")
    me.trials["war"].since -= 14 * ordeals.DAY + 1
    assert ordeals.beaten(me, WAR) == [] and world.travel.follow(me, GATE)
    ordeals.killed(world, me, add_monster(world, SPAN + 20, 20, key="two", boss=True))
    assert ordeals.beaten(me, WAR) == ["two"]
    me.trials["war"].since -= 10**9
    assert ordeals.beaten(me, replace(WAR, days=0)) == ["two"]  # never


def test_frail_hurts_more_and_only_there():
    world = battlefield("FRAIL", 50)
    me = fighter(world, "one")
    assert ordeals.harder(world, me) == 1.5 and ordeals.better(world, me) == 1.1
    world.teleport(me, 5, 5)
    assert ordeals.harder(world, me) == ordeals.better(world, me) == 1.0


def test_blink_brings_what_was_hit_from_afar():
    world = battlefield("BLINK")
    me = fighter(world, "one")
    far = add_monster(world, SPAN + 16, 11)
    ordeals.hit(world, far, me)
    assert max(abs(far.x - me.x), abs(far.y - me.y)) == 1 and world.monster_at[far.x, far.y] is far and (SPAN + 16, 11) not in world.monster_at
    boss = add_monster(world, SPAN + 16, 11, boss=True)
    ordeals.hit(world, boss, me)
    assert boss.x == SPAN + 16  # bosses do not


def test_ambush_calls_the_stalker_but_not_for_a_stalker():
    world = battlefield("AMBUSH")
    me = fighter(world, "one")
    ordeals.killed(world, me, add_monster(world, SPAN + 16, 11, key="rat"))
    [hound] = [m for m in world.monsters.values() if m.kind.key == "hound"]
    ordeals.killed(world, me, hound)
    assert sum(m.kind.key == "hound" for m in world.monsters.values()) == 1 and events(me, p.E_HINT)


def test_undying_heals_completely_instead():
    world = battlefield("UNDYING")
    me = fighter(world, "one")
    rat, boss = add_monster(world, SPAN + 12, 11), add_monster(world, SPAN + 14, 11, boss=True)
    rat.hp = 0
    assert ordeals.undying(world, rat, me) and rat.hp == rat.max_hp
    assert not ordeals.undying(world, boss, me)


def test_drain_takes_a_part_but_never_kills():
    world = battlefield("DRAIN", 10)
    me = fighter(world, "one")
    ordeals.drain(world, me)
    assert me.hp == me.max_hp  # not in a fight
    me.combat_until = world.now + 100
    world.now += 20
    ordeals.drain(world, me)
    assert me.hp == me.max_hp - me.max_hp // 10
    ordeals.drain(world, me)
    assert me.hp == me.max_hp - me.max_hp // 10  # once in ten seconds
    me.hp, world.now = 1, world.now + 20
    ordeals.drain(world, me)
    assert me.hp == 1


def test_snare_slows_down_for_a_moment():
    world = battlefield("SNARE")
    me = fighter(world, "one")
    normal = me.step_ms()
    ordeals.hurt(world, me)
    assert me.step_ms() > normal
    run(world, 4)
    assert me.step_ms() == normal


def test_it_is_saved_and_shown():
    world = battlefield()
    me = fighter(world, "one")
    ordeals.killed(world, me, add_monster(world, SPAN + 20, 20, key="two", boss=True))
    [(who, stored, best)] = world.journal.take(0.0).trials
    again = ordeals.load(stored)["war"]
    assert (who, best, again.beaten, again.wins) == (1, 0, ["one", "two"], 0)
    [row] = ordeals.board(world, me)
    assert row["bosses"] == [("One", True), ("Two", True)] and row["until"] > time.time() and [on for *_, on in row["taints"]] == [True, True]
    assert isinstance(world.journal, Journal)
