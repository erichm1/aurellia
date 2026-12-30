"""The caves, quests and classes that come with the game: published, stored, edited."""

import asyncio
import json
import time

import msgpack
import pytest
from asgiref.sync import sync_to_async

from apps.characters.models import Character, CharacterChest, CharacterQuest, DungeonLockout, Vocation
from apps.items.models import GoldLedger
from apps.studio import store
from apps.world import sync
from apps.world.models import Chest, GameMap, MapLink, Quest
from game import items, quests, rules
from game import protocol as p
from game.tilemap import SPAN
from tests.test_game_server import enter, let_go_of_the_database, running_server  # noqa: F401
from tests.test_studio import files, studio  # noqa: F401

db = sync_to_async


def change(name, edit):
    with store.editing() as editing:
        value = sync.read(name)
        edit(value)
        editing.write(name, value)


# ------------------------------------------------------------------ publishing


def test_everything_is_published(content):
    assert list(GameMap.objects.order_by("slot").values_list("key", "slot"))[:4] == [
        ("starter", 0), ("mine_upper", 1), ("mine_lower", 2), ("crypt", 3)
    ]  # fmt: skip
    assert Vocation.objects.filter(tier=1).count() == Vocation.objects.filter(tier=2).count() == Vocation.objects.filter(tier=3).count() == 6
    assert Quest.objects.filter(retired=False).count() >= 14 and MapLink.objects.count() >= 8 and Chest.objects.count() >= 7


def first_quest(field, value):
    return lambda quests: quests[0].__setitem__(field, value)


GOAL = {"kind": "KILL", "target": "goblin", "amount": 1}


@pytest.mark.parametrize(
    ("file", "edit", "problem"),
    [
        ("quests.json", first_quest("giver", "nobody"), "does not exist: nobody"),
        ("quests.json", first_quest("requires", "nope"), "does not exist: nope"),
        ("quests.json", first_quest("requires", "goblin_camp"), "waits for itself"),
        ("quests.json", first_quest("repeat", "HOURLY"), "repeating"),
        ("quests.json", first_quest("stages", []), "between 1 and 12"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": []}]), "between 1 and 8"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": [GOAL | {"target": "nope"}]}]), "monster that does not exist"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": [GOAL | {"amount": 0}]}]), "how many"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": [GOAL | {"kind": "EXPLORE"}]}]), "place that does not exist"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": [{"kind": "TALK", "npc": "tam"}]}]), "Old Tam says"),
        ("quests.json", first_quest("stages", [{"journal": "x", "objectives": [{"kind": "DELIVER", "target": "nope", "npc": "tam"}]}]), "item that"),
        ("quests.json", first_quest("items", [{"item": "nope", "quantity": 1}]), "item that does not exist"),
        ("quests.json", first_quest("gold", -1), "gold"),
        ("quests.json", first_quest("offer", ""), "the offer"),
        ("quests.json", first_quest("surprise", 1), "unknown field surprise"),
        ("quests.json", lambda q: q.append(q[0]), "same key"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(to_map="nope"), "map that does not exist"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(to_x=0, to_y=0), "ends on a blocked tile"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(to_x=10, to_y=7), "ends on another one"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(x=0, y=5000), "blocked tile"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(item="nope"), "item that does not exist"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(quest="nope"), "quest that does not exist"),
        ("world.json", lambda w: w["maps"][0]["links"][0].update(kind="SLIDE"), "SLIDE"),
        ("world.json", lambda w: w["maps"][0]["links"].append(w["maps"][0]["links"][0]), "same tile"),
        ("world.json", lambda w: w["maps"][0].update(links=[link for link in w["maps"][0]["links"] if link["to_map"] != "crypt"]), "no way into The Sunken Crypt"),
        ("world.json", lambda w: w["maps"][0]["chests"][0].update(gold=0, items=[]), "is empty"),
        ("world.json", lambda w: w["maps"][0]["chests"][0].update(x=9999), "Nobody can reach"),
        ("world.json", lambda w: w["maps"][0]["chests"][0].update(key="deep_hoard"), "Two chests"),
        ("world.json", lambda w: w["maps"][3]["dungeon"].update(max_players=9), "max players"),
        ("world.json", lambda w: w["maps"][3]["dungeon"].pop("level"), "incomplete"),
        ("world.json", lambda w: w["maps"][3].update(kind="CAVE"), "their own copy"),
        ("world.json", lambda w: w["maps"].pop(1), "map that does not exist"),
        ("world.json", lambda w: w["vocations"][4].update(promotes_from="titan"), "tier before"),
        ("world.json", lambda w: w["vocations"][4].pop("promotes_from"), "tier before"),
        ("world.json", lambda w: w["vocations"][4].update(promotion_quest="nope"), "quest that does not exist"),
        ("world.json", lambda w: w["vocations"][4].update(scaling={"CHARM": 120}), "unknown entry"),
        ("world.json", lambda w: w["vocations"][4].update(scaling={"LUCK": 900}), "attributes"),
        ("world.json", lambda w: w["maps"][0]["npcs"][0].update(topics=[{"ask": "?", "say": ""}]), "an answer"),
        ("world.json", lambda w: w["maps"][0]["npcs"][0].update(topics=[{"ask": "?", "say": "!"}] * 9), "at most 8"),
    ],
)  # fmt: skip
def test_mistakes_are_explained_and_change_nothing(own_content, content, file, edit, problem):
    before = files(own_content)
    with pytest.raises(sync.ContentError, match=problem):
        change(file, edit)
    assert files(own_content) == before


