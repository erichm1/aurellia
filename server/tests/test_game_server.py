"""Runs the real server on a real socket against a real SQLite file."""

import asyncio
import contextlib

import msgpack
import pytest
from asgiref.sync import sync_to_async
from django.db import connections
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from apps.characters.models import Character
from apps.liveops.models import RateStage, WsTicket
from apps.staff import services
from apps.studio import store
from apps.world import sync
from game import combat, rules
from game import protocol as p
from game.server import GameServer

pytestmark = pytest.mark.django_db(transaction=True)
db = sync_to_async


@contextlib.asynccontextmanager
async def running_server(port):
    server = GameServer("127.0.0.1", port)
    task = asyncio.create_task(server.run())
    try:
        async with asyncio.timeout(5):
            await server.ready.wait()
        yield server
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


class Client:
    def __init__(self, socket, welcome=None):
        self.socket = socket
        self.welcome = welcome

    async def send(self, *message):
        await self.socket.send(msgpack.packb(message))

    async def until(self, op, check=lambda *_: True):
        async with asyncio.timeout(10):
            while True:
                message = msgpack.unpackb(await self.socket.recv())
                if message[0] == op and check(*message[1:]):
                    return message[1:]

    async def closed(self):
        async with asyncio.timeout(3):
            with contextlib.suppress(ConnectionClosed):
                while True:
                    await self.socket.recv()
        return self.socket.close_code


@pytest.fixture(autouse=True)
def no_calendar(monkeypatch):
    """No raid begins by itself because of the time of day at which the tests run."""
    monkeypatch.setattr("game.raids.next_time", lambda raid, after: None)


@pytest.fixture(autouse=True)
async def let_go_of_the_database():
    yield
    await db(connections.close_all)()  # or Windows cannot delete the test database


@pytest.fixture
def enter(api_for, unused_tcp_port):
    async def ticket(character):
        response = await db(api_for(character.account).post)(
            "/api/game/ticket", {"character": character.pk}, format="json"
        )
        return response.json()["ticket"]

    async def enter(character):
        client = Client(await connect(f"ws://127.0.0.1:{unused_tcp_port}"))
        await client.send(p.C_HELLO, p.PROTOCOL_VERSION, await ticket(character))
        [client.welcome] = await client.until(p.S_WELCOME)
        return client

    enter.ticket = ticket
    return enter


async def test_two_players_share_the_world(make_account, make_character, enter, unused_tcp_port):
    first = await db(make_character)(await db(make_account)("one"), "Aldric")
    second = await db(make_character)(await db(make_account)("two"), "Brina", x=first.x + 1)
    async with running_server(unused_tcp_port):
        a = await enter(first)
        b = await enter(second)
        await a.until(p.S_STATE, lambda s: any(other["name"] == "Brina" for other in s.get("s", ())))
        await b.send(p.C_MOVE, 1, 4)
        [state] = await a.until(p.S_STATE, lambda s: "m" in s)
        assert state["m"] == [[second.pk, second.x, second.y + 1, 4, 200]]
        [state] = await b.until(p.S_STATE, lambda s: "a" in s)
        assert state["a"] == [1, second.x, second.y + 1]

        await b.send(p.C_CHAT, p.CHAT_LOCAL, "  hello\n<b>there</b>  ")
        assert await a.until(p.S_CHAT) == [p.CHAT_LOCAL, second.pk, "Brina", "hello <b>there</b>", "", ""]
        await a.send(p.C_SEE, second.pk)
        [state] = await a.until(p.S_STATE, lambda s: any(event[0] == p.E_SEEN for event in s.get("e", ())))
        assert any("You see Brina (level" in event[1] for event in state["e"] if event[0] == p.E_SEEN)
        await b.socket.close()
        [state] = await a.until(p.S_STATE, lambda s: "g" in s)
        assert state["g"] == [second.pk]


