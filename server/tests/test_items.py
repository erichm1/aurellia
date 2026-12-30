"""Items, gold, loot, shops and trading, without a database."""

import random
from collections import Counter

import pytest

from game.bosses import Merit
from game import combat, items, packs, trade
from game import protocol as p
from game.content import SLOTS, LootDef, NpcDef, Rates
from game.gear import AMMO, BAG, DEPOT, MAIN_HAND, OFF_HAND, PACKS, WORN
from tests.helpers import (
    ARCHER, ARROW, BOW, FIGHTER, GEM, ITEMS, MAGE, PACK, SHIELD, SWORD, WAND, add_monster, events, item_kind, make_player,
    make_world, run, spell,
)  # fmt: skip

PASSIVE = {"abilities": (), "aggro_range": 0, "leash_range": 99}
BOLT = item_kind("bolt", "AMMO", attack=9, ammo="BOLT", stack=100)
FINE_ARROW = item_kind("fine_arrow", "AMMO", attack=7, ammo="ARROW", stack=100)
HARD_ARROW = item_kind("hard_arrow", "AMMO", attack=9, ammo="ARROW", stack=100, level=50)
SMITH = NpcDef("smith", "Smith", {"sprite": "knight"}, 6, 5, 4, "Hello.", False, True, ((SWORD, 30), (ARROW, 3)))
BANKER = NpcDef("banker", "Banker", {"sprite": "noble"}, 4, 5, 4, "Hello.", True, False, ())
POTION = item_kind("potion", kind="POTION", stack=10, use=spell("item:potion", effect="HEAL", target="SELF", group="POTION", scaling="FLAT", power=50, mana=0, cooldown=1.0))  # fmt: skip
RUNE = item_kind("rune", kind="RUNE", stack=10, level=5, use=spell("item:rune", target="SPOT", size=1, mana=0, magic=0))


def bag(player):
    return {slot: (item.kind.key, item.quantity) for slot, item in sorted(player.places[BAG].items())}


def start(*players, **world):
    world = make_world(**world)
    for player in players:
        world.add(player)
    world.tick(1.0)
    return world


def item_at(player, slot, place=BAG):
    return player.places[place][slot]


# ---------------------------------------------------------- inventory, gear


def test_move_split_merge_swap():
    me = make_player(bag=[(GEM, 7), (GEM, 5), (SHIELD, 1)])
    world = start(me)
    gems, more, shield = (item_at(me, slot) for slot in range(3))
    assert items.move(world, me, gems.id, BAG, 5, 3) is None
    assert bag(me) == {0: ("gem", 4), 1: ("gem", 5), 2: ("shield", 1), 5: ("gem", 3)}
    assert items.move(world, me, gems.id, BAG, 1, 0) is None
    assert bag(me) == {1: ("gem", 9), 2: ("shield", 1), 5: ("gem", 3)}
    assert items.move(world, me, item_at(me, 5).id, BAG, 1, 0) is None  # only one more fits
    assert bag(me) == {1: ("gem", 10), 2: ("shield", 1), 5: ("gem", 2)}
    assert items.move(world, me, more.id, BAG, 2, 0) is None
    assert bag(me) == {1: ("shield", 1), 2: ("gem", 10), 5: ("gem", 2)}
    assert items.move(world, me, more.id, BAG, 8, 0) == "There is no such slot."
    assert items.move(world, me, more.id, BAG, 1, 4) == "Choose an empty slot."
    assert items.move(world, me, 12345, BAG, 1, 0) == items.GONE
    assert items.move(world, me, shield.id, DEPOT, -1, 0) == "Stand next to a depot chest first."


def test_equipment_changes_your_numbers():
    strong = item_kind("gauntlets", "RING", bonuses={"STRENGTH": 5000, "VITALITY": 10}, resist={"FIRE": 90}, armor=4, level=5)
    me = make_player(wearing=(), bag=[(strong, 1), (SWORD, 1)], xp=0)
    world = start(me)
    before = me.max_hp
    assert me.weapon.name == "Fists"
    assert items.equip(world, me, item_at(me, 0)) == "Gauntlets needs level 5."
    me.level = 5
    assert items.equip(world, me, item_at(me, 0)) is None
    assert me.attribute("STRENGTH") == 3000  # the cap holds with gear too
    assert me.resist == {"FIRE": 75} and me.gear_armor == 4 and me.max_hp > before
    items.equip(world, me, item_at(me, 1))
    assert me.weapon is SWORD
    me.level = 1  # died: still worn, but no help
    me.recompute()
    assert me.gear_armor == 0 and me.attribute("STRENGTH") == me.attributes["STRENGTH"]


