"""The admin panel and staff commands against the real running game."""

import asyncio
from types import SimpleNamespace

import pytest
from asgiref.sync import sync_to_async
from django.core.cache import cache
from django.utils import timezone

from apps.characters.models import Character
from apps.items.models import GoldLedger, Item
from apps.liveops import commands
from apps.liveops.models import ChatMessage, ServerCommand
from apps.staff.models import AccountRole, AuditLog, Punishment
from game import protocol as p
from game.desk import Desk
from tests.test_game_server import enter, let_go_of_the_database, running_server  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)
db = sync_to_async
WHY = {"reason": "because of a test"}


@pytest.fixture
def cast(make_account, make_character):
    """A god, a game master and a player."""

    def make():
        cache.clear()
        people = []
        for n, (name, role) in enumerate({"Zeus": "GOD", "Gwen": "GM", "Aldric": None}.items()):
            account = make_account(name.lower())
            if role:
                AccountRole.objects.create(account=account, role=role)
            people.append(make_character(account, name, x=48 + n))
        return people

    return db(make)


@pytest.fixture
def panel(api_for):
    async def call(who, method, path, data=None, expect=200):
        def send():
            return getattr(api_for(who.account), method)(f"/api/staff/{path}", data, format="json")

        response = await db(send)()
        assert response.status_code == expect, response.content
        return response.json() if response.content else None

    return call


async def up(server):
    """Waits until the panel can see that the game runs."""
    async with asyncio.timeout(3):
        while await db(commands.live_status)() is None:
            await asyncio.sleep(0.05)


async def note(client, part):
    def has(state):
        return any(e[0] == p.E_NOTE and part in e[1] for e in state.get("e", ()))

    await client.until(p.S_STATE, has)


async def say(client, text, channel=p.CHAT_LOCAL):
    """Types a command and returns the answer."""
    await client.send(p.C_CHAT, channel, text)
    [state] = await client.until(p.S_STATE, lambda s: any(e[0] == p.E_NOTE for e in s.get("e", ())))
    return next(e[1] for e in state["e"] if e[0] == p.E_NOTE)


