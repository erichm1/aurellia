"""The regions, bosses and quests that the tools have made, as they are delivered."""

import re

import pytest

from apps.world import sync
from apps.world.models import GameRules, MonsterDef

REGIONS = {"tanglewood", "hive", "troll_warrens", "howling_glen", "scaled_depths", "bone_catacombs", "hexers_maze", "abyss_mouth", "fallen_choir", "worlds_end"}
FLOORS = [f"worlds_end_{number}" for number in range(2, 7)]


@pytest.fixture(scope="module")
def world():
    return {entry["key"]: entry for entry in sync.read("world.json")["maps"]}


@pytest.fixture(scope="module")
def monsters():
    return {entry["key"]: entry for entry in sync.read("monsters.json")}


def test_a_hundred_monsters_and_fifty_bosses_live_in_the_wild(world, monsters):
    there = [spawn["monster"] for key in REGIONS for spawn in world[key]["spawns"]]
    assert len(there) == len(set(there)) == 150 and sum(monsters[key]["is_boss"] for key in there) == 50
    levels = [monsters[key]["level"] for key in there]
    assert min(levels) == 6 and max(levels) > 110
    assert len({monster["name"] for monster in monsters.values()}) == len(monsters)
    for key in REGIONS:  # the hall says from which level a region is
        [way] = [link for link in world["crossing"]["links"] if link["to_map"] == key]
        assert way["level"] <= min(monsters[spawn["monster"]]["level"] for spawn in world[key]["spawns"])


def test_worlds_end_goes_on_below(world, monsters):
    above, hardest = "worlds_end", 0
    for key in FLOORS:
        there = [monsters[spawn["monster"]] for spawn in world[key]["spawns"]]
        bosses, levels = [m for m in there if m["is_boss"]], [m["level"] for m in there if not m["is_boss"]]
        assert len({m["key"] for m in there}) == 15 and len(bosses) == 5
        assert min(levels) > hardest, "every floor is harder than the one above"
        hardest = max(levels)
        [down] = [link for link in world[above]["links"] if link["to_map"] == key]
        assert min(levels) - 10 <= down["level"] <= min(levels)
        [up] = [link for link in world[key]["links"] if link["to_map"] == above]
        assert up.get("level", 1) == 1, "everybody may leave"
        assert max(abs(up["to_x"] - down["x"]), abs(up["to_y"] - down["y"])) <= 3
        above = key
    assert hardest == 300


def test_the_catacombs_mirror_each_other(world, monsters):
    place = world["rathmoor"]
    [way] = [link for link in world["crossing"]["links"] if link["to_map"] == "rathmoor"]
    [back] = [link for link in place["links"]]
    assert back["to_map"] == "crossing" and max(abs(back["to_x"] - way["x"]), abs(back["to_y"] - way["y"])) <= 2
    there = [monsters[spawn["monster"]] for spawn in place["spawns"]]
    levels = {m["level"] for m in there if not m.get("is_boss")}
    assert way["level"] <= min(levels) <= 305 and max(levels) == 360 and len(levels) == 11
    assert sum(m.get("is_boss", False) for m in there) == 3
    homes = {(s["monster"], s["x"], s["y"]) for s in place["spawns"] if not monsters[s["monster"]].get("is_boss")}
    assert homes == {(who, 134 - x, y) for who, x, y in homes}
    safe = place["zones"][0]  # nobody is attacked while they arrive
    assert safe["x1"] <= way["to_x"] <= safe["x2"] and safe["y1"] <= way["to_y"] <= safe["y2"]
    assert not [s for s in place["spawns"] if safe["x1"] - 4 <= s["x"] <= safe["x2"] + 4 and safe["y1"] <= s["y"]]


def test_bosses_leave_something_and_call_only_helpers_that_exist(monsters):
    for monster in monsters.values():
        if monster.get("is_boss"):
            assert monster["loot"] and monster["xp_reward"], monster["name"]
        for phase in monster.get("phases", ()):
            assert not phase.get("summon") or phase["summon"] in monsters


def test_each_ordeal_can_be_done(world, monsters):
    quests = {quest["key"]: quest for quest in sync.read("quests.json")}
    for ordeal in sync.read("ordeals.json"):
        field, *lairs = ordeal["maps"]
        homes = {spawn["monster"]: key for key in lairs for spawn in world[key]["spawns"]}
        assert set(homes) == {*ordeal["bosses"], ordeal["final"]} and homes[ordeal["final"]] == ordeal["throne"]
        assert {link["to_map"] for link in world[field]["links"]} == {"threshold", *lairs}
        assert all(world[key]["dungeon"]["level"] == ordeal["level"] for key in lairs)
        call, main, weekly = (quests[f"{ordeal['key']}{end}"] for end in ("_call", "", "_weekly"))
        assert {link["quest"] for link in world[field]["links"] if link["to_map"] in lairs} == {call["key"]} and main["requires"] == call["key"]
        assert [goal["target"] for goal in main["stages"][0]["objectives"]] == ordeal["bosses"]
        assert main["stages"][1]["objectives"][0]["target"] == ordeal["final"] and weekly["repeat"] == "WEEKLY"
        assert all(monsters[key]["level"] >= ordeal["level"] for key in homes)


@pytest.mark.django_db
def test_the_rules_are_published(content):
    assert len(GameRules.objects.get(pk="ordeals").data) == 3 and GameRules.objects.get(pk="endurance").data["level"] == 8
    assert MonsterDef.objects.filter(is_boss=True).count() >= 70


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("file", "edit", "problem"),
    [
        ("ordeals.json", lambda o: o[0].update(final="nobody"), "boss that does not exist"),
        ("ordeals.json", lambda o: o[0].update(throne="starter"), "a dungeon"),
        ("ordeals.json", lambda o: o[1]["taints"][0].update(effect="HUG"), "choose what it does"),
        ("ordeals.json", lambda o: o[1].update(stalker="malice"), "ordinary monster"),
        ("ordeals.json", lambda o: o[1].pop("days"), "days"),
        ("ordeals.json", lambda o: o.append(o[0]), "belong to no other"),
        ("endurance.json", lambda e: e.update(map="nope"), "no map"),
        ("endurance.json", lambda e: e.update(map="lair_malice"), "for one player"),
        ("endurance.json", lambda e: e.update(bonus=500), "bonus"),
        ("endurance.json", lambda e: e["rooms"].pop(), "from each room to the next"),
        ("endurance.json", lambda e: e["rooms"][0].__setitem__(0, 0), "nobody can stand"),
        ("endurance.json", lambda e: e.pop("most"), "all of its numbers"),
    ],
)  # fmt: skip
def test_mistakes_in_them_are_explained(own_content, content, file, edit, problem):
    data = sync.read(file)
    edit(data)
    with pytest.raises(sync.ContentError, match=re.compile(problem)):
        (own_content / file).write_text(sync.json.dumps(data), "utf-8")
        sync.publish()
