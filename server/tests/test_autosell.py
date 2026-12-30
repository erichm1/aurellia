"""Selling by itself."""

import pytest

from game import autosell, items
from game.creatures import Progress
from game.gear import BAG, Item
from tests.helpers import GEM, SWORD, item_kind, make_player, make_world, npc_kind, run

HELMET = item_kind("helmet", "HEAD", value=20)
DUST = item_kind("dust", stack=100)


def start(*bag, mode=autosell.AT_ONCE, keys=("gem",), common=False, **world):
    world = make_world(items=(GEM, SWORD, HELMET, DUST), npcs=[npc_kind("shop", 6, 5, buys=True), npc_kind("guard", 5, 6)], **world)
    me = make_player(1, 5, 5, bag=bag)
    world.add(me)
    world.tick(1.0)
    for key in keys:
        assert autosell.change(world, me, mode, common, key, True) is None
    autosell.change(world, me, mode, common, "", False)
    return world, me


def leave(world, kind, quantity=1, craft=None, source="wolf"):
    world.ground.add(5, 5, Item(0, kind, quantity, craft=craft), quantity, 60, source=source)


def owns(me, kind):
    return sum(item.quantity for item in me.places[BAG].values() if item.kind is kind)


def test_what_is_on_the_list_is_sold_where_it_was_found():
    world, me = start()
    leave(world, GEM, 7)
    leave(world, SWORD)
    assert world.ground.take(me, 5, 5) is None
    assert me.gold == 7 * 5 * 80 // 100 and owns(me, GEM) == 0 and owns(me, SWORD) == 1
    log = world.journal.take(world.now, True).item_log
    assert sum(row[4] for row in log if row[3] == GEM.id) == 0  # came and went
    leave(world, GEM, 1, source="")  # what a player dropped
    world.ground.take(me, 5, 5)
    assert owns(me, GEM) == 1


def test_it_needs_no_room():
    world, me = start(*[(SWORD, 1)] * 8)
    leave(world, GEM)
    assert world.ground.take(me, 5, 5) is None and me.gold == 4 and not world.ground.piles.get((5, 5))


def test_common_equipment_but_nothing_better():
    world, me = start(keys=(), common=True)
    for craft in (None, [0, 1, 0, [], [], 3], [0, 3, 0, [], [], 9]):
        leave(world, HELMET, craft=craft)
    leave(world, GEM)
    world.ground.take(me, 5, 5)
    assert me.gold == 16 and owns(me, HELMET) == 2 and owns(me, GEM) == 1


def test_what_is_on_the_list_goes_up_to_uncommon():
    world, me = start(keys=("helmet",))
    for craft in ([0, 1, 0, [], [], 3], [0, 2, 0, [], [], 3], [1, 0, 0, [], [], 0]):
        leave(world, HELMET, craft=craft)
    world.ground.take(me, 5, 5)
    assert me.gold == 16 and owns(me, HELMET) == 2


def test_at_a_merchant_for_the_full_price():
    world, me = start((GEM, 6), (SWORD, 1), (GEM, 2, True), mode=autosell.MERCHANT)
    leave(world, GEM, 2)
    world.ground.take(me, 5, 5)
    assert me.gold == 0
    npcs = {npc.kind.key: npc for npc in world.npc_at.values()}
    autosell.visit(world, me, npcs["guard"])
    assert me.gold == 0
    autosell.visit(world, me, npcs["shop"])
    assert me.gold == 8 * 5 and owns(me, GEM) == 2 and owns(me, SWORD) == 1  # test items stay


def test_a_quest_keeps_what_it_needs():
    world, me = start()
    goal = type("Goal", (), {"kind": "DELIVER", "target": "gem"})
    world.content.quests["q"] = type("Quest", (), {"stages": (type("Stage", (), {"objectives": (goal,)}),)})
    me.quests["q"] = Progress(1, "ACTIVE", 0, [0], 0, 0.0)
    leave(world, GEM)
    world.ground.take(me, 5, 5)
    assert owns(me, GEM) == 1 and me.gold == 0


@pytest.mark.parametrize(("percent", "gold"), [(100, 5), (10, 1), (0, 0)])
def test_staff_decide_what_it_pays(percent, gold):
    world, me = start()
    me.autosell_changed = False
    world.pay_for_auto_sell(percent)
    leave(world, GEM)
    world.ground.take(me, 5, 5)
    assert me.gold == gold and me.autosell_changed


def test_better_things_go_on_unless_they_said_no():
    assert autosell.load({}).wear and autosell.load({"mode": 1, "common": True, "keys": []}).wear  # stored before there was such a choice
    assert not autosell.load({"wear": False}).wear


def test_the_list():
    world, me = start(keys=())
    assert autosell.change(world, me, 1, False, "dust", True) == "No merchant buys that."
    assert autosell.change(world, me, 1, False, "nonsense", True) == "No merchant buys that."
    autosell.change(world, me, 1, True, "gem", True)
    [(who, stored)] = world.journal.take(1.0).autosell
    assert who == me.id and stored == {"mode": 1, "common": True, "keys": ["gem"], "wear": True, "locked": [], "full": True, "show": True} and autosell.load(stored) == me.autosell
    autosell.change(world, me, 0, True, "gem", False)
    assert not me.autosell.keys
    items.receive(world, me, Item(0, GEM, 1))
    run(world, 1)
    assert owns(me, GEM) == 1

def person(me, key):
    return next(c for c in me.known if getattr(c.kind, "key", "") == key)


def shopkeeper(me):
    return person(me, "shop")


