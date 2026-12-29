"""How backpacks are arranged: order, groups, names, purposes, and tidying them up."""

import random

import pytest

from game import arrange, items, packs
from game import protocol as p
from game.content import GemDef
from game.creatures import Arranged
from game.gear import BACKPACK, BAG, DEPOT, PACKS, WORN, Item
from game.journal import Journal
from tests.helpers import ARROW, GEM, SWORD, item_kind
from tests.test_packs import PACK, SACK, give, start, where

RUBY = item_kind("ruby", stack=5, gem=GemDef("ruby", 1, ("DAMAGE", "", 1), ("HEALTH", "", 1)))


def ids(me):
    return [me.places[PACKS][n].id for n in packs.order(me)[1:]]


def carrying(count=3, **extra):
    world, me = start(wearing=(PACK,), carried=(PACK,) * count, **extra)
    return world, me, [me.places[PACKS][n] for n in range(1, count + 1)]


def test_moving_them_up_and_down():
    world, me, (a, b, c) = carrying()
    assert packs.order(me) == [0, 1, 2, 3]
    assert arrange.place(world, me, c.id, 0, a.id) is None and ids(me) == [c.id, a.id, b.id]
    assert arrange.place(world, me, c.id, 0, 0) is None and ids(me) == [a.id, b.id, c.id]
    assert arrange.place(world, me, a.id, 0, c.id) is None and ids(me) == [b.id, a.id, c.id]
    assert packs.slots(me)[20] == 40  # what is new goes in from top to bottom
    assert me.arrangement_changed


def test_ammunition_is_put_together_when_somebody_comes_back():
    world, me, _ = carrying(1)
    for slot, (kind, quantity) in enumerate(((ARROW, 40), (GEM, 3), (ARROW, 70), (ARROW, 100), (GEM, 4), (ARROW, 30))):
        items.put(world, me, Item(world.journal.new_id(), kind, quantity), BAG, slot)
    items.put(world, me, Item(world.journal.new_id(), ARROW, 5, test=True), BAG, 6)
    for slot in (0, 1):
        items.put(world, me, Item(world.journal.new_id(), ARROW, 45), DEPOT, slot)
    assert items.lock(world, me, (me.places[BAG][5].id,), True) is None
    packs.tidy(world, me)
    assert [(slot, i.kind.key, i.quantity, i.test) for slot, i in sorted(me.places[BAG].items())] == [
        (0, "arrow", 100, False), (1, "gem", 3, False), (2, "arrow", 100, False), (3, "arrow", 40, False), (4, "gem", 4, False), (6, "arrow", 5, True),
    ]  # fmt: skip
    assert items.is_locked(me, me.places[BAG][3])  # one of those that went into it was
    assert [i.quantity for i in me.places[DEPOT].values()] == [90]


def test_one_inside_another():
    world, me, (a, b, c) = carrying()
    assert arrange.place(world, me, c.id, a.id, 0) is None and ids(me) == [a.id, c.id, b.id]
    assert arrange.place(world, me, b.id, c.id, 0) is None and ids(me) == [a.id, c.id, b.id]
    assert arrange.place(world, me, a.id, b.id, 0) == "It cannot go inside itself."
    assert arrange.place(world, me, a.id, a.id, 0) == "It cannot go inside itself."
    assert arrange.place(world, me, a.id, 12345, 0) == arrange.NOT_THERE == arrange.place(world, me, 12345, 0, 0)
    assert len(packs.slots(me)) == 80  # and there is as much room as before
    worn = me.places[WORN][BACKPACK]
    assert arrange.place(world, me, worn.id, a.id, 0) == "The one you wear always comes first."
    assert arrange.place(world, me, b.id, worn.id, 0) is None and ids(me) == [b.id, a.id, c.id]


