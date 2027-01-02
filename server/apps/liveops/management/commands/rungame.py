import asyncio
import ctypes
import logging
import signal
import sys

from django.conf import settings
from django.core.management.base import BaseCommand

from game.server import GameServer

ABOVE_NORMAL = 0x8000  # what Windows calls this priority
START_AGAIN = 3  # the exit code after a planned restart; whatever runs the game should start it again


def go_first() -> None:
    """A game client, a browser and everything else on the same computer must not make the world stand still.
    The server needs little time, but it needs it at once. On other systems, whatever starts it decides that."""
    if sys.platform != "win32":
        return
    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    windows.GetCurrentProcess.restype = ctypes.c_void_p
    windows.SetPriorityClass.argtypes = ctypes.c_void_p, ctypes.c_ulong
    if not windows.SetPriorityClass(windows.GetCurrentProcess(), ABOVE_NORMAL):
        logging.getLogger("game").warning("could not raise the priority: error %d", ctypes.get_last_error())


class Command(BaseCommand):
    help = "Run the authoritative game server."

    def handle(self, *args, **options):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        # Being told to stop, or having the window closed, saves everyone just like Ctrl+C.
        for name in ("SIGTERM", "SIGBREAK"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: signal.raise_signal(signal.SIGINT))
        go_first()
        server = GameServer(settings.GAME_HOST, settings.GAME_PORT)
        try:
            if asyncio.run(server.run()):
                sys.exit(START_AGAIN)
        except KeyboardInterrupt:
            pass  # run() has already saved everyone