def test_merchants_buy_everything_but_pay_for_the_plain_thing():
    world, me = start(mode=autosell.OFF)
    for craft in ((0, 4, 0, (), (), 9), (5, 0, 1, (), (), 1)):
        items.receive(world, me, Item(0, SWORD, 1, craft=craft))
    items.receive(world, me, Item(0, SWORD, 1, tier=3))
    items.receive(world, me, Item(0, SWORD, 1, test=True))
    shop = shopkeeper(me)
    mine = [item for item in me.places[BAG].values() if item.kind is SWORD]
    assert [items.sell(world, me, shop.id, item.id, 0) for item in mine] == [None, None, None, "Test items cannot be sold."]
    assert me.gold == 3 * SWORD.value


def test_many_at_once():
    world, me = start((GEM, 7), (HELMET, 1), (SWORD, 1), (DUST, 9), mode=autosell.OFF)
    shop, ids = shopkeeper(me), [item.id for item in me.places[BAG].values()]
    worn = [item.id for item in me.places[1].values()]
    me.events.clear()
    assert autosell.batch(world, me, shop.id, tuple(worn)) == (items.GONE if worn else None)
    assert "does not want" in autosell.batch(world, me, shop.id, (*ids, ids[0], 987654))  # the dust
    assert me.gold == 7 * GEM.value + HELMET.value + SWORD.value and owns(me, DUST) == 9
    assert any("Sold 9 things" in str(event) for event in me.events)
    guard = person(me, "guard")
    assert "does not buy" in autosell.batch(world, me, guard.id, tuple(ids))


def test_a_quest_keeps_its_things(monkeypatch):
    world, me = start((GEM, 7), (HELMET, 1), mode=autosell.OFF)
    monkeypatch.setattr(autosell.quests, "needs", lambda world, player, key: key == GEM.key)
    assert autosell.batch(world, me, shopkeeper(me).id, tuple(item.id for item in me.places[BAG].values())) is None
    assert owns(me, GEM) == 7 and owns(me, HELMET) == 0


def test_full_backpacks_sell_everything_that_is_not_locked():
    fine = item_kind("axe", "MAIN_HAND", value=1000)
    world, me = start((SWORD, 1), (GEM, 7), (GEM, 3, True), *[(HELMET, 1)] * 4, mode=autosell.OFF, keys=())
    kept = next(item for item in me.places[BAG].values() if item.kind is SWORD)
    rare = next(item for item in me.places[BAG].values() if item.kind is HELMET)
    rare.rarity, rare.plus = 4, 3
    items.lock(world, me, (kept.id,), True)
    world.journal.take(world.now, True)
    assert len(items.free_slots(me)) == 1
    leave(world, fine)
    assert world.ground.take(me, 5, 5) is None  # that was the last slot
    assert {item.kind.key for item in me.places[BAG].values()} == {"sword", "gem"} and owns(me, GEM) == 3  # test items stay
    price = 7 * GEM.value * 80 // 100 + 4 * 16 + 800
    assert me.gold == price
    batch = world.journal.take(world.now, True)
    assert sum(row[3] for row in batch.gold_log) == price
    assert any("Your backpacks were full: sold 12 things" in str(event) for event in me.events)


def test_what_a_cavebot_needs_stays():
    world, me = start((GEM, 7), (GEM, 6), *[(HELMET, 1)] * 6, mode=autosell.OFF, keys=())
    me.keeps = {"gem": 10}
    assert autosell.make_room(world, me) and owns(me, GEM) == 10 and owns(me, HELMET) == 0
    assert me.gold == 3 * GEM.value * 80 // 100 + 6 * 16 and me.keeps == {"gem": 10}
    assert not autosell.make_room(world, me)  # there is room now


def test_a_new_connection_starts_afresh():
    world, me = start()
    me.passives, me.hauls, me.keeps = {7: None}, True, {"gem": 10}
    me.passives_changed = False
    me.resend_view()
    assert me.passives_changed and not me.hauls and not me.keeps


def test_a_cavebot_sells_what_a_quest_asks_for(monkeypatch):
    world, me = start((GEM, 7), mode=autosell.OFF, keys=())
    monkeypatch.setattr(autosell.quests, "needs", lambda world, player, key: True)
    ids = tuple(item.id for item in me.places[BAG].values())
    autosell.batch(world, me, shopkeeper(me).id, ids)
    assert owns(me, GEM) == 7
    autosell.batch(world, me, shopkeeper(me).id, ids, True)
    assert owns(me, GEM) == 0 and me.gold == 7 * GEM.value


def test_what_did_not_fit_is_taken_after_the_sale():
    world, me = start(*[(HELMET, 1)] * 8, mode=autosell.OFF, keys=())
    leave(world, GEM, 5)
    assert world.ground.take(me, 5, 5) is None
    assert owns(me, GEM) == 5 and owns(me, HELMET) == 0 and me.gold == 8 * 16


@pytest.mark.parametrize("why", ["off", "staff", "computer", "cavebot", "locked", "priceless"])
def test_full_backpacks_that_stay_full(why):
    world, me = start(*[(DUST if why == "priceless" else HELMET, 1)] * 8, mode=autosell.OFF, keys=())
    if why == "off":
        autosell.change(world, me, autosell.OFF, False, "", False, False)
    elif why == "staff":
        world.pay_for_auto_sell(0)
    elif why == "computer":
        me.cpu = True
    elif why == "cavebot":
        me.hauls = True  # it walks to town
    elif why == "locked":
        items.lock(world, me, tuple(item.id for item in me.places[BAG].values()), True)
    leave(world, GEM, 5)
    assert world.ground.take(me, 5, 5) and me.gold == 0 and len(me.places[BAG]) == 8


def test_the_choice_about_full_backpacks_is_kept():
    world, me = start()
    autosell.change(world, me, 0, False, "", False, False)
    autosell.change(world, me, 1, True, "", False)
    assert not me.autosell.full and not autosell.load(me.autosell.stored()).full and autosell.load({}).full