def test_only_the_right_class_can_wear_it():
    staff = item_kind("staff", "MAIN_HAND", vocations=frozenset({"arcanist"}), weapon_skill="MAGIC")
    me = make_player(bag=[(staff, 1), (GEM, 1)])
    world = start(me)
    assert items.move(world, me, item_at(me, 0).id, WORN, MAIN_HAND, 0) == "Your class cannot use Staff."
    assert items.move(world, me, item_at(me, 1).id, WORN, 0, 0) == "You cannot wear that."


def test_two_handed_weapons_and_shields():
    me = make_player(wearing=(SWORD, SHIELD), bag=[(BOW, 1)])
    world = start(me)
    assert items.equip(world, me, item_at(me, 0)) is None
    assert OFF_HAND not in me.places[WORN] and me.weapon is BOW
    assert Counter(key for key, _ in bag(me).values()) == {"sword": 1, "shield": 1}
    shield = next(i for i in me.places[BAG].values() if i.kind is SHIELD)
    assert items.equip(world, me, shield) is None
    assert me.weapon.name == "Fists" and me.shield  # the bow made way

    full = make_player(2, wearing=(SWORD, SHIELD), bag=[(BOW, 1)] + [(WAND, 1)] * 7)
    world.add(full)
    assert items.equip(world, full, item_at(full, 0)) == "Make some room in your backpack first."
    assert full.weapon is SWORD and full.shield


def test_depot_needs_a_chest():
    me = make_player(x=5, y=5, bag=[(GEM, 7)])
    world = start(me, depots=[(6, 6)])
    gems = item_at(me, 0)
    assert items.move(world, me, gems.id, DEPOT, -1, 3) is None
    assert items.move(world, me, gems.id, DEPOT, 119, 0) is None
    assert bag(me) == {} and len(me.places[DEPOT]) == 2
    world.teleport(me, 20, 20)
    assert items.move(world, me, gems.id, BAG, 0, 0) == "Stand next to a depot chest first."


# ------------------------------------------------------------ in a fight


def test_bows_need_arrows_and_use_them_up():
    me = make_player(x=5, y=5, vocation=ARCHER)
    world = start(me)
    arrows = item_at(me, AMMO, WORN)
    arrows.quantity = 2
    rat = add_monster(world, 8, 5, hp=10_000, **PASSIVE)
    world.set_target(me, rat.id)
    run(world, 10)
    assert len(events(me, p.E_HIT)) == 2
    assert AMMO not in me.places[WORN] and me.ammo is None
    assert ("Your Bow needs arrows.",) in events(me, p.E_HINT)
    assert world.take_update(me)["i"][-1] == (arrows.id,)


def test_weapon_spells_need_the_right_weapon():
    shot, strike = spell(1, scaling="WEAPON", range=6), spell(2, scaling="WEAPON", range=1, group="SUPPORT")
    me = make_player(x=5, y=5, vocation=ARCHER)
    world = start(me, spells=[shot, strike])
    rat = add_monster(world, 6, 5, hp=10_000, **PASSIVE)
    world.set_target(me, rat.id)
    assert world.cast(me, 1, None) is None and item_at(me, AMMO, WORN).quantity == 99
    items.destroy(world, me, item_at(me, AMMO, WORN))
    me.recompute()
    assert world.cast(me, 2, None) == "Your Bow needs arrows."
    items.destroy(world, me, item_at(me, MAIN_HAND, WORN))
    me.recompute()
    run(world, 5)
    assert world.cast(me, 1, None) == "Spell 1 needs a ranged weapon."
    assert world.cast(me, 2, None) is None  # with bare hands


