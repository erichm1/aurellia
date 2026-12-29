from game import protocol as p
from game.combat import hurt_monster
from game.content import Content, PhaseDef, SpawnDef
from game.world import World
from tests.helpers import ability, add_monster, events, kind, make_player, make_world, run

HELPER = kind(key="helper", name="Helper", xp=1000, hp=30)
PHASES = (PhaseDef(0.7, 1.5, 2.0, "Enough!", "helper", 3), PhaseDef(0.3, 2.0, 2.0, "", None, 0))


def boss_fight(**extra):
    world, me = make_world(monsters=[HELPER]), make_player(1, 20, 20)
    world.add(me)
    values = {"boss": True, "phases": PHASES, "hp": 1000, "abilities": (ability(power=(1, 1)),)} | extra
    boss = add_monster(world, 22, 20, **values)
    run(world, 0.1)
    return world, me, boss


def test_phases_make_a_boss_stronger_and_call_helpers():
    world, me, boss = boss_fight()
    boss.hp = 701
    hurt_monster(world, boss, 0, "FIRE", me)
    assert (boss.phase, boss.power, boss.speed) == (1, 1.5, 2.0)
    assert len(boss.minions) == 3 and all(m.target is me for m in boss.minions)
    assert events(me, p.E_TEXT) == [(boss.x, boss.y, "Enough!")]
    hurt_monster(world, boss, 0, "FIRE", me)
    assert len(boss.minions) == 3  # each phase starts once


def test_one_huge_hit_starts_every_phase():
    world, me, boss = boss_fight(hp=100)
    boss.hp = 21
    hurt_monster(world, boss, 0, "FIRE", me)
    assert (boss.phase, boss.power) == (2, 2.0)


def test_helpers_leave_with_their_boss_and_are_worth_nothing():
    world, me, boss = boss_fight(hp=100, xp=10)
    boss.hp = 60
    hurt_monster(world, boss, 0, "FIRE", me)
    minion = boss.minions[0]
    hurt_monster(world, minion, 9999, "FIRE", me)
    assert me.xp == 0 and minion.id not in world.monsters
    boss.hp = 1
    hurt_monster(world, boss, 1, "FIRE", me)
    assert not world.monsters and me.xp == 10
    assert [spawn.monster.key for _, spawn in world._respawns] == ["dummy"]
    assert world.notices == ["Dummy was slain by P1."]


def test_a_boss_that_gives_up_starts_over():
    world, me, boss = boss_fight()
    boss.hp = 500
    hurt_monster(world, boss, 0, "FIRE", me)
    world.remove(me)
    run(world, 20)
    assert (boss.hp, boss.phase, boss.power, boss.minions) == (1000, 0, 1.0, [])
    assert list(world.monsters.values()) == [boss]


def test_abilities_can_wait_for_a_phase():
    world, me, boss = boss_fight(abilities=(ability(1, "RANGED", (5, 5), 8, from_phase=1),), step_ms=60_000)
    run(world, 5)
    assert me.hp == me.max_hp
    boss.phase = 1
    run(world, 5)
    assert me.hp < me.max_hp


def test_area_shapes():
    def tiles(shape, radius):
        attack = ability(kind="AOE", power=(1, 1), range=8, shape=shape, radius=radius, telegraph=1.0)
        world, me, boss = boss_fight(abilities=(attack,), step_ms=60_000)
        run(world, 0.3)
        return {tuple(t) for t in events(me, p.E_WARNING)[0][0]}

    assert tiles("CIRCLE", 1) == {(x, y) for x in (19, 20, 21) for y in (19, 20, 21)}
    assert tiles("LINE", 4) == {(21, 20), (20, 20), (19, 20), (18, 20)}
    assert (22, 20) in tiles("NOVA", 2) and (20, 20) in tiles("NOVA", 2) and (19, 20) not in tiles("NOVA", 2)
    cone = tiles("CONE", 3)
    assert (20, 20) in cone and all(x < 22 for x, _ in cone)


def test_appearing_is_announced():
    ogre = kind(name="Ogre", boss=True)
    spawn = SpawnDef(ogre, 10, 10, 0, 1, 5.0)
    world = World(make_world().tiles, Content(spawns=[spawn]))
    world.tick(1)
    assert world.notices == ["Ogre has appeared."]


def test_reload_keeps_what_was_not_edited():
    rat, wolf = kind(key="rat", name="Rat"), kind(key="wolf", name="Wolf")
    spawns = [SpawnDef(rat, 10, 10, 2, 3, 5.0), SpawnDef(wolf, 40, 40, 2, 2, 5.0)]
    world = World(make_world().tiles, Content(spawns=spawns))
    run(world, 5)
    rats = {m for m in world.monsters.values() if m.name == "Rat"}
    assert len(rats) == 3 and len(world.monsters) == 5
    next(iter(rats)).hp = 7

    same_rat = kind(key="rat", name="Rat", abilities=(ability(id=77),))  # only the database id is new
    edited = kind(key="wolf", name="Dire Wolf")
    world.reload(world.tiles, Content(spawns=[SpawnDef(same_rat, 10, 10, 2, 4, 5.0), SpawnDef(edited, 40, 40, 2, 2, 5.0)]))
    assert set(world.monsters.values()) == rats and 7 in {m.hp for m in rats}
    run(world, 5)
    names = sorted(m.name for m in world.monsters.values())
    assert names == ["Dire Wolf"] * 2 + ["Rat"] * 4
    assert rats <= set(world.monsters.values())


def test_reload_moves_players_off_blocked_tiles():
    world, me = make_world(), make_player(1, 5, 5, town=(1, 1), town_id=9)
    world.add(me)
    rows = ["." * 60] * 60
    rows[5] = "#" * 60
    world.reload(make_world(*rows).tiles, Content(towns={9: (30, 30)}))
    assert (me.x, me.y) == (30, 30)
