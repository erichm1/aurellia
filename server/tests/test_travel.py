"""Ways between maps, chests, dungeons with a copy for each group, and groups themselves."""

import time

import pytest

from game import combat, party
from game import protocol as p
from game.content import ChestDef, LinkDef, SpawnDef
from game.tilemap import SPAN, Plane, TileMap, off_plane, on_plane
from tests.helpers import DUNGEON, GEM, SHIELD, SWORD, add_monster, events, kind, make_plane, make_player, run

KEY = GEM
IN = LinkDef("STAIRS", (10, 10), (SPAN + 20, 20))
OUT = LinkDef("STAIRS", (SPAN + 20, 22), (10, 12))


def walk(world, player, *directions):
    for direction in directions:
        world.queue_move(player, 1, direction)
        run(world, 0.6)


def enter(world, player, x=10, y=11):
    """Steps onto the stairs at 10, 10 from below."""
    world.teleport(player, x, y)
    walk(world, player, 0)


def join(world, *players):
    for player in players:
        world.add(player)
    return players


# -------------------------------------------------------------------- plane


def test_places_on_the_plane():
    assert off_plane(*on_plane(3, 7, 9, 2)) == (3, 7, 9, 2)
    plane = Plane({0: TileMap(20, 20, bytearray(400), depots=[(1, 1)]), 2: TileMap(30, 30, bytearray(900), depots=[(4, 4)])})
    assert plane.walkable(19, 19) and not plane.walkable(20, 5) and not plane.walkable(SPAN + 1, 1) and not plane.walkable(-1, 5)
    assert plane.walkable(2 * SPAN + 29, 5) and plane.walkable(2 * SPAN + 29, 3 * SPAN + 5) and not plane.inside(5, -1)
    assert plane.depots == {(1, 1), (2 * SPAN + 4, 4)}
    assert plane.in_sight(1, 1, 5, 5) and not plane.in_sight(1, 1, 2 * SPAN + 1, 1) and not plane.in_sight(1, 1, 1, SPAN + 1)


# --------------------------------------------------------------------- ways


def test_stairs_lead_to_another_map_and_back():
    world = make_plane(None, None, links=[IN, OUT])
    me, friend = join(world, make_player(1, 10, 11), make_player(2, 11, 11))
    world.take_update(me)
    walk(world, me, 0)
    assert (me.x, me.y) == (SPAN + 20, 20) and friend not in me.known and me not in friend.known
    assert world.where(me.x, me.y) == ["Map 1", 20, 20]
    update = world.take_update(me)
    assert update["a"][1:] == (SPAN + 20, 20) and 2 in update["g"]
    walk(world, me, 4, 4)
    assert (me.x, me.y) == (10, 12) and friend in me.known


def test_moves_that_were_waiting_do_not_go_on_behind_the_stairs():
    world = make_plane(None, None, links=[IN, OUT])
    [me] = join(world, make_player(1, 10, 11))
    for seq in (1, 2, 3):
        world.queue_move(me, seq, 0)
    run(world, 2)
    assert (me.x, me.y) == (SPAN + 20, 20)


def test_a_way_can_need_a_level_an_item_or_a_quest():
    world = make_plane(None, None, links=[LinkDef("STAIRS", (10, 10), (SPAN + 20, 20), item=KEY, consumes=True, level=5)])
    [me] = join(world, make_player(1, 10, 11, bag=[(KEY, 2)]))
    walk(world, me, 0)
    assert (me.x, me.y) == (10, 10) and "level 5" in events(me, p.E_HINT)[0][0]
    me.level = 5
    enter(world, me)
    assert me.x == SPAN + 20 and sum(i.quantity for i in me.places[0].values()) == 1
    log = world.journal.take(0).item_log
    assert [(row[1], row[4]) for row in log] == [("KEY", -1)]
    world.travel.links[10, 10] = LinkDef("STAIRS", (10, 10), (SPAN + 20, 20), quest="nope")
    enter(world, me)
    assert (me.x, me.y) == (10, 10)
    world.travel.links[10, 10] = LinkDef("STAIRS", (10, 10), (SPAN + 20, 20), item=SWORD)
    enter(world, me)
    assert "a Sword" in events(me, p.E_HINT)[-1][0]  # the one in the hand does not count


def test_ladders_and_ropes_wait_until_they_are_used():
    world = make_plane(None, None, links=[LinkDef("ROPE", (10, 10), (SPAN + 20, 20), item=KEY)])
    [me] = join(world, make_player(1, 10, 11, bag=[(KEY, 1)]))
    walk(world, me, 0)
    assert (me.x, me.y) == (10, 10)
    world.teleport(me, 10, 13)
    assert world.travel.use(me, 10, 10) == "Step closer first."
    world.teleport(me, 11, 11)
    assert world.travel.use(me, 12, 12) == "Nothing happens."
    assert world.travel.use(me, 10, 10) is None and me.x == SPAN + 20
    assert me.places[0][0].quantity == 1  # ropes are not used up


