import json

import pytest
from django.core.management import call_command

from apps.world.models import ContentRevision, ItemDef, MonsterDef, MonsterSpawn, Npc


@pytest.fixture
def studio(own_content, make_account, api_for):
    account = make_account("editor")
    call_command("role", "Editor", "EDITOR", verbosity=0)
    account.refresh_from_db()
    return api_for(account)


def monster(studio, key):
    return next(m for m in studio.get("/api/studio").json()["monsters"] if m["value"]["key"] == key)


def save(studio, entry, version, key=None):
    return studio.put(f"/api/studio/monsters/{key or entry['key']}", {"value": entry, "version": version}, format="json")


def files(folder):
    return {path.name: path.read_bytes() for path in folder.rglob("*.json")}


def test_only_editors_get_in(own_content, make_account, api_for):
    for client, expected in ((api_for(), 401), (api_for(make_account("player")), 403)):
        for method, path in (
            ("get", ""), ("put", "/monsters/x"), ("post", "/monsters"), ("delete", "/monsters/goblin"), ("put", "/classes/ranger"), ("put", "/items/x"), ("delete", "/items/arrow"),
            ("get", "/maps/starter"), ("put", "/maps/starter"), ("delete", "/maps/starter"), ("put", "/quests/x"), ("delete", "/quests/x"), ("post", "/generate"), ("post", "/estimate"),
        ):  # fmt: skip
            assert getattr(client, method)(f"/api/studio{path}", {}, format="json").status_code == expected, path


def test_editing_a_monster_changes_files_and_database(studio, own_content, settings):
    found, before = monster(studio, "goblin"), ContentRevision.current()
    entry = found["value"] | {"hp_max": 999, "look": {"sprite": "goblin", "tint": "#FF0000", "strength": 50}}
    reply = save(studio, entry, found["version"])
    assert reply.status_code == 200
    assert MonsterDef.objects.get(key="goblin").hp_max == 999
    assert json.loads((own_content / "monsters.json").read_text("utf-8"))[3]["hp_max"] == 999
    assert ContentRevision.current() != before
    assert len(list(settings.CONTENT_BACKUP_DIR.iterdir())) == 1
    assert save(studio, entry, found["version"]).status_code == 409  # made from the old version
    assert save(studio, entry, reply.json()["version"]).status_code == 200


def test_a_generated_boss_can_be_saved_and_deleted(studio):
    drafts = studio.post("/api/studio/generate", {"level": 30, "boss": True, "seed": 4}, format="json").json()
    assert len({d["value"]["key"] for d in drafts}) == 6 and drafts[0]["estimate"]["kill_seconds"] > 0
    boss = drafts[0]["value"]
    assert save(studio, boss, None).status_code == 200
    assert save(studio, boss, None).status_code == 409  # the key is taken now
    assert MonsterDef.objects.get(key=boss["key"]).is_boss
    assert studio.delete(f"/api/studio/monsters/{boss['key']}").status_code == 204
    assert not MonsterDef.objects.filter(key=boss["key"]).exists()


@pytest.mark.parametrize(
    "change",
    [
        {"look": {"sprite": "nope"}}, {"look": {"sprite": "goblin", "scale": 9000}}, {"hp_max": 0}, {"hp_max": "x"}, {"hp_max": 10**30},
        {"abilities": []}, {"abilities": [5]}, {"abilities": [{"key": "a"}]}, {"resist": {"WATER": 5}}, {"resist": []}, {"surprise": 1},
        {"phases": [{"below": 50}]}, {"aggro_range": 500}, {"step_ms": 1}, {"name": ""}, {"name": 5}, {"level": None},
    ],
)  # fmt: skip
def test_invalid_changes_leave_everything_as_it_was(studio, own_content, change):
    found, before, revision = monster(studio, "goblin"), files(own_content), ContentRevision.current()
    reply = save(studio, found["value"] | change, found["version"])
    assert reply.status_code == 400 and reply.json()["detail"]
    assert files(own_content) == before and ContentRevision.current() == revision
    assert MonsterDef.objects.get(key="goblin").hp_max == 140


