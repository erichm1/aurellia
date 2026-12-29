"""Elite and infernal monsters."""

import json

import pytest
from helpers import ITEMS, ability, add_monster, kind, make_player, make_world, run

from apps.world import sync
from game import combat
from game.content import LootDef, SpawnDef, StrainDef
from game.creatures import Monster


def strain(**extra) -> StrainDef:
    values = {
        "key": "elite", "name": "Elite", "chance": 1.0, "from_level": 1, "damage": 3.0, "health": 3.0, "xp": 4.0, "gold": 5.0, "loot": 3.0,
        "rolls": 2, "scale": 120, "aura": "#ffcc00", "lifetime": 0.0, "announce": False,
    } | extra  # fmt: skip
    return StrainDef(**values)


def joined(world, id, x, y):
    me = make_player(id, x, y)
    world.add(me)
    return me


def appear(world, definition, form) -> Monster:
    world.conjure(definition, 20, 20, 1, form)
    return next(reversed(world.monsters.values()))


def test_three_times_the_health_and_damage():
    world, plain = make_world(), kind(hp=100)
    monster = appear(world, plain, strain())
    assert (monster.name, monster.max_hp, monster.hp) == (f"Elite {plain.name}", 300, 300)
    assert monster.look["aura"] == "#ffcc00" and monster.look["scale"] == 120
    assert monster.describe()["strain"] == ["Elite", 3.0]
    hits = []
    for attacker in (add_monster(world, 5, 5, hp=100), monster, appear(world, plain, strain(damage=10.0))):
        me = joined(world, len(hits) + 1, 30, 30)
        me.max_hp = me.hp = 100_000
        combat.hurt_player(world, me, 200, "PHYSICAL", attacker)
        hits.append(100_000 - me.hp)
        world.remove(me)
    assert hits[1] == pytest.approx(3 * hits[0], abs=2) and hits[2] == pytest.approx(10 * hits[0], abs=5)


def test_more_experience_gold_and_loot():
    found = {}
    for form in (None, strain()):
        world = make_world(items=ITEMS)
        definition = kind(hp=10, xp=50, gold=(100, 100), loot=(LootDef(ITEMS[0], 1.0, (1, 1)),))
        world.conjure(definition, 20, 20, 1, form)
        monster = next(iter(world.monsters.values()))
        me = joined(world, 1, monster.x + 1, monster.y)
        before = me.xp, me.gold, len(me.carried())
        combat.hurt_monster(world, monster, 100_000, "PHYSICAL", me)
        found[form and form.name] = me.xp - before[0], me.gold - before[1], len(me.carried()) - before[2]
    assert found["Elite"] == (4 * found[None][0], 500, 3) and found[None][1:] == (100, 1)


def test_bosses_and_weak_monsters_stay_ordinary():
    world = make_world()
    world.content.strains = (strain(from_level=5),)
    assert world._strain(kind(level=5)) is world.content.strains[0]
    assert world._strain(kind(level=4)) is None
    assert world._strain(kind(level=50, boss=True)) is None
    assert world._strain(kind(level=50, xp=0)) is None


def test_the_rarest_is_tried_first_and_chances_are_kept():
    world = make_world()
    world.content.strains = (strain(chance=0.2), strain(key="infernal", name="Infernal", chance=0.02))
    seen = [world._strain(kind()) for _ in range(20_000)]
    assert sum(s is not None and s.key == "infernal" for s in seen) == pytest.approx(400, rel=0.2)
    assert sum(s is not None and s.key == "elite" for s in seen) == pytest.approx(3920, rel=0.1)


def test_leaves_when_nobody_fights_it_and_an_ordinary_one_can_take_its_place():
    definition = kind()
    world = make_world()
    world.content.strains = (strain(key="infernal", name="Infernal", lifetime=20.0, announce=True),)
    world._respawns.append((0.0, SpawnDef(definition, 20, 20, 2, 1, 5.0)))
    run(world, 2)
    (monster,) = world.monsters.values()
    assert any("An Infernal" in text for text in world.notices)
    monster.threat[1] = 5.0  # a fight keeps it
    world.content.strains = ()
    run(world, 25)
    assert monster.id in world.monsters
    monster.threat.clear()
    run(world, 8)
    assert monster.id not in world.monsters
    assert [m.strain for m in world.monsters.values()] == [None]


def test_heals_itself_as_much_more():
    from game import ai

    world = make_world()
    monster = appear(world, kind(hp=1000), strain())
    monster.hp = 1000
    healing = ability(kind="HEAL", power=(50, 50))
    ai._perform(world, monster, joined(world, 1, 25, 25), healing)
    assert monster.hp == 1150


@pytest.mark.django_db
def test_content_and_mistakes_in_it(own_content):
    file = own_content / "strains.json"
    data = json.loads(file.read_text("utf-8"))
    by_key = {s["key"]: s for s in data["strains"]}
    assert (by_key["elite"]["damage"], by_key["elite"]["health"]) == (300, 300)
    assert (by_key["infernal"]["damage"], by_key["infernal"]["health"]) == (1000, 1000)
    sync.publish()
    for change in ({"damage": 50}, {"aura": "red"}, {"name": ""}, {"chance_bp": 9000}, {"extra": 1}, {"announce": "yes"}, {"key": "infernal"}):
        broken = json.loads(json.dumps(data))
        broken["strains"][0] |= change
        file.write_text(json.dumps(broken), "utf-8")
        with pytest.raises(sync.ContentError):
            sync.publish()


@pytest.mark.django_db
def test_studio_saves_them(own_content, make_account, api_for):
    from django.core.management import call_command

    account = make_account("editor")
    call_command("role", "Editor", "EDITOR", verbosity=0)
    studio = api_for(account)
    entry = studio.get("/api/studio").json()["strains"]
    entry["value"]["strains"][0]["chance_bp"] = 777
    assert studio.put("/api/studio/strains", entry, format="json").status_code == 200
    assert json.loads((own_content / "strains.json").read_text("utf-8"))["strains"][0]["chance_bp"] == 777
    assert studio.put("/api/studio/strains", entry, format="json").status_code == 409