async def test_saying_the_words_casts_a_spell(make_account, make_character, enter, unused_tcp_port):
    first = await db(make_character)(await db(make_account)("one"), "Aldric")
    second = await db(make_character)(await db(make_account)("two"), "Brina", x=first.x + 1)
    async with running_server(unused_tcp_port) as server:
        a, b = await enter(first), await enter(second)
        player = server.world.players[first.pk]
        combat.gain_xp(server.world, player, rules.xp_for_level(5))
        await a.send(p.C_CHAT, p.CHAT_LOCAL, " Veli  VIR ")
        [state] = await b.until(p.S_STATE, lambda s: any("veli vir" in event for event in s.get("e", ())))
        assert player.haste_until > server.world.now
        await a.send(p.C_CHAT, p.CHAT_LOCAL, "veli vir")
        assert await a.until(p.S_HINT) == ["Not ready yet."]
        await a.send(p.C_CHAT, p.CHAT_WORLD, "veli vir")  # only what those nearby hear
        assert (await b.until(p.S_CHAT))[3] == "veli vir"
        player.jailed, player.haste_until = True, 0
        player.spell_ready.clear()
        player.group_ready.clear()
        await a.send(p.C_CHAT, p.CHAT_LOCAL, "veli vir")
        assert (await b.until(p.S_CHAT))[3] == "veli vir" and not player.haste_until


async def test_position_survives_a_restart(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port):
        client = await enter(character)
        await client.send(p.C_MOVE, 1, 4)
        await client.until(p.S_STATE, lambda s: "a" in s)
    assert await client.closed() == p.CLOSE_RESTARTING
    character = await db(Character.objects.select_related("account").get)()
    assert character.lease_token is None
    async with running_server(unused_tcp_port):
        client = await enter(character)
        assert client.welcome["you"]["y"] == 47


async def test_second_login_replaces_the_first(make_account, make_character, enter, unused_tcp_port):
    account = await db(make_account)()
    main = await db(make_character)(account, "Main")
    alt = await db(make_character)(account, "Alt")
    async with running_server(unused_tcp_port) as server:
        first = await enter(main)
        await first.send(p.C_MOVE, 1, 4)
        await first.until(p.S_STATE, lambda s: "a" in s)
        second = await enter(main)
        assert second.welcome["you"]["y"] == main.y + 1  # nothing lost in the handover
        assert await first.closed() == p.CLOSE_REPLACED
        third = await enter(alt)  # another character on the same account counts too
        assert await second.closed() == p.CLOSE_REPLACED
        await third.send(p.C_PING, 1.5)
        assert await third.until(p.S_PONG) == [1.5]
        assert len(server.sessions) == len(server.world.players) == 1


async def test_simultaneous_logins_leave_one_session(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port) as server:
        await asyncio.gather(*(enter(character) for _ in range(6)))
        await asyncio.sleep(0.2)
        assert len(server.sessions) == len(server.world.players) == 1
        assert await db(Character.objects.exclude(lease_token=None).count)() == 1


async def test_tickets_work_once_and_expire(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())

    async def attempt(ticket, version=p.PROTOCOL_VERSION):
        client = Client(await connect(f"ws://127.0.0.1:{unused_tcp_port}"))
        await client.send(p.C_HELLO, version, ticket)
        return client

    async with running_server(unused_tcp_port):
        ticket = await enter.ticket(character)
        await (await attempt(ticket)).until(p.S_WELCOME)
        assert await (await attempt(ticket)).closed() == p.CLOSE_BAD_TICKET
        assert await (await attempt("made-up")).closed() == p.CLOSE_BAD_TICKET
        ticket = await enter.ticket(character)
        await db(WsTicket.objects.update)(expires_at="2020-01-01T00:00:00Z")
        assert await (await attempt(ticket)).closed() == p.CLOSE_BAD_TICKET
        assert await (await attempt("x", version=0)).closed() == p.CLOSE_OUTDATED


