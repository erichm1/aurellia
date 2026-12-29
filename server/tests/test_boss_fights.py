"""What a boss fight earns, and what makes one hard: contribution, ranks, helpers that protect, enrage, new attack shapes, burning ground."""

import time
from collections import Counter

import pytest

from game import ai, bosses, combat
from game import protocol as p
from game.content import BossRules, LootDef, PhaseDef, RankDef, SpawnDef
from tests.helpers import GEM, SWORD, ability, add_monster, events, kind, make_player, make_world, run

HELPER = kind(key="helper", name="Helper", xp=1000, hp=30)
RANKS = (RankDef("Fighter", 0.03, 1.0, 1.0, 0), RankDef("Veteran", 0.2, 2.0, 1.5, 1), RankDef("Champion", 0.5, 3.0, 2.0, 2))
STILL = {"step_ms": 60_000, "abilities": (ability(kind="HEAL", power=(0, 0), chance=0.0),)}


def fight(*players, **extra):
    world = make_world(monsters=[HELPER])
    world.content.bosses = BossRules(1.0, 0.5, RANKS)
    for player in players:
        world.add(player)
    boss = add_monster(world, 20, 20, **{"boss": True, "hp": 1000, "name": "Ogre"} | STILL | extra)
    return world, boss


def merit(world, boss, player, **values):
    row = bosses._merit(world, boss, player)
    for key, value in values.items():
        setattr(row, key, value)


def finish(world, boss, player):
    boss.hp = 1
    combat.hurt_monster(world, boss, 50, "FIRE", player)
    assert boss.id not in world.monsters


# ------------------------------------------------------------ contribution


def test_healing_and_ordinary_blows_count():
    tank, healer, hitter = make_player(1, 21, 20), make_player(2, 19, 20), make_player(3, 20, 21)
    world, boss = fight(tank, healer, hitter)
    tank.max_hp = tank.hp = 1000
    combat.hurt_player(world, tank, 300, "FIRE", boss)
    combat.hurt_player(world, tank, 300, "FIRE", boss, marked=True)  # could have stepped aside
    lost = 1000 - tank.hp
    assert boss.merits[1].wounds == lost and 0 < boss.merits[1].taken < lost
    combat.heal(world, tank, 100, healer)
    combat.heal(world, tank, 5000, healer)
    assert boss.merits[2].healing == lost and tank.hp == 1000  # only what the boss had done
    combat.heal(world, tank, 50, healer)
    tank.hp -= 100  # something else hurt them
    combat.heal(world, tank, 50, healer)
    assert boss.merits[2].healing == lost
    combat.hurt_monster(world, boss, 100, "FIRE", hitter)
    done = 1000 - boss.hp
    taken = boss.merits[1].taken
    total = done + lost + taken * 0.5
    assert {i: round(share, 6) for i, _, share in bosses.shares(world, boss)} == {
        1: round(taken * 0.5 / total, 6), 2: round(lost / total, 6), 3: round(done / total, 6),
    }  # fmt: skip


def test_healing_yourself_is_no_merit_but_uses_up_the_wounds():
    tank, healer = make_player(1, 21, 20), make_player(2, 19, 20)
    world, boss = fight(tank, healer)
    tank.max_hp = tank.hp = 1000
    combat.hurt_player(world, tank, 300, "FIRE", boss)
    combat.heal(world, tank, 5000, tank)
    assert boss.merits[1].healing == 0 and boss.merits[1].wounds == 0
    tank.hp = 500
    combat.heal(world, tank, 100, healer)
    assert 2 not in boss.merits


def test_a_healing_spell_counts():
    from tests.helpers import spell

    tank, healer = make_player(1, 21, 20), make_player(2, 19, 20)
    world, boss = fight(tank, healer)
    combat.hurt_player(world, tank, 30, "FIRE", boss)
    mend = spell(effect="HEAL", target="FRIEND", scaling="FLAT", power=10.0, range=5)
    world.content.spells[mend.id] = mend
    world.set_target(healer, tank.id)
    assert world.cast(healer, mend.id, (tank.x, tank.y)) is None
    assert boss.merits[2].healing > 0


