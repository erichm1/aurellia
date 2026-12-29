"""Echo raids."""

from game import combat
from game.content import BestiaryDef, EchoGroup, EchoRules, LadderDef, StrainDef
from game.creatures import Book, Echo
from tests.helpers import DUNGEON, add_monster, events, kind, make_plane, make_player, make_world, run

WOLF = kind(key="wolf", name="Wolf", hp=10, xp=50, level=5, aggro_range=0, abilities=())
OGRE = kind(key="ogre", name="Ogre", hp=10, xp=50, level=5, boss=True)
WARDEN = StrainDef("warden", "Warden", 0, 1, 2, 5, 3, 2, 2, 2, 130, "#a78bff", 0, False)
BOOK = BestiaryDef(creatures=(LadderDef("Easy", 1, (1, 2, 4), (0, 0, 10)),))


def rules(**extra):
    values = {"chance": 1.0, "seconds": 60.0, "minutes": 2.0, "radius": 3, "counts": 2, "reward": 4.0, "groups": (EchoGroup("A horde", 1, "", ((0.0, 3), (30.0, 2))),), "warden": WARDEN, "stronger": 1.5, "points": 5}
    return EchoRules(**values | extra)


def start(**extra):
    world = make_world(monsters=(WOLF, OGRE), echoes=rules(**extra), bestiary=BOOK)
    me = make_player(1, 20, 20)
    world.add(me)
    world.tick(1.0)
    return world, me


def slay(world, me, monster):
    me.modes.add("slayer")
    combat.hurt_monster(world, monster, 10, "PHYSICAL", me)
    me.modes.discard("slayer")


def wake(world, me):
    [echo] = world.echoes.at.values()
    return world.echoes.begin(echo, me)


def leave(world, me, **extra):
    slay(world, me, add_monster(world, 24, 20, **{f: getattr(WOLF, f) for f in WOLF.__dataclass_fields__} | extra))


def test_an_echo_stays_behind_and_waits():
    world, me = start()
    leave(world, me)
    assert not world.can_enter_monster(24, 20)  # nobody stands in the way
    [echo] = world.echoes.at.values()
    assert (echo.x, echo.y, echo.name) == (24, 20, "Echo of Wolf") and echo in me.known and me.spawned[echo.id]["echo"]
    world.set_target(me, echo.id)
    assert me.target is None
    leave(world, me)
    assert len(world.echoes.at) == 1  # not another one so close
    run(world, 61)
    assert not world.echoes.at and not world.echoes.running and echo not in me.known


def test_who_leaves_none():
    world, me = start(from_level=5)
    leave(world, me, level=4)
    leave(world, me, boss=True)
    leave(world, me, xp=0)
    me.cpu = True
    leave(world, me)
    assert not world.echoes.at
    world = make_plane(None, DUNGEON, monsters={"wolf": WOLF}, echoes=rules())
    from game.tilemap import SPAN

    world.echoes.died(add_monster(world, SPAN + 5, 5, level=5), {make_player(1)})
    assert not world.echoes.at
    world.echoes.died(add_monster(world, 5, 5, level=5), {make_player(1)})
    assert len(world.echoes.at) == 1


def test_stepping_on_it_wakes_it():
    world, me = start(chance=0.0)
    assert world.echoes.leave(WOLF, 21, 20) and not world.echoes.leave(WOLF, 25, 20)
    me.modes.add("ghost")
    world._player_step(me, 2)
    assert (me.x, me.y) == (21, 20) and world.echoes.at  # nobody is there
    me.modes.discard("ghost")
    world._player_step(me, 6)
    world._player_step(me, 2)
    [raid] = world.echoes.running
    assert not world.echoes.at and len(raid.monsters) == 3 and raid.left == 5 and events(me, 11)


def test_wave_after_wave_until_all_are_beaten():
    world, me = start()
    leave(world, me)
    raid = wake(world, me)
    run(world, 2)
    assert world.echoes.shown[me.id][:2] == ("Wolf", 5)
    assert me.book.kills["wolf"] == 1
    for monster in list(raid.monsters):
        slay(world, me, monster)
    assert me.book.kills["wolf"] == 7  # each of them counts twice
    run(world, 1.1)
    assert len(raid.monsters) == 2 and raid.left == 2  # the next ones do not wait
    before = me.xp
    for monster in list(raid.monsters):
        slay(world, me, monster)
    run(world, 1.1)
    assert not world.echoes.running and me.xp == before + 2 * 50 + 4 * 50 and me.id not in world.echoes.shown
    assert not world.echoes.at  # they leave no echo of their own


def test_those_nobody_beats_go_away():
    world, me = start()
    leave(world, me)
    wake(world, me)
    run(world, 35)
    assert len(world.monsters) == 5
    run(world, 90)
    assert not world.monsters and not world.echoes.running


def test_a_warden_makes_the_others_stronger():
    world, me = start(chance_warden=0.0, chance_known=1.0)
    leave(world, me)
    assert not wake(world, me).led
    run(world, 125)
    me.book = Book(kills={"wolf": 4})
    leave(world, me)
    raid = wake(world, me)
    run(world, 32)
    warden = raid.warden
    assert warden.name == "Warden Wolf" and warden.max_hp == 50 and len(raid.monsters) == 6
    other = raid.monsters[0]
    assert world.echoes.strength(other) == 1.5 and world.echoes.strength(warden) == 1
    slay(world, me, warden)
    assert me.book.wardens == {"wolf"} and world.echoes.strength(other) == 1
    assert world.echoes.shown[me.id][3] is True
    run(world, 1.1)
    assert world.echoes.shown[me.id][3] is False


def test_the_content_changes_meanwhile():
    world, me = start()
    leave(world, me)
    wake(world, me)
    world.echoes.leave(WOLF, 45, 45)
    world.content.monsters = {}
    world.echoes.reload()
    assert not world.monsters and not world.echoes.at and not world.echoes.running


def test_the_computer_leaves_it_alone():
    world, me = start(chance=0.0)
    world.echoes.leave(WOLF, 21, 20)
    me.cpu = True
    world._player_step(me, 2)
    assert isinstance(world.echoes.at[21, 20], Echo)
