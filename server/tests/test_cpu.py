"""Players that the computer plays."""

import dataclasses

import pytest
from asgiref.sync import sync_to_async

from apps.accounts.models import Account
from apps.characters.models import Character
from apps.characters.services import computer_players
from apps.items.models import GoldLedger, ItemLedger
from game import combat, cpu, party, rules, trade
from game.content import NpcDef, SpawnDef
from game.gear import BAG, MAIN_HAND, WORN, Item
from helpers import ARCHER, ARROW, BOW, FIGHTER, GEM, SWORD, add_monster, item_kind, kind, make_player, make_world, run, spell
from test_game_server import let_go_of_the_database, running_server  # noqa: F401 - a fixture

db = sync_to_async


def count(player, key):
    return sum(item.quantity for item in player.places[BAG].values() if item.kind.key == key)


def shop(price):
    return NpcDef("shop", "Shop", {"sprite": "larva"}, 8, 8, 4, "", False, True, ((ARROW, price),))


BLUNT = kind(key="wolf", name="Wolf", hp=40, xp=30, abilities=())


def make_mind(world, vocation=FIGHTER, **options):
    vocation = dataclasses.replace(vocation, starting_items=((("sword", 1),) if vocation is FIGHTER else (("bow", 1), ("arrow", 100))))
    world.content.vocations[vocation.key] = vocation
    me = make_player(vocation=vocation, town=(5, 5), **options)
    me.cpu = True
    world.add(me)
    return me, world.minds[me.id]


# ------------------------------------------------------------- what it does


def test_it_walks_to_monsters_and_earns_experience_and_gold():
    world = make_world(monsters=[BLUNT], spawns=[SpawnDef(BLUNT, 30, 30, 3, 2, 5)])
    me, _ = make_mind(world, x=5, y=5)
    run(world, 60)
    assert me.xp > 0


def test_it_picks_up_only_what_is_its_own():
    world = make_world()
    me, _ = make_mind(world, x=20, y=20)
    world.ground.add(22, 20, Item(0, GEM, 1), 1, 60, owner=me.id)
    world.ground.add(18, 20, Item(0, GEM, 1), 1, 60, owner=77)
    world.ground.add(20, 22, Item(0, GEM, 1), 1, 60)
    run(world, 10)
    assert count(me, "gem") == 1


def test_it_leaves_a_monster_alone_that_somebody_else_is_fighting():
    world = make_world(monsters=[BLUNT])
    me, _ = make_mind(world, x=20, y=20)
    somebody = make_player(2, 25, 20)
    world.add(somebody)
    wolf = add_monster(world, 24, 20, abilities=())
    wolf.threat[somebody.id] = 5.0
    run(world, 5)
    assert wolf.hp == wolf.max_hp and me.target is None


@pytest.mark.parametrize("strength", [{"level": 50}, {"boss": True}])
def test_it_does_not_look_for_trouble(strength):
    world = make_world()
    me, _ = make_mind(world, x=20, y=20)
    add_monster(world, 24, 20, abilities=(), **strength)
    run(world, 5)
    assert me.target is None


def test_it_sells_what_it_does_not_need_and_buys_arrows():
    world = make_world(npcs=[shop(1)])
    me, _ = make_mind(world, ARCHER, x=20, y=20, wearing=(BOW,), bag=[(GEM, 10)], gold=40)
    run(world, 40)
    assert count(me, "gem") == 0
    assert sum(item.quantity for place in (BAG, WORN) for item in me.places[place].values() if item.kind is ARROW) >= 30


def test_an_archer_too_poor_for_arrows_fights_with_bare_hands_until_it_can_buy_some():
    world = make_world(npcs=[shop(3)])
    me, _ = make_mind(world, ARCHER, x=20, y=20, wearing=(BOW,), gold=5)
    run(world, 6)
    assert MAIN_HAND not in me.places[WORN]
    world.ground.add(me.x, me.y, None, 200, 60, owner=me.id)
    run(world, 40)
    assert me.places[WORN][MAIN_HAND].kind is BOW and me.ammo is ARROW