def test_ranks_shrink_when_there_are_many():
    world, _ = fight()
    rank = lambda share, fighters: bosses.rank_of(world, share, fighters)  # noqa: E731
    assert [rank(share, 1) for share in (0.01, 0.03, 0.19, 0.2, 0.5, 1.0)] == [-1, 0, 0, 1, 2, 2]
    assert rank(0.03, 10) == 0 and rank(0.029, 10) == -1
    assert rank(0.016, 20) == 0 and rank(0.1, 20) == 1  # half as much is enough among twice as many


def test_a_rank_brings_more_and_what_others_cannot_get():
    a, b, c, idle = (make_player(n, 20 + n, 21) for n in range(1, 5))
    loot = (LootDef(GEM, 1.0, (1, 1)), LootDef(SWORD, 1.0, (1, 1), rank=2))
    world, boss = fight(a, b, c, idle, gold=(100, 100), loot=loot, xp=1000)
    merit(world, boss, a, damage=6000)
    merit(world, boss, b, healing=3000)
    merit(world, boss, c, damage=1000)
    merit(world, boss, idle, damage=10)
    finish(world, boss, a)
    got = {q.id: Counter({"gold": q.gold}) + Counter({i.kind.key: 0 for i in q.carried()}) for q in (a, b, c, idle)}
    for q in (a, b, c, idle):
        for item in q.carried():
            got[q.id][item.kind.key] += item.quantity
    got = {i: dict(found) for i, found in got.items()}
    assert got[1]["gold"] == 200 and got[1]["gem"] == 3 and "sword" in got[1]
    assert got[2] == {"gold": 150, "gem": 2} and got[3] == {"gold": 100, "gem": 1} and got[4] == {}
    assert a.xp > b.xp > c.xp > 0  # healers learn as well
    news = {q.id: events(q, p.E_RESULT)[0][0] for q in (a, b, c, idle)}
    assert [news[i]["rank"] for i in news] == ["Champion", "Veteran", "Fighter", ""]
    assert [news[i]["place"] for i in news] == [1, 2, 3, 4] and news[1]["fighters"] == 4
    assert "2 platinum" in news[1]["loot"] and news[4]["loot"] == []
    assert [row[1] for row in news[4]["rows"]] == ["P1", "P2", "P3", "P4"]
    assert world.notices[-1] == "Ogre was slain by P1, P2, P3 and 1 more."


def test_your_own_row_is_always_there():
    people = [make_player(n, 10 + n, 19) for n in range(1, 15)]
    world, boss = fight(*people)
    for n, player in enumerate(people):
        merit(world, boss, player, damage=1000 - n)
    finish(world, boss, people[0])
    last = events(people[-1], p.E_RESULT)[0][0]
    assert len(last["rows"]) == 11 and last["rows"][-1][:2] == (14, "P14") and last["place"] == 14
    assert len(events(people[0], p.E_RESULT)[0][0]["rows"]) == 10


def test_dying_takes_nothing_away_but_leaving_does():
    a, b, gone = make_player(1, 21, 20), make_player(2, 19, 20), make_player(3, 20, 21)
    world, boss = fight(a, b, gone, gold=(100, 100))
    for player in (a, b, gone):
        combat.hurt_monster(world, boss, 100, "FIRE", player)
    combat.hurt_player(world, a, 10**6, "FIRE", boss)
    assert events(a, p.E_DIED) and 1 not in boss.threat
    world.remove(gone)
    run(world, 0.2)
    finish(world, boss, b)
    assert (a.gold, b.gold, gone.gold) == (200, 150, 0) and len(events(a, p.E_RESULT)) == 1
    [kill] = world.journal.take(0.0).kills
    assert {row[0] for row in kill["fighters"]} == {1, 2, 3}


