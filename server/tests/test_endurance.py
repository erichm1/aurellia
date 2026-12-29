"""Room after room of monsters: how it gets harder, what a room pays, and what dying there costs."""

from dataclasses import replace

import pytest

from game import combat, endurance, gear, generator, rules
from game import protocol as p
from game.content import DungeonDef, EnduranceDef, LinkDef, LootDef, SpawnDef, VocationDef
from game.gear import BAG, WORN, Item
from game.tilemap import SPAN
from tests.helpers import ARCHER, FIGHTER, GEAR, MAGE, SHIELD, SWORD, WAND, BOW, ability, events, item_kind, kind, make_plane, make_player, run, spell

SOLO = DungeonDef(level=1, max_players=1, minutes=60, lockout_minutes=0)
ROOMS = ((SPAN + 10, 10, 4), (SPAN + 30, 30, 4))
WAYS = [
    LinkDef("PORTAL", (10, 10), (SPAN + 10, 15)),
    LinkDef("PORTAL", (SPAN + 10, 4), (SPAN + 30, 35)), LinkDef("PORTAL", (SPAN + 30, 24), (SPAN + 10, 15)),
    LinkDef("STAIRS", (SPAN + 12, 16), (10, 12)), LinkDef("STAIRS", (SPAN + 32, 36), (10, 12)),
]  # fmt: skip
RULES = EnduranceDef(map=1, level=8, step=2, bonus=10, monsters=3, most=5, champion_every=3, rooms=ROOMS)
STAFF = item_kind("great_wand", "MAIN_HAND", attack=20, weapon_skill="MAGIC", level=30)
ROBE = item_kind("robe", "CHEST", armor=3, vocations=frozenset({"arcanist"}), bonuses={"INTELLIGENCE": 2})
HAT = item_kind("cap", "HEAD", armor=1)
MAIL = item_kind("mail", "CHEST", armor=5)
RELIC = item_kind("relic", "RING", level=5)
DRINK = item_kind("mana_drink", kind="POTION", stack=50, value=3, use=spell(effect="MANA", group="POTION"))
THINGS = (SWORD, BOW, WAND, SHIELD, STAFF, ROBE, HAT, MAIL, RELIC, DRINK, *GEAR["ranger"])


def loot(*kinds):
    return tuple(LootDef(item=each, chance=0.1, quantity=(1, 1)) for each in kinds)


def arena(seed=1, **changed):
    weak = kind(key="rat", name="Rat", level=8, hp=100, xp=40, gold=(5, 5), loot=loot(*(t for t in THINGS if t is not RELIC)))
    strong = kind(key="ogre", name="Ogre", level=20, hp=400, xp=200, abilities=(ability(power=(30, 50)),))
    boss = kind(key="king", name="King", level=9, boss=True, loot=loot(RELIC, SWORD))
    return make_plane(
        None, SOLO, seed=seed, links=WAYS, monsters={m.key: m for m in (weak, strong, boss)}, items={t.key: t for t in THINGS},
        spawns=[SpawnDef(weak, 35, 35, 1, 1, 60), SpawnDef(strong, 38, 38, 1, 1, 60), SpawnDef(boss, 2, 38, 1, 1, 60)], endurance=replace(RULES, **changed),
    )  # fmt: skip


def go_in(world, **player):
    me = make_player(1, 11, 11, **player)
    world.add(me)
    assert world.travel.follow(me, WAYS[0]) is None
    [copy] = world.travel.copies
    return me, copy


def owned(player):
    return [item for place in player.places for item in place.values()]


def clear(world, me, copy):
    for monster_id in list(copy.run.left):
        monster = world.monsters[monster_id]
        monster.threat[me.id] = monster.hp
        monster.hp = 0
        combat._monster_dies(world, monster)


