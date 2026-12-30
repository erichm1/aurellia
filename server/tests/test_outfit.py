"""Better things go on by themselves, and gems and enchantments move over."""

import dataclasses
import random
from collections import Counter

import msgpack
import pytest

from game import autosell, combat, items, outfit, rules, trade
from game import protocol as p
from game.content import EnchantDef, EnchantLevel, GemDef, GemsDef, Workshop
from game.gear import AMMO, BAG, MAIN_HAND, OFF_HAND, SLOTS, WORN, Item
from tests.helpers import ARROW, BOW, SHIELD, SWORD, WAND, events, item_kind, make_player, make_world, npc_kind, run

RUBY, OPAL, PEARL = (
    item_kind(key, stack=10, gem=GemDef(key, grade, ("DAMAGE", "FIRE", grade), ("HEALTH", "", grade))) for grade, key in ((3, "ruby"), (1, "opal"), (2, "pearl"))
)
CHEST = SLOTS.index("CHEST")
RAG = item_kind("rag", "CHEST", armor=2, sockets=2, enchant_slots=2, value=5)
COAT = item_kind("coat", "CHEST", armor=20, sockets=1, enchant_slots=1, value=50)
PLATE = item_kind("plate", "CHEST", armor=60, sockets=3, enchant_slots=2, level=30, value=500)
ROBE = item_kind("robe", "CHEST", armor=60, vocations=frozenset({"arcanist"}), value=40)
KNIFE = item_kind("knife", "MAIN_HAND", attack=5, weapon_skill="SWORD")
BLADE = item_kind("blade", "MAIN_HAND", attack=30, weapon_skill="SWORD")
AXE = item_kind("axe", "MAIN_HAND", attack=60, weapon_skill="AXE")
GREATSWORD = item_kind("greatsword", "MAIN_HAND", attack=60, weapon_skill="SWORD", two_handed=True)
WALL = item_kind("wall", "OFF_HAND", armor=15)
ENCHANTS = {
    key: EnchantDef(key, key.title(), frozenset(slots), effect, "", 10, tuple(EnchantLevel(5 * n, 10, ()) for n in (1, 2, 3)))
    for key, slots, effect in (("vigor", {"CHEST"}, "HEALTH"), ("might", {"CHEST"}, "POWER"), ("edge", {"MAIN_HAND"}, "POWER"))
}
KINDS = (SWORD, SHIELD, BOW, ARROW, WAND, RUBY, OPAL, PEARL, RAG, COAT, PLATE, ROBE, KNIFE, BLADE, AXE, GREATSWORD, WALL)


def start(*wearing, level=20, bag=(), **player):
    shop = Workshop(gems=GemsDef(3, (), {k.key: k for k in (RUBY, OPAL, PEARL)}), enchants=ENCHANTS)
    world = make_world(items=KINDS, workshop=shop, npcs=[npc_kind("shop", 6, 5, buys=True)])
    me = make_player(1, 5, 5, wearing=wearing, bag=bag, workshop=shop, **{"xp": rules.xp_for_level(level)} | player)
    world.add(me)
    run(world, 1.5, start=1.0)
    me.events.clear()
    return world, me


def give(world, me, kind, **changes):
    """Something arrives, and a second goes by."""
    item = Item(0, kind, kind.stack)
    for name, value in changes.items():
        setattr(item, name, value)
    before = {i.id for i in me.carried()}
    items.receive(world, me, item)
    [new] = [i for i in me.carried() if i.id not in before]
    run(world, 1.2)
    return new


def worn(me, slot=CHEST):
    item = me.places[WORN].get(slot)
    return item and item.kind


def notes(me):
    return [text for (text,) in events(me, p.E_NOTE)]


def test_what_is_better_goes_on():
    world, me = start(SWORD, RAG)
    armor = me.gear_armor
    coat = give(world, me, COAT)
    assert me.places[WORN][CHEST] is coat and me.gear_armor == armor + 18
    assert [i.kind for i in me.places[BAG].values()] == [RAG]
    assert notes(me) == ["You now wear Coat instead of Rag."]
    give(world, me, RAG)
    assert worn(me) is COAT and len(notes(me)) == 1
    give(world, me, BLADE)
    assert worn(me, MAIN_HAND) is BLADE


def test_an_empty_slot_is_filled():
    world, me = start(SWORD)
    give(world, me, RAG)
    give(world, me, SHIELD)
    assert worn(me) is RAG and worn(me, OFF_HAND) is SHIELD and notes(me)[0] == "You now wear Rag."