def test_armor_and_resistance_reduce_damage():
    from game import combat

    def hurt(wearing, element):
        me = make_player(x=5, y=5, wearing=wearing, hp=10_000)
        world = start(me)
        wolf = add_monster(world, 6, 5, **PASSIVE)
        me.max_hp = me.hp = 10_000
        combat.hurt_player(world, me, 1000, element, wolf)
        return 10_000 - me.hp

    plate = item_kind("plate", "CHEST", armor=100)
    cloak = item_kind("cloak", "CHEST", resist={"FIRE": 50})
    assert hurt((plate,), "PHYSICAL") < 0.6 * hurt((), "PHYSICAL")
    assert hurt((plate,), "FIRE") == hurt((), "FIRE")
    assert hurt((cloak,), "FIRE") == pytest.approx(0.5 * hurt((), "FIRE"), abs=1)
    assert hurt((SHIELD,), "PHYSICAL") < hurt((), "PHYSICAL")


def test_a_potion_for_somebody_else():
    mana = item_kind("mana", kind="POTION", stack=10, use=spell("item:mana", effect="MANA", target="SELF", group="POTION", scaling="FLAT", power=20, mana=0, cooldown=1.0))
    me, friend = make_player(1, 10, 10, bag=[(POTION, 9), (mana, 9)]), make_player(2, 11, 10)
    world = start(me, friend, items=[POTION, mana])
    assert "already" in items.use(world, me, "potion", (11, 10)) and "P2’s mana" in items.use(world, me, "mana", (11, 10))
    friend.hp, friend.mp, me.hp = 1, 0, me.max_hp - 5
    assert "another player" in items.use(world, me, "potion", (10, 11)) and item_at(me, 0).quantity == 9
    assert items.use(world, me, "potion", (11, 10)) is None and friend.hp > 1 and me.hp == me.max_hp - 5
    run(world, 1.2)
    friend.mp = 0
    assert items.use(world, me, "mana", (11, 10)) is None and friend.mp > 0
    run(world, 1.2)
    me.hp -= 20
    before = me.hp
    assert items.use(world, me, "potion", (10, 10)) is None and me.hp > before and item_at(me, 0).quantity == 7
    run(world, 1.2)
    friend.x, friend.hp = 13, 1
    assert "next to P2" in items.use(world, me, "potion", (13, 10))


def test_potions_and_runes():
    me = make_player(x=5, y=5, vocation=MAGE, bag=[(POTION, 2), (RUNE, 3), (GEM, 1)])
    world = start(me, items=(*ITEMS, POTION, RUNE))
    use = lambda key, spot=None: items.use(world, me, key, spot)  # noqa: E731
    assert use("potion") == "You are already at full health."
    me.hp = 10
    assert use("potion") is None
    assert me.hp > 30 and bag(me)[0] == ("potion", 1) and me.mp == me.max_mp
    assert use("potion") == "Not ready yet."
    run(world, 1.1)
    assert use("potion") is None and 0 not in bag(me)
    assert use("potion") == "You have no Potion."
    assert use("rune", (8, 5)) == "Rune needs level 5."
    me.level = 5
    rat = add_monster(world, 8, 5, hp=1000, **PASSIVE)
    assert use("rune", (8, 5)) is None and rat.hp < 1000 and bag(me)[1] == ("rune", 2)
    assert use("gem") == "You cannot use that."
    assert use("nothing") == "There is no such item."


def test_using_equipment_toggles_it():
    me = make_player(bag=[(SHIELD, 1)])
    world = start(me)
    assert items.use(world, me, "shield", None) is None and me.shield
    assert items.use(world, me, "shield", None) is None and not me.shield and bag(me) == {0: ("shield", 1)}


# -------------------------------------------------------------------- loot


def drop_table(**extra):
    return kind_with(gold=(10, 10), loot=(LootDef(GEM, 1.0, (2, 2)), LootDef(SWORD, 0.0, (1, 1))), **extra)


def kind_with(**extra):
    return PASSIVE | extra


def test_loot_goes_straight_to_the_top_fighter():
    a, b = make_player(1, 9, 10), make_player(2, 30, 10)
    world = start(a, b)
    rat = add_monster(world, 10, 10, hp=60, **drop_table())
    rat.threat, rat.hp = {b.id: 50}, 1
    world.set_target(a, rat.id)
    world.tick(2.0)
    assert b.gold == 10 and bag(b) == {0: ("gem", 2)} and a.gold == 0 and not bag(a)  # however far away they are
    assert not world.ground.piles and "l" not in (world.take_update(a) or {})
    assert events(b, p.E_NOTE) == [("Dummy: 10 gold, 2x Gem.",)]  # told only once
    assert {row[1] for row in world.journal.take(world.now, True).item_log} == {"LOOT"}