def test_giving_up_forgets_who_did_what():
    me = make_player(1, 21, 20)
    world, boss = fight(me, enrage=60.0)
    run(world, 0.1)
    combat.hurt_monster(world, boss, 100, "FIRE", me)
    assert boss.merits and boss.fighting_since is not None
    world.remove(me)
    run(world, 5)
    assert not boss.merits and boss.fighting_since is None and boss.hp == boss.max_hp


# ---------------------------------------------------------------- mechanics


def test_nothing_hurts_a_boss_that_its_helpers_protect():
    me = make_player(1, 21, 20)
    world, boss = fight(me, phases=(PhaseDef(0.7, 1.5, 2.0, "", "helper", 2, guard=True),))
    boss.hp = 701
    combat.hurt_monster(world, boss, 50, "FIRE", me)
    health = boss.hp
    assert len(boss.minions) == 2 and bosses.guarded(world, boss)
    assert events(me, p.E_FIGHT)[-1][1:3] == (1, True)
    assert not combat.hurt_monster(world, boss, 50, "FIRE", me) and boss.hp == health
    assert ("Protected" in str(events(me, p.E_TEXT))) and boss.describe()["phases"] == [70]
    damage = boss.merits[1].damage
    for minion in list(boss.minions):
        combat.hurt_monster(world, minion, 9999, "FIRE", me)
    assert boss.merits[1].damage == damage + 60  # helpers count
    assert combat.hurt_monster(world, boss, 50, "FIRE", me) and boss.hp < health


def test_protection_ends_even_if_a_helper_cannot_be_reached():
    me = make_player(1, 21, 20)
    world, boss = fight(me, phases=(PhaseDef(0.7, 1.0, 1.0, "", "helper", 1, guard=True),))
    boss.hp = 700
    ai.check_phase(world, boss)
    assert bosses.guarded(world, boss)
    world.now += bosses.GUARD_SECONDS + 1
    assert not bosses.guarded(world, boss)


def test_a_boss_loses_its_patience():
    me = make_player(1, 21, 20)
    world, boss = fight(me, enrage=5.0, phases=(PhaseDef(0.5, 2.0, 1.5, "", None, 0),))
    run(world, 0.1)
    combat.hurt_monster(world, boss, 50, "FIRE", me)
    run(world, 3)
    left = [event[3] for event in events(me, p.E_FIGHT)]
    assert not boss.enraged and left == sorted(left, reverse=True) and 1 <= left[-1] <= 5
    run(world, 4)
    assert boss.enraged and (boss.power, boss.speed) == (3.0, 1.3) and events(me, p.E_FIGHT)[-1][3] == 0
    boss.hp = 500
    ai.check_phase(world, boss)
    assert (boss.power, boss.speed) == (6.0, 1.5 * 1.3)
    ai.calm(world, boss)
    assert not boss.enraged and boss.power == 1.0


def marks(shape, radius, others=(), seed=1):
    me = make_player(1, 18, 20)
    attack = ability(kind="AOE", power=(1, 1), range=8, shape=shape, radius=radius, telegraph=1.0, key="war_drum")
    world, boss = fight(me, *others, abilities=(attack,))
    world.rng.seed(seed)
    run(world, 0.3)
    assert events(me, p.E_CAST) == [(boss.id, "War drum", 1000)]
    return {tuple(t) for t in events(me, p.E_WARNING)[0][0]}


def test_a_ring_is_safe_in_the_middle():
    ring = marks("RING", 4)
    assert (18, 20) not in ring and (20, 20) not in ring and {(17, 20), (16, 20), (24, 20)} <= ring and (15, 20) not in ring


def test_a_cross_is_a_plus_or_an_x():
    seen = {frozenset(marks("CROSS", 3, seed=seed)) for seed in range(12)}
    plus = {(20 + d * n, 20) for d in (1, -1) for n in (1, 2, 3)} | {(20, 20 + d * n) for d in (1, -1) for n in (1, 2, 3)}
    diagonal = {(20 + a * n, 20 + b * n) for a in (1, -1) for b in (1, -1) for n in (1, 2, 3)}
    assert seen == {frozenset(plus), frozenset(diagonal)}