def test_what_they_cannot_use_or_have_not_trained_stays_in_the_bag():
    world, me = start(SWORD, RAG, SHIELD)
    for kind in (PLATE, ROBE, AXE, GREATSWORD, WAND, BOW):
        give(world, me, kind)
    assert (worn(me), worn(me, MAIN_HAND), worn(me, OFF_HAND)) == (RAG, SWORD, SHIELD) and not notes(me)
    world, me = start(BOW, ARROW)
    give(world, me, SHIELD)  # both hands are full
    give(world, me, ARROW)
    assert worn(me, OFF_HAND) is None and worn(me, AMMO) is ARROW and not notes(me)


def test_a_weapon_of_another_class_makes_way():
    world, me = start(SWORD)
    me.places[WORN][MAIN_HAND].kind = dataclasses.replace(AXE, vocations=frozenset({"monk"}))
    me.recompute()
    assert me.weapon.name == "Fists"
    give(world, me, BLADE)
    assert worn(me, MAIN_HAND) is BLADE


def test_the_level_for_something_is_reached():
    world, me = start(SWORD, RAG, level=29)
    plate = give(world, me, PLATE)
    assert worn(me) is RAG
    combat.gain_xp(world, me, rules.xp_for_level(30) - me.xp)
    run(world, 1.2)
    assert me.level == 30 and me.places[WORN][CHEST] is plate


def test_whoever_wears_something_else_on_purpose_keeps_it_on():
    world, me = start(SWORD, COAT)
    rag = give(world, me, RAG)
    assert items.equip(world, me, rag) is None
    combat.gain_xp(world, me, rules.xp_for_level(25) - me.xp)
    give(world, me, OPAL)
    run(world, 3)
    assert worn(me) is RAG
    assert outfit.change(world, me, "best") is None and worn(me) is COAT
    run(world, 3)
    assert outfit.change(world, me, "best") == "You already wear the best you have."


def test_switched_off():
    world, me = start(SWORD, RAG)
    assert outfit.change(world, me, "off") is None and not me.autosell.wear
    give(world, me, COAT)
    assert worn(me) is RAG
    assert outfit.change(world, me, "on") is None
    run(world, 2)
    assert worn(me) is RAG  # only what comes from now on
    assert outfit.change(world, me, "best") is None and worn(me) is COAT


def test_not_during_a_trade():
    world, me = start(SWORD, RAG)
    me.trade = trade.Trade(world, me, make_player(2, 6, 5))
    give(world, me, COAT)
    assert worn(me) is RAG and outfit.change(world, me, "best") == "Finish your trade first."
    me.trade = None
    run(world, 1.2)
    assert worn(me) is COAT


def test_gems_and_enchantments_move_over_as_far_as_they_fit():
    world, me = start(SWORD, RAG)
    rag = me.places[WORN][CHEST]
    rag.gems, rag.enchants = ["opal", "ruby"], [["might", 1, 500], ["vigor", 2, 900]]
    me.recompute()
    coat = give(world, me, COAT)
    assert me.places[WORN][CHEST] is coat
    assert coat.gems == ["ruby"] and rag.gems == ["opal"]  # the best one first
    assert [e[:2] for e in coat.enchants] == [["vigor", 2]] and [e[:2] for e in rag.enchants] == [["might", 1]]
    assert notes(me) == ["You now wear Coat instead of Rag. 1 gem and 1 enchantment moved over."]
    assert any("GEM" in row for row in world.journal.take(world.now, True).item_log)


def test_what_is_in_the_new_one_stays_there():
    world, me = start(SWORD, RAG)
    rag = me.places[WORN][CHEST]
    rag.gems, rag.enchants = ["ruby"], [["vigor", 3, 700]]
    me.recompute()
    coat = give(world, me, COAT, gems=["opal"], enchants=[["vigor", 1, 800]])
    assert me.places[WORN][CHEST] is coat and coat.gems == ["opal"] and rag.gems == ["ruby"]
    assert coat.enchants[0][1] == 3 and rag.enchants == [["vigor", 1, 800]]  # the stronger one of a kind


def test_nothing_real_mixes_with_test_items():
    world, me = start(SWORD, RAG)
    rag = me.places[WORN][CHEST]
    rag.gems, rag.enchants = ["ruby"], [["vigor", 3, 700]]
    me.recompute()
    coat = give(world, me, COAT, test=True)
    assert not coat.gems and not coat.enchants and rag.gems == ["ruby"] and len(rag.enchants) == 1


