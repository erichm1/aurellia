"""The market, the store and the wheel of destiny."""

import random
import time
from collections import Counter
from dataclasses import replace

import pytest

from apps.world.models import GameRules
from game import combat, items, market, store, wheel
from game.content import ProductDef, SliceDef, WheelDef
from game.gear import BAG, DEPOT
from tests.helpers import FIGHTER, GEM, SWORD, events, item_kind, make_player, make_world, spell
from tests.test_studio import studio  # noqa: F401

BLADE = item_kind("blade", "MAIN_HAND", tier_class=1)
NOTE = 12


def start(*people, **more):
    world = make_world(items=(GEM, SWORD, BLADE), depots=frozenset({(5, 5)}), **more)
    for me in people:
        world.add(me)
    return world


def person(id, gold=10_000, bag=(), **extra):
    return make_player(id, 4 + id % 3, 4, wearing=(), bag=bag, gold=gold, **extra)


def offer(world, me, buying, quantity, price, key="gem", tier=0):
    return world.market.offer(me, buying, key, tier, quantity, price)


def has(me, key="gem"):
    return sum(i.quantity for place in (BAG, DEPOT) for i in me.places[place].values() if i.kind.key == key)


def wealth(me):
    return me.gold + me.bank


def test_selling_to_somebody_who_comes_later():
    seller, buyer = person(1, bag=[(GEM, 10)]), person(2)
    world = start(seller, buyer)
    assert offer(world, seller, False, 8, 100) is None
    assert has(seller) == 2 and seller.gold == 10_000 - 16  # 2% of 800
    [mine] = world.market.offers.values()
    assert world.market.take(seller, mine.id, 1) == "That is your own offer."
    assert "only 8" in world.market.take(buyer, mine.id, 9)
    assert world.market.take(buyer, mine.id, 3) is None
    assert has(buyer) == 3 and buyer.gold == 9_700 and mine.quantity == 5
    world.remove(seller)  # the money waits
    assert world.market.take(buyer, mine.id, 5) is None and not world.market.offers
    world.add(seller)
    world.market.greet(seller)
    assert "Something waits" in events(seller, NOTE)[-1][0]
    assert world.market.collect(seller) is None and seller.bank == 800
    assert world.market.collect(seller) is None and seller.bank == 800 and not world.market.parcels
    assert world.market.sold["gem", 0] == [8, 800, 100]


def test_an_offer_takes_the_best_ones_first():
    a, b, c = person(1, bag=[(GEM, 10)]), person(2, bag=[(GEM, 10)]), person(3)
    world = start(a, b, c)
    offer(world, a, False, 4, 30)
    offer(world, b, False, 4, 20)
    assert offer(world, c, True, 10, 30) is None  # 4 at 20, 4 at 30, and an offer for the other 2
    assert has(c) == 8 and wealth(c) == 10_000 - 80 - 120 - 60 - 2
    [rest] = world.market.offers.values()
    assert (rest.owner, rest.buying, rest.quantity, rest.price) == (3, True, 2, 30)
    assert offer(world, a, False, 5, 25) is None  # somebody pays 30 for two of them
    assert a.bank == 60 and [(o.owner, o.quantity, o.price) for o in world.market.offers.values()] == [(1, 3, 25)]
    assert offer(world, a, True, 1, 30) is None  # never from oneself
    assert len(world.market.offers) == 2


def test_taking_an_offer_back():
    me = person(1, gold=100, bag=[(GEM, 10)], bank=5000)
    world = start(me)
    assert offer(world, me, True, 5, 1000) is None  # 100 fee
    assert (me.gold, me.bank) == (0, 0)
    [mine] = world.market.offers
    assert world.market.cancel(person(2), mine) is not None
    assert world.market.cancel(me, mine) is None and wealth(me) == 5000 and not world.market.offers and not world.market.parcels
    me.x = 20
    assert world.market.cancel(me, mine) == market.AWAY and offer(world, me, False, 1, 1) == market.AWAY


def test_what_cannot_be_offered():
    me = person(1, bag=[(GEM, 5), (GEM, 5, True), (BLADE, 1)])
    world = start(me)
    me.places[BAG][2].enchants = {"flame": (1, 9e9)}
    for args, why in {
        (False, 6, 10): "do not have", (False, 1, 10, "blade"): "do not have", (True, 1, 10, "nothing"): "no such item",
        (True, 1, 10, "gem", 1): "no such item", (True, 1, 10, "blade", 16): "no such item", (True, 0, 10): "Offer 1", (True, 1, 0): "Offer 1",
        (True, 2, 5000): "costs", (True, 10_000, 10**9): "costs",
    }.items():  # fmt: skip
        assert why in offer(world, me, *args), args
    assert wealth(me) == 10_000 and not world.market.offers
    me.gold = 0
    assert "costs" in offer(world, me, False, 5, 100)  # the fee
    me.gold = 10_000
    for _ in range(market.MOST_OFFERS):
        assert offer(world, me, True, 1, 1) is None
    assert "offers at a time" in offer(world, me, True, 1, 1)


