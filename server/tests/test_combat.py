import pytest

from game import protocol as p
from game import rules
from game.content import Rates
from tests.helpers import ARCHER, FIGHTER, MAGE, ability, add_monster, events, make_player, make_world, run, spell

PASSIVE = {"abilities": (), "aggro_range": 0, "leash_range": 99}


def fight(world, player, monster):
    world.set_target(player, monster.id)


def test_basic_attack_timing_and_training():
    world, me = make_world(), make_player(x=10, y=10)
    world.add(me)
    rat = add_monster(world, 11, 10, hp=10_000, **PASSIVE)
    fight(world, me, rat)
    run(world, 10)
    assert len(events(me, p.E_HIT)) == 5  # every two seconds
    assert me.skills["SWORD"].progress == 5 * rules.PROGRESS_UNIT


def test_weapon_range():
    world, sword, bow = make_world(), make_player(1, 10, 10), make_player(2, 10, 10, ARCHER)
    world.add(sword), world.add(bow)
    rat = add_monster(world, 14, 10, hp=10_000, **PASSIVE)
    fight(world, sword, rat)
    run(world, 3)
    assert rat.hp == rat.max_hp
    fight(world, bow, rat)
    run(world, 3)
    assert rat.hp < rat.max_hp


def test_walls_stop_arrows_but_water_does_not():
    for tile, hit in (("#", False), ("~", True)):
        world, me = make_world(f"..{tile}.."), make_player(x=0, y=0, vocation=ARCHER)
        world.add(me)
        rat = add_monster(world, 4, 0, **PASSIVE)
        fight(world, me, rat)
        world.tick(1)
        assert (rat.hp < rat.max_hp) is hit


def test_players_cannot_attack_each_other():
    world, a, b = make_world(spells=[spell()]), make_player(1, 5, 5), make_player(2, 6, 5)
    world.add(a), world.add(b)
    world.set_target(a, b.id)
    run(world, 5)
    assert b.hp == b.max_hp
    assert world.cast(a, 1, None) == "Choose a target first."
    assert world.cast(a, 1, (6, 5)) == "Choose a target first."


def test_cannot_target_what_you_cannot_see():
    world, me = make_world(), make_player(x=5, y=5)
    world.add(me)
    far = add_monster(world, 50, 50, **PASSIVE)
    world.take_update(me)
    world.set_target(me, far.id)
    assert me.target is None
    assert world.take_update(me)["t"] == 0  # the client is told it has no target


def test_xp_is_shared_by_damage():
    world, a, b, idle = make_world(), make_player(1, 9, 10), make_player(2, 11, 10), make_player(3, 10, 11)
    for player in (a, b, idle):
        world.add(player)
    rat = add_monster(world, 10, 10, xp=1000, hp=60, **PASSIVE)
    rat.threat = {a.id: 30, b.id: 10}  # damage dealt so far
    rat.hp = 1
    world.rates = Rates((("XP", 1, None, 2.0),))
    fight(world, a, rat)
    world.tick(1)
    assert rat.id not in world.monsters
    assert (a.xp, b.xp, idle.xp) == (round(2000 * 31 / 41), round(2000 * 10 / 41), 0)
    assert events(a, p.E_DEATH) == [(10, 10)]
    assert a.target is None


def test_monster_comes_back_but_not_on_top_of_a_player():
    world, me = make_world(), make_player(x=11, y=10)
    world.add(me)
    rat = add_monster(world, 10, 10, hp=1, respawn=5.0, **PASSIVE)
    fight(world, me, rat)
    run(world, 12)
    assert not world.monsters  # still standing too close
    world.teleport(me, 40, 40)
    run(world, 2)
    assert len(world.monsters) == 1


def test_monsters_block_players_and_players_pass_each_other():
    world, me, friend = make_world(), make_player(1, 5, 5), make_player(2, 5, 6)
    world.add(me), world.add(friend)
    add_monster(world, 6, 5, **PASSIVE)
    world.queue_move(me, 1, 2)
    world.tick(1)
    assert (me.x, me.y) == (5, 5)
    world.queue_move(me, 2, 4)
    world.tick(2)
    assert (me.x, me.y) == (5, 6)


# ------------------------------------------------------------------- death


