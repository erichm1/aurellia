"""Places with a tide: two maps on top of each other that take turns."""

import re
import time

import pytest

from apps.world import sync
from apps.world.views import guide
from game import protocol as p
from game.content import Content, LinkDef, TideDef
from game.tilemap import SPAN, Plane, TileMap
from tests.helpers import GEM, add_monster, events, make_plane, make_player, run

IN = LinkDef("STAIRS", (10, 10), (SPAN + 5, 5))
TIDE = TideDef(low=1, high=2, seconds=120, warn=15, rises="It rises.", falls="It falls.")
EVEN = 240_000.0  # low water begins


@pytest.fixture
def wall(monkeypatch):
    """The clock on the wall, which decides how high the water is."""
    clock = {"now": EVEN + 1}
    monkeypatch.setattr(time, "time", lambda: clock["now"])
    return clock


def flooded(wall, *players, island=((3, 3, 8, 8), (30, 30, 35, 35))):
    """A map with the way in, one at low water without any walls, and one at high water with two islands."""
    world = make_plane(None, None, None, links=[IN], tides=(TIDE,))
    dry = {(x, y) for x1, y1, x2, y2 in island for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)}
    world.tiles = Plane({**world.tiles.maps, 2: TileMap(40, 40, bytearray((i % 40, i // 40) not in dry for i in range(1600)))})
    world.tides.reload()
    for player in players:
        world.add(player)
    run(world, 0.1)
    return world


def test_everybody_comes_along_when_the_water_rises_and_falls(wall):
    here, there, away = make_player(1, SPAN + 4, 4), make_player(2, SPAN + 12, 5), make_player(3, 20, 20)
    world = flooded(wall, here, there, away)
    world.take_update(here)
    wall["now"] = EVEN + 120
    run(world, 1)
    assert (here.x, here.y) == (2 * SPAN + 4, 4)  # there is land in the same spot
    assert (there.x, there.y) == (2 * SPAN + 8, 5)  # washed up on the closest one
    assert (away.x, away.y) == (20, 20) and not events(away, p.E_NOTE)
    assert ("It rises.",) in events(here, p.E_NOTE) and here in there.known
    wall["now"] = EVEN + 240
    run(world, 1)
    assert (there.x, there.y) == (SPAN + 8, 5) and ("It falls.",) in events(there, p.E_HINT)


def test_nobody_is_moved_twice_and_everybody_is_warned_once(wall):
    me = make_player(1, SPAN + 4, 4)
    world = flooded(wall, me)
    wall["now"] = EVEN + 110
    run(world, 3)
    assert [text for (text,) in events(me, p.E_HINT)] == ["The water rises in 10 seconds."]
    wall["now"] = EVEN + 121
    run(world, 3)
    assert [text for (text,) in events(me, p.E_NOTE)] == ["It rises."] and me.x // SPAN == 2
    me.events.clear()
    wall["now"] = EVEN + 228
    run(world, 2)
    assert [text for (text,) in events(me, p.E_HINT)] == ["The water falls in 12 seconds."]


def test_whoever_comes_in_ends_up_on_the_side_that_is_open(wall):
    me = make_player(1, 10, 11)
    world = flooded(wall, me)
    wall["now"] = EVEN + 130
    run(world, 1)
    world.queue_move(me, 1, 0)
    run(world, 1)
    assert (me.x, me.y) == (2 * SPAN + 5, 5)
    assert world.travel.way_into(1) == world.travel.way_into(2) == (SPAN + 5, 5)
    late = make_player(2, SPAN + 33, 26)  # left the game at low water
    world.add(late)
    assert (late.x, late.y) == (2 * SPAN + 33, 30)
    early = make_player(3, 2 * SPAN + 33, 31)
    wall["now"] = EVEN + 250
    run(world, 1)
    world.add(early)
    assert (early.x, early.y) == (SPAN + 33, 31)


def test_what_lies_on_the_ground_comes_along_and_monsters_stay(wall):
    me = make_player(1, SPAN + 7, 5)
    world = flooded(wall, me)
    monster = add_monster(world, SPAN + 6, 5)
    monster.target = me
    world.set_target(me, monster.id)
    for x in (12, 13):
        world.ground.add(SPAN + x, 5, None, 7, 300)
    world.ground.add(20, 20, None, 1, 300)
    wall["now"] = EVEN + 120
    run(world, 1)
    assert {tile: len(stacks) for tile, stacks in world.ground.piles.items()} == {(2 * SPAN + 8, 5): 2, (20, 20): 1}
    assert me.target is None and monster.target is None and monster.x // SPAN == 1 and monster not in me.known
    assert world.ground.take(me, 2 * SPAN + 8, 5) is None and me.gold == 14


def test_edited_content_moves_whoever_is_on_the_wrong_side(wall):
    me = make_player(1, SPAN + 4, 4)
    world = flooded(wall, me)
    wall["now"] = EVEN + 130
    content = Content(maps=world.content.maps, items={GEM.key: GEM}, towns=world.content.towns, links=[IN], tides=(TIDE,))
    world.reload(world.tiles, content)
    assert (me.x, me.y) == (2 * SPAN + 4, 4)
    world.reload(world.tiles, Content(maps=world.content.maps, towns=world.content.towns, links=[IN]))
    run(world, 1)
    assert me.x // SPAN == 2 and not world.tides.sides


@pytest.mark.django_db
def test_the_tidewrack_is_published_and_the_client_knows_its_tide(content):
    found = guide(100)
    slots = {row["key"]: row["slot"] for row in found["maps"]}
    low, high = slots["tidewrack"], slots["tidewrack_high"]
    turning = [link for link in found["links"] if link.get("tide")]
    assert {(link["slot"], link["to"]["slot"]) for link in turning} == {(low, high), (high, low)}
    assert {link["tide"] for link in turning} == {120}
    assert not [link for link in found["links"] if link["to"]["slot"] == high and not link.get("tide")]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("edit", "problem"),
    [
        (lambda t: t[0].pop("warn"), "exactly these"),
        (lambda t: t[0].update(high="nope"), "no map nope"),
        (lambda t: t.append(t[0]), "only have one tide"),
        (lambda t: t[0].update(high="undertow"), "same size"),
        (lambda t: t[0].update(high="lair_malice"), "dungeon with copies"),
        (lambda t: t[0].update(seconds=5), "seconds"),
        (lambda t: t[0].update(falls=""), "when the water falls"),
        (lambda t: t[0].update(low="tidewrack_high", high="tidewrack"), "lead to The Tidewrack at high water"),
    ],
)
def test_mistakes_are_explained(own_content, content, edit, problem):
    data = sync.read("tides.json")
    edit(data)
    with pytest.raises(sync.ContentError, match=re.compile(problem)):
        (own_content / "tides.json").write_text(sync.json.dumps(data), "utf-8")
        sync.publish()