def test_offers_run_out(monkeypatch):
    me = person(1, bag=[(GEM, 5)])
    world = start(me)
    offer(world, me, False, 5, 10)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + (market.DAYS + 1) * 86_400)
    world.tick(100.0)
    assert not world.market.offers and "run out" in events(me, NOTE)[-1][0]
    assert world.market.collect(me) is None and has(me) == 5


def test_no_room_means_it_waits():
    seller, buyer = person(1, bag=[(SWORD, 1)]), person(2)
    world = start(seller, buyer)
    assert offer(world, buyer, True, 1, 100, "sword") is None
    assert offer(world, seller, False, 1, 100, "sword") is None
    room, items.free_slots = items.free_slots, lambda player, place: []
    try:
        assert world.market.collect(buyer) == market.FULL and world.market.parcels
        assert not has(buyer, "sword")
    finally:
        items.free_slots = room
    assert world.market.collect(buyer) is None and has(buyer, "sword") == 1 and not world.market.parcels


@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_lost_or_made(seed):
    rng = random.Random(seed)
    people = [person(n, gold=3000, bag=[(GEM, 10), (GEM, 10), (BLADE, 1)]) for n in range(1, 6)]
    world = start(*people, seed=seed)
    fees, gems, blades = 0, 100, 5

    def total():
        gold = sum(map(wealth, people)) + sum(o.price * o.quantity for o in world.market.offers.values() if o.buying)
        things = Counter({key: sum(has(me, key) for me in people) for key in ("gem", "blade")})
        for o in world.market.offers.values():
            things[o.key] += 0 if o.buying else o.quantity
        for x in world.market.parcels.values():
            if x.key:
                things[x.key] += x.quantity
            else:
                gold += x.quantity
        return gold, things["gem"], things["blade"]

    done = Counter()
    for _ in range(600):
        me, offers = rng.choice(people), list(world.market.offers.values())
        match rng.choice(("offer", "offer", "take", "cancel", "collect")):
            case "offer":
                before = total()[0]
                buying, key = rng.random() < 0.5, rng.choice(("gem", "gem", "blade"))
                answer = offer(world, me, buying, rng.randint(1, 12), rng.randint(1, 60), key)
                fees += before - total()[0]
                assert before >= total()[0]
            case "take" if offers:
                answer = world.market.take(me, (o := rng.choice(offers)).id, rng.randint(1, o.quantity))
            case "cancel" if offers:
                answer = world.market.cancel(me, rng.choice(offers).id)
            case _:
                answer = world.market.collect(me)
        done[answer is None] += 1
        assert total() == (15_000 - fees, gems, blades)
        assert all(me.gold >= 0 and me.bank >= 0 for me in people)
        assert all(o.quantity > 0 for o in world.market.offers.values()) and all(x.quantity > 0 for x in world.market.parcels.values())
    assert done[True] > 200
    spent = Counter()
    batch = world.journal.take(time.monotonic())
    for row in batch.gold_log:
        spent[next(value for value in row if isinstance(value, str) and value.startswith("MARKET"))] += 1
    assert spent["MARKET_FEE"] and spent["MARKET"]


# --------------------------------------------------------------------- store

XP = ProductDef("xp", "Hour of Learning", 40, boost=("XP", 50, 3600))
XP_DAY = ProductDef("day", "Day of Learning", 90, boost=("XP", 25, 86_400))
GEMS = ProductDef("gems", "Gems", 10, items=((GEM, 25),))


def test_the_store():
    me = person(1)
    world = start(me, store={x.key: x for x in (XP, XP_DAY, GEMS)})
    assert "have 0" in store.buy(world, me, "xp", 40)
    store.change_crowns(world, me, 200, "STAFF", "op")
    assert "price has changed" in store.buy(world, me, "xp", 30) and "not have that" in store.buy(world, me, "nope", 1)
    normal = world.rate_for(me, "XP")
    assert store.buy(world, me, "xp", 40) is None and me.crowns == 160
    assert world.rate_for(me, "XP") == normal * 1.5 and world.rate_for(me, "LOOT") == world.rate("LOOT", me.level)
    assert store.buy(world, me, "xp", 40) is None  # twice as long, not twice as strong
    percent, until = me.boosts["XP"]
    assert percent == 50 and 7190 < until - time.time() <= 7200
    assert "still running" in store.buy(world, me, "day", 90) and me.crowns == 120
    assert store.buy(world, me, "gems", 10) is None and has(me) == 25 and me.crowns == 110
    me.boosts["XP"] = (50, time.time() - 1)
    assert world.rate_for(me, "XP") == normal
    world.tick(1.0)
    world.tick(10.0)
    assert "XP" not in me.boosts and "experience boost is over" in events(me, NOTE)[-1][0]
    batch = world.journal.take(time.monotonic())
    assert batch.crowns == [(1, 110)] and [row[2] for row in batch.crown_log] == [200, -40, -40, -10]