def test_better_things_are_not_sold():
    world, me = start(SWORD, RAG)
    autosell.change(world, me, autosell.AT_ONCE, True, "", False)
    for kind in (COAT, RAG, PLATE):
        world.ground.add(5, 5, Item(0, kind, 1), 1, 60, source="wolf")
        world.ground.take(me, 5, 5)
        run(world, 1.2)
    assert worn(me) is COAT and COAT not in [i.kind for i in me.places[BAG].values()]
    assert me.gold > 0


def bag(me):
    return Counter(item.kind.key for item in me.places[BAG].values())


def test_better_things_stay_when_what_they_wear_is_locked():
    """It cannot go on then, but no way of selling many things at once takes it. A second one is loot."""
    world, me = start(SWORD, RAG, level=40)
    items.lock(world, me, tuple(item.id for item in me.places[WORN].values()), True)
    autosell.change(world, me, autosell.AT_ONCE, True, "", False)
    for kind in (COAT, RAG, COAT, PLATE, PLATE, ROBE):
        world.ground.add(5, 5, Item(0, kind, 1), 1, 60, source="wolf")
        world.ground.take(me, 5, 5)
        run(world, 1.2)
    assert worn(me) is RAG and bag(me) == {"coat": 1, "plate": 1}
    shop = next(npc for npc in world.npc_at.values())
    autosell.batch(world, me, shop.id, tuple(item.id for item in me.places[BAG].values()), True)
    assert bag(me) == {"plate": 1} and any("better than what you wear" in note for note in notes(me))
    plate = next(iter(me.places[BAG].values()))
    assert items.sell(world, me, shop.id, plate.id, 0) is None  # by hand they can


def test_full_backpacks_keep_what_is_better():
    world, me = start(SWORD, RAG, level=40, bag=[(COAT, 1), (PLATE, 1), (PLATE, 1), (ROBE, 1)])
    items.lock(world, me, tuple(item.id for item in me.places[WORN].values()), True)
    while items.free_slots(me):
        items.receive(world, me, Item(0, RAG, 1))
    before = me.hp, me.mp, me.max_hp, me.gear_armor, me.level
    assert autosell.make_room(world, me)
    assert bag(me) == {"plate": 1} and before == (me.hp, me.mp, me.max_hp, me.gear_armor, me.level)
    assert worn(me) is RAG and worn(me, MAIN_HAND) is SWORD


def test_what_they_are_not_ready_for_stays_too():
    world, me = start(SWORD, RAG, level=10, bag=[(PLATE, 1), (ROBE, 1), (COAT, 1)])
    items.lock(world, me, tuple(item.id for item in me.places[WORN].values()), True)
    assert [item.kind for item in outfit.finds(me)] == [PLATE]
    assert me.level == 10


def test_a_better_weapon_for_both_hands_is_compared_without_the_shield():
    world, me = start(SWORD, WALL, level=40)
    small = dataclasses.replace(GREATSWORD, key="small", attack=SWORD.attack)
    assert not outfit.is_find(me, Item(901, small, 1)) and outfit.is_find(me, Item(902, GREATSWORD, 1))
    assert worn(me, OFF_HAND) is WALL and me.shield


def test_a_change_of_clothes_is_noticed():
    world, me = start(SWORD, RAG, level=40)
    items.lock(world, me, tuple(item.id for item in me.places[WORN].values()), True)
    coat = Item(903, COAT, 1)
    assert outfit.is_find(me, coat)
    me.places[WORN][CHEST] = Item(904, PLATE, 1)
    me.recompute()
    assert not outfit.is_find(me, coat)


def test_a_look_changes_nothing_by_itself():
    world, me = start(SWORD, RAG)
    me.hp, me.mp, me.sheet_changed = 7, 3, False
    coat = Item(77, COAT, 1)
    coat.owner = me.id
    before = me.max_hp, me.gear_armor
    assert outfit.is_find(me, coat) and not outfit.is_find(me, Item(78, RAG, 1))
    assert (me.hp, me.mp, me.sheet_changed, me.max_hp, me.gear_armor) == (7, 3, False, *before) and worn(me) is RAG


