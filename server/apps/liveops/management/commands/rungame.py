import asyncio
import logging
import signal
import sys

from django.conf import settings
from django.core.management.base import BaseCommand

from game.server import GameServer

START_AGAIN = 3  # the exit code after a planned restart; whatever runs the game should start it again


class Command(BaseCommand):
    help = "Run the authoritative game server."

    def handle(self, *args, **options):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        # Being told to stop, or having the window closed, saves everyone just like Ctrl+C.
        for name in ("SIGTERM", "SIGBREAK"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: signal.raise_signal(signal.SIGINT))
        server = GameServer(settings.GAME_HOST, settings.GAME_PORT)
        try:
            if asyncio.run(server.run()):
                sys.exit(START_AGAIN)
        except KeyboardInterrupt:
            pass  # run() has already saved everyone