def test_a_monster_grows_with_its_level():
    ogre = kind(level=20, hp=generator.nice(generator.health(20)), xp=200, abilities=(ability(power=(10, 50)), ability(2, "HEAL", power=(30, 30))))
    same, more, champion = endurance.fit(ogre, 20), endurance.fit(ogre, 60), endurance.fit(ogre, 60, champion=True)
    assert (same.hp, same.xp, same.abilities[0].power) == (ogre.hp, 200, (10, 50))
    assert more.level == 60 and more.hp == pytest.approx(generator.health(60), rel=0.05)
    assert more.abilities[0].power[1] == pytest.approx(50 * generator.hardest_hit(60) / generator.hardest_hit(20), abs=1)
    assert champion.hp == pytest.approx(3 * more.hp, rel=0.01) and champion.name == "Champion Dummy" and champion.look["aura"] and "aura" not in ogre.look


def test_rooms_start_at_level_8_and_go_on():
    world = arena()
    me, copy = go_in(world)
    levels, champions = [], []
    for room in range(1, 8):
        assert copy.run.room == room
        inside = [world.monsters[i] for i in copy.run.left]
        x, y, _ = ROOMS[(room - 1) % 2]
        assert all(abs(m.x - x) <= 4 and abs(m.y % SPAN - y) <= 4 for m in inside) and len(inside) == min(5, 3 + (room - 1) // 2)
        levels.append({m.level for m in inside})
        champions.append(sum(m.name.startswith("Champion") for m in inside))
        assert not any(m.boss for m in inside) and all(max(abs(m.x - me.x), abs(m.y - me.y)) >= 5 for m in inside)
        clear(world, me, copy)
        assert world.travel.follow(me, WAYS[1 + (room - 1) % 2]) is None
    assert levels == [{8}, {10}, {12}, {14}, {16}, {18}, {20}] and champions == [0, 0, 1, 0, 0, 1, 0]


def test_the_way_on_opens_when_the_room_is_clear():
    world = arena()
    me, copy = go_in(world)
    assert "3 monsters are left" in world.travel.follow(me, WAYS[1]) and copy.run.room == 1
    clear(world, me, copy)
    assert world.travel.follow(me, WAYS[1]) is None
    assert copy.run.room == 2 and world.travel.copies == [copy] and me.x // SPAN == 1


def test_a_room_pays_when_it_is_clear_and_each_one_ten_percent_more():
    world = arena()
    me, copy = go_in(world)
    for bonus in (0, 10, 20, 30):
        before, gold, owed = me.xp, me.gold, copy.run.xp
        first, *others = copy.run.left
        world.monsters[first].threat[me.id] = 1
        combat._monster_dies(world, world.monsters[first])
        assert (me.xp, me.gold) == (before, gold) and not world.ground.piles  # nothing for the monster itself
        clear(world, me, copy)
        assert me.xp - before == round(owed * (1 + bonus / 100)) and me.endurance == copy.run.room
        world.travel.follow(me, WAYS[1 + (copy.run.room - 1) % 2])
    assert me.gold > 0
    notes = [text for text, in events(me, p.E_NOTE)]
    assert any("Room 1 is clear" in text and "%" not in text for text in notes) and any("(+30%)" in text for text in notes)


def test_dying_costs_nothing_and_the_room_pays_nothing():
    world = arena()
    me, copy = go_in(world, xp=rules.xp_for_level(20) + 50)
    clear(world, me, copy)
    world.travel.follow(me, WAYS[1])
    xp, gold, mine = me.xp, me.gold, sorted((i.kind.key, i.quantity) for i in owned(me))
    killer = world.monsters[next(iter(copy.run.left))]
    combat.hurt_player(world, me, 10**6, "FIRE", killer)
    assert (me.x, me.y) == me.town and (me.xp, me.gold) == (xp, gold) and events(me, p.E_DIED) == [(killer.name, 0, me.level)]
    assert sorted((i.kind.key, i.quantity) for i in owned(me)) == mine and not world.ground.piles
    assert not world.travel.copies and not any(m.run for m in world.monsters.values()) and me.endurance == 1
    world.travel.follow(me, WAYS[0])  # and then from the beginning
    assert world.travel.copies[0].run.room == 1


def test_dying_anywhere_else_still_costs_experience():
    world = arena()
    me = make_player(1, 20, 20, xp=rules.xp_for_level(20) + 50)
    world.add(me)
    rat = world.appear_once(world.content.monsters["rat"], SpawnDef(world.content.monsters["rat"], 21, 20, 1, 1, 0), (21, 20))
    combat.hurt_player(world, me, 10**6, "FIRE", rat)
    assert me.xp < rules.xp_for_level(20) + 50


def test_leaving_ends_the_run_and_keeps_what_was_earned():
    world = arena()
    me, copy = go_in(world)
    clear(world, me, copy)
    earned = me.xp
    assert world.travel.follow(me, WAYS[3]) is None
    assert (me.x, me.y) == (10, 12) and not world.travel.copies and me.xp == earned > 0
    assert any("Rooms cleared: 1. Your best: 1." in text for text, in events(me, p.E_NOTE))


def test_a_lost_connection_does_not_end_it():
    world = arena()
    me, copy = go_in(world)
    world.remove(me)
    run(world, 5)
    assert world.travel.copies == [copy] and copy.run.room == 1 and copy.run.left
    back = make_player(1, SPAN + 10, 15)
    world.travel.come_back(back)
    world.add(back)
    clear(world, back, copy)
    assert back.endurance == 1


def test_everybody_has_their_own_rooms():
    world = arena()
    me, copy = go_in(world)
    other = make_player(2, 11, 11)
    world.add(other)
    assert world.travel.follow(other, WAYS[0]) is None
    assert len(world.travel.copies) == 2 and copy.run.player == me.id and world.travel.copies[1].run.player == other.id


MONK = VocationDef("monk", 12, 12, 12, 12, 1000, {"MELEE": 1.1, "SWORD": 1.4, "MAGIC": 1.5, "SHIELDING": 1.2})
KNIGHT = replace(FIGHTER, skill_factors={"MELEE": 1.1, "SWORD": 1.1, "AXE": 1.1, "CLUB": 1.1, "DISTANCE": 1.4, "SHIELDING": 1.1, "MAGIC": 3.0})
WIZARD = replace(MAGE, skill_factors={"MELEE": 1.5, "SWORD": 2.0, "DISTANCE": 2.0, "SHIELDING": 1.5, "MAGIC": 1.1})
HUNTER = replace(ARCHER, skill_factors={"MELEE": 1.2, "SWORD": 1.2, "DISTANCE": 1.1, "SHIELDING": 1.15, "MAGIC": 1.4})


@pytest.mark.parametrize(
    ("vocation", "level", "found"),
    [
        (KNIGHT, 50, {"sword", "shield", "cap", "mail"}), (WIZARD, 50, {"wand", "great_wand", "robe", "cap"}),
        (WIZARD, 29, {"wand", "robe", "cap"}), (HUNTER, 50, {"bow", "cap", "mail"}), (MONK, 50, {"cap", "mail"}),
    ],
)  # fmt: skip
def test_what_there_is_to_wear_suits_the_class_and_the_level(vocation, level, found):
    world, me = arena(), make_player(1, 5, 5, vocation, wearing=(), xp=rules.xp_for_level(level))
    assert {k.key for k in endurance.equipment(world, me, level)} == found
    assert {k.key for k in endurance.equipment(world, me, level, bosses=True)} == {"relic"}  # which only bosses leave


@pytest.mark.parametrize("vocation", [KNIGHT, WIZARD, HUNTER, MONK])
def test_nothing_found_is_above_the_level_or_for_somebody_else(vocation):
    world = arena(champion_every=1)
    me = make_player(1, 5, 5, vocation, wearing=(), xp=rules.xp_for_level(9))
    for room in range(1, 60):
        for item, quantity in endurance.treasure(world, me, endurance.Run(1, room, gold=(1, 2))):
            if item is None:
                continue
            assert quantity > 0 and endurance.suits(me, item.kind) and item.kind.level <= 9
            assert gear.unusable(me.level, me.vocation, gear.improved(item, world.content.workshop)) is None


def test_loot_goes_into_the_backpack():
    world = arena(champion_every=1)
    me, copy = go_in(world, vocation=KNIGHT, xp=rules.xp_for_level(10))
    clear(world, me, copy)
    assert any(isinstance(i, Item) and i.place == BAG for i in owned(me)) and me.gold > 0
    assert not world.ground.piles and all(i.place in (BAG, WORN) for i in owned(me))