def test_arriving_next_to_a_monster_rather_than_on_it():
    world = make_plane(None, None, links=[IN])
    [me] = join(world, make_player(1, 10, 11))
    beast = add_monster(world, SPAN + 20, 20, aggro_range=0)
    enter(world, me)
    assert (me.x, me.y) != (beast.x, beast.y) and me.x // SPAN == 1


# ------------------------------------------------------------------- chests


def test_a_chest_pays_once_for_each_player():
    chest = ChestDef(7, "stash", (12, 12), 50, ((GEM, 3),), level=2)
    world = make_plane(None, chests=[chest])
    me, other = join(world, make_player(1, 11, 11), make_player(2, 13, 13))
    assert "level 2" in world.travel.use(me, 12, 12)
    me.level = other.level = 2
    assert world.travel.use(me, 12, 12) is None and world.travel.use(me, 12, 12) == "It is empty."
    assert me.gold == 50 and me.places[0][0].quantity == 3
    assert world.travel.use(other, 12, 12) is None
    batch = world.journal.take(0)
    assert [row[:2] for row in batch.chests] == [(1, 7), (2, 7)] and len(batch.item_log) == len(batch.gold_log) == 2


def test_a_chest_that_fills_up_again_and_one_that_does_not_fit(monkeypatch):
    chest = ChestDef(7, "stash", (12, 12), 50, ((SHIELD, 1),), hours=2)
    world = make_plane(None, chests=[chest])
    [me] = join(world, make_player(1, 11, 11, bag=[(SWORD, 1)] * 8))
    assert "room" in world.travel.use(me, 12, 12)
    assert me.gold == 0 and not me.chests and not world.journal.pending
    del me.places[0][0]
    assert world.travel.use(me, 12, 12) is None
    del me.places[0][0]
    assert "2 hours" in world.travel.use(me, 12, 12)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 7201)
    assert world.travel.use(me, 12, 12) is None and me.gold == 100


# ----------------------------------------------------------------- dungeons


def crypt(rules=DUNGEON, **extra):
    boss = kind(key="king", name="King", boss=True, hp=10)
    guard = kind(key="guard", hp=10)
    spawns = [SpawnDef(boss, SPAN + 5, 5, 0, 1, 60), SpawnDef(guard, SPAN + 30, 30, 2, 3, 60)]
    return make_plane(None, rules, links=[IN, OUT], spawns=spawns, monsters={"king": boss, "guard": guard}, **extra)


def test_every_group_gets_its_own_copy():
    world = crypt()
    a, b, c = join(world, *(make_player(i, 9 + i, 11) for i in (1, 2, 3)))
    run(world, 1)
    assert not world.monsters  # nobody has gone in yet
    party.ask(world, a, b.id)
    party.ask(world, b, a.id)
    for player in (a, b, c):
        enter(world, player)
    assert off_plane(a.x, a.y)[3] == off_plane(b.x, b.y)[3] != off_plane(c.x, c.y)[3]
    assert b in a.known and c not in a.known and len(world.travel.copies) == 2 and len(world.monsters) == 8
    walk(world, a, 4, 4)
    assert (a.x, a.y) == (10, 12)  # the way out leads to the only outside there is


