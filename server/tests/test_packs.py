"""Backpacks and bags."""

import json
import random

import pytest

from apps.world import sync
from game import items, packs
from game import protocol as p
from game.gear import BACKPACK, BAG, DEPOT, PACKS, WORN, Item
from tests.helpers import BOW, GEM, SWORD, item_kind, make_player, make_world, npc_kind

SACK, PACK = item_kind("sack", "BACKPACK", room=8, value=5), item_kind("big", "BACKPACK", room=20, value=15)


def start(wearing=(), bag=(), carried=(), **world):
    me = make_player(1, 5, 5, wearing=wearing, bag=bag, gold=10_000)
    for n, kind in enumerate(carried, start=1):
        me.places[PACKS][n] = item = Item(9000 + n, kind, 1, PACKS, n)
        item.owner = me.id
    world = make_world(items=(SWORD, GEM, SACK, PACK, BOW), **world)
    world.add(me)
    return world, me


def where(me, item):
    return item.place, item.slot


def give(world, me, kind, quantity=1):
    items.receive(world, me, Item(0, kind, quantity))


def test_each_has_slots_of_its_own():
    world, me = start()
    assert items.room(me) == packs.POCKETS == 8
    give(world, me, PACK)
    assert items.equip(world, me, me.places[PACKS][1]) is None
    assert items.room(me) == 20 and not me.places[PACKS]
    give(world, me, SACK)
    give(world, me, PACK)
    assert packs.rooms(me) == {0: 20, 1: 8, 2: 20} and items.room(me) == 48
    assert packs.slots(me) == [*range(20), *range(20, 28), *range(40, 60)]
    give(world, me, SWORD, 21)
    assert max(me.places[BAG]) == 20
    sword = me.places[BAG][3]
    assert items.move(world, me, sword.id, BAG, 28, 0) == "There is no such slot."
    assert items.move(world, me, sword.id, BAG, 59, 0) is None and where(me, sword) == (BAG, 59)
    assert items.move(world, me, sword.id, PACKS, 1, 0) is None and where(me, sword) == (BAG, 21)
    assert items.move(world, me, sword.id, PACKS, 5, 0) == "There is no more room in it."


def test_swapping_them_keeps_what_is_inside():
    world, me = start(wearing=(PACK,), bag=[(SWORD, 1)] * 20, carried=(SACK,))
    inner = Item(7000, GEM, 3)
    items.put(world, me, inner, BAG, 25)
    big, sack = me.places[WORN][BACKPACK], me.places[PACKS][1]
    assert items.equip(world, me, sack) is None
    assert where(me, sack) == (WORN, BACKPACK) and where(me, big) == (PACKS, 1)
    assert where(me, inner) == (BAG, 5) and sorted(me.places[BAG]) == [5, *range(20, 40)]
    assert all(packs.has_slot(me, slot) for slot in me.places[BAG])
    assert items.equip(world, me, big) is None
    assert where(me, inner) == (BAG, 25) and sorted(me.places[BAG]) == [*range(20), 25]


def test_taking_it_off_takes_the_contents_along():
    world, me = start(wearing=(PACK,), bag=[(SWORD, 1)] * 12)
    pack = me.places[WORN][BACKPACK]
    assert items.move(world, me, pack.id, BAG, -1, 0) is None
    assert where(me, pack) == (PACKS, 1) and sorted(me.places[BAG]) == list(range(20, 32)) and items.room(me) == 28


def test_what_is_in_the_pockets_goes_into_the_first_one():
    world, me = start(bag=[(SWORD, 1)] * 8, carried=(PACK, SACK))
    for slot in range(20, 33):
        items.put(world, me, Item(world.journal.new_id(), GEM, 1), BAG, slot)
    pack, sack = me.places[PACKS][1], me.places[PACKS][2]
    assert items.equip(world, me, pack) == "Make some room in it first."
    items.destroy(world, me, me.places[BAG][20])
    assert items.equip(world, me, pack) is None and sorted(me.places[BAG]) == list(range(20))
    assert where(me, sack) == (PACKS, 2)