def test_what_does_not_fit_stays_on_the_ground():
    me = make_player(x=9, y=10, bag=[(SHIELD, 1)] * 8)
    me.autosell.full = False
    world = start(me)
    rat = add_monster(world, 10, 10, hp=1, **drop_table())
    world.set_target(me, rat.id)
    world.tick(2.0)
    assert me.gold == 10 and [(s.key, s.quantity) for s in world.ground.piles[10, 10]] == [("gem", 2)]
    assert (items.FULL,) in events(me, p.E_HINT)
    items.destroy(world, me, item_at(me, 0))
    assert world.ground.take(me, 10, 10) is None and bag(me)[0] == ("gem", 2)


def test_others_things_on_the_same_tile_are_left_alone():
    me, other = make_player(1, 9, 10), make_player(2, 11, 10)
    world = start(me, other)
    world.ground.add(10, 10, None, 7, 60)  # dropped by somebody
    world.ground.add(10, 10, None, 5, 60, owner=other.id, source="dummy")
    rat = add_monster(world, 10, 10, hp=1, **drop_table())
    world.set_target(me, rat.id)
    world.tick(2.0)
    assert me.gold == 10 and sorted(s.quantity for s in world.ground.piles[10, 10]) == [5, 7]


def test_loot_on_the_ground_belongs_to_the_top_fighter_first():
    a, b = make_player(1, 9, 10), make_player(2, 11, 10)
    world = start(a, b)
    rat = add_monster(world, 10, 10, hp=60, **drop_table())
    world.ground.leave_loot(rat, [(b, None, 0)])
    assert world.take_update(a)["l"] == [(10, 10, "bag")]
    assert ("Dummy: 10 gold, 2x Gem.",) in events(b, p.E_NOTE)
    assert "belongs to P2" in world.ground.take(a, 10, 10)
    assert world.ground.gather(b) is None
    assert b.gold == 10 and bag(b) == {0: ("gem", 2)} and a.gold == 0
    assert world.take_update(a)["l"] == [(10, 10, None)]


def test_after_a_while_anyone_may_take_it_and_then_it_is_gone():
    a, b = make_player(1, 9, 10), make_player(2, 11, 10)
    world = start(a, b)
    for x in (10, 12):
        rat = add_monster(world, x, 10, hp=1, **drop_table())
        world.ground.leave_loot(rat, [(b, None, 0)])
        world.remove(rat)
    run(world, 31)
    assert world.ground.take(a, 10, 10) is None and a.gold == 10
    run(world, 200)
    assert not world.ground.piles


def test_everyone_who_fought_a_boss_gets_their_own():
    a, b, late = make_player(1, 9, 10), make_player(2, 11, 10), make_player(3, 10, 11)
    world = start(a, b, late)
    boss = add_monster(world, 10, 10, hp=1000, boss=True, **drop_table())
    boss.merits, boss.hp = {a.id: Merit("P1", 600), b.id: Merit("P2", 390), late.id: Merit("P3", 10)}, 1
    world.set_target(a, boss.id)
    world.tick(2.0)
    for player in (a, b):
        assert player.gold == 10 and bag(player) == {0: ("gem", 2)}
    assert late.gold == 0 and not bag(late) and not world.ground.piles
    world.ground.leave_loot(boss, [(b, None, 0)])  # what does not fit is still seen by nobody else
    assert world.take_update(b)["l"] and "l" not in (world.take_update(late) or {})
    assert world.ground.take(late, 10, 10) == "There is nothing to take here."


def test_loot_rate_and_summoned_monsters():
    me = make_player(x=9, y=10)
    world = start(me)
    world.rates = Rates((("LOOT", 1, None, 3.0),))
    rat = add_monster(world, 10, 10, hp=1, **drop_table())
    world.set_target(me, rat.id)
    world.tick(2.0)
    assert me.gold == 30 and bag(me) == {0: ("gem", 6)}
    minion = add_monster(world, 10, 9, hp=1, **drop_table())
    minion.summoner = minion
    world.set_target(me, minion.id)
    run(world, 3)
    assert not world.ground.piles


