"""Locked things stay with whoever locked them."""

from game import anvil, arrange, autosell, forge, items, outfit, trade
from game.gear import BAG, DEPOT, WORN, Item
from tests.helpers import GEM, SWORD, item_kind, make_player, make_world, npc_kind, run

RAG = item_kind("rag", "CHEST", armor=2, value=5)
PLATE = item_kind("plate", "CHEST", armor=60, value=500)
item_at = lambda me, slot: me.places[BAG][slot]  # noqa: E731


def start(*bag, wearing=(), **player):
    world = make_world(items=(GEM, SWORD, RAG, PLATE), npcs=[npc_kind("shop", 6, 5, buys=True)], depots={(4, 5)})
    me = make_player(1, 5, 5, bag=bag, wearing=wearing, **player)
    world.add(me)
    run(world, 1.5, start=1.0)
    return world, me


def lock(world, me, *things, on=True):
    assert items.lock(world, me, tuple(item.id for item in things), on) is None


def test_it_is_not_sold_in_any_way():
    world, me = start((SWORD, 1), (SWORD, 1), (GEM, 5), wearing=(SWORD,))
    shop = next(iter(world.npc_at.values()))
    kept, other, gems = (item_at(me, i) for i in range(3))
    lock(world, me, kept, gems)
    assert items.sell(world, me, shop.id, kept.id, 0) == items.LOCKED and items.sell(world, me, shop.id, gems.id, 1) == items.LOCKED
    assert autosell.batch(world, me, shop.id, (kept.id, other.id, gems.id)) is None
    assert set(me.places[BAG].values()) == {kept, gems} and me.gold == SWORD.value
    autosell.change(world, me, autosell.MERCHANT, True, "gem", True)
    autosell.visit(world, me, shop)
    assert set(me.places[BAG].values()) == {kept, gems}
    lock(world, me, kept, gems, on=False)
    autosell.visit(world, me, shop)
    assert not me.places[BAG]


def test_it_is_not_dropped_traded_melted_or_spent():
    world, me = start((SWORD, 1), (GEM, 5))
    sword, gems = item_at(me, 0), item_at(me, 1)
    lock(world, me, sword, gems)
    assert world.ground.drop(me, sword.id, 0) == items.LOCKED
    assert items.spare(me, GEM) == 0 and items.spare(me, SWORD) == 0
    assert world.market._sellable(me, SWORD, 0) == []
    other = make_player(2, 5, 6)
    world.add(other)
    deal = trade.Trade(world, me, other)
    assert deal.offer(me, 0, [(sword.id, 1)]) == items.LOCKED
    assert items.lock(world, me, (sword.id,), False) == "Finish your trade first."
    assert sword.id in me.autosell.locked


def test_smiths_do_not_use_it_up(monkeypatch):
    world, me = start((SWORD, 1), (SWORD, 1), (RAG, 1))
    monkeypatch.setattr(forge, "workshop", lambda *_: object())
    monkeypatch.setattr(anvil, "melted", lambda *_: [(GEM, 1)])
    first, second, rag = (item_at(me, i) for i in range(3))
    lock(world, me, second, rag)
    assert "locked" in forge.fuse(world, me, 0, first.id, second.id, False, False)
    assert anvil.melt(world, me, rag.id) == items.LOCKED


def test_what_is_worn_and_locked_stays_on():
    world, me = start(wearing=(RAG,))
    [rag] = me.places[WORN].values()
    lock(world, me, rag)
    items.receive(world, me, Item(0, PLATE, 1))
    run(world, 2, start=world.now)  # nor does it by itself
    outfit.change(world, me, "best")
    assert rag.place == WORN
    lock(world, me, rag, on=False)
    run(world, 3, start=world.now)
    outfit.change(world, me, "best")
    assert rag.place == BAG


def test_the_lock_goes_with_the_stack():
    world, me = start((GEM, 5), (GEM, 5))
    first, second = item_at(me, 0), item_at(me, 1)
    lock(world, me, first)
    assert items.move(world, me, first.id, BAG, second.slot, 0) is None
    assert me.autosell.locked == {second.id} and second.quantity == 10  # and nothing is left of the old one
    assert items.move(world, me, second.id, BAG, 5, 4) is None
    assert me.autosell.locked == {item.id for item in me.places[BAG].values()} and len(me.places[BAG]) == 2
    assert arrange.sort(world, me, 0) is None
    [left] = me.places[BAG].values()
    assert me.autosell.locked == {left.id} and left.quantity == 10
    assert items.move(world, me, left.id, DEPOT, 0, 0) is None and me.autosell.locked == {left.id}


def test_it_is_stored():
    world, me = start((SWORD, 1))
    sword = item_at(me, 0)
    world.journal.take(world.now, True)
    lock(world, me, sword)
    [(who, stored)] = world.journal.take(world.now, True).autosell
    assert who == me.id and stored["locked"] == [sword.id] and autosell.load(stored) == me.autosell
    assert autosell.load({}).locked == set()
    assert items.lock(world, me, (999_999,), True) is None and me.autosell.locked == {sword.id}  # not theirs
