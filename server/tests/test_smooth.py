"""What keeps a tick short must not change what happens in the game."""

import random
from types import SimpleNamespace

from game import ai, cpu
from game.movement import find_path, try_step
from game.tilemap import SPAN, Plane, TileMap

from tests.helpers import add_monster, make_player, make_world, run


def maze(seed: int, side: int = 30) -> TileMap:
    rng = random.Random(seed)
    return TileMap(side, side, bytearray(rng.random() < 0.3 for _ in range(side * side)))


def test_the_known_steps_are_the_possible_ones():
    for tiles in (maze(1), maze(2, 16)):
        for _ in range(2):  # the second time from memory
            for x in range(tiles.width):
                for y in range(tiles.height):
                    ways = {way: (x + dx, y + dy) for way, dx, dy in tiles.steps(x, y)}
                    assert ways == {way: there for way in range(8) if (there := try_step(tiles, x, y, way))}


def test_ways_are_the_same_on_every_map_and_copy():
    tiles = maze(3)
    plane = Plane({0: maze(4), 2: tiles})
    free = [(x, y) for x in range(30) for y in range(30) if tiles.walkable(x, y)]
    rng, found = random.Random(5), 0
    for _ in range(60):
        start, goal = rng.sample(free, 2)
        way = find_path(tiles, start, goal, 0, lambda x, y: 0)
        there = lambda at: (at[0] + 2 * SPAN, at[1] + SPAN)  # noqa: E731
        assert find_path(plane, there(start), there(goal), 0, lambda x, y: 0) == way
        x, y = start
        for direction in way or ():
            x, y = try_step(tiles, x, y, direction)
        assert way is None or (x, y) == goal
        long = [step for step in cpu.search(SimpleNamespace(tiles=plane), there(start), there(goal), 0, set()) if step is not None]
        assert bool(long[0]) == bool(way)
        found += way is not None
    assert found > 20


def test_nobody_finds_a_way_from_outside_the_map():
    plane = Plane({0: maze(4)})
    assert find_path(plane, (5 * SPAN, 3), (3, 3), 0, lambda x, y: 0) is None
    assert list(cpu.search(SimpleNamespace(tiles=plane), (5 * SPAN, 3), (3, 3), 0, set())) == [[]]


def test_monsters_sleep_until_somebody_comes():
    world = make_world()
    monster = add_monster(world, 50, 50, aggro_range=8)
    run(world, 2)
    assert monster.id not in world.awake
    player = make_player(x=5, y=5)
    world.add(player)
    run(world, 2)
    assert monster.id not in world.awake  # far away from it
    world.teleport(player, 46, 50)
    run(world, 1.2)
    assert monster.target is player


def test_a_sleeping_monster_defends_itself_at_once():
    world = make_world()
    monster, player = add_monster(world, 50, 50, aggro_range=0), make_player(x=44, y=50)
    run(world, 2)
    world.add(player)
    ai.provoke(world, monster, player, 5)
    assert monster.id in world.awake
    run(world, 0.1)
    assert monster.target is player and monster.x < 50


def test_they_fall_asleep_again_and_nobody_who_is_gone_wakes_up():
    world = make_world()
    monster, other = add_monster(world, 50, 50), add_monster(world, 10, 10)
    player = make_player(x=46, y=50)
    world.add(player)
    run(world, 2)
    world.remove(player)
    world.remove(other)
    run(world, 30)
    assert (monster.x, monster.y) == monster.home and monster.hp == monster.max_hp
    assert not world.awake or set(world.awake) == {monster.id}
    assert len(world._asleep) <= 2