def test_a_map_that_goes_away(own_content, make_account, make_character):
    lower = GameMap.objects.get(key="mine_lower")
    stranded = make_character(make_account(), x=45, y=50, map=lower)

    def remove(world):
        world["maps"] = [entry for entry in world["maps"] if entry["key"] != "mine_lower"]
        world["maps"][1]["links"] = [link for link in world["maps"][1]["links"] if link["to_map"] != "mine_lower"]

    def forget_quests(world):
        for thing in (thing for game_map in world["maps"] for thing in (*game_map["links"], *game_map["chests"])):
            thing.pop("quest", None)
        for vocation in world["vocations"]:
            vocation.pop("promotion_quest", None)

    change("world.json", forget_quests)
    change("quests.json", lambda quests: quests.__setitem__(slice(None), [QUEST]))
    change("world.json", remove)
    stranded.refresh_from_db()
    assert (stranded.map, stranded.x) == (stranded.town.map, stranded.town.x)
    assert GameMap.objects.get(key="crypt").slot == 3  # nobody else moves
    assert Quest.objects.get(key="silent_mine").retired and not Quest.objects.get(key="tiny").retired


QUEST = {
    "key": "tiny", "name": "Tiny", "giver": "tam", "offer": "Go.", "done": "Good.",
    "stages": [{"journal": "Go.", "objectives": [{"kind": "KILL", "target": "goblin"}]}],
}  # fmt: skip


# ---------------------------------------------------------------------- studio


def test_quests_in_the_studio(studio):  # noqa: F811
    put = lambda value, version: studio.put(f"/api/studio/quests/{value['key']}", {"value": value, "version": version}, format="json")  # noqa: E731
    saved = put(QUEST, None)
    assert saved.status_code == 200 and Quest.objects.get(key="tiny").data["repeat"] == "NEVER"
    assert put(QUEST, None).status_code == 409
    assert put(QUEST | {"giver": "x"}, saved.json()["version"]).status_code == 400
    assert studio.delete("/api/studio/quests/tiny").status_code == 204 and Quest.objects.get(key="tiny").retired
    for path, reason in (
        ("quests/silent_mine", "comes after it"), ("quests/trial_of_the_deep", "become a Titan"), ("items/bone_key", "sells it"),
        ("items/rope", "sells it"), ("items/king_seal", "leaves it behind"), ("monsters/cave_beetle", "appears on the map"),
    ):  # fmt: skip
        reply = studio.delete(f"/api/studio/{path}")
        assert reply.status_code == 409 and reason in reply.json()["detail"], path
    overview = studio.get("/api/studio").json()
    assert overview["maps"][0]["people"]["tam"] == "Old Tam" and overview["maps"][1]["places"] == ["mine_entrance"]


def test_making_and_deleting_a_map(studio, own_content):  # noqa: F811
    size = 20 * 20
    value = {
        "map": {"width": 20, "height": 20, "palette": ["", "cave"], "ground": [1] * size, "objects": [0] * size},
        "name": "Cellar", "kind": "CAVE", "dungeon": None, "towns": [], "zones": [], "spawns": [], "npcs": [], "chests": [], "veins": [],
        "links": [{"kind": "LADDER", "x": 5, "y": 5, "to_map": "starter", "to_x": 48, "to_y": 46}],
    }  # fmt: skip
    url = "/api/studio/maps/cellar"
    put = lambda value, version, url=url: studio.put(url, {"value": value, "version": version}, format="json")  # noqa: E731
    assert put(value | {"links": [value["links"][0] | {"to_map": "x"}]}, None).status_code == 400
    assert not (own_content / "maps/cellar.json").exists()  # nothing is left behind
    free = GameMap.objects.count()
    saved = put(value, None)
    assert saved.status_code == 200 and GameMap.objects.get(key="cellar").slot == free
    assert put(value, None).status_code == 409 and studio.get(url).json() == saved.json()
    assert put(value | {"towns": [{"name": "New", "x": 1, "y": 1}]}, saved.json()["version"]).status_code == 400
    assert put(value, None, "/api/studio/maps/..").status_code in (400, 404)
    assert put(value, None, "/api/studio/maps/A-b").status_code == 400
    assert studio.delete(url).status_code == 204 and not (own_content / "maps/cellar.json").exists()
    assert studio.get(url).status_code == 404 and studio.delete(url).status_code == 409
    assert "characters live" in studio.delete("/api/studio/maps/starter").json()["detail"]
    assert "leads there" in studio.delete("/api/studio/maps/crypt").json()["detail"]
    assert json.loads((own_content / "world.json").read_text("utf-8"))["maps"][3]["key"] == "crypt"