async def test_abuse_is_cut_off(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        for i in range(8):
            await client.send(p.C_CHAT, p.CHAT_WORLD, f"spam {i}")
        assert "too fast" in (await client.until(p.S_NOTICE))[0]
        with contextlib.suppress(ConnectionClosed):
            for i in range(500):
                await client.send(p.C_MOVE, i, 0)
        assert await client.closed() == p.CLOSE_TOO_FAST

        client = await enter(character)
        await client.socket.send(b"\xc1")
        assert await client.closed() == p.CLOSE_BAD_REQUEST
        client = await enter(character)
        await client.socket.send(b"x" * 5000)
        assert await client.closed() == 1009
        await asyncio.sleep(0.1)
        assert not server.sessions


async def test_startup_clears_leases_left_by_a_crash(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port):
        client = await enter(character)
        lease = (await db(Character.objects.get)()).lease_token
    await db(Character.objects.update)(lease_token=lease)
    async with running_server(unused_tcp_port):
        client = await enter(character)
        assert client.welcome["you"]["name"] == "Aldric"


async def test_fighting_progress_is_saved(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "c" in s and "v" in s)
        assert state["c"]["level"] == 1 and state["v"][5] is True
        player = server.world.players[character.pk]
        combat.gain_xp(server.world, player, 200)
        combat.train(server.world, player, "SWORD", 3)
        await client.until(p.S_STATE, lambda s: "c" in s and s["c"]["level"] == 3)
        await client.send(p.C_SPEND, 0, 7)
        [state] = await client.until(p.S_STATE, lambda s: "c" in s and s["c"]["points"] == 3)
        await client.send(p.C_CAST, 9999, None)
        assert await client.until(p.S_HINT) == ["You do not know that spell."]
        await client.socket.close()
        while server.sessions:
            await asyncio.sleep(0.01)
    row = await db(Character.objects.get)()
    assert (row.level, row.xp, row.attribute_points, row.peak_level) == (3, 200, 3, 3)
    assert (await db(row.attributes.get)(key="STRENGTH")).base_value == 17
    assert (await db(row.skills.get)(skill="SWORD")).progress == 1500
    async with running_server(unused_tcp_port) as server:
        await enter(character)
        player = server.world.players[character.pk]
        assert (player.level, player.points, player.attributes["STRENGTH"]) == (3, 3, 17)


async def test_pulling_the_plug_does_not_escape_a_fight(make_account, make_character, enter, unused_tcp_port):
    account = await db(make_account)()
    fighter = await db(make_character)(account, "Fighter")
    alt = await db(make_character)(account, "Alt")
    async with running_server(unused_tcp_port) as server:
        client = await enter(fighter)
        player = server.world.players[fighter.pk]
        player.combat_until = server.world.now + 60
        player.hp = 17
        await client.socket.close()
        await asyncio.sleep(0.2)
        assert player.id in server.world.players  # still standing there

        other = Client(await connect(f"ws://127.0.0.1:{unused_tcp_port}"))
        await other.send(p.C_HELLO, p.PROTOCOL_VERSION, await enter.ticket(alt))
        assert await other.closed() == p.CLOSE_BAD_TICKET

        client = await enter(fighter)  # coming back finds everything as it was
        assert server.world.players[fighter.pk] is player and player.hp <= 20
        await asyncio.sleep(0.7)
        assert len(server.sessions) == 1
        await client.send(p.C_MOVE, 1, 4)
        await client.until(p.S_STATE, lambda s: "a" in s)

        await client.socket.close()
        player.combat_until, player.locked_until = 0, server.world.now + 60  # it has attacked a player
        await asyncio.sleep(0.7)
        assert player.id in server.world.players
        player.locked_until = 0
        async with asyncio.timeout(3):
            while server.sessions:
                await asyncio.sleep(0.05)
    assert (await db(Character.objects.get)(name="Fighter")).lease_token is None


async def test_rates_change_while_running(make_account, make_character, enter, unused_tcp_port, monkeypatch):
    monkeypatch.setattr("game.server.RATES_SECONDS", 0.1)
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port):
        client = await enter(character)
        [state] = await client.until(p.S_STATE, lambda s: "c" in s)
        assert state["c"]["rates"][0] == 10
        await db(RateStage.replace)("XP", [(1, None, 25_000)])
        [state] = await client.until(p.S_STATE, lambda s: "c" in s)
        assert state["c"]["rates"][0] == 2.5