def test_a_full_backpack_leaves_the_rest():
    me = make_player(x=5, y=5, bag=[(SHIELD, 1)] * 7 + [(GEM, 9)])
    me.autosell.full = False
    world = start(me)
    assert world.ground.drop(me, item_at(me, 0).id, 0) is None
    assert world.ground.drop(me, item_at(me, 7).id, 5) is None
    me.places[BAG][0] = me.places[BAG].pop(1)
    items.receive(world, me, items.Item(0, SHIELD, 1))
    assert world.ground.gather(me) == items.FULL
    assert bag(me)[7] == ("gem", 9)
    assert world.ground.contents(me, (5, 5))[0][1:] == ("shield", 1, 0, None)


def test_piles_are_shown_once_and_only_nearby():
    me, far = make_player(1, 5, 5, bag=[(GEM, 9)]), make_player(2, 50, 50)
    world = start(me, far)
    world.take_update(me)
    world.ground.drop(me, item_at(me, 0).id, 0)
    world.ground.look(me, 5, 5)
    update = world.take_update(me)
    assert update["l"] == [(5, 5, "gem")] and update["o"][:2] == [5, 5] and update["o"][2][0][1:] == ("gem", 9, 0, None)
    assert "l" not in (world.take_update(far) or {})
    world.teleport(far, 6, 6)
    assert world.take_update(far)["l"] == [(5, 5, "gem")]
    world.teleport(me, 40, 40)
    update = world.take_update(me)
    assert update["l"] == [(5, 5, None)] and update["o"] is None


# ----------------------------------------------------------- shop and bank


def test_shop():
    me = make_player(x=5, y=5, gold=100, bag=[(GEM, 4)])
    world = start(me, npcs=[SMITH, BANKER])
    smith, banker = (next(n for n in world.npc_at.values() if n.name == name) for name in ("Smith", "Banker"))
    assert items.buy(world, me, smith.id, "gem", 1) == "Smith does not sell that."
    assert "costs 1 platinum, 20 gold" in items.buy(world, me, smith.id, "sword", 4)
    assert items.buy(world, me, smith.id, "sword", 2) is None
    assert me.gold == 40 and [key for key, _ in bag(me).values()].count("sword") == 2
    assert items.sell(world, me, smith.id, item_at(me, 0).id, 3) is None
    assert me.gold == 55 and bag(me)[0] == ("gem", 1)
    assert items.sell(world, me, banker.id, item_at(me, 0).id, 0) == "Banker does not want that."
    assert items.sell(world, me, smith.id, item_at(me, MAIN_HAND, WORN).id, 0) == items.GONE  # not what you wear
    world.teleport(me, 20, 5)
    assert items.buy(world, me, smith.id, "arrow", 1) in ("They are gone.", "Come closer to Smith.")


def test_buying_needs_room():
    me = make_player(x=5, y=5, gold=10**6, bag=[(SHIELD, 1)] * 7 + [(ARROW, 60)])
    world = start(me, npcs=[SMITH])
    [smith] = world.npc_at.values()
    assert items.buy(world, me, smith.id, "arrow", 41) == items.FULL and me.gold == 10**6
    assert items.buy(world, me, smith.id, "arrow", 40) is None and bag(me)[7] == ("arrow", 100)


def test_bank():
    me = make_player(x=5, y=5, gold=100)
    world = start(me, npcs=[BANKER])
    [banker] = world.npc_at.values()
    assert items.bank(world, me, banker.id, 70) is None
    assert (me.gold, me.bank) == (30, 70)
    assert items.bank(world, me, banker.id, 31) and items.bank(world, me, banker.id, -71)
    assert items.bank(world, me, banker.id, -70) is None
    assert (me.gold, me.bank) == (100, 0)


def test_townspeople_block_the_way_and_cannot_be_fought():
    me = make_player(x=5, y=5)
    world = start(me, npcs=[SMITH], spells=[spell(target="AROUND", size=2)])
    [smith] = world.npc_at.values()
    world.queue_move(me, 1, 2)
    world.tick(2.0)
    assert (me.x, me.y) == (5, 5)
    world.set_target(me, smith.id)
    assert world.cast(me, 1, None) is None
    run(world, 3)
    assert me.target is None and not events(me, p.E_HIT)


# ------------------------------------------------------------------- trade


def trading(**extra):
    a = make_player(1, 5, 5, gold=100, bag=[(GEM, 7), (SHIELD, 1)])
    b = make_player(2, 6, 5, gold=50, bag=[(PACK, 1)], **extra)
    world = start(a, b)
    assert trade.ask(world, a, b.id) is None and a.trade is None
    assert trade.ask(world, b, a.id) is None
    return world, a, b, a.trade


