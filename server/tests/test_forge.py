"""Tiers and enchantments."""

import json
import random

import pytest

from apps.world.models import GameRules
from game import combat, forge, items
from game import protocol as p
from game.content import EnchantDef, EnchantLevel, ForgeDef, TierDef, Workshop
from game.gear import BAG, WORN
from tests.helpers import FIGHTER, GEM, SWORD, ability, add_monster, events, item_kind, make_player, make_world, npc_kind, run, spell
from tests.test_studio import files, studio  # noqa: F401

DUST, CORE = item_kind("dust", stack=100, value=1), item_kind("core", stack=100, value=1)
BLADE = item_kind("blade", "MAIN_HAND", attack=20, weapon_skill="SWORD", value=10, tier_class=1, enchant_slots=2)
SABRE = item_kind("sabre", "MAIN_HAND", attack=30, weapon_skill="SWORD", tier_class=1, enchant_slots=1)
COAT = item_kind("coat", "CHEST", armor=10, tier_class=2, enchant_slots=1)
HAT = item_kind("hat", "HEAD", tier_class=2)
RULES = ForgeDef(
    dust=DUST, core=CORE, most=(3, 4, 4, 4), cost=(1, 5, 9, 9),
    tiers=tuple(TierDef(gold=100 * n, dust=n, power=10 * n, effect=100.0 if n == 4 else 0.0) for n in range(1, 5)),
)  # fmt: skip


def enchantment(key, effect, target="", slots=("MAIN_HAND",), values=(10, 20, 30), hours=1):
    levels = tuple(EnchantLevel(value, 50 * n, ((GEM, n),)) for n, value in enumerate(values, 1))
    return EnchantDef(key, key.title(), frozenset(slots), effect, target, hours, levels)


ENCHANTS = {
    e.key: e
    for e in (
        enchantment("leech", "LIFE_LEECH"), enchantment("flame", "DAMAGE", "FIRE"), enchantment("edge", "CRIT", values=(90,)),
        enchantment("ward", "RESIST", "FIRE", ("CHEST",)), enchantment("hand", "SKILL", "SWORD"), enchantment("vigor", "ATTRIBUTE", "VITALITY"),
        enchantment("wind", "SPEED"), enchantment("sip", "MANA_LEECH"),
    )
}  # fmt: skip
KINDS = (DUST, CORE, BLADE, SABRE, COAT, HAT, GEM, SWORD)


def start(*bag, chance=50, wearing=(), seed=1, **player):
    workshop = Workshop(ForgeDef(**{f: getattr(RULES, f) for f in ForgeDef.__slots__} | {"chance": chance}), ENCHANTS)
    people = [npc_kind("smith", 6, 5, smith=True), npc_kind("witch", 5, 6, enchanter=True)]
    world = make_world(items=KINDS, npcs=people, workshop=workshop, seed=seed)
    me = make_player(1, 5, 5, bag=bag, wearing=wearing, workshop=workshop, **{"gold": 10_000} | player)
    world.add(me)
    world.tick(1.0)
    ids = {npc.kind.key: npc.id for npc in world.npc_at.values()}
    return world, me, ids["smith"], ids["witch"]


def bag(me):
    return sorted((i.kind.key, i.quantity, i.tier) for i in me.places[BAG].values())


def at(me, slot, place=BAG):
    return me.places[place][slot]


# -------------------------------------------------------------------- tiers


def test_fusion_that_works():
    world, me, smith, _ = start((BLADE, 1), (BLADE, 1), (DUST, 5), chance=100)
    first, second = at(me, 0), at(me, 1)
    assert forge.fuse(world, me, smith, first.id, second.id, False, False) is None
    assert bag(me) == [("blade", 1, 1), ("dust", 4, 0)] and me.gold == 9_900
    assert first.tier == 1 and first.name == "Blade (tier 1)"
    assert events(me, p.E_FORGED)[0][0] is True
    batch = world.journal.take(world.now, everything=True)
    assert second.id in batch.removed
    assert {row[1] for row in batch.item_log} == {"FORGE"}


