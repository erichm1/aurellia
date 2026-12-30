"""Rivermeet as it is delivered: a walled town of houses with doors, floors and roofs. Made by tools/make_town.py."""

import json

import pytest
from django.conf import settings

from apps.world import sync
from apps.world.views import guide
from game.tilemap import MapError, TileMap

WALL = (27, 21, 61, 66)  # the town wall
MARKET = (47, 44)
GATES = range(46, 50)
COURT = 59, 78, 67, 85  # behind the yard
YARD = (51, 66, 67, 78)  # to train in: walled as well, and only open to the town
JAIL = (54, 31)  # staff put people in, and nobody walks in or out


def load(key):
    return json.loads((settings.CONTENT_DIR / "maps" / f"{key}.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def town():
    return load("starter")


@pytest.fixture(scope="module")
def tiles(town):
    return TileMap.parse(town, sync.read("tileset.json"))


@pytest.fixture(scope="module")
def places():
    return {entry["key"]: entry for entry in sync.read("world.json")["maps"]}


def reached(tiles, start, closed=()):
    seen, edge = {start}, [start]
    while edge:
        x, y = edge.pop()
        for spot in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if spot not in seen and spot not in closed and tiles.walkable(*spot):
                seen.add(spot)
                edge.append(spot)
    return seen


def houses(town):
    """The tiles under each roof."""
    width, left, found = town["width"], {i for i, value in enumerate(town["roofs"]) if value}, []
    while left:
        edge = [left.pop()]
        house = set(edge)
        while edge:
            i = edge.pop()
            for other in (i - 1, i + 1, i - width, i + width):
                if other in left:
                    left.remove(other)
                    house.add(other)
                    edge.append(other)
        found.append({(i % width, i // width) for i in house})
    return found


def test_the_wall_has_four_gates_and_no_other_way_in(tiles):
    x1, y1, x2, y2 = WALL
    inside = reached(tiles, MARKET)
    assert (5, 5) in inside or any(x < x1 - 3 for x, _ in inside), "people can leave"
    gates = {(x, y) for x in range(x1, x2 + 1) for y in (y1, y2) if x in GATES} | {(x, y) for y in range(y1, y2 + 1) for x in (x1, x2) if y in GATES}
    assert all(any(gate in inside for gate in side) for side in ([g for g in gates if g[1] == y1], [g for g in gates if g[1] == y2], [g for g in gates if g[0] == x1], [g for g in gates if g[0] == x2]))
    shut = reached(tiles, MARKET, gates)
    assert all(any(a - 1 <= x <= c + 1 and b - 1 <= y <= d + 1 for a, b, c, d in (WALL, YARD, COURT)) for x, y in shut)


def test_every_house_has_a_roof_a_floor_and_a_way_in(town, tiles):
    found = houses(town)
    assert len(found) >= 12
    inside = reached(tiles, MARKET)
    for house in found:
        floor = {spot for spot in house if tiles.walkable(*spot)}
        if JAIL in floor:
            assert not floor & inside
            continue
        assert len(floor & inside) >= 4, f"nobody gets into the house at {min(house)}"
        kinds = {town["palette"][town["ground"][y * town["width"] + x]] for x, y in floor}
        assert "grass" not in kinds, f"no floor in the house at {min(house)}"


def test_everybody_in_town_can_be_talked_to(tiles, places):
    inside = reached(tiles, MARKET)
    for npc in places["starter"]["npcs"]:
        assert any((npc["x"] + dx, npc["y"] + dy) in inside for dx in range(-2, 3) for dy in range(-2, 3)), npc["name"]


def test_the_floors_upstairs_are_reached_and_left_by_stairs(tiles, places):
    above = places["rivermeet_upstairs"]
    upstairs = TileMap.parse(load("rivermeet_upstairs"), sync.read("tileset.json"))
    up = [link for link in places["starter"]["links"] if link["to_map"] == above["key"]]
    assert up and len(up) == len(above["links"])
    inside = reached(tiles, MARKET)
    for link in up:
        assert any((link["x"] + dx, link["y"] + dy) in inside for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        room = reached(upstairs, (link["to_x"], link["to_y"]))
        assert any((down["x"], down["y"]) in room for down in above["links"]) and len(room) >= 9


def test_roofs_must_be_known_and_fit(town):
    tileset = sync.read("tileset.json")
    with pytest.raises(MapError, match="size"):
        TileMap.parse(town | {"roofs": town["roofs"][:-1]}, tileset)
    with pytest.raises(MapError, match="Unknown tile"):
        TileMap.parse(town | {"roofs": [town["palette"].index("grass")] * len(town["roofs"])}, tileset)
    bare = TileMap.parse({key: value for key, value in town.items() if key != "roofs"}, tileset)
    assert all(bare.walkable(x, y) == TileMap.parse(town, tileset).walkable(x, y) for x, y in ((47, 44), (40, 28)))


@pytest.mark.django_db
def test_the_client_knows_the_endless_stair(content):
    found = guide(100)
    slots = {row["key"]: row["slot"] for row in found["maps"]}
    assert found["stair"]["slot"] == slots["endless_stair"] and len(found["stair"]["rooms"]) == 8
    for x, y, _ in found["stair"]["rooms"]:  # each has a way on and a way out, which the bot looks for
        near = [link for link in found["links"] if link["slot"] == slots["endless_stair"] and abs(link["x"] - x) < 12 and abs(link["y"] - y) < 12]
        assert sorted(link["to"]["slot"] == slots["endless_stair"] for link in near) == [False, True]