@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_lost_or_doubled(seed):
    rng = random.Random(seed)
    world, me = start(SWORD, RAG, level=40)
    count = lambda: Counter(  # noqa: E731
        key for place in me.places for i in place.values() for key in [(i.kind.key, "item"), *((g, "gem") for g in i.gems), *((e[0], e[1], "enchant") for e in i.enchants)]
    )
    given = count()
    for _ in range(12):
        kind = rng.choice((RAG, COAT, PLATE, KNIFE, BLADE, SHIELD, WALL))
        gems = [rng.choice(("ruby", "opal", "pearl")) for _ in range(rng.randint(0, kind.sockets))]
        fitting = [key for key, e in ENCHANTS.items() if kind.slot in e.slots]
        enchants = [[key, rng.randint(1, 3), rng.randint(100, 900)] for key in rng.sample(fitting, min(len(fitting), rng.randint(0, kind.enchant_slots)))]
        if len(me.places[BAG]) == 8:
            me.places[BAG].clear()
            given = count()
        given.update([(kind.key, "item"), *((g, "gem") for g in gems), *((e[0], e[1], "enchant") for e in enchants)])
        give(world, me, kind, gems=list(gems), enchants=[list(e) for e in enchants])
        assert count() == given
        for item in me.carried():
            assert len(item.gems) <= item.kind.sockets and len(item.enchants) <= item.kind.enchant_slots
            assert len({e[0] for e in item.enchants}) == len(item.enchants)


def test_the_computer_does_that_its_own_way():
    world, me = start(SWORD, RAG)
    me.cpu = True
    give(world, me, COAT)
    assert worn(me) is RAG


def test_the_stronger_of_two_wins_in_every_slot():
    """Of things that differ only in how strong they are, the stronger one always wins."""
    world, me = start(SWORD, RAG, level=50)
    for slot in ("CHEST", "HEAD", "RING"):
        weak, strong = (item_kind(f"{slot}{n}", slot, armor=n, bonuses={"VITALITY": n}) for n in (5, 9))
        me.places[WORN][SLOTS.index(slot)] = Item(500, weak, 1, WORN, SLOTS.index(slot))
        me.recompute()
        assert outfit.is_find(me, Item(501, strong, 1)) and not outfit.is_find(me, Item(502, dataclasses.replace(weak), 1))


def test_others_see_what_somebody_wears():
    world, me = start(RAG, bag=[(COAT, 1)])
    pictures = {kind.key: dataclasses.replace(kind, sprite=f"{kind.key}_picture") for kind in (RAG, COAT)}
    for item in me.carried() + [me.places[WORN][CHEST]]:
        item.kind = pictures[item.kind.key]
    other = make_player(2, 6, 6)
    world.add(other)
    me.recompute()
    run(world, 0.1, start=world.now)
    assert me.look == me.vocation.look | {"worn": {"CHEST": "rag_picture"}}
    other.spawned.clear()
    [coat] = [i for i in me.places[BAG].values() if i.kind.key == "coat"]
    assert items.equip(world, me, coat) is None
    run(world, 0.1, start=world.now)
    assert other.spawned[me.id]["look"]["worn"] == {"CHEST": "coat_picture"} and world.take_update(me)["z"] == me.look
    assert outfit.change(world, me, "hide") is None
    run(world, 0.1, start=world.now)
    assert me.look == me.vocation.look and other.spawned[me.id]["look"] == me.look and me.autosell.wear
    assert world.take_update(me)["z"] == me.vocation.look and "z" not in (world.take_update(me) or {})  # you see it yourself, and are told once
    assert not autosell.load(me.autosell.stored()).show
    assert outfit.change(world, me, "show") is None
    run(world, 0.1, start=world.now)
    assert me.look["worn"] == {"CHEST": "coat_picture"} and world.take_update(me)["z"] == me.look


def test_other_clothes_while_you_play():
    world, me = start(RAG)
    blue = {"sprite": "citizen", "colors": ["#2f5fb3"] * 4}
    outfit.put_on(world, me, blue)
    run(world, 0.1, start=world.now)
    assert me.look == blue and world.take_update(me)["z"] == blue
    batch = world.journal.take(world.now, True)
    assert batch.outfits == [(me.id, blue)]
    outfit.put_on(world, me, None)
    world.journal.restore(batch)  # it could not be saved: the later choice counts
    assert world.journal.take(world.now, True).outfits == [(me.id, None)]
    outfit.put_on(world, me, None)
    assert not world.journal.take(world.now, True).outfits
    assert p.decode(msgpack.packb([p.C_OUTFIT, "wear", blue])) == p.Outfit("wear", blue) and p.decode(msgpack.packb([p.C_OUTFIT, "wear", None])) == p.Outfit("wear")
