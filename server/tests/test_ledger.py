"""Items and gold in the real database: saving, crashes and the ledgers."""

import asyncio
import random
from datetime import timedelta
from types import SimpleNamespace

import pytest
from asgiref.sync import sync_to_async
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from apps import append_only
from apps.characters.models import Character
from apps.items import checks, ledgers
from apps.items.checks import find_problems
from apps.items.models import GoldLedger, GoldTotal, Item, ItemLedger, ItemTotal, LedgerMark
from apps.world import sync
from apps.world.models import ItemDef
from game import items as things
from game import pets
from game import protocol as p
from game.gear import BAG, WORN
from game.journal import SPAN, Journal
from game.persistence import Persistence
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


# ------------------------------------------------------------ after some days


def found_and_sold(character, days, rng):
    """What a cavebot leaves behind in so many days, and a trade each day. Returns what the character has at the end."""
    kinds, has, gold = list(ItemDef.objects.values_list("pk", flat=True)[:4]), {}, 0
    for ago in range(days - 1, -1, -1):
        items, coins, at = [], [], timezone.now() - timedelta(days=ago, minutes=1)
        for n in range(40):
            kind, amount, same = rng.choice(kinds), rng.randint(1, 9), {"operation": f"{ago}-{n}", "item_id": 1000 * (days - ago) + n}
            items.append(ItemLedger(kind="LOOT", item_def_id=kind, quantity_delta=amount, to_character_id=character.pk, **same))
            sold = rng.randint(0, amount)
            if sold:
                items.append(ItemLedger(kind="NPC_SELL", item_def_id=kind, quantity_delta=-sold, from_character_id=character.pk, **same))
                gold += sold
                coins.append(GoldLedger(operation=same["operation"], character_id=character.pk, purse="GOLD", delta=sold, balance=gold, reason="NPC_SELL"))
            has[kind] = has.get(kind, 0) + amount - sold
        items.append(ItemLedger(operation=f"t{ago}", kind="TRADE", item_id=5, item_def_id=kinds[0], quantity_delta=1, from_character_id=character.pk, to_character_id=999))
        has[kinds[0]] -= 1
        for model, rows in ((ItemLedger, items), (GoldLedger, coins)):
            made = model.objects.bulk_create(rows)
            model.objects.filter(pk__in=[row.pk for row in made]).update(created_at=at)
    return has, gold


def test_old_rows_become_totals_and_everything_still_adds_up(make_account, make_character, settings, monkeypatch):
    settings.LEDGER_DAYS = 7
    monkeypatch.setattr(ledgers, "STEP", 50)
    character = make_character(make_account())
    has, gold = found_and_sold(character, 12, random.Random(1))
    for slot, (kind, amount) in enumerate(has.items()):
        Item.objects.create(id=slot + 1, character=character, item_def_id=kind, quantity=amount, place=BAG, slot=slot)
    Character.objects.filter(pk=character.pk).update(gold=gold)
    assert find_problems() == []

    old = timezone.now() - timedelta(days=7)
    young = [set(model.objects.filter(created_at__gte=old).values_list("pk", flat=True)) for model in (ItemLedger, GoldLedger)]
    trades = set(ItemLedger.objects.filter(kind="TRADE").values_list("pk", flat=True))
    next_id = Persistence._next_item_id()
    append_only.install(connection, append_only.LEDGERS)
    append_only.let_go(connection)
    try:
        steps = 0
        while ledgers.settle():
            steps += 1
            assert find_problems() == []  # at any moment, whether read before or not
            if steps % 2:
                checks._totals.clear()
        assert steps > 5
        with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
            ItemLedger.objects.filter(kind="LOOT").order_by("id")[0].delete()  # not in the totals yet
        with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
            ItemLedger.objects.filter(kind="TRADE").order_by("id")[0].delete()  # never goes there
        with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
            GoldLedger.objects.update(delta=1)
    finally:
        append_only.remove(connection, append_only.LEDGERS)
    assert [set(model.objects.values_list("pk", flat=True)) for model in (ItemLedger, GoldLedger)] == [young[0] | trades, young[1]]
    assert len(set(ItemTotal.objects.values_list("day", flat=True))) == 5 and GoldTotal.objects.count() == 5
    checks._totals.clear()
    assert find_problems() == []

    # Everything gone, as after a month in which nobody played: no id may come back.
    monkeypatch.setattr(ledgers.timezone, "now", lambda: old + timedelta(days=60))
    while ledgers.settle():
        pass
    assert set(ItemLedger.objects.values_list("kind", flat=True)) == {"TRADE"} and not GoldLedger.objects.exists()
    assert find_problems() == [] == find_problems()
    assert Persistence._next_item_id() == next_id
    Character.objects.filter(pk=character.pk).update(gold=gold + 5)
    assert [problem["extra"] for problem in find_problems()] == [5]


def test_logs_can_be_kept_for_good(content, settings):
    settings.LEDGER_DAYS = 0
    row = ItemLedger.objects.create(operation="x", kind="LOOT", item_id=1, item_def_id=1, quantity_delta=1)
    ItemLedger.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=900))
    assert ledgers.settle() == 0 and ItemLedger.objects.exists() and not LedgerMark.objects.exists()


def test_several_alike_are_one_row():
    journal, me = Journal(), SimpleNamespace(id=7, gold=0, bank=0)
    sword, arrow = SimpleNamespace(id=1), SimpleNamespace(id=2)
    for n, (operation, kind, thing, amount) in enumerate([
        ("a", "LOOT", sword, 1), ("a", "LOOT", arrow, 40), ("a", "LOOT", sword, 1), ("a", "LOOT", sword, 2), ("b", "LOOT", sword, 1), ("a", "LOOT", sword, 1), ("a", "CHEST", sword, 1), ("a", "CHEST", sword, 1),
    ]):  # fmt: skip
        journal.log_item(operation, kind, 10 + n, thing, amount, taker=7, source="wolf")
    journal.log_item("a", "LOOT", 10 + SPAN, sword, 1, taker=7, source="wolf")  # too far away to find the first one from it
    for paid in (5, 6, -2, 7):
        me.gold += paid
        journal.log_gold("a", me, "GOLD", paid, "NPC_SELL")
    batch = journal.take(0.0)
    assert [(row[0], row[2], row[3], row[4], row[7].get("ids")) for row in batch.item_log] == [
        ("a", 15, 1, 3, [10, 12, 15]), ("a", 11, 2, 40, None), ("a", 13, 1, 2, None), ("b", 14, 1, 1, None), ("a", 16, 1, 1, None), ("a", 17, 1, 1, None), ("a", 10 + SPAN, 1, 1, None),
    ]  # fmt: skip
    assert [row[3:5] for row in batch.gold_log] == [(11, 11), (-2, 9), (7, 16)]
    journal.log_item("a", "LOOT", 20, sword, 1, taker=7, source="wolf")  # what is being saved does not change any more
    journal.restore(batch)
    journal.log_item("a", "LOOT", 21, sword, 1, taker=7, source="wolf")
    assert sum(row[4] for row in journal.take(0.0).item_log if row[3] == 1) == 11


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
