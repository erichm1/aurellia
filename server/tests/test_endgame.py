"""Refining, rarities, gems, recipes, evolution, pets, ascension and ore."""

import dataclasses
import json
import random
from collections import Counter

import pytest

from apps.world.models import GameRules
from game import anvil, forge, items, packs, pets, quests, rules
from game import protocol as p
from game.content import (
    AffixDef, AscensionDef, EvolutionDef, EvolveDef, GemDef, GemsDef, GradeDef, LootDef, PetDef, RaritiesDef, RarityDef, RecipeDef, RefineDef,
    RefiningDef, StrainDef, VeinDef, Workshop,
)  # fmt: skip

from game.gear import BAG, WORN, Item
from tests.helpers import GEM, add_monster, events, item_kind, kind, make_player, make_world, npc_kind, run
from tests.test_studio import files, studio  # noqa: F401

ORE, WARD, HEART = item_kind("ore", stack=100, value=1), item_kind("ward", stack=100), item_kind("heart", stack=100)
SCRAP, ESSENCE, CHEESE = item_kind("scrap", stack=100), item_kind("essence", stack=100), item_kind("cheese", stack=10)
BLADE = item_kind("blade", "MAIN_HAND", attack=20, weapon_skill="SWORD", value=10, level=10, most_plus=15, sockets=2, most_stage=3, bonuses={"STRENGTH": 10})
COAT = item_kind("coat", "CHEST", armor=10, most_plus=3, sockets=1)
RING = item_kind("ring", "RING", bonuses={"LUCK": 4, "VITALITY": -3}, value=5)
RUBY, BIG_RUBY = (
    item_kind(key, stack=10, value=5, gem=GemDef("ruby", grade, ("DAMAGE", "FIRE", 5 * grade), ("RESIST", "FIRE", 4 * grade)))
    for grade, key in ((1, "ruby"), (2, "big_ruby"))
)
KINDS = (ORE, WARD, HEART, SCRAP, ESSENCE, CHEESE, BLADE, COAT, RING, RUBY, BIG_RUBY, GEM)
EVERYWHERE = frozenset({"MAIN_HAND", "CHEST", "RING"})


def step(success=100.0, fail=0.0, downgrade=0.0, breaks=0.0, power=10):
    return RefineDef(5, ((ORE, 1),), success, fail, downgrade, breaks, power)


def workshop(levels=None, **changes):
    affixes = (
        AffixDef("bull", "of the Bull", "ATTRIBUTE", "STRENGTH", EVERYWHERE, 1, 2, 4, 10, 100),
        AffixDef("flame", "Flame", "DAMAGE", "FIRE", frozenset({"MAIN_HAND"}), 2, 3, 3, 0, 100),
        AffixDef("life", "Endurance", "HEALTH", "", EVERYWHERE, 1, 5, 5, 0, 100),
    )
    ranks = tuple(RarityDef(min(n, 3), 10 ** (5 - n), 10 * n, n, 3, ((ESSENCE, 1),), 100.0 if n == 1 else 0.0) for n in range(6))
    parts = {
        "refining": RefiningDef(WARD, tuple(levels or [step(power=10 * n) for n in range(1, 16)])),
        "rarity": RaritiesDef(ranks, {a.key: a for a in affixes}, 3, SCRAP, 5, ESSENCE),
        "gems": GemsDef(3, (GradeDef(10, 100, 100, 50), GradeDef(0, 100, 0, 200)), {"ruby": RUBY, "big_ruby": BIG_RUBY}),
        "recipes": {
            r.key: r for r in (RecipeDef("blade", BLADE, 1, 5, 10, ((ORE, 4),), 100), RecipeDef("hope", GEM, 2, 1, 1, ((ORE, 1),), 50))
        },
        "evolution": EvolutionDef(
            tuple(EvolveDef(100, ((HEART, n),), 50 * n, plus=5) for n in (1, 2, 3)), tuple(EvolveDef(10, ((HEART, 1),), 100 * n) for n in (1, 2, 3)),
            (AscensionDef(20, 10, 500, ((HEART, 2),), 30, (("HEALTH", 10), ("POWER", 5))),),
        ),
        "pets": {
            "cat": PetDef("cat", "Cat", {"sprite": "cat"}, CHEESE, False, 5, (("ATTRIBUTE", "LUCK", 20),)),
            "boar": PetDef("boar", "Boar", {"sprite": "boar"}, GEM, True, 5, (("RIDE", "", 20), ("HEALTH", "", 10))),
        },
    }  # fmt: skip
    return Workshop(**parts | changes)


