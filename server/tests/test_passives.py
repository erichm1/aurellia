"""The passive tree: points, learning, unlearning, gems in sockets, what it does, and the content."""

import json
from dataclasses import replace

import pytest

from apps.world import sync
from game import combat, passives, rules, tree
from game.content import GemDef, GemsDef, NodeDef, TreeDef, Workshop
from game.gear import BAG
from tests.helpers import GEM, MAGE, SWORD, add_monster, item_kind, make_player, make_world, spell
from tests.test_studio import files, studio  # noqa: F401

RUBY = item_kind("ruby", stack=10, value=5, gem=GemDef("ruby", 1, ("DAMAGE", "FIRE", 5), ("RESIST", "FIRE", 4)))
STR, INT = 0, rules.ATTRIBUTES.index("INTELLIGENCE")
# 1 (vanguard) - 3 - 4 - 5 - 6 - 7, and 4 - 8 - 6 round about; 2 (arcanist) - 7
WEB = TreeDef(
    nodes={
        1: NodeDef("START", "V"), 2: NodeDef("START", "A"), 3: NodeDef("ATTRIBUTE", "Step"), 4: NodeDef("SMALL", "Little", (("POWER", "", 10),)),
        5: NodeDef("SOCKET", "Hole"), 6: NodeDef("NOTABLE", "Big", (("HEALTH", "", 50), ("SKILL", "SWORD", 5))),
        7: NodeDef("KEYSTONE", "Key", (("POWER", "", 80), ("HEALTH", "", -90))), 8: NodeDef("ATTRIBUTE", "Other step"),
    },
    links={
        id: frozenset(near) for id, near in {1: [3], 2: [7], 3: [1, 4], 4: [3, 5, 8], 5: [4, 6], 6: [5, 7, 8], 7: [2, 6], 8: [4, 6]}.items()
    },
    starts={"vanguard": 1, "arcanist": 2}, per_level=1, most=10, per_ascension=5, attribute=8, socket=3, refund=2, free_until=20,
)  # fmt: skip


def start(web=WEB, level=8, bag=((RUBY, 2),), **player):
    shop = Workshop(gems=GemsDef(3, (), {"ruby": RUBY}))
    world = make_world(items=(SWORD, RUBY, GEM), workshop=shop, tree=web, spells=[spell(1, vocations=frozenset({"vanguard"}), mana=20)])
    me = make_player(1, 5, 5, bag=bag, workshop=shop, tree=web, **{"xp": rules.xp_for_level(level), "gold": 1000} | player)
    world.add(me)
    world.tick(1.0)
    return world, me, lambda action, value=0, key="": passives.act(world, me, action, value, key)


def rubies(me):
    return sum(i.quantity for i in me.places[BAG].values() if i.kind is RUBY)


def test_points_come_with_levels_and_ascensions():
    _, me, _ = start(level=8)
    assert tree.points(WEB, me) == 7
    me.ascension = 2
    assert tree.points(WEB, me) == 17
    _, me, _ = start(level=50)
    assert tree.points(WEB, me) == 10
    _, me, _ = start(replace(WEB, most=0), level=5)
    assert tree.points(me.tree, me) == 4
    me.peak_level = 500
    assert tree.points(me.tree, me) == 6, "without a limit they go on until all of it is learned"


def test_learning_goes_step_by_step():
    world, me, do = start()
    assert do("learn", [(4, None)]) == "Learn something next to it first."
    assert do("learn", [(3, None)]) == "Choose an attribute."
    assert do("learn", [(1, None)]) == do("learn", [(99, None)]) == "That cannot be learned."
    assert do("learn", [(7, None)]) == "Learn something next to it first.", "the start of another class is no way in"
    assert do("learn", [(3, STR), (4, None), (4, None)]) == "That cannot be learned." and not me.passives, "all or nothing"
    strength, health = me.attribute("STRENGTH"), me.max_hp
    assert do("learn", [(3, STR), (4, STR), (8, INT), (6, None)]) is None
    assert me.passives == {3: STR, 4: None, 8: INT, 6: None}
    assert me.attribute("STRENGTH") == strength + 8 and me.powers["POWER"] == 10 and me.max_hp >= health * 1.4
    assert me.skill("SWORD") == me.skills["SWORD"].level + 5
    assert do("learn", [(5, None), (7, None), (2, None)]) == "That cannot be learned."
    me.xp, me.peak_level = 0, 4
    assert do("learn", [(5, None)]) == "You do not have enough points."


def test_keystones_have_a_price():
    _, me, do = start()
    before = me.max_hp
    assert do("learn", [(3, STR), (4, None), (5, None), (6, None), (7, None)]) is None
    assert me.powers["POWER"] == 90 and me.powers["HEALTH"] == -40 and me.max_hp == round(before * 0.6) and me.hp <= me.max_hp


