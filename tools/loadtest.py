"""Fills a throwaway world with bots that walk, fight and loot, and reports how the game loop copes.

    server\\.venv\\Scripts\\python tools\\loadtest.py 100 200 400

Uses its own database and port, never your real one. Bots run on this machine
too, so the numbers are lower than a dedicated server would give.
"""

import asyncio
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import msgpack
from websockets.asyncio.client import connect

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
from game.protocol import C_GATHER, PROTOCOL_VERSION, S_WELCOME  # noqa: E402

PORT = 8911
SETTLE, MEASURE = 11, 10.5  # the first 10 s report covers everyone joining at once, so skip it


async def bot(ticket: str, stop: asyncio.Event, latencies: list[float], joined: list[float]) -> None:
    clock = asyncio.get_running_loop().time
    asked = clock()
    async with connect(f"ws://127.0.0.1:{PORT}", compression=None, open_timeout=30) as socket:
        await socket.send(msgpack.packb([1, PROTOCOL_VERSION, ticket]))
        sent = {}

        async def read():
            async for raw in socket:
                message = msgpack.unpackb(raw)
                if message[0] == S_WELCOME:
                    joined.append(clock() - asked)
                if message[0] == 102 and random.random() < 0.3:
                    if monster := next((e for e in message[1].get("s", []) if e["monster"]), None):
                        await socket.send(msgpack.packb([5, monster["id"]]))  # fight it
                if message[0] == 102 and "a" in message[1] and message[1]["a"][0] in sent:
                    latencies.append(clock() - sent.pop(message[1]["a"][0]))

        reader = asyncio.create_task(read())
        direction, seq = random.randrange(8), 0
        await asyncio.sleep(random.random())
        while not stop.is_set():
            if random.random() < 0.15:
                direction = random.randrange(8)
            seq += 1
            sent[seq] = clock()
            await socket.send(msgpack.packb([2, seq, direction]))
            if seq % 7 == 0:
                await socket.send(msgpack.packb([C_GATHER]))  # pick up whatever is near
            await asyncio.sleep(0.29)
        reader.cancel()


def prepare(count: int) -> list[str]:
    """Creates accounts, characters and login tickets straight in the throwaway database."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.accounts.models import Account
    from apps.accounts.tokens import new_token
    from apps.characters.models import Character, Vocation
    from apps.items.models import Item
    from apps.liveops.models import WsTicket
    from apps.world.models import Town
    from django.conf import settings
    from game.tilemap import TileMap

    WsTicket.objects.all().delete()
    Item.objects.all().delete()
    Character.objects.all().delete()
    Account.objects.all().delete()
    town = Town.objects.get()
    tiles = TileMap.load(settings.CONTENT_DIR / town.map.file_path)
    vocations = list(Vocation.objects.filter(tier=1).order_by("id"))
    spots = [(x, y) for x in range(tiles.width) for y in range(tiles.height) if tiles.walkable(x, y)]
    accounts = Account.objects.bulk_create(
        Account(username=f"bot{i}", email=f"bot{i}@example.com", password="!") for i in range(count)
    )
    tickets, rows = [], []
    for i, account in enumerate(accounts):
        x, y = random.choice(spots)
        character = Character.objects.create(
            account=account, name=f"Bot {i}", vocation=vocations[i % 4], hp=1, mp=1, town=town, map=town.map, x=x, y=y, z=0
        )
        raw, digest = new_token()
        tickets.append(raw)
        rows.append(WsTicket(token_hash=digest, account=account, character=character, expires_at=timezone.now() + timedelta(minutes=5)))
    WsTicket.objects.bulk_create(rows)
    return tickets


async def drive(tickets: list[str]) -> list[float]:
    stop, latencies, joined = asyncio.Event(), [], []
    bots = [asyncio.create_task(bot(t, stop, latencies, joined)) for t in tickets]
    await asyncio.sleep(SETTLE)
    if joined:
        print(f"  {len(joined)} of {len(tickets)} logged in at once, the last after {max(joined):.1f} s; worst answer meanwhile {max(latencies, default=0) * 1000:.0f} ms")
    latencies.clear()
    await asyncio.sleep(MEASURE)
    result = sorted(latencies)
    failed = [b.exception() for b in bots if b.done() and b.exception()]
    if failed:
        print(f"  {len(failed)} bots disconnected, first: {failed[0]!r}")
    stop.set()
    await asyncio.gather(*bots, return_exceptions=True)
    return result


def main() -> None:
    counts = [int(a) for a in sys.argv[1:]] or [100, 200]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ |= {"GAME_DB_PATH": str(Path(folder) / "load.sqlite3"), "GAME_PORT": str(PORT), "CPU_PLAYERS": "0"}
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.dev"
        os.chdir(SERVER)
        import django

        django.setup()
        from django.core.management import call_command
        from django.db import connections

        call_command("migrate", verbosity=0)
        call_command("sync_content", verbosity=0)
        for count in counts:
            tickets = prepare(count)
            log_path = Path(folder) / f"{count}.log"
            with log_path.open("w") as log:
                server = subprocess.Popen([sys.executable, "-u", "manage.py", "rungame"], stdout=log, stderr=log)
                try:
                    while "listening" not in log_path.read_text():
                        if server.poll() is not None:
                            sys.exit(log_path.read_text())
                        time.sleep(0.1)
                    latencies = asyncio.run(drive(tickets))
                finally:
                    server.terminate()
                    server.wait()
            text = log_path.read_text()
            stats = re.findall(r"stats (players=\d+ .*)", text)
            print(f"{count} bots: {stats[-1] if stats else 'no stats'}")
            if latencies:
                p = lambda q: latencies[int(len(latencies) * q)] * 1000
                print(f"  move answered in p50={p(0.5):.0f} ms, p95={p(0.95):.0f} ms")
            for line in re.findall(r".*(?:ERROR|WARNING).*", text)[:3]:
                print("  ", line)
        connections.close_all()


if __name__ == "__main__":
    main()