def start(*bag, wearing=(), seed=1, shop=None, content=None, **player):
    shop = shop or workshop()
    people = [npc_kind("smith", 6, 5, smith=True), npc_kind("witch", 5, 6, enchanter=True), npc_kind("master", 4, 5, trainer=True)]
    world = make_world(items=KINDS, npcs=people, workshop=shop, seed=seed, **content or {})
    me = make_player(1, 5, 5, bag=bag, wearing=wearing, workshop=shop, **{"gold": 100_000, "xp": rules.xp_for_level(20)} | player)
    world.add(me)
    world.tick(1.0)
    npcs = {npc.kind.key: npc.id for npc in world.npc_at.values()}
    return world, me, lambda action, a, b=0: anvil.act(world, me, npcs["smith" if action in anvil.SMITH else "witch"], action, a, b)


def at(me, slot, place=BAG):
    return me.places[place][slot]


def count(me, wanted):
    return sum(i.quantity for i in me.places[BAG].values() if i.kind is wanted)


# ----------------------------------------------------------------- refining


def test_refining_makes_everything_on_it_better():
    world, me, do = start((BLADE, 1), (ORE, 5))
    blade = at(me, 0)
    assert do("refine", blade.id) is None and do("refine", blade.id) is None
    assert blade.plus == 2 and blade.name == "Blade +2" and me.gold == 100_000 - 2 * 5 * 10 and count(me, ORE) == 3
    items.equip(world, me, blade)
    assert me.weapon.attack == 24 and me.bonuses == {"STRENGTH": 12}
    assert events(me, p.E_FORGED)[0][0] is True
    blade.plus = 15
    items.move(world, me, blade.id, BAG, -1, 0)
    assert do("refine", blade.id) == "Blade +15 cannot be refined any further."


@pytest.mark.parametrize(
    ("odds", "ward", "left"),
    [
        ((0, 100, 0, 0), False, 4), ((0, 0, 100, 0), False, 3), ((0, 0, 0, 100), False, None), ((0, 0, 100, 0), True, 4), ((0, 0, 0, 100), True, 4),
        ((100, 0, 0, 0), True, 5),
    ],
)  # fmt: skip
def test_what_can_happen(odds, ward, left):
    world, me, do = start((BLADE, 1), (ORE, 5), (WARD, 1), shop=workshop([step(*map(float, odds))] * 15))
    blade = at(me, 0)
    blade.plus = 4
    assert do("refine", blade.id, int(ward)) is None
    assert (blade.plus if items.find(me, blade.id) else None) == left
    assert count(me, WARD) == (0 if ward else 1) and count(me, ORE) == 4  # it always costs the same
    batch = world.journal.take(world.now, everything=True)
    assert (blade.id in batch.removed) == (left is None)
    assert sum(row[4] for row in batch.item_log if row[2] == blade.id) == (-1 if left is None else 0)


def test_the_odds_are_what_we_say():
    world, me, do = start((BLADE, 1), (ORE, 100), shop=workshop([step(50.0, 30.0, 15.0, 5.0)] * 15), seed=3)
    seen = Counter()
    for _ in range(4000):
        blade = next((i for i in me.places[BAG].values() if i.kind is BLADE), None)
        if blade is None:
            items.grant(world, me, BLADE, 1, False, "test")
            blade = next(i for i in me.places[BAG].values() if i.kind is BLADE)
        blade.plus, at(me, 1).quantity, me.gold = 5, 100, 10**6
        assert do("refine", blade.id) is None
        seen[blade.plus if items.find(me, blade.id) else None] += 1
    for outcome, percent in ((6, 50), (5, 30), (4, 15), (None, 5)):
        assert abs(seen[outcome] / 40 - percent) < 3


def test_what_cannot_be_refined():
    world, me, do = start((BLADE, 1), (GEM, 1), (COAT, 1), (WARD, 1), wearing=(RING,))
    blade, gem, coat = (at(me, slot) for slot in range(3))
    before = [i.describe() for i in me.places[BAG].values()]
    assert do("refine", blade.id) == "You need 1x Ore, and you carry 0."
    assert do("refine", gem.id) == "Gem cannot be refined."
    assert do("refine", at(me, 6, WORN).id) == anvil.IN_BAG
    assert do("refine", 999) == items.GONE
    coat.plus = 3
    assert "any further" in do("refine", coat.id)
    coat.plus = 0
    witch = next(n.id for n in world.npc_at.values() if n.kind.key == "witch")
    assert anvil.act(world, me, witch, "refine", blade.id, 0) == "Witch cannot do that."
    assert do("refine", "x") == do("nonsense", 1) == "That cannot be done."
    me.gold = 3
    assert "you carry 3" in do("refine", blade.id)
    assert before == [i.describe() for i in me.places[BAG].values()]


