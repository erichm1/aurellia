"""Items and gold in the real database: saving, crashes and the ledgers."""

import asyncio

import pytest
from asgiref.sync import sync_to_async
from django.db import DatabaseError, connection, transaction

from apps import append_only
from apps.characters.models import Character
from apps.items.checks import find_problems
from apps.items.models import GoldLedger, Item, ItemLedger
from apps.world import sync
from apps.world.models import ItemDef
from game import items as things
from game import pets
from game import protocol as p
from game.gear import BAG, WORN
from tests.test_game_server import enter, let_go_of_the_database, running_server  # noqa: F401

db = sync_to_async


def test_ledger_rows_cannot_be_changed(db):
    append_only.install(connection, append_only.LEDGERS)  # the test database starts without them, see conftest
    try:
        ItemLedger.objects.create(operation="x", kind="LOOT", item_id=1, item_def_id=1, quantity_delta=1)
        GoldLedger.objects.create(operation="x", character_id=1, purse="GOLD", delta=1, balance=1, reason="LOOT")
        for model in (ItemLedger, GoldLedger):
            for change in (lambda rows: rows.update(operation="y"), lambda rows: rows.delete()):
                with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
                    change(model.objects.all())
            assert model.objects.count() == 1
    finally:
        append_only.remove(connection, append_only.LEDGERS)


def owned(character):
    return {(i.item_def.key, i.quantity, i.place) for i in Item.objects.filter(character=character).select_related("item_def")}


def balanced():
    """The ledger must add up to what exists."""
    for key, purse in (("gold", "GOLD"), ("bank_gold", "BANK")):
        for character in Character.objects.all():
            rows = GoldLedger.objects.filter(character_id=character.pk, purse=purse).order_by("id")
            assert sum(row.delta for row in rows) == getattr(character, key)
            assert not rows or rows.last().balance == getattr(character, key)


@pytest.mark.django_db(transaction=True)
async def test_the_starting_kit_comes_once(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port):
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "i" in s)
        kit = {(key, quantity, place) for _, key, quantity, place, *_ in state["i"]}
        assert ("training_sword", 1, WORN) in kit and ("small_health_potion", 10, BAG) in kit
    assert await db(owned)(character) == kit
    async with running_server(unused_tcp_port):
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "i" in s)
        assert {(key, quantity, place) for _, key, quantity, place, *_ in state["i"]} == kit
    assert await db(ItemLedger.objects.filter(kind="START").count)() == len(kit)