def test_wearing_one_and_putting_one_away():
    world, me, (a, b, c) = carrying(depots=[(6, 6)])
    worn = me.places[WORN][BACKPACK]
    arrange.place(world, me, c.id, a.id, 0)
    arrange.rename(world, me, a.id, "Loot")
    assert items.equip(world, me, c) is None
    assert sorted(packs.order(me)) == [0, 1, 2, 3] and packs.order(me)[0] == 0
    assert arrange.place(world, me, a.id, c.id, 0) is None  # the one that is worn is in nothing any more
    assert ids(me)[0] == a.id
    assert items.equip(world, me, worn) is None and sorted(packs.order(me)) == [0, 1, 2, 3]
    assert items.move(world, me, a.id, DEPOT, -1, 0) is None and len(ids(me)) == 2
    arrange.place(world, me, b.id, 0, 0)
    assert items.move(world, me, a.id, BAG, -1, 0) is None
    assert ("Loot" in [entry.name for entry in me.arrangement if entry.id == a.id]) and len(ids(me)) == 3
    items.destroy(world, me, a)
    arrange.place(world, me, b.id, 0, 0)
    assert a.id not in [entry.id for entry in me.arrangement]


def test_names_and_purposes():
    world, me, (a, b, c) = carrying()
    assert arrange.rename(world, me, a.id, "  My   gems ") is None and packs.order(me) == [0, 1, 2, 3]
    assert arrange.describe(me)[1] == (a.id, 0, "My gems", "")
    assert arrange.rename(world, me, a.id, "x" * 21) and arrange.rename(world, me, a.id, "a\u202eb")
    assert arrange.rename(world, me, 5, "x") == arrange.NOT_THERE == arrange.dedicate(world, me, 5, "GEMS")
    assert arrange.dedicate(world, me, a.id, "FISH")
    assert [packs.sort_of(kind) for kind in (RUBY, SWORD, ARROW, GEM, SACK)] == ["GEMS", "GEAR", "SUPPLIES", "OTHER", "GEAR"]
    arrange.dedicate(world, me, a.id, "GEMS")
    arrange.dedicate(world, me, b.id, "GEAR")
    give(world, me, RUBY, 5)
    give(world, me, SWORD)
    give(world, me, ARROW, 5)
    assert {item.kind.key: item.slot // 20 for item in me.places[BAG].values()} == {"ruby": 1, "sword": 2, "arrow": 0}
    give(world, me, SWORD, 19 + 19 + 20)  # theirs, then the ones for anything, then the rest
    assert not [slot for slot in items.free_slots(me) if slot // 20 != 1] and len(items.free_slots(me)) == 19
    give(world, me, SWORD)
    assert len(items.free_slots(me)) == 18


def test_sorting_one():
    world, me, (a, *_) = carrying()
    for slot, (kind, many) in {39: (GEM, 4), 23: (SWORD, 1), 25: (GEM, 9), 30: (ARROW, 50), 3: (GEM, 1)}.items():
        items.put(world, me, Item(world.journal.new_id(), kind, many), BAG, slot)
    assert arrange.sort(world, me, 1) is None
    assert [(slot, i.kind.key, i.quantity) for slot, i in sorted(me.places[BAG].items())] == [
        (3, "gem", 1), (20, "sword", 1), (21, "arrow", 50), (22, "gem", 10), (23, "gem", 3),
    ]  # fmt: skip
    me.items_changed.clear()
    assert arrange.sort(world, me, 1) is None and not me.items_changed  # nothing to do
    assert arrange.sort(world, me, 9) == arrange.NOT_THERE


def test_organising_all():
    world, me, (a, b, c) = carrying()
    arrange.dedicate(world, me, b.id, "GEMS")
    for slot, (kind, many) in {0: (RUBY, 2), 5: (SWORD, 1), 21: (RUBY, 2), 45: (SWORD, 1), 46: (RUBY, 3), 70: (GEM, 1)}.items():
        items.put(world, me, Item(world.journal.new_id(), kind, many), BAG, slot)
    assert arrange.organise(world, me) is None
    assert [(slot, i.kind.key, i.quantity) for slot, i in sorted(me.places[BAG].items())] == [
        (0, "sword", 1), (1, "sword", 1), (40, "ruby", 5), (41, "ruby", 2), (60, "gem", 1),
    ]  # fmt: skip
    me.items_changed.clear()
    arrange.organise(world, me)
    assert not me.items_changed


@pytest.mark.parametrize("seed", range(8))
def test_nothing_is_ever_lost_or_doubled(seed):
    rng = random.Random(seed)
    kinds = (SWORD, GEM, RUBY, ARROW)
    world, me = start(wearing=(PACK,), carried=(SACK, PACK, SACK, PACK), depots=[(6, 6)])
    for slot in packs.slots(me):
        if rng.random() < (0.5, 0.97, 1)[seed % 3]:
            kind = rng.choice(kinds)
            items.put(world, me, Item(world.journal.new_id(), kind, rng.randint(1, kind.stack), test=rng.random() < 0.2), BAG, slot)
    total = lambda: {(k.key, t): sum(i.quantity for place in me.places for i in place.values() if i.kind is k and i.test == t) for k in (*kinds, SACK, PACK) for t in (True, False)}  # noqa: E731
    before = total()
    for _ in range(300):
        own = [pack.id for pack in (*me.places[PACKS].values(), *me.places[WORN].values())]
        every = [i for place in me.places for i in place.values()]
        match rng.randrange(8):
            case 0 | 1:
                arrange.place(world, me, rng.choice(own), rng.choice([0, *own]), rng.choice([0, *own]))
            case 2:
                arrange.dedicate(world, me, rng.choice(own), rng.choice(["", *packs.SORTS]))
            case 3:
                arrange.sort(world, me, rng.randrange(5))
            case 4:
                arrange.organise(world, me)
                arranged = {item.id: slot for slot, item in me.places[BAG].items()}
                arrange.organise(world, me)
                assert len(me.places[BAG]) == len(arranged)
            case 5:
                items.move(world, me, rng.choice(own), rng.choice((WORN, BAG, DEPOT)), -1, 0)
            case _:
                items.move(world, me, rng.choice(every).id, rng.choice((BAG, DEPOT, PACKS)), rng.choice((-1, rng.randrange(80))), 0)
        assert total() == before
        assert sorted(packs.order(me)) == sorted([0, *me.places[PACKS]])
        for number, place in enumerate(me.places):
            assert all((i.place, i.slot) == (number, slot) and i.quantity <= max(1, i.kind.stack) for slot, i in place.items())
        assert all(packs.has_slot(me, slot) for slot in me.places[BAG])


def test_it_is_stored():
    world, me, (a, *_) = carrying()
    arrange.rename(world, me, a.id, "Loot")
    journal: Journal = world.journal
    batch = journal.take(0)
    [(owner, stored)] = batch.arranged
    assert owner == me.id and [a.id, 0, "Loot", ""] in stored
    assert Arranged(a.id, 0, "Loot", "") in arrange.load(stored)
    assert not journal.take(0).arranged
    journal.restore(batch)


def test_messages():
    for sent, action in (
        ([p.C_PACKS, "place", 1, 2, 3], ("place", 1, 2, 3)), ([p.C_PACKS, "name", 1, "x"], ("name", 1, "x")), ([p.C_PACKS, "holds", 1, ""], ("holds", 1, "")),
        ([p.C_PACKS, "sort", 0], ("sort", 0)), ([p.C_PACKS, "organise"], ("organise",)),
    ):  # fmt: skip
        assert p.decode(p.encode(sent)) == p.Arrange(*action)
    for bad in ([p.C_PACKS], [p.C_PACKS, "place", 1, 2], [p.C_PACKS, "place", 1, -2, 0], [p.C_PACKS, "name", 1, 5], [p.C_PACKS, "name", 1, "x" * 51], [p.C_PACKS, "sort", "x"], [p.C_PACKS, "burn", 1]):
        with pytest.raises(p.ProtocolError):
            p.decode(p.encode(bad))