def test_death_sends_you_home_and_costs_xp():
    start = rules.xp_for_level(10)
    world = make_world(safe=[(0, 0, 3, 3)])
    me = make_player(x=20, y=20, town=(1, 1), xp=start, hp=1, points=3)
    world.add(me)
    killer = add_monster(world, 21, 20)
    run(world, 0.3)
    assert (me.x, me.y) == (1, 1)
    assert (me.xp, me.level) == (start - start // 10, rules.level_for_xp(start - start // 10))
    assert (me.hp, me.points) == (me.max_hp, 3)
    assert events(me, p.E_DIED) == [("Dummy", start // 10, me.level)]
    assert killer.target is None and me not in killer.known
    assert world.take_update(me)["a"][1:] == (1, 1)


def test_beginners_lose_nothing():
    world, me = make_world(), make_player(x=20, y=20, town=(1, 1), xp=rules.xp_for_level(7), hp=1)
    world.add(me)
    add_monster(world, 21, 20)
    run(world, 0.3)
    assert me.xp == rules.xp_for_level(7) and (me.x, me.y) == (1, 1)


def test_safe_zone():
    world = make_world(safe=[(0, 0, 9, 9)], spells=[spell()])
    me = make_player(x=9, y=5, vocation=ARCHER)
    world.add(me)
    wolf = add_monster(world, 11, 5)
    fight(world, me, wolf)
    run(world, 5)
    assert me.hp == me.max_hp and wolf.hp == wolf.max_hp
    assert not world.is_safe(wolf.x, wolf.y)
    assert world.cast(me, 1, None) == "You cannot attack from a safe zone."


# ------------------------------------------------------------------ spells


def test_spell_costs_cooldown_and_magic_training():
    world, me = make_world(spells=[spell(1), spell(2)]), make_player(x=5, y=5, vocation=MAGE)
    world.add(me)
    rat = add_monster(world, 8, 5, hp=10_000, **PASSIVE)
    assert world.cast(me, 1, None) == "Choose a target first."
    assert me.mp == me.max_mp  # a failed cast is free
    fight(world, me, rat)
    assert world.cast(me, 1, None) is None
    assert me.mp == me.max_mp - 10
    assert me.skills["MAGIC"].progress == 10 * rules.PROGRESS_UNIT
    assert world.cast(me, 1, None) == "Not ready yet."
    assert world.cast(me, 2, None) == "Not ready yet."  # shared by the group
    run(world, 2.1)
    assert world.cast(me, 2, None) is None
    assert world.cast(me, 1, None) == "Not ready yet."  # its own cooldown is longer
    me.mp = 3
    run(world, 4)
    me.mp = 3
    assert world.cast(me, 1, None) == "Not enough mana."


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"vocations": frozenset({"warden"})}, "You do not know that spell."),
        ({"level": 9}, "Spell 1 needs level 9."),
        ({"magic": 3}, "Spell 1 needs magic level 3."),
        ({"range": 2}, "Too far away."),
    ],
)
def test_spell_requirements(changes, message):
    world, me = make_world(spells=[spell(**changes)]), make_player(x=5, y=5)
    world.add(me)
    fight(world, me, add_monster(world, 8, 5, **PASSIVE))
    assert world.cast(me, 1, None) == message
    assert world.cast(me, 99, None) == "You do not know that spell."


def test_area_spells_hit_what_they_cover():
    spells = [
        spell(1, target="SPOT", size=1),
        spell(2, target="CONE", size=3, group="SUPPORT"),
        spell(3, target="AROUND", size=1, group="HEALING"),
    ]
    world, me = make_world(spells=spells), make_player(x=10, y=10)
    world.add(me)
    hit = lambda: {m.home for m in world.monsters.values() if m.hp < m.max_hp}  # noqa: E731
    for x, y in ((14, 10), (15, 11), (17, 10), (11, 10), (10, 13)):
        add_monster(world, x, y, hp=1000, **PASSIVE)
    assert world.cast(me, 1, (14, 10)) is None
    assert hit() == {(14, 10), (15, 11)}
    assert world.cast(me, 2, (10, 14)) is None  # aims south
    assert hit() == {(14, 10), (15, 11), (10, 13)}
    assert world.cast(me, 3, None) is None
    assert (11, 10) in hit()


def test_area_does_not_pass_walls():
    world, me = make_world("...", "###", "..."), make_player(x=1, y=0)
    world.content.spells[1] = spell(1, target="AROUND", size=2)
    world.add(me)
    behind = add_monster(world, 1, 2, **PASSIVE)
    assert world.cast(me, 1, None) is None
    assert behind.hp == behind.max_hp


def test_healing_yourself_and_others():
    heal = spell(1, effect="HEAL", target="FRIEND", group="HEALING")
    world, me, friend = make_world(spells=[heal]), make_player(1, 5, 5, hp=1), make_player(2, 7, 5, hp=1)
    world.add(me), world.add(friend)
    world.set_target(me, friend.id)
    assert world.cast(me, 1, None) is None
    assert me.hp == 1 and friend.hp > 1
    run(world, 4.1)
    before = me.hp
    assert world.cast(me, 1, (5, 5)) is None  # aimed at my own tile
    assert me.hp > before + 5