async def test_edits_reach_players_without_a_restart(
    make_account, make_character, enter, unused_tcp_port, monkeypatch, own_content
):
    monkeypatch.setattr("game.server.CONTENT_SECONDS", 0.1)
    character = await db(make_character)(await db(make_account)())

    def cut_down_and_retrain():
        with store.editing() as edit:
            starter, world = sync.read("maps/starter.json"), sync.read("world.json")
            starter["objects"] = [0] * len(starter["objects"])
            world["vocations"][0]["look"] = {"sprite": "warrior"}
            world["maps"][0]["spawns"] = []
            edit.write("maps/starter.json", starter, compact=True)
            edit.write("world.json", world)

    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        while not server.world.monsters:
            await asyncio.sleep(0.01)
        assert not server.world.tiles.walkable(48, 43)  # the fountain
        old = client.welcome["maps"][0]["checksum"]
        await db(cut_down_and_retrain)()
        [maps] = await client.until(p.S_MAP)
        assert maps[0]["checksum"] != old and [m["slot"] for m in maps] == list(range(len(sync.read("world.json")["maps"])))
        assert server.world.tiles.walkable(48, 43) and not any(m.x < 1024 for m in server.world.monsters.values())
        assert server.world.players[character.pk].look["sprite"] == "warrior"
        await client.send(p.C_MOVE, 1, 0)
        await client.until(p.S_STATE, lambda s: "a" in s)  # still connected and walking


async def test_a_full_server_lets_only_staff_in(make_account, make_character, enter, unused_tcp_port, settings):
    settings.MAX_ONLINE = 1
    one, two, boss = [await db(make_character)(await db(make_account)(name), name.title()) for name in ("one", "two", "boss")]
    await db(services.set_roles)(None, boss.account, {"GM"})
    async with running_server(unused_tcp_port) as server:
        await enter(one)
        client = Client(await connect(f"ws://127.0.0.1:{unused_tcp_port}"))
        await client.send(p.C_HELLO, p.PROTOCOL_VERSION, await enter.ticket(two))
        assert await client.closed() == p.CLOSE_FULL
        await enter(one)  # coming back to a character that is in the game takes no more room
        await enter(boss)
        assert len(server.sessions) == 2


async def test_connections_from_one_address(content, unused_tcp_port, settings):
    settings.CONNECTIONS_PER_ADDRESS = 2

    def come(address):
        headers = {"X-Forwarded-For": f"1.1.1.1, {address}"} if address else {}
        return connect(f"ws://127.0.0.1:{unused_tcp_port}", additional_headers=headers)

    async with running_server(unused_tcp_port) as server:
        first = [await come("9.9.9.9") for _ in range(2)]
        with pytest.raises(InvalidStatus) as refused:
            await come("9.9.9.9")
        assert refused.value.response.status_code == 429
        others = [await come(address) for address in ("9.9.9.8", None, None, None, "2001:db8::1", "2001:db8::2")]
        with pytest.raises(InvalidStatus):
            await come("2001:db8:0:0:ffff::3")  # the same network of one customer
        await first[0].close()
        async with asyncio.timeout(3):
            while server.connections["9.9.9.9"] > 1:
                await asyncio.sleep(0.01)
        others.append(await come("9.9.9.9"))
        for socket in first + others:
            await socket.close()
        async with asyncio.timeout(3):
            while server.connections:
                await asyncio.sleep(0.01)


async def test_with_too_much_to_do_everybody_hears_less_often(make_account, make_character, enter, unused_tcp_port):
    character = await db(make_character)(await db(make_account)())
    async with running_server(unused_tcp_port) as server:
        client = await enter(character)
        for _ in range(60):
            server._pace(0.0)
        assert server._saving_work
        await client.send(p.C_MOVE, 1, 4)
        [state] = await client.until(p.S_STATE, lambda s: "a" in s)  # but nothing is lost
        assert state["a"] == [1, character.x, character.y + 1]
        async with asyncio.timeout(5):
            while server._saving_work:  # with time to spare, it goes back by itself
                await asyncio.sleep(0.05)