def test_forgetting_one():
    _, me, do = start(level=30)
    do("learn", [(3, STR), (4, None), (5, None), (6, None)])
    assert do("forget", 4) == "Something else depends on it." and do("forget", 8) == "You have not learned that."
    do("learn", [(8, STR)])
    assert do("forget", 5) is None and 6 in me.passives, "there is another way to it"
    assert me.gold == 1000 - 2 * 30
    me.gold = 10
    assert "costs 60 gold" in do("forget", 6) and 6 in me.passives
    me.combat_until = 1e9
    assert do("forget", 6) == do("reset") == do("gem", 5, "ruby") == "Not while you are fighting."


def test_another_attribute():
    _, me, do = start(level=30)
    do("learn", [(3, STR), (4, None)])
    assert do("learn", [(3, INT)]) is None and me.passives == {3: INT, 4: None} and me.gold == 1000 - 60
    assert do("learn", [(3, INT)]) == do("learn", [(4, STR)]) == do("learn", [(3, None)]) == "You have learned that already."


def test_starting_over_is_free_for_beginners():
    _, me, do = start(level=10)
    assert do("reset") == "You have not learned anything yet."
    do("learn", [(3, STR), (4, None), (5, None)])
    do("gem", 5, "ruby")
    assert do("reset") is None and me.passives == me.augments == {} and me.gold == 1000 and rubies(me) == 2
    assert "POWER" not in me.powers


def test_gems_in_sockets_count_several_times_and_are_never_lost():
    world, me, do = start()
    do("learn", [(3, STR), (4, None)])
    assert do("gem", 5, "ruby") == do("gem", 4, "ruby") == "Learn the socket first."
    do("learn", [(5, None)])
    assert do("gem", 5, "sword") == "You do not have that gem." and do("gem", 5) == "There is nothing in it."
    assert do("gem", 5, "ruby") is None and rubies(me) == 1 and me.resist["FIRE"] == 12
    assert do("gem", 5, "ruby") == "Take the other gem out first." and do("forget", 5) == "Take the gem out first."
    assert do("gem", 5) is None and rubies(me) == 2 and not me.resist.get("FIRE")
    log = [row for row in world.journal.take(world.now, everything=True).item_log if "ruby" in row or RUBY.id in row or RUBY in row]
    assert log and sum(row[4] for row in log) == 0


def test_a_full_backpack_keeps_the_gem_in_the_tree():
    _, me, do = start(bag=((RUBY, 1),))
    do("learn", [(3, STR), (4, None), (5, None)])
    do("gem", 5, "ruby")
    room = 0
    while passives.items.fits(me, [(GEM, 10 * (room + 1))]):
        room += 1
    passives.items.reward(_, me, 0, ((GEM, 10 * room),), "TEST")
    assert "room" in do("gem", 5) and "room" in do("reset") and me.augments == {5: "ruby"}


def test_when_the_tree_changes_points_come_back():
    world, me, do = start()
    do("learn", [(3, STR), (4, None), (5, None), (6, None)])
    do("gem", 5, "ruby")
    links = {id: near - {4, 5} if id in (4, 5) else near for id, near in WEB.links.items()} | {4: frozenset([3, 8]), 5: frozenset([6])}
    changed = TreeDef(WEB.nodes, links, WEB.starts, 1, 10, 5, 8, 3, 2, 20)
    world.content.tree = me.tree = changed
    passives.tidy(world, me)
    assert me.passives == {3: STR, 4: None} and me.augments == {} and rubies(me) == 2
    assert tree.left(changed, me) == 5
    me.vocation = MAGE  # begins somewhere else
    passives.tidy(world, me)
    assert me.passives == {}


def fight(**powers):
    world, me, _ = start()
    me.powers |= powers
    world.rng.uniform = lambda a, b: b
    world.rng.random = lambda: 0.99
    return world, me, add_monster(world, 6, 5, hp=100_000)


def dealt(world, me, monster, power=100.0):
    before = monster.hp
    combat.hurt_monster(world, monster, power, "FIRE", me)
    return before - monster.hp


def test_special_effects_on_damage():
    world, me, monster = fight(OPENING=50)
    assert (dealt(world, me, monster), dealt(world, me, monster)) == (150, 100)
    world, me, monster = fight(EXECUTE=50)
    assert dealt(world, me, monster) == 100
    monster.hp = 20_000
    assert dealt(world, me, monster) == 150
    world, me, monster = fight(RAGE=100)
    me.hp = me.max_hp // 2
    assert dealt(world, me, monster) == pytest.approx(150, abs=2)
    world, me, monster = fight(POWER=-300)
    assert dealt(world, me, monster) == 10