# ----------------------------------------------------------------- rarities


def test_rolling_rarities():
    world, *_ = start(seed=5)
    found = [anvil.roll(world, BLADE) for _ in range(3000)]
    ranks = Counter(craft[1] if craft else 0 for craft in found)
    assert ranks[0] > ranks[1] > ranks[2] > 0
    better = Counter((anvil.roll(world, BLADE, 5) or [0, 0])[1] for _ in range(3000))
    assert better[0] < ranks[0] / 1.3
    for craft in filter(None, found):
        keys = [key for key, _ in craft[3]]
        assert len(keys) == len(set(keys)) == min(craft[1], 3 if craft[1] > 1 else 2)
        assert all(4 <= value <= 8 for key, value in craft[3] if key == "bull")  # 2 to 4, doubled by level 10
        assert craft[1] > 1 or "flame" not in keys
    assert anvil.roll(world, GEM) is None


def test_rare_items_do_more():
    world, me, _ = start((RING, 1), wearing=(BLADE,))
    blade = at(me, 3, WORN)
    blade.rarity, blade.affixes = 2, [["bull", 7], ["flame", 3], ["gone", 9]]
    ring = at(me, 0)
    ring.rarity = 5
    before = me.max_hp
    items.equip(world, me, ring)
    assert blade.name == "Rare Blade" and me.weapon.attack == 24
    assert me.bonuses == {"STRENGTH": 12 + 7, "LUCK": 6, "VITALITY": -3}  # what weakens you does not grow
    assert me.added_damage == {"FIRE": 3}
    ring.affixes = [["life", 5]]
    me.recompute()
    assert me.max_hp > before
    assert not ring.stacks_with(Item(0, RING, 1)) and items.spare(me, RING) == 0


def leveled(**extra):
    """Rarities that are worth item levels."""
    rules = workshop().rarity
    ranks = tuple(dataclasses.replace(rank, levels=5 * n, from_level=(1, 1, 1, 20, 20, 90)[n]) for n, rank in enumerate(rules.ranks))
    return workshop(rarity=dataclasses.replace(rules, ranks=ranks, level_power=2, boss_levels=3, ahead=10, **extra))