@pytest.mark.parametrize(("tier", "saves", "left"), [(0, 0, [0]), (2, 0, [1, 2]), (0, 100, [0, 0]), (2, 100, [2, 2])])
def test_fusion_that_fails(tier, saves, left):
    world, me, smith, _ = start((BLADE, 1), (BLADE, 1), (DUST, 9), (CORE, 5), chance=0)
    rules = {f: getattr(RULES, f) for f in ForgeDef.__slots__} | {"chance": 0, "core_saves": saves}
    world.content.workshop = Workshop(ForgeDef(**rules), ENCHANTS)
    for slot in (0, 1):
        at(me, slot).tier = tier
    assert forge.fuse(world, me, smith, at(me, 0).id, at(me, 1).id, False, True) is None
    assert sorted(i.tier for i in me.places[BAG].values() if i.kind is BLADE) == left
    assert ("core", 4, 0) in bag(me) and events(me, p.E_FORGED)[0][0] is False


def test_the_odds_are_what_we_say():
    for luck, expected in ((False, 0.5), (True, 0.65)):
        world, me, smith, _ = start((BLADE, 1), (DUST, 100), (CORE, 100), gold=10**9)
        world.rng, worked = random.Random(5), 0
        for _ in range(2000):
            me.places[BAG].clear()
            for kind in (BLADE, BLADE, DUST, CORE):
                items.grant(world, me, kind, 1, False, "test")
            a, b = (i for i in me.places[BAG].values() if i.kind is BLADE)
            me.events.clear()
            assert forge.fuse(world, me, smith, a.id, b.id, luck, False) is None
            worked += events(me, p.E_FORGED)[0][0]
        assert abs(worked / 2000 - expected) < 0.04


def test_what_cannot_be_fused():
    world, me, smith, witch = start((BLADE, 1), (BLADE, 1), (SABRE, 1), (SWORD, 1), (SWORD, 1), (DUST, 2), (BLADE, 1, True), wearing=(BLADE,))
    before, gold = bag(me), me.gold
    a, b, sabre, s1, s2, _, test = (at(me, slot) for slot in range(7))
    worn = at(me, 3, WORN)

    def fuse(x, y, npc=smith, luck=False):
        return forge.fuse(world, me, npc, x.id, y.id, luck, False)

    assert fuse(a, a) == "Choose two different items."
    assert fuse(a, sabre) == "Fusion needs two of the same item, of the same tier."
    assert fuse(s1, s2) == "Sword cannot reach a higher tier."
    assert fuse(a, worn) == "Put both items into your backpack."
    assert fuse(a, test) == "Test items only go together with test items."
    assert fuse(a, b, witch) == "Witch cannot do that."
    assert fuse(a, b, 999)
    assert fuse(a, b, luck=True) == "You need 1x Core, and you carry 0."
    a.tier = 1
    assert fuse(a, b).startswith("Fusion needs")
    b.tier = 1
    me.gold = 10
    assert "you carry 10" in fuse(a, b)
    me.gold = gold
    a.tier = b.tier = 3
    assert fuse(a, b) == "Blade cannot reach a higher tier."
    a.tier = b.tier = 0
    assert bag(me) == before and me.gold == gold


def test_transfer():
    world, me, smith, _ = start((BLADE, 1), (SABRE, 1), (COAT, 1), (DUST, 9), (CORE, 2))
    blade, sabre, coat = (at(me, slot) for slot in range(3))
    move = lambda a, b: forge.transfer(world, me, smith, a.id, b.id)  # noqa: E731
    blade.tier = 1
    assert move(blade, sabre) == "Only items of tier 2 or higher can give their tier away."
    blade.tier = 3
    assert move(blade, coat) == "Both items must be of the same class."
    assert move(blade, sabre) is None
    assert bag(me) == [("coat", 1, 0), ("core", 1, 0), ("dust", 7, 0), ("sabre", 1, 2)] and me.gold == 9_800
    assert move(sabre, sabre) == "Choose two different items."


def test_a_tier_makes_you_stronger():
    world, me, *_ = start(wearing=(BLADE, COAT, HAT))
    assert (me.weapon.attack, me.gear_armor, me.powers) == (20, 10, {})
    at(me, 3, WORN).tier, at(me, 4, WORN).tier, at(me, 0, WORN).tier = 2, 4, 4
    me.recompute()
    assert (me.weapon.attack, me.gear_armor) == (24, 14)
    assert me.powers == {"DEADLY": 0.0, "DODGE": 100.0, "CLARITY": 100.0}
    me.places[WORN][3].tier = 15  # there used to be more tiers
    me.recompute()
    assert me.weapon.attack == 28