def test_a_circle_on_everybody():
    tiles = marks("EACH", 0, [make_player(2, 23, 22), make_player(3, 20, 26), make_player(4, 20, 31)])
    assert tiles == {(18, 20), (23, 22), (20, 26)}  # the last one is too far away


def test_ground_goes_on_burning():
    me = make_player(1, 18, 20)
    fire = ability(kind="AOE", power=(40, 40), range=8, shape="CIRCLE", radius=0, telegraph=0.5, linger=3.0, element="FIRE", cooldown=600.0)
    world, boss = fight(me, abilities=(fire,))
    me.max_hp = me.hp = 10_000
    run(world, 0.7)
    [first] = events(me, p.E_HIT)
    run(world, 4)
    hits = [event[2] for event in events(me, p.E_HIT)]
    assert len(hits) == 3 and all(hit < first[2] / 2 for hit in hits[1:])
    assert not world.fields and events(me, p.E_FIELD)[0] == ("FIRE", [(18, 20)], 1000)
    assert boss.merits[1].taken == 0


def test_burning_ground_goes_out_with_whoever_lit_it():
    me = make_player(1, 18, 20)
    fire = ability(kind="AOE", power=(40, 40), range=8, telegraph=0.1, linger=30.0, element="FIRE", cooldown=600.0)
    world, boss = fight(me, abilities=(fire,))
    run(world, 0.5)
    assert world.fields
    finish(world, boss, me)
    run(world, 0.1)
    assert not world.fields


# ------------------------------------------------------------------- timers


def boss_world(content_seed=1, **extra):
    from game.content import Content
    from game.world import World

    ogre = kind(key="ogre", name="Ogre", boss=True, **STILL | extra)
    return World(make_world().tiles, Content(spawns=[SpawnDef(ogre, 10, 10, 0, 1, 600.0)]))


def test_a_restart_does_not_bring_a_boss_back_early():
    world, me = boss_world(), make_player(1, 11, 10)
    run(world, 1)
    world.add(me)
    [boss] = world.monsters.values()
    world.journal.take(0.0)
    finish(world, boss, me)
    timers = dict(world.journal.take(0.0).timers)
    [(key, [due])] = timers.items()
    assert key.endswith("10,10:ogre") and due == pytest.approx(time.time() + 600, abs=2)

    again = boss_world()
    again.resume({key: [time.time() + 30]}, [], 5000.0)
    run(again, 29, start=5000.0)
    assert not again.monsters
    run(again, 3)
    assert len(again.monsters) == 1 and dict(again.journal.take(0.0).timers) == {key: []}

    late = boss_world()
    late.resume({key: [time.time() - 5], "raid:x": [1, True], "boss:gone": [time.time() + 99]}, [], 5000.0)
    run(late, 1, start=5000.0)
    assert len(late.monsters) == 1


def test_staff_can_bring_a_boss_back():
    world, me = boss_world(), make_player(1, 30, 30)
    run(world, 1)
    world.add(me)
    [boss] = world.monsters.values()
    finish(world, boss, me)
    key = bosses.spot_key(world, boss.spawn)
    assert world.bring_back("nonsense") is None and world.bring_back(key) == "Ogre"
    run(world, 0.2)
    assert len(world.monsters) == 1 and world.bring_back(key) is None


def test_the_board():
    world, me = boss_world(), make_player(1, 30, 30)
    run(world, 1)
    world.add(me)
    [row] = bosses.board(world, me)["bosses"]
    assert row[0] == "Ogre" and row[3:7] == (10, 10, 0, 1000)
    finish(world, next(iter(world.monsters.values())), me)
    board = bosses.board(world, me)
    assert board["bosses"][0][5] == pytest.approx(time.time() + 600, abs=2) and board["kills"][0][3] == ["P1"]