# ------------------------------------------------------------- the running game


async def talk(client, npc, choice=""):
    await client.send(p.C_ANSWER, npc.id, choice)
    return (await client.until(p.S_NPC))[0]


def person(server, key):
    return next(npc for npc in server.world.npc_at.values() if npc.kind.key == key)


def loose_keys(raw):
    return msgpack.unpackb(raw, strict_map_key=False)


@pytest.mark.django_db(transaction=True)
async def test_a_quest_from_start_to_reward_and_a_restart(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    character = await db(make_character)(await db(make_account)(), x=45, y=43)
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        rhea, me = person(server, "rhea"), server.world.players[character.pk]
        [state] = await client.until(p.S_STATE, lambda s: "n" in s)
        assert [rhea.id, "!"] in state["n"]
        page = await talk(client, rhea)
        assert page["text"].startswith("The watch") and ["quest:meadow_trouble", "Trouble in the Meadow", "!"] in page["choices"]
        await talk(client, rhea, "accept:meadow_trouble")
        for _ in range(3):
            quests.killed(server.world, me, "meadow_larva")
        await client.until(p.S_STATE, lambda s: any(e[1] and e[1]["goals"][0][1] == 3 for e in s.get("q", ())))
        await client.send(p.C_ABANDON, "nope")
        assert await client.until(p.S_HINT) == ["You are not doing that quest."]
        await client.send(p.C_TOUCH, 45, 43)
        assert await client.until(p.S_HINT) == ["Nothing happens."]
        await client.send(p.C_PARTY, 99)
        assert await client.until(p.S_HINT) == ["They are not in the game."]
    row = await db(CharacterQuest.objects.get)()
    assert (row.state, row.stage, row.counts) == ("ACTIVE", 0, [3])
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "q" in s)
        assert state["q"][0][1]["goals"] == [["Kill Meadow Larva", 3, 10]]
        me = server.world.players[character.pk]
        for _ in range(7):
            quests.killed(server.world, me, "meadow_larva")
        await talk(client, person(server, "rhea"), "finish:meadow_trouble")
        await client.until(p.S_STATE, lambda s: "w" in s)
    row = await db(CharacterQuest.objects.get)()
    assert (row.state, row.times_completed) == ("DONE", 1)
    gold = await db(GoldLedger.objects.get)()
    assert (gold.reason, gold.delta) == ("QUEST", 60) and (await db(Character.objects.get)()).gold == 60


