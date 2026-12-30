"""The rapid respawn event: monsters come back sooner, bosses do not."""

import time

import pytest

from game.content import Rates, SpawnDef
from game.creatures import Monster
from tests.helpers import kind, make_world


def rush(times: float) -> Rates:
    return Rates(events=(("RESPAWN", time.time() - 10, time.time() + 1000, times, "Rush"),))


def fall(world, **extra) -> float:
    """In how many seconds it is back."""
    spawn = SpawnDef(kind(**extra), 20, 20, 2, 1, 60.0)
    world.schedule_respawn(Monster(world.next_id(), spawn.monster, spawn, 20, 20, 0))
    return world._respawns[-1][0] - world.now


def test_monsters_come_back_sooner_and_bosses_do_not():
    world = make_world()
    assert fall(world) == pytest.approx(60)
    world.rates = rush(3)
    assert fall(world) == pytest.approx(20)
    assert fall(world, boss=True) == pytest.approx(60)


def test_those_who_wait_already_are_sped_up_once():
    world = make_world()
    fall(world), fall(world, boss=True)
    world.rates = rush(2)
    world.hurry_respawns()
    world.hurry_respawns()
    assert [round(due - world.now) for due, _ in world._respawns] == [30, 60]
    world.rates = Rates()
    world.hurry_respawns()  # it is over: nobody has to wait longer than before
    assert [round(due - world.now) for due, _ in world._respawns] == [30, 60]