def test_dodging_and_clarity():
    world, me, *_ = start(wearing=(BLADE, COAT, HAT))
    at(me, 4, WORN).tier = at(me, 0, WORN).tier = 4
    me.recompute()
    add_monster(world, 5, 4, abilities=(ability(power=(50, 50)),), hp=10**6)
    run(world, 6)
    assert me.hp == me.max_hp
    world.content.spells[1] = spell(cooldown=8.0, target="AROUND", size=1)
    assert world.cast(me, 1, None) is None
    assert events(me, p.E_COOLDOWN)[0][1] == 4000


def test_improved_items_are_never_mixed_up_or_spent():
    world, me, smith, _ = start((BLADE, 1), (BLADE, 1))
    at(me, 0).tier = 2
    assert items.spare(me, BLADE) == 1
    items.spend(world, me, BLADE, 1, "op", "QUEST")
    assert bag(me) == [("blade", 1, 2)]
    shop = make_world(items=KINDS, npcs=[npc_kind("shop", 6, 5, buys=True)])
    shop.add(me)
    [npc] = shop.npc_at.values()
    before = me.gold
    assert items.sell(shop, me, npc.id, at(me, 0).id, 1) is None  # who wants to can sell it, for the price of a plain one
    assert me.gold == before + BLADE.value and not bag(me)


# ------------------------------------------------------------- enchantments


def test_enchanting():
    world, me, _, witch = start((BLADE, 1), (GEM, 9), (COAT, 1))
    blade, _, coat = (at(me, slot) for slot in range(3))
    put = lambda item, key, level: forge.enchant(world, me, witch, item.id, key, level)  # noqa: E731
    assert put(blade, "leech", 1) is None
    assert blade.enchants == [["leech", 1, 3600]] and me.gold == 9_950 and items.spare(me, GEM) == 8
    assert put(blade, "ward", 1) == "Ward does not work on Blade."
    assert put(blade, "leech", 3) is None  # a stronger one replaces it
    assert put(blade, "leech", 1) == "A stronger one is already on it."
    assert put(blade, "flame", 1) is None
    assert put(blade, "edge", 1) == "Blade cannot hold more enchantments. Take one off first."
    assert put(blade, "edge", 2) == put(blade, "nonsense", 1) == "There is no such enchantment."
    assert put(blade, "leech", 0) is None and put(blade, "leech", 0) == "It does not have that enchantment."
    assert [e[0] for e in blade.enchants] == ["flame"]
    assert put(coat, "ward", 3) is None
    items.equip(world, me, coat)
    assert me.resist == {"FIRE": 30}
    assert put(coat, "ward", 0) is None and me.resist == {}  # also while it is worn


def test_what_enchantments_do():
    world, me, *_ = start(wearing=(BLADE,))
    before = me.step_ms(), me.max_hp, me.skill("SWORD")
    blade = at(me, 3, WORN)
    blade.enchants = [["wind", 1, 9], ["vigor", 3, 9], ["hand", 2, 9], ["flame", 2, 9], ["gone", 1, 9], ["edge", 3, 9]]
    me.recompute()
    assert me.step_ms() < before[0] and me.max_hp > before[1] and me.skill("SWORD") == before[2] + 20
    assert me.added_damage == {"FIRE": 20} and set(me.powers) == {"SPEED"}  # what is no longer in the game does nothing
    assert me.skills["SWORD"].level == before[2]


def test_leeching():
    world, me, *_ = start(wearing=(BLADE,))
    at(me, 3, WORN).enchants = [["leech", 3, 999], ["sip", 2, 999]]
    me.recompute()
    me.hp = me.mp = 1
    me.vocation = FIGHTER
    world.set_target(me, add_monster(world, 5, 4, abilities=(), aggro_range=0, leash_range=99, hp=10**6).id)
    run(world, 0.2)
    assert me.hp > 1 and me.mp > 1


def test_the_client_is_told_what_was_leeched():
    world, me, *_ = start(wearing=(BLADE,))
    at(me, 3, WORN).enchants = [["leech", 3, 999], ["sip", 2, 999]]
    me.recompute()
    me.hp = me.mp = 1
    combat._leech(world, me, 100)
    combat._leech(world, me, 100)  # another one hit by the same spell
    given = me.leeched[:]
    assert all(value > 0 for value in given)
    [told] = [event for event in world.take_update(me)["e"] if event[0] == p.E_LEECH]
    assert list(told[1:]) == given and me.leeched == [0, 0]
    combat._leech(world, me, 100)
    assert p.E_LEECH not in [event[0] for event in world.take_update(me).get("e", ())]  # not again at once
    world.now += 1
    assert p.E_LEECH in [event[0] for event in world.take_update(me)["e"]]


