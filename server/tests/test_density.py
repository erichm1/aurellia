"""How many monsters there are on the floors of caves, which staff decide."""

from collections import Counter
from dataclasses import replace

import pytest

from apps.liveops.models import Upkeep
from game.content import SpawnDef
from game.tilemap import SPAN

from helpers import DUNGEON, kind, make_plane, run


def crowded_world():
    """A cave with ordinary monsters, a boss and some for beginners, and a dungeon behind it."""
    spawns = [
        SpawnDef(kind(key="ogre", name="Ogre", level=50), 10, 10, 4, 3, 5.0),
        SpawnDef(kind(key="king", name="King", level=60, boss=True), 30, 10, 2, 1, 5.0),
        SpawnDef(kind(key="rat", name="Rat", level=5), 10, 30, 4, 3, 5.0),
        SpawnDef(kind(key="ghost", name="Ghost", level=50), SPAN + 10, 10, 4, 3, 5.0),
    ]
    return make_plane(None, DUNGEON, spawns=spawns)


def there(world) -> dict:
    return dict(Counter(monster.name for monster in world.monsters.values()))


def test_more_and_fewer_monsters_while_the_game_runs():
    world = crowded_world()
    run(world, 2)
    assert there(world) == {"Ogre": 3, "King": 1, "Rat": 3}

    before = set(world.monsters.values())
    world.crowd(200)
    run(world, 10)
    assert there(world) == {"Ogre": 6, "King": 1, "Rat": 3}
    assert before <= set(world.monsters.values())  # nobody was sent away for it

    world.crowd(50)
    run(world, 10)
    assert there(world) == {"Ogre": 2, "King": 1, "Rat": 3}


def test_those_in_a_fight_stay():
    world = crowded_world()
    world.crowd(200)
    run(world, 10)
    fighting = [monster for monster in world.monsters.values() if monster.name == "Ogre"][-3:]
    for monster in fighting:
        monster.threat = {1: 5}
    world.crowd(100)
    assert {monster for monster in world.monsters.values() if monster.name == "Ogre"} == set(fighting)


def test_edited_content_keeps_the_density():
    world = crowded_world()
    world.crowd(200)
    run(world, 10)
    before = set(world.monsters.values())
    world.reload(world.tiles, replace(world.content))
    run(world, 10)
    assert set(world.monsters.values()) == before


@pytest.mark.django_db
def test_the_guide_knows_how_many_there_are(make_account, api_for, content):
    api = api_for(make_account())
    amounts = lambda: [row["amount"] for row in api.get("/api/guide").json()["spawns"]]  # noqa: E731
    Upkeep(pk=1, monster_density=100).save()
    usual = amounts()
    Upkeep(pk=1, monster_density=300).save()
    many = amounts()
    assert set(b / a for a, b in zip(usual, many)) == {1, 3}
