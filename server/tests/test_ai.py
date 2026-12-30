import random

from game import protocol as p
from game.movement import distance
from tests.helpers import ARCHER, ability, add_monster, make_player, make_world, run


def gap(a, b):
    return distance(a.x, a.y, b.x, b.y)


def test_chases_and_bites():
    world, me = make_world(), make_player(x=10, y=10)
    world.add(me)
    wolf = add_monster(world, 15, 10)
    run(world, 4)
    assert gap(wolf, me) == 1 and me.hp < me.max_hp


def test_ignores_players_out_of_range_or_behind_walls():
    world, me = make_world(), make_player(x=10, y=10)
    world.add(me)
    add_monster(world, 18, 10)
    run(world, 3)
    assert me.hp == me.max_hp
    world, me = make_world(".#.", ".#.", ".#."), make_player(x=0, y=1)
    world.add(me)
    assert add_monster(world, 2, 1).target is None


def test_patrols_near_home_only_while_watched():
    world, me = make_world(), make_player(x=20, y=20)
    rat = add_monster(world, 30, 20, radius=3, aggro_range=2)
    run(world, 20)
    assert (rat.x, rat.y) == (30, 20)  # asleep
    world.add(me)
    seen = set()
    run(world, 60, each=lambda: seen.add((rat.x, rat.y)))
    assert len(seen) > 3 and all(distance(x, y, 30, 20) <= 3 for x, y in seen)


def test_finds_the_way_around_a_wall():
    rows = ["." * 20 for _ in range(12)]
    for y in range(1, 11):  # a pocket open to the west: walking straight at the player gets stuck inside
        rows[y] = rows[y][:10] + "#" + rows[y][11:]
    rows[1] = "....." + "#" * 6 + "." * 9
    rows[10] = "....." + "#" * 6 + "." * 9
    world, me = make_world(*rows), make_player(x=13, y=5)
    world.add(me)
    wolf = add_monster(world, 8, 5)
    wolf.threat[me.id] = 1  # already angry, so sight does not matter
    run(world, 15)
    assert gap(wolf, me) == 1


def test_gives_up_when_led_too_far_and_heals_untouchable():
    world, me = make_world(), make_player(x=12, y=10)
    world.add(me)
    wolf = add_monster(world, 10, 10, leash_range=5, hp=500)
    world.set_target(me, wolf.id)
    run(world, 1)
    assert wolf.hp < 500
    seq = iter(range(10_000))

    def flee():
        if me.x < 40 and not me.moves:
            world.queue_move(me, next(seq), 2)

    returned = []
    run(world, 12, each=lambda: (flee(), returned.append(wolf.returning)))
    assert any(returned)
    assert (wolf.x, wolf.y) == wolf.home and wolf.hp == 500 and not wolf.threat


def test_cannot_be_farmed_from_across_the_water():
    world, me = make_world("...~...", "...~...", "...~..."), make_player(x=5, y=1, vocation=ARCHER)
    world.add(me)
    wolf = add_monster(world, 1, 1, hp=5000)
    world.set_target(me, wolf.id)
    evading = []
    run(world, 12, each=lambda: evading.append(wolf.returning))
    assert any(evading)


def test_ranged_monster_keeps_its_distance():
    sling = ability(kind="RANGED", range=6)
    world, me = make_world(), make_player(x=20, y=20)
    world.add(me)
    slinger = add_monster(world, 22, 20, preferred_range=5, abilities=(sling,))
    run(world, 6)
    assert 4 <= gap(slinger, me) <= 6 and me.hp < me.max_hp


def test_flees_when_nearly_dead():
    world, me = make_world(), make_player(x=20, y=20)
    world.add(me)
    slinger = add_monster(world, 21, 20, flee_below=0.2, hp=100, preferred_range=4, abilities=(ability(kind="RANGED", range=6),))
    run(world, 0.2)
    slinger.hp = 10
    run(world, 3)
    assert gap(slinger, me) > 4


def test_who_fights_close_never_backs_off():
    world, me = make_world(), make_player(x=20, y=20)
    world.add(me)
    wolf = add_monster(world, 24, 23, flee_below=0.5, hp=100)
    wolf.hp = 5
    run(world, 4)
    assert gap(wolf, me) == 1 and me.hp < me.max_hp


def steps(world, monster, seconds, each=lambda: None):
    """Every step it takes, as how far it goes on both axes."""
    found, last = [], [(monster.x, monster.y)]

    def look():
        each()
        if (monster.x, monster.y) != last[0]:
            found.append((monster.x - last[0][0], monster.y - last[0][1]))
            last[0] = monster.x, monster.y

    run(world, seconds, each=look)
    return found


