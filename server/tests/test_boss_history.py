"""Bosses and raids in the real running game: what staff can do, what is stored, and what survives a restart."""

import asyncio

import pytest
from asgiref.sync import sync_to_async

from apps.liveops.models import BossKill, Timer
from apps.staff.models import AuditLog
from game import combat
from game import protocol as p
from tests.test_game_server import enter, let_go_of_the_database, no_calendar, running_server  # noqa: F401
from tests.test_staff_game import cast, panel, say, up  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)
db = sync_to_async


async def beat(server, player, name="Cinderheart"):
    """Lets a player defeat a boss, and waits until that is stored."""
    world = server.world
    boss = next(m for m in world.monsters.values() if m.name == name)
    before = await db(BossKill.objects.count)()
    world.now += 65  # nothing protects it any more
    combat.hurt_monster(world, boss, boss.max_hp * 100, "FIRE", player)
    if boss.id in world.monsters:  # its helpers came to its aid
        boss.guarded_until = 0.0
        combat.hurt_monster(world, boss, boss.max_hp * 100, "FIRE", player)
    assert boss.id not in world.monsters
    async with asyncio.timeout(8):
        while await db(BossKill.objects.count)() == before:
            await asyncio.sleep(0.05)


async def test_a_victory_is_kept_and_the_boss_stays_away(cast, panel, enter, api_for, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        client = await enter(player)
        await beat(server, server.world.players[player.pk])
        [state] = await client.until(p.S_STATE, lambda s: any(e[0] == p.E_RESULT for e in s.get("e", ())))
        result = next(e[1] for e in state["e"] if e[0] == p.E_RESULT)
        assert (result["boss"], result["place"], result["rank"]) == ("Cinderheart", 1, "Champion")

        [kill] = await panel(gm, "get", "bosses")
        assert (kill["name"], kill["raid"], kill["map"]) == ("Cinderheart", "", "Rivermeet")
        [row] = kill["fighters"]
        assert (row["name"], row["share"], row["rank"]) == ("Aldric", 100.0, "Champion") and row["damage"] > 0
        assert await panel(gm, "get", "bosses?boss=hollow") == [] == await panel(gm, "get", f"bosses?character={gm.pk}")
        assert len(await panel(gm, "get", f"bosses?boss=cinder&character={player.pk}")) == 1
        assert await panel(gm, "get", f"bosses?before={kill['id']}") == []
        await panel(player, "get", "bosses", expect=403)

        def mine(who, character):
            return api_for(who.account).get(f"/api/characters/{character.pk}/bosses")

        [record] = (await db(mine)(player, player)).json()
        assert (record["name"], record["times"], record["best"]) == ("Cinderheart", 1, 100.0)
        assert (await db(mine)(gm, player)).status_code == 404

        await client.send(p.C_BOSSES)
        [board] = await client.until(p.S_BOSSES)
        away = next(row for row in board["bosses"] if row[0] == "Cinderheart")
        assert away[5] > 0 and board["kills"][0][0] == "Cinderheart"
    away = await db(lambda: [key for key, due in Timer.objects.values_list("key", "data") if due])()
    assert len(away) == 1 and away[0].endswith(":cinderheart")

    async with running_server(unused_tcp_port) as server:  # after a restart
        await up(server)
        assert not any(m.name == "Cinderheart" for m in server.world.monsters.values())
        assert server.world.kills[0]["name"] == "Cinderheart"
        async with asyncio.timeout(5):
            while not (gone := [b for b in (await panel(gm, "get", "status"))["bosses"] if b["name"] == "Cinderheart"]):
                await asyncio.sleep(0.1)
        assert "health" not in gone[0] and gone[0]["seconds"] > 1
        assert await panel(god, "post", "bosses", {"spot": gone[0]["spot"]}) == {"result": "Cinderheart"}
        async with asyncio.timeout(5):
            while not any(m.name == "Cinderheart" for m in server.world.monsters.values()):
                await asyncio.sleep(0.05)
        await panel(god, "post", "bosses", {"spot": gone[0]["spot"]}, expect=409)
    assert await db(AuditLog.objects.filter(action="game.spawn").count)() == 1


async def test_staff_start_and_stop_a_raid(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        raids = server.world.raids
        client, his = await enter(player), await enter(god)
        assert await panel(god, "post", "raids/goblin_march", {"action": "start"}) == {"result": "started"}
        await client.until(p.S_ANNOUNCE, lambda text: text.startswith("Goblins march"))
        async with asyncio.timeout(5):
            while "goblin_march" not in raids.running:
                await asyncio.sleep(0.05)
        await panel(god, "post", "raids/goblin_march", {"action": "start"}, expect=409)
        assert await panel(god, "post", "raids/goblin_march", {"action": "stop"}) == {"result": "ended"}
        assert "goblin_march" not in raids.running and not any(m.raid for m in server.world.monsters.values())
        await panel(god, "post", "raids/goblin_march", {"action": "stop"}, expect=409)
        assert "10 min" in (await panel(god, "post", "raids/siege", {"action": "start", "seconds": 600}))["result"]
        assert await panel(god, "post", "raids/siege", {"action": "stop"}) == {"result": "called off"}
        await panel(god, "post", "raids/nonsense", {"action": "start"}, expect=409)
        await panel(player, "post", "raids/siege", {"action": "start"}, expect=403)

        assert "started" in await say(his, "/raid goblin")
        assert "goblin_march" in raids.running
        assert "ended" in await say(his, "/raid stop goblin")
        await say(client, "/raid goblin")
        assert "goblin_march" not in raids.running