def test_mana_as_a_shield_and_blood_for_mana():
    world, me, monster = fight(SHIELD=50)
    me.hp, me.mp = 100, 15
    me.max_hp = 100
    combat.hurt_player(world, me, 40, "FIRE", monster)
    lost = 100 - me.hp + 15 - me.mp
    assert me.mp == max(0, 15 - round(lost / 2)) and me.hp < 100
    world, me, monster = fight(BLOOD=100, COOLDOWN=25)
    me.mp, me.target = 0, monster
    hp = me.hp
    assert combat.perform(world, me, world.content.spells[1], None) is None
    assert me.hp == hp - 20 and me.spell_ready[1] == world.now + 3
    world.now += 10
    me.hp = 20
    assert combat.perform(world, me, world.content.spells[1], None) == "Not enough health."


def test_swift_attacks():
    world, me, monster = fight(SWIFT=100)
    combat.basic_attack(world, me, monster)
    assert me.next_attack_at == pytest.approx(world.now + rules.ATTACK_INTERVAL / 2)


def read(folder):
    return json.loads((folder / "tree.json").read_text("utf-8"))


def test_the_tree_is_huge_and_fair():
    from django.conf import settings

    data = read(settings.CONTENT_DIR)
    assert len(data["nodes"]) > 900 and sum(n["kind"] == "KEYSTONE" for n in data["nodes"]) >= 20
    places = {(n["x"], n["y"]) for n in data["nodes"]}
    assert len(places) == len(data["nodes"])
    cells = {}
    for x, y in places:
        cells.setdefault((x // 60, y // 60), []).append((x, y))
    close = [
        (a, b) for (cx, cy), here in cells.items() for a in here for dx in (-1, 0, 1) for dy in (-1, 0, 1)
        for b in cells.get((cx + dx, cy + dy), ()) if a < b and (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 < 60**2
    ]  # fmt: skip
    assert not close, "nodes on top of each other"
    names = [n["name"] for n in data["nodes"] if n["kind"] in ("NOTABLE", "KEYSTONE")]
    assert len(set(names)) == len(names)


@pytest.mark.django_db
def test_mistakes_in_the_content(own_content):
    from apps.world import passive_tree

    data = read(own_content)
    vocations = [{"key": key, "name": key} for key in ("vanguard", "ranger", "arcanist", "warden", "monk", "necromancer")]

    def problem(change):
        broken = json.loads(json.dumps(data))
        nodes = {kind: next(n for n in broken["nodes"] if n["kind"] == kind) for kind in ("START", "SMALL", "ATTRIBUTE", "NOTABLE", "KEYSTONE")}
        change(broken, nodes)
        with pytest.raises(sync.ContentError) as error:
            passive_tree.check(sync, broken, vocations)
        return str(error.value)

    def effect(value, what="POWER", target=""):
        return [{"effect": what, "target": target, "value": value}]

    assert passive_tree.check(sync, data, vocations)["most"] == data["most"]
    assert "same number" in problem(lambda d, n: d["nodes"].append(d["nodes"][-1]))
    assert "connect" in problem(lambda d, n: d["links"].append([1, 999_999]))
    assert "start" in problem(lambda d, n: n["START"].update({"class": "x"}))
    assert "cannot reach" in problem(lambda d, n: d["links"].clear())
    assert "strength" in problem(lambda d, n: n["SMALL"].update(effects=effect(-5)))
    assert "strength" in problem(lambda d, n: n["NOTABLE"].update(effects=effect(5000)))
    assert "nothing" in problem(lambda d, n: n["KEYSTONE"].update(effects=effect(0)))
    assert "only notables" in problem(lambda d, n: n["SMALL"].update(effects=effect(5, "RAGE")))
    assert "choose" in problem(lambda d, n: n["SMALL"].update(effects=effect(5, "RESIST")))
    assert "choose" in problem(lambda d, n: n["SMALL"].update(effects=effect(5, "FLY")))
    assert "no effects" in problem(lambda d, n: n["ATTRIBUTE"].update(effects=effect(5)))
    assert "twice" in problem(lambda d, n: n["SMALL"].update(effects=effect(5) * 2))
    for field in ("x", "id"):
        problem(lambda d, n, field=field: n["SMALL"].update({field: "5"}))
    problem(lambda d, n: d.update(socket=5))
    problem(lambda d, n: d.pop("most"))


def test_studio_and_the_way_the_game_reads_it(studio, own_content):  # noqa: F811
    entry = studio.get("/api/studio").json()["tree"]
    node = next(n for n in entry["value"]["nodes"] if n["kind"] == "KEYSTONE")
    node["name"], entry["value"]["most"] = "Renamed", 99
    assert studio.put("/api/studio/tree", entry, format="json").status_code == 200
    assert read(own_content)["most"] == 99
    assert studio.put("/api/studio/tree", entry, format="json").status_code == 409
    seen = studio.get("/api/tree").json()
    assert next(n for n in seen["nodes"] if n["id"] == node["id"])["name"] == "Renamed" and seen["caps"]["RAGE"] == 100