# --------------------------------------------------------------------- wheel

WHEEL = WheelDef(
    100, {"STRENGTH": ("POWER", 40), "VITALITY": ("HEALTH", 20)},
    {"vanguard": (SliceDef("STRENGTH", "s1"), SliceDef("VITALITY", "s2"))},
)  # fmt: skip


def test_the_wheel():
    ultimate = spell(1, mastery="STRENGTH", target="SELF", effect="HEAL", mana=0)
    me = person(1, vocation=replace(FIGHTER, line=frozenset({"vanguard"})), wheel=WHEEL)
    world = start(me, spells=(ultimate,), wheel=WHEEL)
    health = me.max_hp
    assert world.fill_slice(me, "STRENGTH", 5) == "You have no points for the wheel left."  # they begin at level 1
    me.peak_level, attributes, points = 21, dict(me.attributes), me.points
    assert wheel.points(WHEEL, me) == wheel.left(WHEEL, me) == 100
    assert world.fill_slice(me, "LUCK", 5) == "Your wheel has no such slice."
    assert world.fill_slice(me, "STRENGTH", 24) is None and "POWER" not in me.powers
    assert world.fill_slice(me, "STRENGTH", 26) is None and me.powers["POWER"] == 20 and wheel.left(WHEEL, me) == 50
    assert "50 of 100" in combat.cast(world, me, ultimate, None)
    assert world.fill_slice(me, "STRENGTH", 1000) is None and wheel.left(WHEEL, me) == 0
    assert world.fill_slice(me, "STRENGTH", 1) == "This slice is full." and world.fill_slice(me, "VITALITY", 1) == "You have no points for the wheel left."
    me.peak_level = 500  # there are never more points than the wheel has room for
    assert wheel.points(WHEEL, me) == 200 and world.fill_slice(me, "VITALITY", 100) is None and wheel.left(WHEEL, me) == 0
    assert me.powers["POWER"] == 40 and me.max_hp > health
    assert (me.attributes, me.points) == (attributes, points)  # those are something else
    assert combat.cast(world, me, ultimate, None) is None
    assert world.journal.take(time.monotonic(), True).destinies[-1] == (me.id, {"STRENGTH": 100, "VITALITY": 100})
    me.combat_until = world.now + 5
    assert world.empty_wheel(me) == "Not while you are fighting." and me.destiny
    me.combat_until = 0
    assert world.empty_wheel(me) is None and not me.destiny and "POWER" not in me.powers and wheel.left(WHEEL, me) == 200


def test_the_wheel_in_the_studio(studio, own_content):  # noqa: F811
    found = studio.get("/api/studio").json()["wheel"]
    value, url = found["value"], "/api/studio/wheel"
    assert set(value["classes"]) == {"vanguard", "ranger", "arcanist", "warden", "monk", "necromancer"} and all(len(c) == 4 for c in value["classes"].values())
    put = lambda value, version: studio.put(url, {"value": value, "version": version}, format="json")  # noqa: E731
    reply = put(value | {"full": 1500}, found["version"])
    assert reply.status_code == 200, reply.content
    assert GameRules.of("wheel")["full"] == 1500 and studio.get("/api/wheel").json()["full"] == 1500
    assert put(value, found["version"]).status_code == 409
    version = reply.json()["version"]
    three = value["classes"] | {"ranger": value["classes"]["ranger"][:3]}
    twice = value["classes"] | {"ranger": [value["classes"]["ranger"][0]] * 4}
    for bad in ({"full": 0}, {"full": 99_999}, {"per_level": 0}, {"per_level": "x"}, {"classes": three}, {"classes": twice}, {"classes": {}}, {"bonuses": {}}, {"bonuses": {"LUCK": 5}}):
        assert put(value | bad, version).status_code == 400, bad


def test_the_store_in_the_studio(studio, own_content):  # noqa: F811
    found = studio.get("/api/studio").json()["store"][0]
    url = f"/api/studio/store/{found['value']['key']}"
    put = lambda value, version, at=url: studio.put(at, {"value": value, "version": version}, format="json")  # noqa: E731
    reply = put(found["value"] | {"price": 77}, found["version"])
    assert reply.status_code == 200 and studio.get("/api/store").json()[0]["price"] == 77
    for bad in ({"price": 0}, {"price": "x"}, {"boost": {"rate": "NOPE", "percent": 5, "minutes": 5}}, {"category": 5}, {"name": ""}):
        assert put(found["value"] | bad, reply.json()["version"]).status_code == 400, bad
    assert studio.delete(url).status_code == 204
    assert found["value"]["key"] not in {x["key"] for x in studio.get("/api/store").json()}
