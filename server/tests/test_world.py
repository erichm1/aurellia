import random

import pytest

from game.movement import step_duration_ms, try_step
from game.tilemap import TileMap
from game.creatures import VIEW_X
from game.world import MAX_QUEUED_MOVES, TICK_SECONDS, World
from tests.helpers import make_player

N, NE, E, SE, S, SW, W, NW = range(8)


def tiles(*rows):
    return TileMap(len(rows[0]), len(rows), bytearray(c == "#" for row in rows for c in row))


def open_world(size=80):
    return World(tiles(*["." * size] * size))


def player(id=1, x=0, y=0):
    return make_player(id, x, y)


def update(world, p):
    """What the client is told, without the player's own numbers."""
    changes = {k: v for k, v in (world.take_update(p) or {}).items() if k not in ("v", "c", "i", "w")}
    return changes or None


def run(world, ticks, start=0.0):
    for i in range(ticks):
        world.tick(start + i * TICK_SECONDS)


def test_walls_edges_and_corners():
    grid = tiles("..#", "...", "#..")
    assert try_step(grid, 0, 0, E) == (1, 0)
    assert try_step(grid, 1, 0, E) is None
    assert try_step(grid, 0, 0, N) is None
    assert try_step(grid, 0, 0, SE) == (1, 1)
    assert try_step(grid, 1, 0, SE) is None  # wall to the east
    assert try_step(grid, 0, 1, SE) is None  # wall to the south


def test_walking_speed_is_exact_over_time():
    for direction in (E, SE):
        world, p = open_world(200), player()
        world.add(p)
        for i in range(400):  # 20 seconds
            if len(p.moves) < 2:
                world.queue_move(p, i, direction)
            world.tick(i * TICK_SECONDS)
        assert p.x == pytest.approx(20_000 / step_duration_ms(direction), abs=1)


def test_speed_hack_gains_nothing():
    world, p = open_world(), player()
    world.add(p)
    seq = 0
    for i in range(100):  # 5 seconds at 10 moves per tick
        for _ in range(10):
            seq += 1
            world.queue_move(p, seq, E)
        assert len(p.moves) <= MAX_QUEUED_MOVES
        world.tick(i * TICK_SECONDS)
    assert p.x <= 26


def test_standing_still_does_not_bank_steps():
    world, p = open_world(), player()
    world.add(p)
    world.tick(0)
    for seq in range(3):
        world.queue_move(p, seq, E)
    world.tick(100.0)
    world.tick(100.05)
    assert p.x == 1


def test_blocked_move_is_answered_with_the_real_position():
    world, p = World(tiles(".#")), player()
    world.add(p)
    world.queue_move(p, 7, E)
    world.tick(0)
    assert update(world, p) == {"a": (7, 0, 0)}


def test_overflow_drops_the_backlog():
    world, p = open_world(), player()
    world.add(p)
    for seq in range(1, MAX_QUEUED_MOVES + 2):
        world.queue_move(p, seq, E)
    assert not p.moves
    assert update(world, p) == {"a": (MAX_QUEUED_MOVES + 1, 0, 0)}
    run(world, 20)
    assert p.x == 0


def test_players_appear_move_and_vanish():
    world, a, b = open_world(), player(1, 0, 0), player(2, VIEW_X + 1, 0)
    world.add(a)
    world.add(b)
    assert update(world, a) is None  # out of view: not even hinted at
    world.queue_move(b, 1, W)
    world.tick(0)
    assert [e["id"] for e in update(world, a)["s"]] == [2]
    assert [e["id"] for e in update(world, b)["s"]] == [1]
    world.queue_move(b, 2, W)
    world.tick(1)
    assert update(world, a) == {"m": [(2, VIEW_X - 1, 0, W, 200)]}
    world.remove(b)
    assert update(world, a) == {"g": [2]}


def test_visibility_matches_brute_force():
    """Random walks: what each client was told must equal what it should see."""
    rng = random.Random(1)
    world = open_world(70)
    players = [player(i, rng.randrange(70), rng.randrange(70)) for i in range(40)]
    told = {p.id: {} for p in players}
    for p in players:
        world.add(p)
    for i in range(1500):
        for p in players:
            if rng.random() < 0.3 and len(p.moves) < 2:
                world.queue_move(p, i, rng.randrange(8))
        world.tick(i * TICK_SECONDS)
        for p in players:
            changes = update(world, p) or {}
            view = told[p.id]
            for gone in changes.get("g", ()):
                del view[gone]
            for entity in changes.get("s", ()):
                view[entity["id"]] = entity["x"], entity["y"]
            for id, x, y, *_ in changes.get("m", ()):
                assert id in view
                view[id] = x, y
        if i % 50 == 0:
            for p in players:
                assert told[p.id] == {o.id: (o.x, o.y) for o in players if o is not p and p.sees(o)}