@pytest.mark.django_db(transaction=True)
async def test_underground_and_back_after_a_restart(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    character = await db(make_character)(await db(make_account)(), x=8, y=44, level=30, xp=rules.xp_for_level(30))
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        assert [m["name"] for m in client.welcome["maps"]][:4] == ["Rivermeet", "Old Mine", "Old Mine, lower floor", "The Sunken Crypt"]
        await client.send(p.C_MOVE, 1, 0)
        [state] = await client.until(p.S_STATE, lambda s: "a" in s)
        assert state["a"][1:] == [SPAN + 10, 9]
        me = server.world.players[character.pk]
        server.world.teleport(me, SPAN + 18, 54)
        await client.send(p.C_TOUCH, SPAN + 18, 55)
        await client.until(p.S_STATE, lambda s: any("rope" in key.lower() for _, key, *_ in (i for i in s.get("i", ()) if len(i) > 1)))
    row = await db(Character.objects.select_related("map").get)()
    assert (row.map.key, row.x, row.y) == ("mine_upper", 18, 54) and await db(CharacterChest.objects.count)() == 1
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        assert (client.welcome["you"]["x"], client.welcome["you"]["y"]) == (SPAN + 18, 54)
        await client.send(p.C_TOUCH, SPAN + 18, 55)
        assert await client.until(p.S_HINT) == ["It is empty."]
        me = server.world.players[character.pk]
        items.reward(server.world, me, 0, ((server.world.content.items["bone_key"], 1),), "TEST")
        for guard in [m for m in server.world.monsters.values() if m.kind.key == "skeleton_knight" and m.y < SPAN]:
            server.world.remove(guard)  # one of them might stand on the stairs
        server.world.teleport(me, 83, 81)
        await client.send(p.C_MOVE, 1, 4)
        await client.until(p.S_STATE, lambda s: "a" in s and s["a"][1] == 3 * SPAN + 24)
        assert me.y == SPAN + 65
        king = next(m for m in server.world.monsters.values() if m.kind.key == "hollow_king")
        server.world.travel.beaten(king)
        await asyncio.sleep(0.5)
    lockout = await db(DungeonLockout.objects.get)()
    assert lockout.locked_until.timestamp() > time.time() + 3600 * 19
    row = await db(Character.objects.select_related("map").get)()
    assert (row.map.key, row.x, row.y) == ("crypt", 24, 65)
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        assert (client.welcome["you"]["x"], client.welcome["you"]["y"]) == (83, 82)  # that copy is gone


@pytest.mark.django_db(transaction=True)
async def test_promotion_is_stored_at_once(make_account, make_character, enter, unused_tcp_port, api_for):  # noqa: F811
    account = await db(make_account)()
    character = await db(make_character)(account, x=43, y=34, level=20, xp=rules.xp_for_level(20), gold=5000)
    trial = await db(Quest.objects.get)(key="trial_of_ascension")
    await db(CharacterQuest.objects.create)(character=character, quest=trial, state="DONE", times_completed=1)
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        orin = person(server, "orin")
        assert ["promote:warlord", "I want to become a Warlord.", ""] in (await talk(client, orin))["choices"]
        await talk(client, orin, "promote:warlord:yes")
        assert await client.until(p.S_CLASS) == ["warlord"]
        row = await db(Character.objects.select_related("vocation").get)()
        assert (row.vocation.key, row.gold) == ("warlord", 2500)  # and the player is still in the game
        known = await db(lambda: api_for(account).get(f"/api/characters/{character.pk}/hotkeys").json()["spells"])()
        assert {"sunder", "whirlwind"} <= {spell["key"] for spell in known}


def test_every_class_has_weapons_of_its_own(content):
    from apps.world.models import ItemDef

    kinds = {"vanguard": {"SWORD", "AXE", "CLUB"}, "ranger": {"DISTANCE"}, "arcanist": {"MAGIC"}, "warden": {"MAGIC"}, "monk": {"MELEE"}, "necromancer": {"MAGIC"}}
    weapons = list(ItemDef.objects.filter(retired=False, slot="MAIN_HAND"))
    assert all(len(row.vocations) == 1 and row.weapon_skill in kinds[row.vocations[0]] for row in weapons)
    for vocation, skills in kinds.items():
        own = [row for row in weapons if row.vocations == [vocation]]
        assert {row.weapon_skill for row in own} == skills and min(row.level_required for row in own) == 1 and max(row.level_required for row in own) == 1000
    assert all({"arcanist": "Wand", "warden": "Rod", "necromancer": "Scythe"}[row.vocations[0]] in row.name for row in weapons if row.weapon_skill == "MAGIC")
    shots = list(ItemDef.objects.filter(retired=False, slot="AMMO"))
    for ammo in ("ARROW", "BOLT"):
        assert sum(row.ammo == ammo for row in weapons) >= 5 and sum(row.ammo == ammo for row in shots) == 3
    assert all(row.vocations == ["ranger"] for row in shots)
    left = {drop["item"] for monster in sync.read("monsters.json") for drop in monster["loot"]}
    assert {row.key for row in weapons if row.level_required >= 30} <= left, "every strong weapon can be found"


def test_everything_can_be_sold_and_never_for_more_than_it_costs(content):
    from apps.world.models import ItemDef

    assert not ItemDef.objects.filter(retired=False, value=0).exists()
    from apps.world import sync

    for entry in sync.read("world.json")["maps"]:
        for person in entry["npcs"]:
            for row in person.get("sells", []):
                assert row["price"] > ItemDef.objects.get(key=row["item"]).value, (person["key"], row["item"])


def test_every_class_finds_both_kinds_of_leech(content):
    """In the tree, on things to wear, and in gems for any place."""
    from apps.world.models import ItemDef

    gems = [row.gem for row in ItemDef.objects.filter(retired=False) if row.gem]
    for leech in ("LIFE_LEECH", "MANA_LEECH"):
        assert {gem["grade"] for gem in gems if gem["armor"]["effect"] == gem["weapon"]["effect"] == leech} == {1, 2, 3, 4}
        for vocation in ("vanguard", "ranger", "arcanist", "warden", "monk", "necromancer"):
            weapons = [row for row in ItemDef.objects.filter(retired=False, slot="MAIN_HAND") if leech in row.bonuses]
            assert any(not row.vocations or vocation in row.vocations for row in weapons), (leech, vocation)