def test_keys_cannot_point_elsewhere(studio):
    entry = monster(studio, "goblin")["value"]
    for key in ("Goblin", "a b", "..", "x-y"):
        assert save(studio, entry | {"key": key}, None, key).status_code in (400, 404)
    assert save(studio, entry | {"key": "other"}, None, "goblin").status_code == 400


def test_monsters_in_use_stay(studio):
    assert "appears on the map" in studio.delete("/api/studio/monsters/goblin").json()["detail"]
    assert "summons" in studio.delete("/api/studio/monsters/ember_whelp").json()["detail"]


def test_editing_a_class(studio, api_for):
    found = next(c for c in studio.get("/api/studio").json()["classes"] if c["value"]["key"] == "ranger")
    url = "/api/studio/classes/ranger"
    put = lambda value, version: studio.put(url, {"value": value, "version": version}, format="json")  # noqa: E731
    assert put(found["value"] | {"hp_per_level": 11}, found["version"]).status_code == 200
    assert next(v for v in studio.get("/api/vocations").json() if v["key"] == "ranger")["hp_per_level"] == 11
    assert put(found["value"], found["version"]).status_code == 409
    current = next(c for c in studio.get("/api/studio").json()["classes"] if c["value"]["key"] == "ranger")
    for bad in ({"starting_items": [{"item": "nope", "quantity": 1}]}, {"base_attributes": {}}, {"skill_factors": {}}, {"look": None}, {"tier": 2}, {"starting_items": None}):
        assert put(current["value"] | bad, current["version"]).status_code == 400, bad
    assert put({}, current["version"]).status_code == 400


def test_editing_the_map(studio, own_content):
    document = studio.get("/api/studio/maps/starter").json()
    value, version = document["value"], document["version"]
    put = lambda changed: studio.put("/api/studio/maps/starter", {"value": value | changed, "version": version}, format="json")  # noqa: E731
    before = files(own_content)
    town = value["towns"][0]
    objects = list(value["map"]["objects"])
    objects[town["y"] * 96 + town["x"]] = value["map"]["palette"].index("oak")
    spawn = value["spawns"][0]
    for bad in (
        {"map": value["map"] | {"objects": objects}},  # a tree where players come back to life
        {"map": value["map"] | {"ground": [0]}}, {"map": value["map"] | {"palette": ["", "lava"]}}, {"map": None}, {"map": {}},
        {"towns": []}, {"towns": None}, {"towns": [town | {"name": "Elsewhere"}]}, {"towns": [town | {"x": 90}]}, {"zones": []},
        {"spawns": [spawn | {"monster": "nope"}]}, {"spawns": [spawn | {"x": 48, "y": 46, "radius": 1}]}, {"spawns": [spawn | {"amount": 0}]},
        {"zones": [value["zones"][0] | {"x2": 5000}]}, {"extra": 1},
    ):  # fmt: skip
        reply = put(bad)
        assert reply.status_code == 400 and reply.json()["detail"], bad
    assert files(own_content) == before

    objects[town["y"] * 96 + town["x"]] = 0
    objects[0] = value["map"]["palette"].index("oak")
    reply = put({"map": value["map"] | {"objects": objects}, "spawns": [spawn]})
    assert reply.status_code == 200 and MonsterSpawn.objects.filter(map__key="starter").count() == 1
    assert put({}).status_code == 409


def test_generator_refuses_nonsense(studio):
    for body in ({}, {"level": 0, "boss": True}, {"level": "5", "boss": True}, {"level": 5, "boss": False, "theme": "cars"},
                 {"level": 5, "boss": False, "count": 500}, {"level": 5, "boss": False, "seed": -1}, []):  # fmt: skip
        assert studio.post("/api/studio/generate", body, format="json").status_code == 400, body
    for value in (None, {}, {"level": 1, "hp_max": 1, "abilities": [1]}):
        assert studio.post("/api/studio/estimate", {"value": value}, format="json").status_code == 400