def test_trade():
    world, a, b, deal = trading()
    assert deal and deal is b.trade
    assert deal.offer(a, 30, [(item_at(a, 0).id, 5), (item_at(a, 1).id, 0)]) is None
    assert deal.offer(b, 0, [(item_at(b, 0).id, 0)]) is None
    assert "just changed" in deal.accept(a, deal.version)
    run(world, 2)
    assert deal.accept(a, deal.version) is None and a.trade
    assert deal.accept(b, deal.version) is None and not a.trade and not b.trade and not world.trades
    assert (a.gold, b.gold) == (70, 80)
    assert sorted(bag(a).values()) == [("gem", 2)] and [pack.kind for pack in a.places[PACKS].values()] == [PACK]
    assert sorted(bag(b).values()) == [("gem", 5), ("shield", 1)]


def test_a_changed_offer_cannot_be_accepted_by_surprise():
    world, a, b, deal = trading()
    deal.offer(a, 0, [(item_at(a, 0).id, 7)])
    run(world, 2)
    seen = deal.version
    assert deal.accept(b, seen) is None
    deal.offer(a, 0, [(item_at(a, 0).id, 1)])  # the classic trick
    run(world, 2)
    assert "just changed" in deal.accept(b, seen)
    assert deal.accept(a, deal.version) is None
    assert a.trade and bag(a)[0] == ("gem", 7)  # b has not agreed to this
    world.ground.drop(a, item_at(a, 0).id, 0)
    run(world, 0.1)
    assert deal.describe(b)["theirs"] == {"gold": 0, "items": [], "accepted": False}


def test_trade_ends_when_somebody_leaves_or_walks_away():
    world, a, b, _ = trading()
    world.remove(b)
    assert a.trade is None and a.gold == 100
    world, a, b, _ = trading()
    world.teleport(b, 30, 30)
    run(world, 0.1)
    assert a.trade is None and b.trade is None


def test_trade_needs_room_on_both_sides():
    world, a, b, deal = trading()
    for _ in range(7):
        items.receive(world, b, items.Item(0, SHIELD, 1))
    deal.offer(a, 0, [(item_at(a, 0).id, 0)])
    run(world, 2)
    deal.accept(a, deal.version)
    deal.accept(b, deal.version)
    assert b.trade and ("P2 has no room for that.",) in events(a, p.E_HINT)
    assert bag(a)[0] == ("gem", 7)


def test_only_your_own_backpack_can_be_offered():
    world, a, b, deal = trading()
    sword, theirs = item_at(a, MAIN_HAND, WORN).id, item_at(b, 0).id
    gems = item_at(a, 0).id
    for gold, offered in ((0, [(sword, 0)]), (0, [(theirs, 0)]), (101, []), (0, [(gems, 1), (gems, 1)]), (0, [(gems, 1)] * 21)):
        assert deal.offer(a, gold, offered)
    assert deal.offer(a, 0, [(gems, 999)]) is None and deal.describe(b)["theirs"]["items"] == [(gems, "gem", 7, 0, [], None)]


# -------------------------------------------------------------- everything


class Table:
    """The items table: the same rules as the real one."""

    def __init__(self, players):
        self.rows = {i.id: (i.kind.id, p.id, i.quantity, i.place, i.slot, i.test, i.tier, i.enchants) for p in players for place in p.places for i in place.values()}
        self.purses = {}

    def commit(self, batch):
        for item_id in [*batch.removed, *(row[0] for row in batch.items)]:
            self.rows.pop(item_id, None)
        for item_id, *row in batch.items:
            assert item_id not in self.rows
            self.rows[item_id] = tuple(row)
        slots = [(owner, place, slot) for _, owner, _, place, slot, *_ in self.rows.values()]
        assert len(slots) == len(set(slots))
        self.purses |= {player: (gold, bank) for player, gold, bank in batch.purses}


