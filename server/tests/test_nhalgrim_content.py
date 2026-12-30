"""The island of Nhalgrim as it is delivered: its creatures, the prison below it, and who sleeps beneath. Made by tools/make_nhalgrim.py."""

import json

import pytest
from django.conf import settings

from apps.world import sync
from game.tilemap import TileMap

FLOORS = [f"nhalgrim_prison_{number}" for number in range(1, 9)]
THRONE = "nhalgrim_throne"


@pytest.fixture(scope="module")
def world():
    return {entry["key"]: entry for entry in sync.read("world.json")["maps"]}


@pytest.fixture(scope="module")
def monsters():
    return {entry["key"]: entry for entry in sync.read("monsters.json")}


def living(world, monsters, key):
    return [monsters[spawn["monster"]] for spawn in world[key]["spawns"]]


def test_the_island_is_home_to_the_new_creatures(world, monsters):
    names = {monster["name"] for monster in living(world, monsters, "nhalgrim")}
    assert {"Abyssal Maw", "Infernal Maw", "Robotron"} <= names and len(names) == 12
    [way] = [link for link in world["crossing"]["links"] if link["to_map"] == "nhalgrim"]
    levels = [monster["level"] for monster in living(world, monsters, "nhalgrim")]
    assert way["level"] <= min(levels) and max(levels) < 600


def test_the_prison_has_eight_floors_each_harder_than_the_last(world, monsters):
    above, before = "nhalgrim", 0
    for key in FLOORS:
        there = [monster for monster in living(world, monsters, key) if not monster.get("is_boss")]
        weakest, strongest = min(m["hp_max"] for m in there), max(m["hp_max"] for m in there)
        assert weakest > before and len({m["key"] for m in there}) == 3
        before = strongest if key == FLOORS[-1] else weakest
        [down] = [link for link in world[above]["links"] if link["to_map"] == key]
        [up] = [link for link in world[key]["links"] if link["to_map"] == above]
        assert down["level"] <= min(m["level"] for m in there) and up.get("level", 1) == 1
        assert max(abs(up["to_x"] - down["x"]), abs(up["to_y"] - down["y"])) <= 3
        above = key
    assert before > 800 * min(m["hp_max"] for m in living(world, monsters, FLOORS[0]))


@pytest.mark.parametrize("key", ["nhalgrim", *FLOORS, THRONE])
def test_everything_can_be_reached(world, key):
    entry = world[key]
    tiles = TileMap.load(settings.CONTENT_DIR / "maps" / f"{key}.json")
    start = next((link["to_x"], link["to_y"]) for other in world.values() for link in other["links"] if link["to_map"] == key)
    seen, edge = {start}, [start]
    while edge:
        x, y = edge.pop()
        for spot in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if spot not in seen and tiles.walkable(*spot):
                seen.add(spot)
                edge.append(spot)
    missed = [(row.get("monster") or row.get("to_map"), row["x"], row["y"]) for row in entry["spawns"] + entry["links"] if (row["x"], row["y"]) not in seen]
    assert not missed


def test_the_last_one_is_the_hardest_there_is_and_leaves_the_best(world, monsters):
    [lord] = living(world, monsters, THRONE)
    others = [monster for monster in monsters.values() if monster is not lord]
    assert lord["is_boss"] and lord["hp_max"] > 300_000_000 and lord["hp_max"] > max(m["hp_max"] for m in others)
    assert len(lord["phases"]) >= 4 and lord["enrage_seconds"]
    items = {item["key"]: item for item in sync.read("items.json")}
    shards = [row for row in lord["loot"] if row["item"].startswith("dreamshard_")]
    assert len(shards) == 11
    for row in shards:
        mine, old = items[row["item"]], items[row["item"].replace("dreamshard", "bloodroot")]
        assert mine["slot"] == old["slot"] and mine["level_required"] > old["level_required"]
        assert all(mine.get(field, 0) > old[field] for field in ("attack", "armor") if old.get(field))
    text = json.dumps(sorted(monsters)) + json.dumps([m["name"] for m in monsters.values()])
    assert "haragoth" not in text.lower() and "roshamuul" not in json.dumps(world).lower()