async def test_changing_somebody_in_the_game_and_out_of_it(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        path = f"characters/{player.pk}"
        changes = {"level": 20, "gold": 700, "attributes": {"STRENGTH": 4000}, "skills": {"SWORD": 33}}
        done = (await panel(god, "patch", path, WHY | {"changes": changes}))["changed"]  # offline
        assert done["level"] == [1, 20] and done["gold"] == [0, 700]
        given = await panel(god, "post", f"{path}/give", WHY | {"item": "small_health_potion", "quantity": 3, "test": False})
        assert given["result"]["quantity"] == 3

        client = await enter(player)
        me = server.world.players[player.pk]
        assert (me.level, me.gold, me.attribute("STRENGTH"), me.skills["SWORD"].level) == (20, 700, 4000, 33)
        await panel(god, "patch", path, WHY | {"changes": {"gold": 100}})  # online
        await note(client, "changed your gold")
        await panel(gm, "post", f"{path}/give", WHY | {"item": "small_health_potion", "quantity": 2, "test": True})
        await note(client, "gave you 2x")
        assert await panel(gm, "post", f"{path}/move", {"to": [45, 45]}) == {"result": ["Rivermeet", 45, 45]}
        assert (me.x, me.y) == (45, 45)

        shown = await panel(gm, "get", path)
        assert shown["gold"] == 100 and shown["online"] and (shown["x"], shown["y"]) == (45, 45)
        fake = next(i for i in shown["items"] if i["test"])
        assert fake["quantity"] == 2
        await panel(god, "post", f"{path}/take", WHY | {"item_id": fake["id"], "quantity": 0})
        assert await panel(god, "patch", path, WHY | {"changes": {"gold": 100}}) == {"changed": {}}
        await panel(god, "post", f"{path}/take", WHY | {"item_id": fake["id"], "quantity": 0}, expect=409)
        await panel(god, "post", f"{path}/give", WHY | {"item": "soldier_sword", "quantity": 1, "test": False, "tier": 5}, expect=409)
        await panel(god, "post", f"{path}/give", WHY | {"item": "soldier_sword", "quantity": 1, "test": False, "tier": 2})
        sword = next(i for i in (await panel(god, "get", path))["items"] if i["tier"])
        assert sword["key"] == "soldier_sword" and sword["enchant_slots"] == 1
        better = {"item_id": sword["id"], "tier": 3, "enchants": [{"key": "embers", "level": 2}]}
        changed = (await panel(god, "post", f"{path}/improve", WHY | better))["result"]
        assert changed["changed"] == {"tier": [2, 3], "enchantments": ["none", "Greater Embers"]}
        assert (await panel(god, "post", f"{path}/improve", WHY | better))["result"]["changed"] == {}
        for wrong in ({"tier": 9}, {"enchants": [{"key": "quickstep", "level": 1}]}, {"enchants": [{"key": k, "level": 1} for k in ("embers", "winter")]}):
            await panel(god, "post", f"{path}/improve", WHY | better | wrong, expect=409)
        await panel(god, "post", f"{path}/improve", WHY | better | {"tier": -1}, expect=400)
        craft = {"plus": 9, "rarity": 4, "stage": 1, "gems": ["ruby"], "level": 30}
        changed = (await panel(god, "post", f"{path}/improve", WHY | better | {"craft": craft}))["result"]["changed"]
        assert changed == {"refined": [0, 9], "rarity": ["Common", "Legendary"], "item level": [0, 30], "stage": ["I", "II"], "gems": ["none", "Ruby"]}
        sword = next(i for i in (await panel(god, "get", path))["items"] if i["id"] == sword["id"])
        assert (sword["plus"], sword["rarity"], sword["stage"], sword["gems"], sword["level"], len(sword["affixes"])) == (9, 4, 1, ["ruby"], 30, 4)
        for wrong in ({"plus": 16}, {"rarity": 6}, {"stage": 4}, {"gems": 5}):
            await panel(god, "post", f"{path}/improve", WHY | better | {"craft": craft | wrong}, expect=400)
        for wrong in ({"stage": 2}, {"gems": ["ruby"] * 3}, {"gems": ["worm"]}):
            await panel(god, "post", f"{path}/improve", WHY | better | {"craft": craft | wrong}, expect=409)
        await panel(god, "post", f"{path}/give", WHY | {"item": "nonsense", "quantity": 1, "test": False}, expect=409)
        assert (await panel(gm, "get", "economy"))["problems"] == []

    def look():
        row = Character.objects.get(pk=player.pk)
        assert (row.level, row.gold) == (20, 100) and not Item.objects.filter(character=row, is_test=True).exists()
        assert list(GoldLedger.objects.order_by("id").values_list("delta", "reason")) == [(700, "STAFF"), (-600, "STAFF")]
        log = list(AuditLog.objects.order_by("id").values_list("action", "actor_name", "target_name", "reason"))
        why = WHY["reason"]
        assert log == [
            ("players.edit", "zeus", "Aldric", why), ("players.edit", "zeus", "Aldric", why), ("players.edit", "zeus", "Aldric", why),
            ("items.test", "gwen", "Aldric", why), ("players.move", "gwen", "Aldric", ""), *[("players.edit", "zeus", "Aldric", why)] * 4,
        ]  # fmt: skip

    await db(look)()


async def test_a_new_name_and_a_new_class(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, _, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        client = await enter(player)
        await panel(god, "post", f"characters/{player.pk}/rename", WHY | {"name": "Bertram"})
        assert await client.closed() == p.CLOSE_REMOVED
        client = await enter(player)
        assert client.welcome["you"]["name"] == "Bertram"
        shown = await panel(god, "get", "matrix")
        other = next(key for key in shown["classes"] if key != "vanguard")
        await panel(god, "patch", f"characters/{player.pk}", WHY | {"changes": {"class": other}})
        assert await client.closed() == p.CLOSE_REMOVED
        assert (await panel(god, "get", f"characters/{player.pk}"))["class"] == other
        client = await enter(player)
        assert server.world.players[player.pk].vocation.key == other


async def test_punishments_in_the_game(cast, panel, enter, unused_tcp_port, monkeypatch):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        server.world.content.jails = [(player.x + 3, player.y, player.x + 4, player.y + 1)]
        server.world._set_zones()
        monkeypatch.setattr("apps.staff.views.Zone.objects.filter", lambda **_: Character.objects.all())  # there is a jail
        client = await enter(player)
        path = f"accounts/{player.account_id}/punishments"

        await panel(gm, "post", path, {"kind": "MUTE", "minutes": 5, "reason": "spam"}, expect=201)
        await note(client, "You are muted")
        await client.send(p.C_CHAT, p.CHAT_LOCAL, "hello?")
        await client.until(p.S_NOTICE, lambda text: "You are muted" in text)
        mute = await db(Punishment.objects.get)()
        await panel(gm, "post", f"punishments/{mute.pk}/lift", WHY, expect=204)
        await note(client, "can talk again")

        await panel(gm, "post", path, {"kind": "JAIL", "minutes": 5, "reason": "spam"}, expect=201)
        await note(client, "You are in jail")
        me = server.world.players[player.pk]
        assert (me.x, me.y) in server.world.jail
        await client.send(p.C_CAST, 1, None)
        assert await client.until(p.S_HINT) == ["Not in jail."]
        await panel(gm, "post", f"characters/{player.pk}/move", {"to": None}, expect=409)
        await client.socket.close()
        client = await enter(player)  # leaving does not help
        await note(client, "You are in jail")
        jail = await db(Punishment.objects.get)(kind="JAIL")
        await panel(gm, "post", f"punishments/{jail.pk}/lift", WHY, expect=204)
        await note(client, "free again")
        assert (me.x, me.y) not in server.world.jail or not server.world.players[player.pk].jailed

        await panel(gm, "post", path, {"kind": "BAN", "minutes": None, "reason": "botting"}, expect=201)
        assert await client.closed() == p.CLOSE_REMOVED
        async with asyncio.timeout(3):
            while player.account_id in server.sessions:
                await asyncio.sleep(0.05)


async def test_commands_in_the_chat(cast, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        g, m, c = await enter(god), await enter(gm), await enter(player)
        world = server.world
        zeus, gwen, aldric = (world.players[who.pk] for who in (god, gm, player))
        assert "no commands" in await say(c, "/god")
        answer = await say(m, "/god")
        assert "/ghost" in answer and "/god" not in answer and "/slayer" not in answer
        assert await say(g, "/god") == "God is on." and "god" in zeus.modes
        assert await say(m, "/ghost") == "Ghost is on." and gwen.invisible
        [state] = await c.until(p.S_STATE, lambda s: gm.pk in s.get("g", ()))
        assert "is in the game" in await say(g, "/bring Gwen")  # ghosts are only listed in the panel
        assert await say(m, "/goto 45, 45") == "You are at 45, 45 on Rivermeet."
        assert (await say(m, "/bring aldric")).startswith("Aldric is at 4") and abs(aldric.x - 45) <= 1
        assert "rank" in await say(m, "/kick Zeus because I can")
        assert "Say why" in await say(m, "/kick Aldric")
        assert "to test with" in await say(m, "/item 5 small health potion")
        assert "There is nothing" in await say(m, "/item ²") and "outside the map" in await say(m, "/goto 99999999 1")
        assert "Everybody" in await say(m, "/announce  Hi all")
        assert await c.until(p.S_ANNOUNCE) == ["Hi all"]
        assert await say(m, "/kick Aldric for a test") == "Aldric was kicked."
        assert await c.closed() == p.CLOSE_REMOVED
        assert "You can use" in await say(m, "/monster wolf")  # not a GM's job

        await db(AccountRole.objects.filter(role="GM").delete)()  # losing the role ends the powers at once
        await db(commands.tell)("REFRESH_ACCOUNT", {"account": gm.account_id})
        async with asyncio.timeout(3):
            while gwen.modes or gwen.may or gwen.title:
                await asyncio.sleep(0.05)

    def look():
        log = list(AuditLog.objects.order_by("id").values_list("action", "actor_name"))
        assert log == [
            ("game.god", "zeus"), ("game.ghost", "gwen"), ("game.teleport", "gwen"), ("players.move", "gwen"), ("items.test", "gwen"),
            ("announce", "gwen"), ("players.punish", "gwen"),
        ]  # fmt: skip
        assert AuditLog.objects.last().reason == "for a test" and AuditLog.objects.last().ip == "127.0.0.1"
        assert not ChatMessage.objects.exists()  # commands are not chat

    await db(look)()


async def test_staff_on_other_maps(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        m = await enter(gm)
        world, gwen = server.world, server.world.players[gm.pk]
        assert (await say(m, "/goto Old Mine")).endswith(" on Old Mine.") and world.where(gwen.x, gwen.y)[0] == "Old Mine"
        assert (await say(m, "/goto 45 45")).endswith(" on Old Mine.")  # numbers mean the map they are on
        assert (await say(m, "/goto The Sunken Crypt")).endswith(" on Rivermeet.")  # to its entrance

        path = f"characters/{player.pk}"
        moved = await panel(gm, "post", f"{path}/move", {"to": [10, 10], "map": "mine_upper"})  # not in the game
        assert moved["result"][0] == "Old Mine"
        assert (await panel(gm, "get", path))["map"] == "Old Mine"
        await panel(gm, "post", f"{path}/move", {"to": [10, 10], "map": "crypt"}, expect=409)
        await panel(god, "patch", path, WHY | {"changes": {"class": "warlord"}})
        await enter(player)
        assert world.where(world.players[player.pk].x, 0)[0] == "Old Mine"
        assert world.players[player.pk].vocation.key == "warlord"

        async with asyncio.timeout(5):
            while len((status := await panel(gm, "get", "status"))["players"]) < 2:
                await asyncio.sleep(0.2)
        assert {who["name"]: who["map"] for who in status["players"]} == {"Gwen": "Rivermeet", "Aldric": "Old Mine"}
        assert [m["key"] for m in status["maps"]][:4] == ["starter", "mine_upper", "mine_lower", "crypt"] and status["dungeons"] == []
        assert "The Sunken Crypt" not in {boss["map"] for boss in status["bosses"]}  # only copies of it have monsters


async def test_the_help_channel_and_titles(cast, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port):
        m, c = await enter(gm), await enter(player)
        await c.send(p.C_CHAT, p.CHAT_HELP, "How do I eat?")
        assert await m.until(p.S_CHAT) == [p.CHAT_HELP, player.pk, "Aldric", "How do I eat?", "", ""]
        await m.send(p.C_CHAT, p.CHAT_HELP, "With your mouth.")
        assert await c.until(p.S_CHAT, lambda *line: line[1] == gm.pk) == [p.CHAT_HELP, gm.pk, "Gwen", "With your mouth.", "GM", ""]
    assert await db(list)(ChatMessage.objects.order_by("id").values_list("text", flat=True)) == ["How do I eat?", "With your mouth."]


async def test_status_save_and_restart(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    from game.server import GameServer

    server = GameServer("127.0.0.1", unused_tcp_port)
    task = asyncio.create_task(server.run())
    async with asyncio.timeout(5):
        await server.ready.wait()
    await up(server)
    client = await enter(player)
    assert await panel(god, "post", "server/save", {}) == {"result": 1}
    async with asyncio.timeout(5):
        while not (status := await panel(gm, "get", "status"))["players"]:
            await asyncio.sleep(0.2)
    assert status["running"] and status["players"][0]["name"] == "Aldric" and any(b["name"] for b in status["bosses"])

    await panel(god, "post", "server/cancel-restart", {}, expect=409)
    await panel(god, "post", "server/restart", {"seconds": 90, "reason": "New things."})
    assert await client.until(p.S_ANNOUNCE) == ["The server restarts in 90 seconds. New things."]
    await panel(god, "post", "server/cancel-restart", {})
    assert await client.until(p.S_ANNOUNCE) == ["The restart was called off."]
    await panel(god, "post", "server/restart", {"seconds": 0})
    assert await client.closed() == p.CLOSE_RESTARTING
    assert await task is True  # rungame then exits with the code that asks to be started again
    assert await panel(gm, "get", "status") | {"last_seen": 0} == {"running": False, "last_seen": 0}


@pytest.mark.parametrize(
    "seconds, expected",
    [
        (3600, ["60 minutes", "10 minutes", "5 minutes", "2 minutes", "1 minute", "30 seconds", "10 seconds", "5 seconds"]),
        (90, ["90 seconds", "1 minute", "30 seconds", "10 seconds", "5 seconds"]),
        (10, ["10 seconds", "5 seconds"]),
        (0, []),
    ],
)
async def test_the_countdown_warns_once_each_time(monkeypatch, seconds, expected):
    said, clock = [], [1000.0]
    server = SimpleNamespace(announce=said.append, restarting=False)
    desk = Desk(server)
    monkeypatch.setattr("game.desk.time", SimpleNamespace(time=lambda: clock[0]))
    await desk._restart({"seconds": seconds}, SimpleNamespace(reason=""))
    while not server.restarting:
        desk._count_down()
        clock[0] += 0.2
    assert said == [f"The server restarts in {left}." for left in expected] and clock[0] - 1000 == pytest.approx(seconds, abs=0.5)


async def test_old_commands_are_never_carried_out(cast, unused_tcp_port):
    _, _, player = await cast()
    late = await db(ServerCommand.objects.create)(kind="ANNOUNCE", payload={"text": "x"})
    await db(ServerCommand.objects.update)(created_at=timezone.now() - commands.LIFETIME)
    odd = await db(ServerCommand.objects.create)(kind="SELF_DESTRUCT")
    broken = await db(ServerCommand.objects.create)(kind="MOVE", payload={})
    async with running_server(unused_tcp_port):
        async with asyncio.timeout(3):
            while (await db(ServerCommand.objects.get)(pk=broken.pk)).status != "REFUSED":
                await asyncio.sleep(0.05)
    statuses = {row.pk: row.status for row in await db(list)(ServerCommand.objects.all())}
    assert statuses == {late.pk: "EXPIRED", odd.pk: "REFUSED", broken.pk: "REFUSED"}