def test_walks_straight_and_by_the_shortest_way():
    for dx, dy in ((5, 5), (5, 3), (-4, 5), (2, -5), (-5, -1), (0, 5)):
        world, me = make_world(), make_player(x=20, y=20)
        world.add(me)
        wolf = add_monster(world, 20 + dx, 20 + dy)
        taken = steps(world, wolf, 5)
        assert all(0 in step for step in taken), (dx, dy)
        assert len(taken) == max(0, abs(dx) - 1) + max(0, abs(dy) - 1) and gap(wolf, me) == 1
        assert sum(a != b for a, b in zip(taken, taken[1:])) <= 1  # it turns once, and does not zigzag


def test_steps_diagonally_only_past_something_in_the_way():
    world, me = make_world("." * 20, "." * 20, "." * 20), make_player(x=4, y=1)
    world.add(me)
    for y in (0, 1):
        add_monster(world, 9, y, step_ms=60_000, aggro_range=0)
    wolf = add_monster(world, 10, 1, step_ms=300)
    taken = steps(world, wolf, 6)
    assert gap(wolf, me) == 1
    assert sum(0 not in step for step in taken) <= 1  # past the two, and straight from there


def test_strolls_straight():
    world, me = make_world(), make_player(x=20, y=20)
    world.add(me)
    rat = add_monster(world, 28, 20, radius=3, aggro_range=1)
    taken = steps(world, rat, 60)
    assert len(taken) > 5 and all(0 in step for step in taken)


def test_switches_target():
    rules = {"NEAREST": 1, "HIGHEST_THREAT": 2, "LOWEST_HP": 3}
    for rule, expected in rules.items():
        world = make_world()
        players = [make_player(1, 21, 20), make_player(2, 23, 20), make_player(3, 20, 23, hp=20)]
        for player in players:
            world.add(player)
        wolf = add_monster(world, 20, 20, retarget_rule=rule, abilities=(), step_ms=60_000)
        wolf.threat = {1: 5, 2: 50}
        run(world, 0.2)
        assert wolf.target.id == expected, rule


def test_heals_itself_when_hurt():
    world, me = make_world(), make_player(x=20, y=20)
    world.add(me)
    shaman = add_monster(world, 23, 20, abilities=(ability(kind="HEAL", power=(30, 30)),), step_ms=60_000)
    shaman.hp = 40
    run(world, 0.2)
    assert shaman.hp == 70


def test_crowd_never_shares_a_tile_and_survives_chaos():
    """Many monsters and players at random for a while: the bookkeeping must stay exact."""
    rng = random.Random(3)
    world = make_world(safe=[(0, 0, 6, 6)])
    slam = ability(2, kind="AOE", range=5, radius=2, telegraph=0.6, cooldown=3.0, power=(20, 60))
    for i in range(40):
        add_monster(world, 20 + i % 8 * 2, 20 + i // 8 * 2, radius=3, hp=12, respawn=1.0, flee_below=0.2,
                    preferred_range=1 + i % 2 * 4, abilities=(ability(), slam))  # fmt: skip
    players = [make_player(i + 1, 25 + i, 15, ARCHER, town=(2, 2)) for i in range(8)]
    for player in players:
        world.add(player)
    views = {player.id: {} for player in players}
    kills = 0
    for tick in range(2400):
        for player in players:
            if rng.random() < 0.3 and len(player.moves) < 2:
                # wander back towards the monsters after dying
                direction = 3 if player.x < 18 else rng.randrange(8)
                world.queue_move(player, tick, direction)
            if player.target is None and player.known:
                world.set_target(player, rng.choice([c.id for c in player.known]))
        world.tick(tick * 0.05)
        for player in players:
            changes, view = world.take_update(player) or {}, views[player.id]
            kills += sum(event[0] == p.E_XP for event in changes.get("e", ()))
            for gone in changes.get("g", ()):
                del view[gone]
            for entity in changes.get("s", ()):
                view[entity["id"]] = entity["x"], entity["y"]
            for id, x, y, *_ in changes.get("m", ()):
                assert id in view
                view[id] = x, y
            assert all(id in view for id, _ in changes.get("h", ()))
        if tick % 20 == 0:
            assert world.monster_at == {(m.x, m.y): m for m in world.monsters.values()}
            assert len(world.monster_at) == len(world.monsters)
            assert not any(world.is_safe(m.x, m.y) for m in world.monsters.values())
            assert all(0 < c.hp <= c.max_hp for c in (*players, *world.monsters.values()))
            for player in players:
                assert views[player.id] == {c.id: (c.x, c.y) for c in player.known}
                assert all(player in c.known for c in player.known)
    assert kills > 0