def test_it_wears_what_is_better():
    better = item_kind("better", "MAIN_HAND", attack=30, weapon_skill="SWORD")
    other_kind = item_kind("axe", "MAIN_HAND", attack=90, weapon_skill="AXE")
    world = make_world()
    me, _ = make_mind(world, x=20, y=20, bag=[(better, 1), (other_kind, 1)])
    run(world, 1)
    assert me.places[WORN][MAIN_HAND].kind is better
    assert {item.kind.key for item in me.places[BAG].values()} == {SWORD.key, "axe"}


def test_dying_makes_it_careful():
    world = make_world()
    me, mind = make_mind(world, x=20, y=20)
    before = mind._strongest()
    combat._player_dies(world, me, add_monster(world, 25, 20))
    assert mind.courage < 0 and mind._strongest() <= before and (me.x, me.y) == me.town


def test_all_of_them_are_one_group_that_shares():
    world = make_world(monsters=[BLUNT], spawns=[SpawnDef(BLUNT, 30, 30, 3, 4, 5), SpawnDef(BLUNT, 30, 50, 3, 4, 5)])
    person = make_player(9, 2, 2)
    world.add(person)
    found = [make_mind(world, id=n, x=5 + n, y=5) for n in range(1, 6)]
    run(world, 1.5)
    group = found[0][0].party
    assert group.shared and [member.id for member in group.members] == [1, 2, 3, 4, 5] and person.party is None
    run(world, 60)
    assert all(mind.ground is found[0][1].ground for _, mind in found)
    assert all(party.gap(world, found[0][0], me) <= party.SHARE_RANGE for me, _ in found)
    assert not group.sharing() and all(me.xp > 0 for me, _ in found)
    world.remove(found[0][0])  # somebody else leads then
    run(world, 2)
    assert group.members[0].id == 2 and group.shared and len(group.members) == 4
    make_mind(world, id=1, x=5, y=5)
    run(world, 2)
    assert len(group.members) == 5 and "played by the computer" in party.ask(world, person, 1)


def test_a_newcomer_hunts_alone_until_they_have_caught_up():
    """They used to belong to the group of the others at once, and stood in town for ever because they could not follow."""
    world = make_world(monsters=[BLUNT], spawns=[SpawnDef(BLUNT, 30, 30, 3, 4, 5)])
    old = [make_mind(world, id=n, x=5 + n, y=5, xp=rules.xp_for_level(100 + n))[0] for n in (1, 2)]
    new, mind = make_mind(world, id=3, x=5, y=9)
    run(world, 1.5)
    assert old[0].party.members == old and new.party is None and mind._chief() is mind
    run(world, 60)
    assert new.xp > 0
    new.level = 70
    run(world, 1.5)
    assert new.party is old[0].party
    new.level = 55  # a little behind is no reason to leave
    run(world, 1.5)
    assert new.party
    new.level = 40
    run(world, 1.5)
    assert new.party is None and old[0].party.members == old and mind.ground is not world.minds[1].ground


def test_they_fight_the_same_monster_and_heal_each_other():
    mend = spell(1, effect="HEAL", target="FRIEND", range=7, group="HEALING", mana=1)
    world = make_world(spells=[mend])
    (a, _), (b, _) = make_mind(world, id=1, x=20, y=20), make_mind(world, id=2, x=22, y=20)
    run(world, 1.5)
    wolf = add_monster(world, 21, 22, hp=100_000, abilities=())
    run(world, 5)
    assert set(wolf.threat) == {1, 2}
    a.hp, mend_only_by_b = a.max_hp // 2, a.group_ready
    mend_only_by_b["HEALING"] = world.now + 99
    before = a.hp
    run(world, 2)
    assert a.hp > before + 10