@pytest.mark.parametrize("seed", range(12))
def test_nothing_is_ever_copied_or_lost(seed):
    """Thousands of random actions, with saving that sometimes fails. Everything must still be there, exactly once."""
    rng = random.Random(seed)
    a = make_player(1, 5, 5, gold=1000, bag=[(GEM, 9), (GEM, 4), (ARROW, 90), (PACK, 1), (SHIELD, 1), (BOW, 1), (ARROW, 50, True), (SWORD, 1, True)])
    b = make_player(2, 5, 6, gold=1000, bag=[(GEM, 2), (ARROW, 30), (SWORD, 1), (PACK, 1), (WAND, 1)], vocation=FIGHTER)
    world = start(a, b, depots=[(6, 6)], npcs=[NpcDef("bank", "Bank", {}, 4, 5, 4, "", True, False, ())])
    [banker] = world.npc_at.values()
    table = Table([a, b])

    def total():
        count = Counter()
        for player in (a, b):
            count["gold"] += player.gold + player.bank
            for number, place in enumerate(player.places):
                for slot, item in place.items():
                    assert (item.owner, item.place, item.slot) == (player.id, number, slot)
                    assert 0 < item.quantity <= item.kind.stack
                    assert number != WORN or SLOTS.index(item.kind.slot) == slot
                    if item.test:  # never merges with real ones and never leaves its owner, but dropping it destroys it
                        assert player is a and item.kind in (ARROW, SWORD)
                    else:
                        count[item.kind.key] += item.quantity
            assert all(packs.has_slot(player, slot) for slot in player.places[BAG])
        for stacks in world.ground.piles.values():
            for stack in stacks:
                assert not (stack.item and stack.item.test)
                count[stack.key] += stack.quantity
        return count

    before, done = total(), Counter()
    for step in range(2500):
        me, other = rng.sample((a, b), 2)
        own = [item for place in me.places for item in place.values()]
        thing = rng.choice(own).id if own else 0
        quantity = rng.choice((0, 0, 1, 3, 50))
        action = rng.randrange(8)
        result = "skipped"
        if action <= 2:
            result = items.move(world, me, thing, rng.randrange(3), rng.randrange(-1, 14), quantity)
        elif action == 3:
            result = world.ground.drop(me, thing, quantity)
        elif action == 4:
            result = world.ground.gather(me)
        elif action == 5:
            result = items.bank(world, me, banker.id, rng.randrange(-500, 500))
        elif action == 6 and not me.trade:
            result = trade.ask(world, me, other.id)
        elif me.trade:
            result = me.trade.offer(me, rng.randrange(300), [(i.id, quantity) for i in rng.sample(own, min(len(own), 2))])
            for player in (me, other) if rng.random() < 0.7 else ():
                world.now += 2
                if player.trade:
                    result = player.trade.accept(player, player.trade.version)
        done[action, result is None] += 1
        world.tick(world.now + 0.05)
        assert total() == before, (step, action)
        if rng.random() < 0.2:
            batch = world.journal.take(world.now)
            if rng.random() < 0.3:
                world.journal.restore(batch)
            else:
                table.commit(batch)
    table.commit(world.journal.take(world.now, everything=True))
    assert table.rows == {
        i.id: (i.kind.id, player.id, i.quantity, i.place, i.slot, i.test, i.tier, i.enchants, i.craft) for player in (a, b) for place in player.places for i in place.values()
    }
    assert all(table.purses[player.id] == (player.gold, player.bank) for player in (a, b))
    assert all(done[action, True] > 10 for action in range(8)), done


def test_the_next_arrows_come_out_of_the_backpack_by_themselves():
    me = make_player(1, 5, 5, ARCHER, wearing=(BOW, ARROW), bag=[(BOLT, 9), (HARD_ARROW, 9), (FINE_ARROW, 1), (ARROW, 2)])
    world = start(me)
    me.places[WORN][AMMO].quantity = 1
    shot = []
    while AMMO in me.places[WORN]:
        shot.append(me.places[WORN][AMMO].kind.key)
        assert me.ammo is me.places[WORN][AMMO].kind
        items.spend_ammo(world, me)
    # First more of the same, then others that fit the bow and that they may use.
    assert shot == ["arrow", "arrow", "arrow", "fine_arrow"]
    assert {item.kind.key for item in me.places[BAG].values()} == {"bolt", "hard_arrow"} and me.ammo is None


def test_whoever_gets_arrows_after_the_last_one_shoots_on():
    me = make_player(1, 5, 5, ARCHER, wearing=(BOW,), bag=[(ARROW, 2)])
    world = start(me)
    assert me.ammo is None and combat._ammo_missing(world, me) is None and me.ammo is ARROW
    me.places[WORN][AMMO].quantity = 1
    items.spend_ammo(world, me)
    assert "needs arrows" in combat._ammo_missing(world, me)