def test_a_full_dungeon_and_one_for_higher_levels():
    world = crypt()
    three = join(world, *(make_player(i, 9 + i, 11) for i in (1, 2, 3)))
    for other in three[1:]:
        party.ask(world, three[0], other.id)
        party.ask(world, other, three[0].id)
    for player in three:
        enter(world, player)
    assert [player.x // SPAN for player in three] == [1, 1, 0] and "At most 2" in events(three[2], p.E_HINT)[-1][0]
    world = crypt(type(DUNGEON)(10, 5, 30, 60))
    [me] = join(world, make_player(1, 10, 11))
    enter(world, me)
    assert me.x == 10 and "level 10" in events(me, p.E_HINT)[-1][0]


def test_beating_the_boss_closes_the_dungeon_for_a_while():
    world = crypt()
    me, other = join(world, make_player(1, 10, 11), make_player(2, 14, 14))
    enter(world, me)
    notices = len(world.notices)
    king = next(m for m in world.monsters.values() if m.boss)
    combat.hurt_monster(world, king, 1000, "PHYSICAL", me)
    assert len(world.notices) == notices  # only those inside hear of it
    assert any("cleared" in text for [text] in events(me, p.E_NOTE)) and not other.lockouts
    assert me.lockouts[2] == pytest.approx(time.time() + 3600, abs=5)
    assert [row[:2] for row in world.journal.take(0).lockouts] == [(1, 2)]
    walk(world, me, 4, 4)
    enter(world, me)
    assert me.x // SPAN == 1  # the copy is still open to those who were in it
    walk(world, me, 4, 4)
    run(world, 301)
    assert not world.travel.copies and not world.monsters
    enter(world, me)
    assert me.x == 10 and "again in 60 minutes" in events(me, p.E_HINT)[-1][0]


def test_coming_back_after_death_costs_no_second_key():
    world = crypt()
    world.travel.links[10, 10] = LinkDef("STAIRS", (10, 10), (SPAN + 20, 20), item=KEY, consumes=True)
    [me] = join(world, make_player(1, 10, 11, bag=[(KEY, 1)], town=(5, 5)))
    enter(world, me)
    combat.hurt_player(world, me, 10**6, "FIRE", next(iter(world.monsters.values())))
    assert (me.x, me.y) == (5, 5) and not me.places[0]
    enter(world, me)
    assert me.x // SPAN == 1 and len(world.travel.copies) == 1


def test_time_runs_out():
    world = crypt(type(DUNGEON)(1, 5, 2, 0))
    [me] = join(world, make_player(1, 10, 11))
    enter(world, me)
    world.ground.leave_loot(next(m for m in world.monsters.values() if m.boss), [(me, None, 9)])
    run(world, 121)
    assert (me.x, me.y) == (10, 10) and not world.monsters and not world.travel.copies and not world.ground.piles
    said = [text for [text] in events(me, p.E_NOTE)]
    assert any("closes in 1 minute" in text for text in said) and said[-1] == "Map 1 has closed."


def test_logging_out_inside():
    world = crypt()
    [me] = join(world, make_player(1, 10, 11))
    enter(world, me)
    copy, spot = world.travel.copies[0], (me.x, me.y)
    world.remove(me)
    back = make_player(1, spot[0], spot[1] % SPAN)  # as it is stored
    world.add(back)
    assert (back.x, back.y) == spot and copy.holds(back.x, back.y)
    world.remove(back)
    run(world, 301)
    late = make_player(1, spot[0], spot[1] % SPAN)
    world.add(late)
    assert (late.x, late.y) == (10, 10)


def test_editing_while_a_dungeon_is_open():
    world = crypt()
    [me] = join(world, make_player(1, 10, 11))
    enter(world, me)
    before = set(world.monsters)
    world.reload(world.tiles, world.content)
    assert set(world.monsters) == before and me.x // SPAN == 1
    world.reload(world.tiles, make_plane(None, None).content)  # no longer a dungeon
    assert me.x // SPAN == 0 and not world.monsters


# ------------------------------------------------------------------- groups


def test_groups():
    world = make_plane(None)
    a, b, c, far = join(world, *(make_player(i, 9 + i, 11) for i in (1, 2, 3)), make_player(4, 39, 39))
    assert party.ask(world, a, a.id) and party.ask(world, a, 99) and "far" in party.ask(world, a, far.id)
    assert party.ask(world, a, b.id) is None and events(b, p.E_INVITED) == [(1, "P1")]
    assert "already asked" in party.ask(world, a, b.id)
    assert party.ask(world, b, a.id) is None and a.party is b.party
    assert "already in your group" in party.ask(world, a, b.id)
    assert "another group" in party.ask(world, c, a.id)
    assert [member[1] for member in world.take_update(b)["p"]["members"]] == ["P1", "P2"]
    a.hp -= 10
    run(world, 1.1)
    assert world.take_update(b)["p"]["members"][0][3] < 1000
    party.leave(a)
    assert a.party is b.party is None and world.take_update(b)["p"] is None


def test_an_invitation_runs_out():
    world = make_plane(None)
    a, b = join(world, make_player(1, 10, 10), make_player(2, 11, 10))
    party.ask(world, a, b.id)
    run(world, 31)
    party.ask(world, b, a.id)  # a new invitation, not an answer
    assert a.party is None and events(a, p.E_INVITED) == [(2, "P2")]


def test_leaving_the_game_leaves_the_group():
    world = make_plane(None)
    three = join(world, *(make_player(i, 9 + i, 11) for i in (1, 2, 3)))
    for other in three[1:]:
        party.ask(world, three[0], other.id)
        party.ask(world, other, three[0].id)
    world.remove(three[0])
    assert three[1].party is three[2].party and [m.id for m in three[1].party.members] == [2, 3]