@pytest.mark.django_db(transaction=True)
async def test_shopping_banking_and_trading_are_saved_at_once(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    world_file = await db(sync.read)("world.json")
    npcs = {n["key"]: n for n in world_file["maps"][0]["npcs"]}
    a = await db(make_character)(await db(make_account)("one"), "Aldric", x=npcs["brann"]["x"], y=npcs["brann"]["y"] - 1, gold=0)
    b = await db(make_character)(await db(make_account)("two"), "Brina", x=a.x + 1, y=a.y)
    async with running_server(unused_tcp_port) as server:
        one, two = await enter(a), await enter(b)
        world = server.world
        me = world.players[a.pk]
        things.change_gold(world, me, 500, "LOOT", world.journal.operation())
        smith = next(n for n in world.npc_at.values() if n.kind.key == "brann")
        await one.send(p.C_TALK, smith.id)
        [offer] = await one.until(p.S_NPC)
        price = dict(offer["sells"])["leather_cap"]
        await one.send(p.C_BUY, smith.id, "leather_cap", 1)
        await one.until(p.S_STATE, lambda s: s.get("w") == [500 - price, 0, 0])
        await one.send(p.C_BUY, smith.id, "crown_of_kings", 1)
        assert await one.until(p.S_HINT) == ["Brann does not sell that."]

        await one.send(p.C_TRADE, b.pk)
        await two.until(p.S_STATE, lambda s: any(e[0] == p.E_ASKED for e in s.get("e", ())))
        await two.send(p.C_TRADE, a.pk)
        await one.until(p.S_TRADE, bool)
        potions = next(i for i in me.places[BAG].values() if i.kind.key == "small_health_potion")
        await one.send(p.C_OFFER, 100, [[potions.id, 4]])
        [deal] = await two.until(p.S_TRADE, lambda t: t["theirs"]["gold"] == 100)
        await asyncio.sleep(1.6)
        await one.send(p.C_ACCEPT, deal["version"])
        await two.send(p.C_ACCEPT, deal["version"])
        await two.until(p.S_TRADE, lambda t: t is None)
        # Pulled out of the wall: nothing is saved on the way out, except what was already written.
        await asyncio.sleep(0.6)
        assert ("small_health_potion", 6, BAG) in await db(owned)(a)
        assert ("small_health_potion", 14, BAG) in await db(owned)(b)
        assert (await db(Character.objects.get)(pk=b.pk)).gold == 100
        await db(balanced)()
    trade = await db(lambda: list(ItemLedger.objects.filter(kind="TRADE")))()
    assert [(row.from_character_id, row.to_character_id, row.quantity_delta) for row in trade] == [(a.pk, b.pk, 4)]
    assert await db(GoldLedger.objects.filter(operation=trade[0].operation).count)() == 2


@pytest.mark.django_db(transaction=True)
async def test_failed_saves_are_tried_again(make_account, make_character, enter, unused_tcp_port, monkeypatch):  # noqa: F811
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        await client.until(p.S_STATE, lambda s: "i" in s)
        real, failures = server.db.commit, []

        async def broken(batch):
            if len(failures) < 2:
                failures.append(batch)
                raise DatabaseError("the disk is full")
            await real(batch)

        monkeypatch.setattr(server.db, "commit", broken)
        things.change_gold(server.world, server.world.players[character.pk], 77, "LOOT", "op")
        await client.socket.close()
        async with asyncio.timeout(20):
            while (await db(Character.objects.get)()).lease_token or not failures:
                await asyncio.sleep(0.1)
        assert len(failures) == 2
    assert (await db(Character.objects.get)()).gold == 77
    assert await db(GoldLedger.objects.count)() == 1


@pytest.mark.django_db(transaction=True)
async def test_stopping_during_a_save_writes_nothing_twice(make_account, make_character, enter, unused_tcp_port, monkeypatch):  # noqa: F811
    character = await db(make_character)(await db(make_account)(), has_kit=True)
    saving = asyncio.Event()
    async with running_server(unused_tcp_port) as server:
        await enter(character)
        real = server.db.commit

        async def slow(batch):
            saving.set()
            await asyncio.sleep(0.3)
            await real(batch)

        monkeypatch.setattr(server.db, "commit", slow)
        things.change_gold(server.world, server.world.players[character.pk], 77, "LOOT", "op")
        await saving.wait()  # and now the server stops
    assert (await db(Character.objects.get)()).gold == 77
    assert await db(GoldLedger.objects.count)() == 1


@pytest.mark.django_db(transaction=True)
async def test_a_removed_item_still_belongs_to_its_owner(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    character = await db(make_character)(await db(make_account)(), has_kit=True)
    diamond = await db(ItemDef.objects.get)(key="diamond")
    await db(Item.objects.create)(id=500, character=character, item_def=diamond, quantity=3, place=BAG, slot=2)
    await db(ItemDef.objects.filter(key="diamond").update)(retired=True)
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "i" in s)
        assert state["i"] == [[500, "diamond", 3, BAG, 2, False, 0, [], None]]
        assert server.world.journal.new_id() == 501


@pytest.mark.django_db(transaction=True)
async def test_what_was_done_to_items_and_pets_is_kept(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    character = await db(make_character)(await db(make_account)(), has_kit=True)
    craft = [7, 3, 1, [["strength", 4], ["precision", 2]], ["ruby", "chipped_amber"], 24]
    async with running_server(unused_tcp_port) as server:
        await enter(character)
        world, me = server.world, server.world.players[character.pk]
        for key in ("mace", "cat_treat", "boar_saddle"):
            things.grant(world, me, world.content.items[key], 1, False, "test")
        mace = next(i for i in me.places[BAG].values() if i.kind.key == "mace")
        mace.plus, mace.rarity, mace.stage, mace.affixes, mace.gems, mace.level = craft
        things.changed(world, me, mace)
        assert things.use(world, me, "cat_treat", None) is things.use(world, me, "boar_saddle", None) is None
        pets.learn(world, me, 200)  # not yet stored by itself
        me.ascension = 2
        first = world.content.tree.starts["vanguard"]
        near = next(id for id in world.content.tree.links[first] if world.content.tree.nodes[id].kind == "ATTRIBUTE")
        me.passives, me.augments = {near: 3}, {}
        world.journal.passives(me)
        world.journal.ascended(me)
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "i" in s)
        assert [i[8] for i in state["i"]] == [craft]
        assert [(key, level, active) for key, _, level, _, active, _ in state["k"]] == [("cat", 2, True), ("boar", 2, True)]
        assert state["y"] == {"nodes": [[near, 3]], "gems": []} and state["c"]["bonuses"][3] >= 8
        assert state["c"]["ascension"] == 2 and state["c"]["powers"]["RIDE"] > 7
    await db(balanced)()
    assert await db(find_problems)() == []
