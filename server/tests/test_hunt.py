"""The sums behind the hunt analyser."""

from dataclasses import replace

from game import hunt, party
from game import protocol as p
from tests.helpers import ARCHER, ARROW, BOW, GEM, SWORD, add_monster, item_kind, make_player, make_world, npc_kind, run, spell

DRINK = item_kind("drink", stack=100, value=10, use=spell(9, target="SELF", effect="HEAL", scaling="FLAT", power=30.0, group="POTION", mana=0))


def start(*people, npcs=()):
    world = make_world(npcs=npcs, items=(SWORD, BOW, ARROW, GEM, DRINK))
    for player in people:
        world.add(player)
    world.tick(1.0)
    return world


def group_of(world, *people):
    for other in people[1:]:
        party.ask(world, people[0], other.id)
        party.ask(world, other, people[0].id)
    assert people[0].party.members == list(people)


def test_it_begins_with_the_first_blow():
    me = make_player(1, 5, 5)
    world = start(me)
    run(world, 30)
    assert hunt.describe(world, me)[0]["seconds"] == 0
    monster = add_monster(world, 6, 5, hp=40, xp=70)
    world.set_target(me, monster.id)
    run(world, 40)
    own, group = hunt.describe(world, me)
    assert group is None and monster.id not in world.monsters
    xp, _, supplies, damage, healing, taken = own["sums"]
    assert (xp, supplies, damage, healing) == (70, 0, 40, 0) and taken > 0
    assert own["kills"] == [("Dummy", 1)] and own["elements"] == [("PHYSICAL", 40)]
    assert 30 < own["seconds"] <= 40


def test_loot_counts_for_what_merchants_pay_but_not_what_somebody_dropped():
    me = make_player(1, 5, 5)
    world = start(me)
    monster = add_monster(world, 6, 5, gold=(25, 25))
    world.ground.add(5, 5, None, 25, 60, source="dummy", owner=1, reserved_until=0)
    world.ground.gather(me)
    me.places[0].clear()
    assert me.hunt.loot == 25 and me.hunt.found == {"gold": 25}
    world.ground.add(5, 5, None, 40, 60)  # somebody's gift
    world.ground.gather(me)
    assert me.gold >= 65 and me.hunt.loot == 25
    assert monster.id in world.monsters


def test_supplies_cost_what_the_cheapest_merchant_asks():
    me = make_player(1, 5, 5, ARCHER, bag=((DRINK, 5),))
    shops = [npc_kind("dear", 20, 20, sells=((DRINK, 40),)), npc_kind("cheap", 22, 20, sells=((DRINK, 25),))]
    world = start(me, npcs=shops)
    from game import items

    me.hp = 1
    assert items.use(world, me, "drink", None) is None
    items.spend_ammo(world, me)
    assert me.hunt.supplies == 25 + ARROW.value and me.hunt.used == {"drink": 1, "arrow": 1}
    assert me.hunt.healing == me.hp - 1 > 0
    world.content = replace(world.content, npcs=[]) if hasattr(world.content, "__dataclass_fields__") else world.content
    me.hp, me.spell_ready, me.group_ready = 1, {}, {}
    assert items.use(world, me, "drink", None) is None
    assert me.hunt.supplies == 25 + ARROW.value + DRINK.value  # nobody sells it any more


def test_a_group_has_sums_of_its_own():
    me, friend = make_player(1, 5, 5), make_player(2, 7, 5)
    world = start(me, friend)
    hunt.note(world, me, "damage", 500)
    group_of(world, me, friend)
    run(world, 5)
    hunt.note(world, me, "damage", 100)
    hunt.note(world, friend, "healing", 60)
    assert me.hunt.damage == 600 and friend.hunt.healing == 60
    rows = hunt.describe(world, friend)[1]["members"]
    assert [(name, here, sums[3], sums[4]) for _, name, here, sums in rows] == [("P1", True, 100, 0), ("P2", True, 0, 60)]
    # Only the leader begins again, and what is your own stays.
    assert hunt.clear(world, friend, "group") == "Only the leader can do that."
    assert hunt.clear(world, me, "group") is None
    assert not any(any(sums) for *_, sums in hunt.describe(world, me)[1]["members"]) and me.hunt.damage == 600
    assert hunt.clear(world, friend, "mine") is None and friend.hunt.healing == 0


def test_who_leaves_stays_in_the_sums_of_the_group():
    people = [make_player(n, 4 + n, 5) for n in (1, 2, 3)]
    world = start(*people)
    group_of(world, *people)
    hunt.note(world, people[2], "loot", 900)
    party.leave(people[2])
    assert [(row[1], row[2], row[3][1]) for row in hunt.describe(world, people[0])[1]["members"]] == [("P1", True, 0), ("P2", True, 0), ("P3", False, 900)]
    assert hunt.describe(world, people[2])[1] is None and hunt.clear(world, people[2], "group") == "You are not in a group."


def test_news_come_now_and_then_and_only_if_there_are_any():
    me = make_player(1, 5, 5)
    world = start(me)
    assert hunt.news(world, me)[0] == p.S_HUNT
    hunt.note(world, me, "xp", 5)
    assert hunt.news(world, me) is None
    run(world, 3)
    op, own, group = hunt.news(world, me)
    assert own["sums"][0] == 5 and p.encode((op, own, group))
    run(world, 3)
    assert hunt.news(world, me) is None


def test_the_messages():
    assert p.decode(p.encode((p.C_HUNT, "group"))) == p.ClearHunt("group")