def test_they_wear_off_only_in_a_fight():
    world, me, *_ = start(wearing=(BLADE,))
    blade = at(me, 3, WORN)
    blade.enchants = [["wind", 1, 4], ["leech", 1, 500]]
    me.recompute()
    run(world, 10)
    assert blade.enchants[0][2] == 4  # resting
    world.set_target(me, add_monster(world, 5, 4, abilities=(), aggro_range=0, leash_range=99, hp=10**6).id)
    run(world, 8)
    assert [e[0] for e in blade.enchants] == ["leech"] and 480 < blade.enchants[0][2] < 500
    assert "SPEED" not in me.powers and ("Wind on your Blade has worn off.",) in events(me, p.E_NOTE)
    world.journal.take(world.now, everything=True)
    world.remove(me)
    [row] = [row for row in world.journal.take(world.now, everything=True).items if row[0] == blade.id]
    assert row[-2] == blade.enchants


def test_nothing_is_ever_copied_or_lost_at_the_workshop():
    """Random, also senseless, requests: gold and materials only leave when something happens, and no item appears twice."""
    world, me, smith, witch = start((BLADE, 1), (BLADE, 1), (BLADE, 1), (SABRE, 1), (DUST, 60), (CORE, 9), (GEM, 10))
    rng = random.Random(3)
    for _ in range(3000):
        own = [i for place in me.places for i in place.values()]
        a, b = rng.choice(own), rng.choice(own)
        before = me.gold, len(own), [(i.id, i.quantity, i.tier, [e[:2] for e in i.enchants]) for i in own]
        match rng.randrange(5):
            case 0:
                problem = forge.fuse(world, me, smith, a.id, b.id, rng.random() < 0.3, rng.random() < 0.3)
            case 1:
                problem = forge.transfer(world, me, smith, a.id, b.id)
            case 2:
                problem = forge.enchant(world, me, witch, a.id, rng.choice([*ENCHANTS, "x"]), rng.randrange(4))
            case 3:
                problem = items.move(world, me, a.id, rng.choice((BAG, WORN)), -1, 0)
            case _:
                if len(me.places[BAG]) < 6:
                    items.grant(world, me, rng.choice((BLADE, SABRE, DUST, GEM)), 1, False, "test")
                continue
        now = [i for place in me.places for i in place.values()]
        if problem:
            assert before == (me.gold, len(now), [(i.id, i.quantity, i.tier, [e[:2] for e in i.enchants]) for i in now])
        assert me.gold >= 0 and len({i.id for i in now}) == len(now)
        assert all(0 <= i.tier <= 3 and len(i.enchants) <= i.kind.enchant_slots and i.quantity > 0 for i in now)


# ------------------------------------------------------------------- studio


def test_studio_changes_tiers(studio, own_content):  # noqa: F811
    found = studio.get("/api/studio").json()["forge"]
    put = lambda value, version: studio.put("/api/studio/forge", {"value": value, "version": version}, format="json")  # noqa: E731
    value = found["value"] | {"tiers": found["value"]["tiers"][:6], "most": [1, 2, 3, 6]}
    reply = put(value, found["version"])
    assert reply.status_code == 200 and len(GameRules.of("forge")["tiers"]) == 6
    assert studio.get("/api/workshop").json()["forge"]["most"] == [1, 2, 3, 6]
    assert put(value, found["version"]).status_code == 409
    before, version = files(own_content), reply.json()["version"]
    for wrong in (
        {"tiers": []}, {"tiers": [{"gold": 1}]}, {"chance": 101}, {"most": [1, 2, 3]}, {"most": [1, 2, 3, 7]}, {"dust": "nope"},
        {"dust": "star_core"}, {"cost": [0, 1, 1, 1]}, {"surprise": 1}, {"tiers": None}, {"core": []},
    ):  # fmt: skip
        reply = put(value | wrong, version)
        assert reply.status_code == 400 and reply.json()["detail"], wrong
    assert files(own_content) == before