def test_a_ground_that_is_too_hard_for_one_is_left_by_all():
    hard = kind(key="hard", name="Hard", level=9, hp=40, xp=30, abilities=())
    world = make_world(monsters=[hard], spawns=[SpawnDef(hard, 30, 30, 3, 2, 5)])
    (a, chief), (b, mind) = (make_mind(world, id=n, x=5, y=4 + n, xp=rules.xp_for_level(level)) for n, level in ((1, 20), (2, 10)))
    run(world, 3)
    assert chief.ground
    for _ in range(3):
        mind.died()
    assert not chief.ground


def test_it_does_not_hoard_potions():
    drink = item_kind("drink", stack=100, value=5, kind="POTION", use=spell(9, effect="HEAL", target="SELF", group="POTION", scaling="FLAT", cooldown=1.0))
    world = make_world()
    me, mind = make_mind(world, x=20, y=20, bag=[(drink, 100)] * 4)
    # each is judged by what is left of the others
    for item in list(me.places[BAG].values()):
        if not mind._keeps(item):
            del me.places[BAG][item.slot]
    assert cpu.PLENTY <= sum(item.quantity for item in me.places[BAG].values()) <= cpu.PLENTY + 100


def test_it_answers_nobody():
    world = make_world()
    me, _ = make_mind(world, x=20, y=20)
    person = make_player(2, 21, 20)
    world.add(person)
    for answer in (trade.ask(world, person, me.id), party.ask(world, person, me.id)):
        assert "played by the computer" in answer


def test_what_it_does_is_stored_but_not_logged():
    world = make_world()
    me, _ = make_mind(world, x=20, y=20)
    world.ground.add(20, 21, Item(0, GEM, 1), 1, 60, owner=me.id)
    world.ground.add(20, 21, None, 7, 60, owner=me.id)
    run(world, 5)
    batch = world.journal.take(world.now, True)
    assert batch.items and batch.purses == [(me.id, 7, 0)]
    assert not batch.item_log and not batch.gold_log


# ------------------------------------------------------------- in the server


def test_there_is_one_of_each_class_and_it_stays_the_same_one(content):
    found = computer_players()
    assert computer_players() == found
    classes = list(Character.objects.filter(pk__in=[character for _, character in found]).values_list("vocation__key", flat=True))
    assert sorted(classes) == ["arcanist", "monk", "necromancer", "ranger", "vanguard", "warden"]


def test_names_that_are_taken_are_left_to_people(make_account, make_character):
    make_character(make_account("cpu_vanguard"), "Bram")
    assert not Character.objects.filter(pk__in=[c for _, c in computer_players()], name="Bram").exists()


def test_nobody_can_log_in_as_one_of_them(content, api_for, mailoutbox):
    computer_players()
    for password in ("", "!", "cpu_vanguard"):
        assert api_for().post("/api/auth/login", {"login": "cpu_vanguard", "password": password}, format="json").status_code >= 400
    api_for().post("/api/auth/forgot-password", {"login": "cpu_vanguard"}, format="json")
    assert not mailoutbox


@pytest.mark.django_db(transaction=True)
async def test_the_server_plays_them_and_sends_them_home(content, unused_tcp_port):
    async with running_server(unused_tcp_port) as server:
        await server.play(True)
        await server.play(True)
        players = [session.player for session in server.sessions.values()]
        assert len(players) == 6 and all(player.cpu and player.title == cpu.TITLE for player in players)
        assert server.people() == []
        assert all(entry["cpu"] and entry["connected"] for entry in server.desk.status()["players"])
        await server.play(False)
        assert not server.sessions and not server.world.minds
    assert not await db(Character.objects.exclude(lease_token=None).exists)()
    assert not await db(ItemLedger.objects.exists)() and not await db(GoldLedger.objects.exists)()
    assert await db(Account.objects.exclude(cpu="").count)() == 6
    assert await db(Character.objects.filter(has_kit=True).count)() == 6