def test_haste_changes_real_walking_speed_and_ends():
    world = make_world(spells=[spell(effect="HASTE", target="SELF", group="SUPPORT", power=2.0, duration=5.0)])
    me = make_player()
    world.add(me)
    world.cast(me, 1, None)
    seq = iter(range(1, 10_000))

    def keep_walking():
        while len(me.moves) < 2:
            world.queue_move(me, next(seq), 2)

    run(world, 4, each=keep_walking)
    assert me.x == pytest.approx(40, abs=1)
    run(world, 2)
    assert me.step_ms() == 200


def test_regeneration():
    world, me = make_world(), make_player(hp=1, mp=0)
    world.add(me)
    run(world, 10.1)
    assert me.hp == pytest.approx(1 + 12 * 1.05, abs=1.5)
    assert me.mp == pytest.approx(8 * 1.05, abs=1.5)


def test_defense_and_resistance():
    assert rules.mitigate(100, 100) == 50
    world, me = make_world(spells=[spell(cooldown=0.0)]), make_player(x=5, y=5, vocation=MAGE)
    world.add(me)
    immune = add_monster(world, 7, 5, hp=1000, resist={"FIRE": 100}, **PASSIVE)
    fight(world, me, immune)
    world.cast(me, 1, None)
    assert immune.hp == 999  # always at least one


def test_telegraphed_attack_can_be_dodged_or_cancelled():
    slam = ability(kind="AOE", power=(30, 30), range=6, radius=1, telegraph=1.0, cooldown=60.0)
    for reaction, hurt in (("stand", True), ("walk", False), ("kill", False)):
        world, me = make_world(), make_player(x=10, y=10)
        world.add(me)
        ogre = add_monster(world, 14, 10, abilities=(slam,), step_ms=5000)
        run(world, 0.5)
        [(tiles, delay)] = events(me, p.E_WARNING)
        assert (10, 10) in tiles and delay == 1000
        if reaction == "walk":
            for seq in range(3):
                world.queue_move(me, seq, 6)
        elif reaction == "kill":
            world.remove(ogre)
        run(world, 1.2)
        assert (me.hp < me.max_hp) is hurt, reaction


def test_a_player_leaving_mid_fight_breaks_nothing():
    world, me = make_world(), make_player(x=10, y=10)
    world.add(me)
    wolf = add_monster(world, 11, 10)
    fight(world, me, wolf)
    run(world, 1)
    world.remove(me)
    run(world, 5)
    assert wolf.target is None and not wolf.threat and wolf.hp == wolf.max_hp


def shots(player) -> list[tuple]:
    """Where everything that flew landed, its element and its look."""
    return [shot[2:] for shot in events(player, p.E_PROJECTILE)]


def test_what_flies_looks_like_what_was_shot():
    world = make_world()
    archer, mage = make_player(1, 10, 10, ARCHER), make_player(2, 10, 12, MAGE)
    knight = make_player(3, 15, 11)
    for player in (archer, mage, knight):
        world.add(player)
    monster = add_monster(world, 14, 11, hp=10_000)
    for player in (archer, mage, knight):
        player.target = monster
    run(world, 0.2)
    assert sorted(shots(archer)) == [(14, 11, "ARCANE", ""), (14, 11, "PHYSICAL", "ARROW")]  # a sword throws nothing


@pytest.mark.parametrize(
    ("vocation", "changes", "element", "look", "count"),
    [
        (MAGE, {"target": "CONE", "size": 3, "element": "ICE"}, "ICE", "", 3),
        (MAGE, {"target": "AROUND", "size": 3, "element": "NATURE"}, "NATURE", "", 8),
        (ARCHER, {"target": "CONE", "size": 4, "element": "PHYSICAL", "scaling": "WEAPON"}, "PHYSICAL", "ARROW", 5),
        (MAGE, {"target": "SINGLE", "element": "PHYSICAL"}, "PHYSICAL", "BONE", 1),
        (FIGHTER, {"target": "AROUND", "size": 2, "element": "PHYSICAL", "scaling": "WEAPON", "range": 1}, None, None, 0),
    ],
)
def test_spells_throw_something(vocation, changes, element, look, count):
    world = make_world(spells=[spell(**changes)])
    me = make_player(1, 20, 20, vocation)
    world.add(me)
    me.target = add_monster(world, 20, 18, hp=10_000)
    me.next_attack_at = 99
    me.mp = 100
    assert world.cast(me, 1, None) is None
    flown = shots(me)
    assert len(flown) == count
    assert all(shot[2:] == (element, look) for shot in flown)
    assert len({shot[:2] for shot in flown}) == count  # each goes somewhere else


def test_nothing_flies_through_walls():
    rows = ["." * 20] * 20
    rows[8] = "#" * 20
    world = make_world(*rows, spells=[spell(target="AROUND", size=4)])
    me = make_player(1, 10, 10, MAGE)
    world.add(me)
    me.mp = 100
    assert world.cast(me, 1, None) is None
    assert shots(me) and all(y >= 8 for _, y, *_ in shots(me))  # the wall itself is as far as it gets