def test_studio_makes_enchantments(studio, own_content):  # noqa: F811
    put = lambda value, version: studio.put(f"/api/studio/enchants/{value['key']}", {"value": value, "version": version}, format="json")  # noqa: E731
    step = {"value": 5, "gold": 10, "items": [{"item": "worm", "quantity": 3}]}
    new = {"key": "luck", "name": "Luck", "sprite": "leaf", "slots": ["HEAD"], "effect": "ATTRIBUTE", "target": "LUCK", "hours": 5, "levels": [step]}
    assert put(new, None).status_code == 200
    found = next(e for e in studio.get("/api/studio").json()["enchants"] if e["value"]["key"] == "luck")
    assert any(e["key"] == "luck" for e in studio.get("/api/workshop").json()["enchants"])
    before = files(own_content)
    for wrong in (
        {"slots": []}, {"slots": ["RING"]}, {"effect": "MAGIC"}, {"target": "FIRE"}, {"hours": 0}, {"levels": [step, step]}, {"levels": []},
        {"levels": [step | {"items": [{"item": "nope", "quantity": 1}]}]}, {"sprite": "nope"}, {"x": 1}, {"levels": [step | {"value": 9999}]},
        {"levels": [step | {"items": [{"item": "worm", "quantity": 3}] * 2}]}, {"slots": [["HEAD"]]}, {"effect": ["CRIT"]}, {"sprite": []},
    ):  # fmt: skip
        reply = put(new | wrong, found["version"])
        assert reply.status_code == 400 and reply.json()["detail"], wrong
    assert files(own_content) == before
    assert studio.delete("/api/studio/enchants/luck").status_code == 204


def test_only_equipment_can_be_improved(studio, own_content):  # noqa: F811
    entries = {i["value"]["key"]: i for i in studio.get("/api/studio").json()["items"]}
    for key, change, expected in (("worm", {"tier_class": 1}, 400), ("mace", {"tier_class": 5}, 400), ("mace", {"enchant_slots": 3}, 200), ("backpack", {"enchant_slots": 1}, 400)):
        found = entries[key]
        body = {"value": found["value"] | change, "version": found["version"]}
        assert studio.put(f"/api/studio/items/{key}", body, format="json").status_code == expected, key


def test_the_content_makes_sense():
    from django.conf import settings

    kinds = {i["key"]: i for i in json.loads((settings.CONTENT_DIR / "items.json").read_text("utf-8"))}
    for enchant in json.loads((settings.CONTENT_DIR / "enchants.json").read_text("utf-8")):
        assert any(k.get("slot") in enchant["slots"] and k.get("enchant_slots") for k in kinds.values()), enchant["key"]
        for step in enchant["levels"]:
            assert all(kinds[thing["item"]]["kind"] == "GOODS" for thing in step["items"])


def test_items_with_leech_of_their_own():
    fang = item_kind("fang", "MAIN_HAND", attack=20, weapon_skill="SWORD", bonuses={"STRENGTH": 4, "LIFE_LEECH": 3, "MANA_LEECH": 2})
    charm = item_kind("charm", "NECK", bonuses={"LIFE_LEECH": 28})
    world, me, *_ = start(wearing=(fang,))
    assert me.powers["LIFE_LEECH"] == 3 and me.powers["MANA_LEECH"] == 2
    assert me.bonuses == {"STRENGTH": 4}  # it is no attribute
    me = make_player(2, 8, 8, wearing=(fang, charm))
    assert me.powers["LIFE_LEECH"] == 30  # the most that equipment can add
    me.hp = me.mp = 1
    world.add(me)
    world.set_target(me, add_monster(world, 9, 8, abilities=(), aggro_range=0, leash_range=99, hp=10**6).id)
    run(world, 0.2)
    assert me.hp > 1 and me.mp > 1 and me.hunt.healing >= 1


def test_refining_does_not_make_leech_grow():
    from game.gear import Item, improved
    from game.content import RefineDef, RefiningDef

    fang = item_kind("fang", "MAIN_HAND", attack=20, weapon_skill="SWORD", bonuses={"STRENGTH": 4, "LIFE_LEECH": 3})
    fields = {name: 0 for name in RefineDef.__slots__} | {"power": 100}
    shop = Workshop(refining=RefiningDef(**{name: None for name in RefiningDef.__slots__} | {"levels": (RefineDef(**fields),)}))
    kind = improved(Item(1, fang, 1, craft=[1, 0, 0, [], [], 0]), shop)
    assert kind.attack == 40 and kind.bonuses == {"STRENGTH": 8, "LIFE_LEECH": 3}