def test_only_empty_ones_can_go_away():
    world, me = start(wearing=(PACK,), carried=(SACK,), bag=[(SWORD, 1)], depots=[(6, 6)], npcs=[npc_kind("shop", 6, 5, buys=True)])
    world.tick(1.0)
    [shop] = [npc.id for npc in world.npc_at.values()]
    sack, sword = me.places[PACKS][1], me.places[BAG][0]
    items.move(world, me, sword.id, PACKS, 1, 0)
    for refused in (items.move(world, me, sack.id, DEPOT, -1, 0), items.sell(world, me, shop, sack.id, 0), world.ground.drop(me, sack.id, 0)):
        assert refused == packs.FILLED
    assert items.spare(me, SACK) == 0
    items.move(world, me, sword.id, PACKS, 0, 0)
    assert items.spare(me, SACK) == 1
    assert items.move(world, me, sack.id, DEPOT, -1, 0) is None and where(me, sack) == (DEPOT, 0) and items.room(me) == 20
    assert items.move(world, me, sack.id, BAG, -1, 0) is None and where(me, sack) == (PACKS, 1)
    assert items.sell(world, me, shop, sack.id, 0) is None and me.gold == 10_005 and not me.places[PACKS]


def test_twenty_of_each_at_most_wherever_they_are():
    world, me = start(wearing=(PACK,), depots=[(6, 6)], npcs=[npc_kind("shop", 6, 5, sells=((SACK, 1), (PACK, 1)))])
    world.tick(1.0)
    [shop] = [npc.id for npc in world.npc_at.values()]
    assert items.buy(world, me, shop, "sack", 21) == "You can own 20 bags at most."
    assert items.buy(world, me, shop, "sack", 20) is None
    items.move(world, me, me.places[PACKS][1].id, DEPOT, -1, 0)
    assert items.buy(world, me, shop, "sack", 1) == "You can own 20 bags at most."
    assert items.buy(world, me, shop, "big", 20) == "You can own 20 backpacks at most."
    assert items.buy(world, me, shop, "big", 19) is None
    assert items.room(me) == 20 * 20 + 19 * 8
    world.ground.add(5, 5, Item(0, PACK, 1), 1, 60)
    assert world.ground.take(me, 5, 5) == "You can own 20 backpacks at most." and world.ground.piles[5, 5]
    assert max(packs.slots(me)) < 1000 and p.decode(p.encode((p.C_ITEM, 1, BAG, max(packs.slots(me)), 0)))


def test_bigger_ones_may_shrink_in_the_studio():
    world, me = start(wearing=(PACK,), bag=[(SWORD, 1)] * 18, carried=(SACK,))
    small = item_kind("big", "BACKPACK", room=10)
    me.places[WORN][BACKPACK].kind = small
    packs.tidy(world, me)
    assert sorted(me.places[BAG]) == [*range(10), *range(20, 28)] and len(me.places[BAG]) == 18


@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_ever_lost_or_doubled(seed):
    rng = random.Random(seed)
    world, me = start(wearing=(PACK,), bag=[(SWORD, 1)] * 6 + [(GEM, 7)] * 3, carried=(SACK, PACK, SACK), depots=[(6, 6)])
    total = lambda key: sum(i.quantity for place in me.places for i in place.values() if i.kind.key == key)  # noqa: E731
    before = {key: total(key) for key in ("sword", "gem", "sack", "big")}
    for _ in range(600):
        thing = rng.choice([i for place in me.places for i in place.values()])
        items.move(world, me, thing.id, rng.choice((BAG, WORN, DEPOT, PACKS)), rng.choice((-1, rng.randrange(80))), rng.choice((0, 0, 2)))
        if rng.random() < 0.1:
            items.equip(world, me, thing)
        assert {key: total(key) for key in before} == before
        for number, place in enumerate(me.places):
            assert all((i.place, i.slot) == (number, slot) for slot, i in place.items())
        assert all(packs.has_slot(me, slot) for slot in me.places[BAG])


def test_what_the_studio_allows(own_content, content):
    entries = json.loads((own_content / "items.json").read_text("utf-8"))
    kinds = {entry["key"]: entry for entry in entries}
    assert [kinds[key]["room"] for key in ("satchel", "backpack", "travel_backpack")] == [8, 20, 20]
    for room in (0, 21):
        kinds["backpack"]["room"] = room
        (own_content / "items.json").write_text(json.dumps(entries), "utf-8")
        with pytest.raises(sync.ContentError, match="Backpack"):
            sync.publish()