def test_what_strong_monsters_leave_has_a_higher_item_level_and_is_rarer():
    world, *_ = start(seed=5, shop=leveled())
    weak, strong = ([craft for _ in range(1500) if (craft := anvil.roll(world, BLADE, 9, source))] for source in (3, 25))
    assert {craft[5] - 5 * craft[1] for craft in weak} == {10}  # never below the usual level of the item
    assert {craft[5] - 5 * craft[1] for craft in strong} == {25}
    assert max(craft[1] for craft in weak) == 2 and max(craft[1] for craft in strong) == 4
    values = {craft[5]: value for craft in strong for key, value in craft[3] if key == "bull"}
    assert min(values) >= 30 and all(level * 2 // 10 + 2 <= value for level, value in values.items())  # 2 to 4, and 10% more for each level


def test_a_higher_item_level_is_stronger_but_takes_a_higher_level_to_wear():
    world, me, _ = start((BLADE, 1), (BLADE, 1), shop=leveled())
    blade, better = at(me, 0), at(me, 1)
    blade.rarity, blade.level = 1, 30
    better.rarity, better.level = 1, 31
    assert items.equip(world, me, better) == "Blade needs level 21."  # and they have 20
    assert items.equip(world, me, blade) is None
    assert me.weapon.attack == 20 * (100 + 10 + 2 * 20) / 100 and me.bonuses == {"STRENGTH": 15}
    me.level = 19  # after dying
    me.recompute()
    assert me.weapon.key != "blade" and me.bonuses == {}


def test_item_levels_from_monsters_of_all_kinds():
    strain = StrainDef("elite", "Elite", 0, 1, 1, 1, 1, 1, 1, 5, 100, "#ffffff", 0, False, item_levels=7)
    for extra, more in (({}, 0), ({"boss": True}, 3)):
        world, me, _ = start(shop=leveled())
        monster = add_monster(world, 9, 9, level=22, loot=(LootDef(BLADE, 5.0, (3, 3)),), **extra)
        for _ in range(20):
            world.ground.leave_loot(monster, [(me, None, 0)])
        assert {pile.item.level - 5 * pile.item.rarity for pile in world.ground.piles[9, 9] if pile.item.rarity} == {22 + more}
    monster.strain, monster.boss = strain, False
    world.ground.piles.clear()
    world.ground.leave_loot(monster, [(me, None, 0)])
    assert {pile.item.level - 5 * pile.item.rarity for pile in world.ground.piles[9, 9] if pile.item.rarity} == {29}


def test_becoming_rarer_lifts_the_item_level():
    world, me, do = start((BLADE, 1), (ESSENCE, 50), shop=leveled())
    blade = at(me, 0)
    blade.rarity, blade.level = 1, 20
    assert do("reforge", blade.id) is None and (blade.rarity, blade.level) == (2, 25) and me.gold == 100_000 - 3 * 20
    assert do("reforge", blade.id) is None and (blade.rarity, blade.level) == (2, 25)


def test_what_somebody_makes_is_of_their_own_level_within_limits():
    for level, expected in ((12, 12), (19, 19), (60, 20)):
        world, me, do = start((ORE, 10**6), shop=leveled(), xp=rules.xp_for_level(level))
        made = []
        while len(made) < 3:
            assert do("make", "blade", 1) is None
            blade = next(i for i in me.places[BAG].values() if i.kind is BLADE)
            made += [blade] if blade.rarity else []
            items.destroy(world, me, blade)
        assert {i.level - 5 * i.rarity for i in made} == {expected}


def test_reforging():
    world, me, do = start((BLADE, 1), (ESSENCE, 50), (COAT, 1), (GEM, 1))
    blade = at(me, 0)
    assert do("reforge", blade.id) == "There is nothing to reforge on Blade."  # in these rules nothing common ever rises
    blade.rarity, blade.affixes = 1, [["bull", 4]]
    assert do("reforge", blade.id) is None and blade.rarity == 2 and len(blade.affixes) == 2
    seen = set()
    for _ in range(20):
        assert do("reforge", blade.id) is None and blade.rarity == 2
        seen.add(str(blade.affixes))
    assert len(seen) > 5 and count(me, ESSENCE) == 29 and me.gold == 100_000 - 21 * 3 * 10
    assert do("reforge", at(me, 3).id) == "Gem cannot have bonuses."


def test_melting():
    world, me, do = start((BLADE, 1), (BLADE, 1, True), (GEM, 1), (COAT, 1))
    blade, test, gem, coat = (at(me, slot) for slot in range(4))
    blade.rarity, blade.gems = 4, ["ruby"]
    assert do("melt", blade.id) == "Take the gems out of Legendary Blade first."
    blade.gems = []
    assert do("melt", blade.id) is None
    assert count(me, SCRAP) == 3 and count(me, ESSENCE) == 4 and items.find(me, blade.id) is None
    assert do("melt", coat.id) is None and count(me, SCRAP) == 4
    assert do("melt", test.id) == "Test items cannot be melted." and do("melt", gem.id) == "Gem cannot be melted."


def test_recipes():
    world, me, do = start((ORE, 50), seed=2)
    assert do("make", "blade", 3) is None and count(me, ORE) == 38 and count(me, BLADE) == 3 and me.gold == 99_970
    assert do("make", "hope", 20) is None
    assert 0 < count(me, GEM) < 40 and count(me, GEM) % 2 == 0 and "of 20 failed" in events(me, p.E_FORGED)[-1][1]
    assert do("make", "x", 1) == "There is no such recipe." and "You need" in do("make", "blade", 20)
    me.level = 4
    assert do("make", "blade", 1) == "You need level 5 for that."
    me.level = 20
    while me.places[BAG].keys() != set(range(packs.POCKETS)):
        items.grant(world, me, COAT, 1, False, "test")
    assert do("make", "blade", 1) == anvil.NO_ROOM and count(me, ORE) == 18


def test_evolving_starts_again_but_is_worth_it():
    world, me, do = start((BLADE, 1), (HEART, 6), (COAT, 1))
    blade = at(me, 0)
    assert do("evolve", blade.id) == "It has to be refined to +5 first."
    for name in ("Blade II", "Blade III", "Awakened Blade"):
        blade.plus, blade.tier = 7, 0
        assert do("evolve", blade.id) is None and blade.name == name and blade.plus == 0
    assert count(me, HEART) == 0 and any("awakened Blade" in text for text in world.notices)
    items.equip(world, me, blade)
    assert me.weapon.attack == 50
    items.move(world, me, blade.id, BAG, -1, 0)
    assert "any further" in do("evolve", blade.id) and do("evolve", at(me, 2).id) == "Coat cannot evolve."


# --------------------------------------------------------------------- gems


def test_gems_in_sockets():
    world, me, do = start((RUBY, 5), (BIG_RUBY, 1), (GEM, 1), wearing=(BLADE, COAT))
    blade, coat = at(me, 3, WORN), at(me, 4, WORN)
    assert do("set", blade.id, "ruby") is None and do("set", blade.id, "big_ruby") is None and do("set", coat.id, "ruby") is None
    assert me.added_damage == {"FIRE": 15} and me.resist == {"FIRE": 4}  # at once, although they are worn
    assert do("set", blade.id, "ruby") == "Blade has no free socket." and do("set", blade.id, "gem") == "That is not a gem."
    assert do("take", blade.id, 11) is None and blade.gems == ["ruby"] and count(me, BIG_RUBY) == 1 and me.gold == 99_800  # paid: always whole
    assert do("take", blade.id, 0) is None and blade.gems == [] and count(me, RUBY) == 3  # for nothing, and this grade always shatters
    assert me.added_damage == {} and do("take", blade.id, 0) == items.GONE
    assert do("set", at(me, 2).id, "ruby") == "Gem has no sockets."


def test_a_gem_from_a_test_item_stays_a_test_item():
    world, me, do = start((BLADE, 1, True), (BIG_RUBY, 1))
    assert do("set", at(me, 0).id, "big_ruby") is None
    assert do("take", at(me, 0).id, 0) is None
    [gem] = [i for i in me.places[BAG].values() if i.kind is BIG_RUBY]
    assert gem.test and items.spare(me, BIG_RUBY) == 0


def test_combining_gems():
    world, me, do = start((RUBY, 10))
    assert do("combine", "ruby", 3) is None and count(me, BIG_RUBY) == 3 and count(me, RUBY) == 1 and me.gold == 99_970
    assert do("combine", "ruby", 1) == "You need 3x Ruby, and you carry 1."
    assert do("combine", "big_ruby", 1) == "There is nothing better than Big Ruby." and do("combine", "gem", 1) == "That is not a gem."


def test_improved_things_are_safe_from_mistakes():
    world, me, do = start((BLADE, 1), (BLADE, 1), (ORE, 9))
    blade = at(me, 0)
    shop = make_world(items=KINDS, npcs=[npc_kind("shop", 6, 5, buys=True)])
    shop.add(me)
    for field, value in (("plus", 1), ("rarity", 2), ("stage", 1), ("gems", ["ruby"])):
        old = getattr(blade, field)
        setattr(blade, field, value)
        assert items.spare(me, BLADE) == 1 and shop.market._sellable(me, BLADE, 0) == [at(me, 1)]
        setattr(blade, field, old)
    other = at(me, 1)
    other.gems = ["ruby"]
    assert items.find(me, blade.id) is blade  # nothing took it for a plain one
    smith = next(n.id for n in world.npc_at.values() if n.kind.key == "smith")
    me.known = set(world.npc_at.values())  # back from the shop
    assert forge.fuse(world, me, smith, blade.id, other.id, False, False) == "Take the gems out of the second one first."


def test_nothing_is_ever_copied_or_lost():
    """Random requests: what the ledger says is what they own, and a refusal changes nothing."""
    shop = workshop([step(50.0, 20.0, 20.0, 10.0)] * 15)
    world, me, do = start(shop=shop, seed=9)
    rng, ledger, done = random.Random(4), Counter(), Counter()
    row = lambda: sorted(repr(i.describe()) for place in me.places for i in place.values())  # noqa: E731
    for _ in range(4000):
        own = [i for place in me.places for i in place.values()]
        if len(me.places[BAG]) < 6 or not own:
            items.grant(world, me, rng.choice((BLADE, COAT, RUBY, ORE, HEART, ESSENCE, WARD)), rng.randint(1, 3), False, "test")
            for item in me.places[BAG].values():
                if item.kind is BLADE and not item.improved:
                    item.plus, item.rarity = rng.randint(0, 6), rng.randint(0, 2)
            continue
        thing, before = rng.choice(own), (me.gold, row())
        action, a, b = rng.choice(
            [
                ("refine", thing.id, rng.randrange(2)), ("reforge", thing.id, 0), ("melt", thing.id, 0), ("evolve", thing.id, 0),
                ("make", rng.choice(["blade", "hope"]), rng.randint(1, 3)), ("set", thing.id, rng.choice(["ruby", "big_ruby"])),
                ("take", thing.id, rng.choice([0, 1, 10, 11])), ("combine", "ruby", 1), ("equip", 0, 0), ("drop", 0, 0),
            ]
        )  # fmt: skip
        if action == "equip":
            items.move(world, me, thing.id, rng.choice((BAG, WORN)), -1, 0)
            continue
        if action == "drop":
            items.confiscate(world, me, thing, 0, "test")
            continue
        problem = do(action, a, b)
        done[action, problem is None] += 1
        if problem:
            assert before == (me.gold, row())
        now = [i for place in me.places for i in place.values()]
        assert len({i.id for i in now}) == len(now) and me.gold >= 0
        assert all(i.quantity > 0 and 0 <= i.plus <= i.kind.most_plus and i.stage <= i.kind.most_stage and len(i.gems) <= i.kind.sockets for i in now)
        for *_, kind_id, delta, giver, taker, _ in (r[:4] + r[4:] for r in world.journal._item_log):
            ledger[kind_id] += delta if (giver, taker) != (me.id, me.id) else 0
        world.journal._item_log.clear()
    owned = Counter()
    for place in me.places:
        for item in place.values():
            owned[item.kind.id] += item.quantity
    for _, _, _, kind_id, delta, giver, taker, _ in world.journal._item_log:
        ledger[kind_id] += delta if (giver, taker) != (me.id, me.id) else 0
    assert +ledger == owned
    assert all(done[action, True] > 5 for action in ("refine", "reforge", "melt", "evolve", "make", "set", "take", "combine")), done


# --------------------------------------------------------------- loot, trade


def test_loot_comes_in_all_rarities():
    from game.content import LootDef

    world, me, _ = start(seed=3)
    prey = kind(loot=(LootDef(BLADE, 1.0, (1, 1)), LootDef(GEM, 1.0, (2, 2))), key="prey")
    world.content.monsters["prey"] = prey
    for _ in range(300):
        monster = add_monster(world, 5, 4, key="prey", loot=prey.loot, abilities=())
        world.ground.leave_loot(monster, [(me, None, 0)])
        world.remove(monster)
    stacks = [s for s in world.ground.piles[5, 4] if s.item.kind is BLADE]
    assert len({s.item.rarity for s in stacks}) > 2 and any("Uncommon Blade" in note for note, in events(me, p.E_NOTE))
    rare = next(s for s in stacks if s.item.rarity)
    assert next(c for c in world.ground.contents(me, (5, 4)) if c[0] == rare.id)[4] == rare.item.craft
    assert world.ground.take(me, 5, 4, rare.id) is None
    [got] = [i for i in me.places[BAG].values() if i.kind is BLADE]
    assert got.craft == rare.item.craft and got.rarity
    row = next(r for r in world.journal.take(world.now, everything=True).items if r[0] == got.id)
    assert row[-1] == got.craft


# --------------------------------------------------------------------- pets


def test_a_pet_comes_along_and_learns():
    world, me, _ = start((CHEESE, 2), (GEM, 1))
    other = make_player(2, 6, 6)
    world.add(other)
    assert items.use(world, me, "cheese", None) is None
    assert me.pets["cat"].active and count(me, CHEESE) == 1 and me.bonuses == {"LUCK": 12}
    assert items.use(world, me, "cheese", None) == "You already have Cat." and count(me, CHEESE) == 1
    assert other.spawned[me.id]["pet"] == {"sprite": "cat"}
    pets.learn(world, me, rules.pet_xp(1) + rules.pet_xp(2) + 7)
    assert (me.pets["cat"].level, me.pets["cat"].xp) == (3, 7) and me.bonuses["LUCK"] == 16
    pets.learn(world, me, 10**9)
    assert (me.pets["cat"].level, me.pets["cat"].xp) == (5, 0) and me.bonuses["LUCK"] == 20
    assert pets.describe(me) == [("cat", 0, 5, 0, True, [("ATTRIBUTE", "LUCK", 20)])]
    assert pets.act(world, me, "call", "cat") is None and not me.bonuses and "pet" not in me.describe()
    pets.learn(world, me, 500)
    assert pets.act(world, me, "call", "boar") == "You do not have that pet."


def test_riding_is_faster():
    world, me, _ = start((CHEESE, 1), (GEM, 1))
    before, health = me.step_ms(), me.max_hp
    items.use(world, me, "cheese", None)
    items.use(world, me, "gem", None)
    assert [p.key for p in me.pets.values() if p.active] == ["cat", "boar"]  # one of each sort
    assert me.step_ms() == round(before / 1.12) and me.max_hp > health and me.describe()["mount"] == {"sprite": "boar"}


def test_evolving_a_pet():
    world, me, _ = start((CHEESE, 1), (HEART, 1))
    items.use(world, me, "cheese", None)
    assert pets.act(world, me, "evolve", "cat") == "Cat has to reach level 5 first."
    me.pets["cat"].level = 5
    assert pets.act(world, me, "evolve", "cat") is None
    cat = me.pets["cat"]
    assert (cat.stage, cat.level) == (1, 1) and me.bonuses["LUCK"] == 24 and count(me, HEART) == 0
    cat.level = 5
    assert "You need" in pets.act(world, me, "evolve", "cat")
    assert set(world.journal.take(world.now, everything=True).pets) == {(1, "cat", 1, 5, 0, True)}


# --------------------------------------------------------------- ascension


def test_ascension():
    world, me, _ = start((HEART, 2), xp=rules.xp_for_level(19))
    master = next(n for n in world.npc_at.values() if n.kind.key == "master")
    assert any(choice == "ascend" for choice, *_ in quests.talk(world, me, master, "")["choices"])
    assert "Come back when you have reached level 20." in quests.talk(world, me, master, "ascend")["text"]
    assert quests.talk(world, me, master, "ascend:yes") == "Come back when you have reached level 20."
    from game.combat import gain_xp

    gain_xp(world, me, rules.xp_for_level(20) - me.xp)
    points, health = me.points, me.max_hp
    page = quests.talk(world, me, master, "ascend")
    assert "10% more health" in page["text"] and page["choices"][0][0] == "ascend:yes"
    assert "You have risen" in quests.talk(world, me, master, "ascend:yes")["text"]
    assert (me.ascension, me.level, me.points, me.xp) == (1, 10, points + 30, rules.xp_for_level(10)) and count(me, HEART) == 0
    assert me.powers == {"HEALTH": 10, "POWER": 5} and me.max_hp < health
    gain_xp(world, me, rules.xp_for_level(20) - me.xp)
    assert me.points == points + 30 and me.max_hp > health  # no second helping of points for the same levels
    assert quests.talk(world, me, master, "ascend") == "There is nothing above you any more."
    assert world.journal.take(world.now, everything=True).ascended == [(1, 1, 20, me.xp, me.points)]


# ---------------------------------------------------------------------- ore


def test_digging_for_ore():
    vein = VeinDef((6, 6), ORE, (2, 4), 5, level=10)
    world, me, _ = start(content={"veins": [vein]})
    other = make_player(2, 6, 7, xp=rules.xp_for_level(20))
    world.add(other)
    assert world.travel.use(me, 6, 6) is None and 2 <= count(me, ORE) <= 4
    assert world.travel.use(other, 6, 6) == "There is nothing left. Come back in 5 minutes."
    run(world, 0.1, start=302.0)
    me.level = 9
    assert world.travel.use(me, 6, 6) == "You need level 10 to dig here."
    assert world.travel.use(other, 6, 6) is None


# ------------------------------------------------------------------- studio


def test_studio_changes_the_rules(studio, own_content):  # noqa: F811
    for key, wrong in {
        "refining": ({"ward": "x"}, {"levels": []}, {"more": 1}, {"levels": None}),
        "rarities": ({"boss_rolls": 0}, {"scrap": "vivid_essence"}, {"ranks": []}, {"affixes": [{}]}, {"affixes": "x"}, {"scrap": "iron_bar"}),
        "gems": ({"combine": 1}, {"grades": []}, {"grades": [{}]}, {"combine": 2}),
        "evolution": ({"stages": []}, {"ascensions": [{}]}, {"pets": 5}),
    }.items():
        found = studio.get("/api/studio").json()[key]
        put = lambda value, version, key=key: studio.put(f"/api/studio/{key}", {"value": value, "version": version}, format="json")  # noqa: E731
        before = files(own_content)
        for change in wrong:
            reply = put(found["value"] | change, found["version"])
            assert reply.status_code == 400 and reply.json()["detail"], (key, change)
        assert files(own_content) == before
        assert put(found["value"], found["version"]).status_code == 200
        assert studio.get("/api/workshop").json()[key] == GameRules.of(key)


def test_the_odds_must_add_up(studio, own_content):  # noqa: F811
    found = studio.get("/api/studio").json()["refining"]
    value = json.loads(json.dumps(found["value"]))
    value["levels"][7]["success_bp"] += 100
    reply = studio.put("/api/studio/refining", {"value": value, "version": found["version"]}, format="json")
    assert reply.status_code == 400 and reply.json()["detail"] == "Refining to +8: the four chances add up to 101%, but it has to be 100%."


def test_studio_makes_recipes_and_pets(studio, own_content):  # noqa: F811
    def put(what, value, version=None):
        return studio.put(f"/api/studio/{what}/{value['key']}", {"value": value, "version": version}, format="json")

    recipe = {"key": "worms", "item": "worm", "quantity": 1, "level": 1, "gold": 1, "items": [{"item": "hide", "quantity": 1}], "chance": 100}
    assert put("recipes", recipe).status_code == 200
    version = next(r for r in studio.get("/api/studio").json()["recipes"] if r["value"]["key"] == "worms")["version"]
    for wrong in ({"items": []}, {"item": "x"}, {"chance": 0}, {"item": "diamond"}, {"x": 1}, {"items": [{"item": "hide", "quantity": 1}] * 2}):
        assert put("recipes", recipe | wrong, version).status_code == 400, wrong
    pet = {
        "key": "worm", "name": "Worm", "look": {"sprite": "larva"}, "item": "worm", "mount": False, "most_level": 10,
        "bonuses": [{"effect": "SPEED", "target": "", "value": 3}],
    }  # fmt: skip
    assert put("pets", pet).status_code == 200
    version = next(r for r in studio.get("/api/studio").json()["pets"] if r["value"]["key"] == "worm")["version"]
    for wrong in (
        {"item": "mace"}, {"item": "cat_treat"}, {"look": {"sprite": "x"}}, {"bonuses": []}, {"bonuses": [{"effect": "RIDE", "target": "", "value": 5}]},
        {"bonuses": [{"effect": "RESIST", "target": "", "value": 5}]}, {"mount": 1}, {"most_level": 1},
    ):  # fmt: skip
        assert put("pets", pet | wrong, version).status_code == 400, wrong
    for what, key in (("items", "worm"), ("items", "dragon_heart"), ("items", "iron_ore"), ("items", "scrap"), ("items", "guardian_charm")):
        assert studio.delete(f"/api/studio/{what}/{key}").status_code == 409, key
    assert studio.delete("/api/studio/pets/worm").status_code == studio.delete("/api/studio/recipes/worms").status_code == 204


def test_gems_and_limits_of_items(studio, own_content):  # noqa: F811
    entries = {i["value"]["key"]: i for i in studio.get("/api/studio").json()["items"]}
    for key, change, expected in (
        ("worm", {"sockets": 1}, 400), ("mace", {"sockets": 5}, 400), ("mace", {"sockets": 4, "most_plus": 9, "most_stage": 3}, 200),
        ("backpack", {"most_plus": 1}, 400), ("ruby", {"gem": {"family": "ruby"}}, 400), ("mace", {"gem": entries["ruby"]["value"]["gem"]}, 400),
        ("ruby", {"gem": entries["emerald"]["value"]["gem"]}, 400), ("ruby", {"gem": None}, 200),
    ):  # fmt: skip
        found = entries[key]
        body = {"value": found["value"] | change, "version": found["version"]}
        reply = studio.put(f"/api/studio/items/{key}", body, format="json")
        assert reply.status_code == expected, (key, change)
        if expected == 200:
            entries[key] = reply.json()


def test_ore_on_maps(studio, own_content):  # noqa: F811
    found = studio.get("/api/studio/maps/mine_upper").json()
    vein = found["value"]["veins"][0]
    for wrong in ({"item": "x"}, {"x": 500}, {"least": 5, "most": 2}, {"minutes": 0}, {"colour": 1}):
        value = found["value"] | {"veins": [vein | wrong]}
        assert studio.put("/api/studio/maps/mine_upper", {"value": value, "version": found["version"]}, format="json").status_code == 400, wrong
    value = found["value"] | {"veins": [vein]}
    assert studio.put("/api/studio/maps/mine_upper", {"value": value, "version": found["version"]}, format="json").status_code == 200


def test_the_content_makes_sense():
    from django.conf import settings

    def read(name):
        return json.loads((settings.CONTENT_DIR / name).read_text("utf-8"))

    kinds = {i["key"]: i for i in read("items.json")}
    world = read("world.json")
    sources = {loot["item"] for m in read("monsters.json") for loot in m.get("loot", [])}
    sources |= {s["item"] for m in world["maps"] for n in m["npcs"] for s in n["sells"]}
    sources |= {v["item"] for m in world["maps"] for v in m.get("veins", [])} | {"scrap", "vivid_essence"}
    made = {r["item"]: r["items"] for r in read("recipes.json")}
    wanted = {i["item"] for row in (*read("refining.json")["levels"], *read("rarities.json")["ranks"]) for i in row["items"]}
    evolution = read("evolution.json")
    wanted |= {i["item"] for part in evolution.values() for row in part for i in row["items"]}
    wanted |= {pet["item"] for pet in read("pets.json")} | {i["item"] for goods in made.values() for i in goods}
    assert not {key for key in wanted if key not in sources and key not in made}, "nobody can ever get these"
    slots = {k["slot"] for k in kinds.values() if k.get("most_plus")}
    for affix in read("rarities.json")["affixes"]:
        assert set(affix["slots"]) <= slots
    for game_map in world["maps"]:
        tiles = read(game_map["file"])
        for vein in game_map.get("veins", []):
            assert tiles["palette"][tiles["objects"][vein["y"] * tiles["width"] + vein["x"]]] in ("ore_rock", "crystal_rock")