# ------------------------------------------------------------------- items


def item(studio, key):
    return next(i for i in studio.get("/api/studio").json()["items"] if i["value"]["key"] == key)


def save_item(studio, entry, version):
    return studio.put(f"/api/studio/items/{entry['key']}", {"value": entry, "version": version}, format="json")


def test_editing_items(studio):
    found = item(studio, "mace")
    reply = save_item(studio, found["value"] | {"attack": 21, "bonuses": {"STRENGTH": 3, "LUCK": 0}}, found["version"])
    assert reply.status_code == 200
    shown = next(i for i in studio.get("/api/items").json() if i["key"] == "mace")
    assert (shown["attack"], shown["bonuses"]) == (21, {"STRENGTH": 3})
    new = {"key": "crown", "name": "Crown", "sprite": "crown", "kind": "EQUIPMENT", "slot": "HEAD", "armor": 2, "value": 5000}
    assert save_item(studio, new, None).status_code == 200
    assert save_item(studio, new, None).status_code == 409
    assert studio.delete("/api/studio/items/crown").status_code == 204
    assert ItemDef.objects.get(key="crown").retired  # somebody may own one
    assert "wearing" not in save_item(studio, new, None).json()
    assert not ItemDef.objects.get(key="crown").retired


@pytest.mark.parametrize(
    "change",
    [
        {"slot": "RING"}, {"kind": "GOODS"}, {"sprite": "nope"}, {"attack": -1}, {"attack": "x"}, {"attack": 10**9}, {"max_stack": 50},
        {"bonuses": {"CHARM": 1}}, {"bonuses": {"LUCK": 9999}}, {"bonuses": {"LUCK": "1"}}, {"bonuses": None}, {"resist": {"FIRE": 100}},
        {"vocations": ["king"]}, {"vocations": "ranger"}, {"vocations": [["ranger"]]}, {"weapon_skill": "SHIELDING"}, {"weapon_skill": ""},
        {"ammo": "ARROW"}, {"element": "WATER"}, {"room": 5}, {"use": {"effect": "HEAL", "power": 5}}, {"surprise": 1}, {"name": ""},
        {"attack_range": 50}, {"level_required": 0}, {"value": None}, {"two_handed": "maybe"},
    ],
)  # fmt: skip
def test_invalid_items_change_nothing(studio, own_content, change):
    found, before = item(studio, "mace"), files(own_content)
    reply = save_item(studio, found["value"] | change, found["version"])
    assert reply.status_code == 400 and reply.json()["detail"], change
    assert files(own_content) == before and ItemDef.objects.get(key="mace").attack == found["value"]["attack"]


@pytest.mark.parametrize(
    "use",
    [None, [], {}, {"effect": "HASTE", "power": 1}, {"effect": "HEAL"}, {"effect": "HEAL", "power": 0}, {"effect": "HEAL", "power": 5, "x": 1},
     {"effect": "DAMAGE", "power": 5, "target": "SINGLE"}, {"effect": "HEAL", "power": 5, "cooldown_ms": 0}],
)  # fmt: skip
def test_invalid_potions(studio, use):
    found = item(studio, "health_potion")
    assert save_item(studio, found["value"] | {"use": use}, found["version"]).status_code == 400


def test_items_in_use_stay(studio):
    for key, reason in (("training_sword", "every new Vanguard"), ("worm", "Meadow Larva leaves"), ("travel_backpack", "Brann sells")):
        reply = studio.delete(f"/api/studio/items/{key}")
        assert reply.status_code == 409 and reason in reply.json()["detail"]


def test_loot_is_checked(studio):
    found = monster(studio, "goblin")
    entry = {"item": "worm", "chance_ppm": 5000, "quantity_min": 1, "quantity_max": 2}
    for bad in ({"item": "nope"}, {"chance_ppm": 0}, {"chance_ppm": 1_000_001}, {"quantity_min": 3}, {"quantity_max": "2"}, {"item": None}):
        assert save(studio, found["value"] | {"loot": [entry | bad]}, found["version"]).status_code == 400, bad
    assert save(studio, found["value"] | {"gold_min": 9, "gold_max": 1}, found["version"]).status_code == 400
    assert save(studio, found["value"] | {"loot": [entry]}, found["version"]).status_code == 200


def test_editing_townspeople(studio):
    document = studio.get("/api/studio/maps/starter").json()
    value, version = document["value"], document["version"]
    put = lambda npcs: studio.put("/api/studio/maps/starter", {"value": value | {"npcs": npcs}, "version": version}, format="json")  # noqa: E731
    smith, town = value["npcs"][0], value["towns"][0]
    for bad in (
        {"x": town["x"], "y": town["y"]}, {"x": 0, "y": 0, "look": {"sprite": "nope"}}, {"x": -5}, {"x": "x"}, {"direction": 9},
        {"sells": [{"item": "nope", "price": 5}]}, {"sells": [{"item": "mace", "price": 1}]},  # cheaper than merchants pay
        {"sells": [{"item": "mace", "price": 500}] * 2}, {"sells": None}, {"key": value["npcs"][1]["key"]}, {"name": ""},
        {"x": value["npcs"][1]["x"], "y": value["npcs"][1]["y"]},
    ):  # fmt: skip
        reply = put([smith | bad, *value["npcs"][1:]])
        assert reply.status_code == 400 and reply.json()["detail"], bad
    assert "names somebody" in put([smith]).json()["detail"]  # quests need the others
    assert put([smith | {"sells": [{"item": "mace", "price": 500}]}, *value["npcs"][1:]]).status_code == 200
    assert Npc.objects.get(key=smith["key"]).sells.get().price == 500


def test_generated_monsters_leave_real_items(studio):
    for level, boss in ((1, False), (8, False), (20, True), (90, True)):
        for draft in studio.post("/api/studio/generate", {"level": level, "boss": boss, "seed": 9}, format="json").json():
            assert draft["value"]["gold_max"] >= draft["value"]["gold_min"] > 0
            assert level > 25 or draft["value"]["loot"]
        assert save(studio, draft["value"], None).status_code == 200


@pytest.mark.parametrize(
    ("file", "change", "problem"),
    [
        ("bestiary", lambda r: r["creatures"][0].update(from_level=2), "begins at level 1"),
        ("bestiary", lambda r: r["creatures"][1].update(kills=[5, 5, 9]), "more kills than the one before"),
        ("bestiary", lambda r: r["bosses"][0].update(points=[1, 2]), "there must be 3 to 3"),
        ("bestiary", lambda r: r["marks"][0].update(effect="FLY"), "choose what it does"),
        ("bestiary", lambda r: r["marks"].append(r["marks"][0]), "the same key"),
        ("bestiary", lambda r: r.update(loot_most=1), "most a favorite leaves"),
        ("bestiary", lambda r: r.pop("second"), "check the field second"),
        ("echoes", lambda r: r["groups"][0].update(strain="nonsense"), "does not exist"),
        ("echoes", lambda r: r["groups"][0]["waves"][0].update(after=10_000), "when a wave comes"),
        ("echoes", lambda r: r.update(groups=[]), "there must be 1 to 8"),
        ("echoes", lambda r: r["warden"].update(aura="violet"), ""),
        ("echoes", lambda r: r["warden"].update(health=1), "health"),
    ],
)
def test_rules_for_hunting(studio, file, change, problem):
    rules = studio.get("/api/studio").json()[file]
    bad = json.loads(json.dumps(rules))
    change(bad["value"])
    answer = studio.put(f"/api/studio/{file}", bad, format="json")
    assert answer.status_code == 400 and problem in answer.content.decode()
    assert studio.put(f"/api/studio/{file}", rules, format="json").status_code == 200
