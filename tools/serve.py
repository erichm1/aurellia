"""Runs the game for the public: the API and the game server, started again whenever they stop. Ctrl+C saves everyone and stops both.

    server\\.venv\\Scripts\\python tools\\serve.py

Needs GAME_MODE=public and the rest in .env, a built client (`npm run build`) and a web server
in front, see deploy/Caddyfile. What the programs say also goes to server/data/logs.
"""

import logging
import signal
import socket
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "server"
sys.path.insert(0, str(SERVER))
from config import env  # noqa: E402

LOGS = SERVER / "data" / "logs"
MANAGE = [sys.executable, "-u", "manage.py"]
START_AGAIN = 3  # the game's exit code after a restart that staff asked for or planned
LONGEST_WAIT = 60  # seconds between two attempts to start something that keeps failing
STEADY = 60  # what has run for this long was fine
SAVING = 60  # seconds the game may take to save everyone

log = logging.getLogger("serve")


class Program:
    """Something that should always be running."""

    def __init__(self, name: str, command: str):
        self.name, self.command = name, command
        self.wait = 1
        self.start_at = 0.0
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        # Elsewhere than on Windows, Ctrl+C reaches only this program, which then passes it on once. A second
        # signal would interrupt the game while it is saving.
        apart = {} if sys.platform == "win32" else {"start_new_session": True}
        self.started = time.monotonic()
        self.process = subprocess.Popen(
            [*MANAGE, self.command], cwd=SERVER, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", **apart,
        )  # fmt: skip
        threading.Thread(target=self.relay, args=(self.process,), daemon=True).start()

    def relay(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            log.info("%-4s | %s", self.name, line.rstrip())

    def look_after(self) -> None:
        now = time.monotonic()
        if self.process is None:
            if now >= self.start_at:
                self.start()
            return
        code = self.process.poll()
        if code is None:
            return
        self.process = None
        if code == START_AGAIN:
            log.info("The %s starts again.", self.name)
            self.start_at, self.wait = now, 1
            return
        if now - self.started > STEADY:
            self.wait = 1
        log.error("The %s stopped with code %s. Next try in %s s.", self.name, code, self.wait)
        self.start_at, self.wait = now + self.wait, min(self.wait * 2, LONGEST_WAIT)

    def stop(self, patience: float) -> None:
        if self.process is None:
            return
        try:
            self.process.wait(patience)
        except subprocess.TimeoutExpired:
            log.error("The %s did not stop in time and was ended.", self.name)
            self.process.kill()
            self.process.wait()


def in_use(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def problem() -> str | None:
    """Why it cannot start."""
    if not env.public():
        return "Copy .env.example to .env, set GAME_MODE=public and fill in the rest first."
    if not (ROOT / "client" / "dist" / "index.html").exists():
        return "Build the client first: run `npm run build` in the client folder."
    return None


def main() -> int:
    env.load()
    if reason := problem():
        print(reason)
        return 1
    LOGS.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(sys.stdout), RotatingFileHandler(LOGS / "server.log", maxBytes=10 * 2**20, backupCount=5, encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=handlers)
    sys.stdout.reconfigure(errors="replace")

    for command in (["check", "--deploy", "--fail-level", "WARNING"], ["prepare"]):
        done = subprocess.run([*MANAGE, *command], cwd=SERVER, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        lines = done.stdout.splitlines()
        if done.returncode and lines and "ImproperlyConfigured: " in lines[-1]:
            lines = [lines[-1].partition(": ")[2]]  # that says it all
        for line in lines:
            log.info("%s", line)
        if done.returncode:
            log.error("Not started, because of the problem above.")
            return 1
    ports = {"API": env.number("API_PORT", 8100), "game": env.number("GAME_PORT", 8101)}
    if busy := [f"{port} ({name})" for name, port in ports.items() if in_use(port)]:
        log.error("Port %s is already in use. Is the game already running?", " and ".join(busy))
        return 1

    programs = [Program("API", "runapi"), Program("game", "rungame")]
    stopping = threading.Event()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stopping.set())
    while not stopping.wait(0.3):
        for program in programs:
            program.look_after()

    log.info("Stopping. Saving characters...")
    api, game = programs
    if sys.platform != "win32":  # there the console has told them already
        for program in programs:
            if program.process:
                program.process.terminate()
    game.stop(SAVING)
    api.stop(5)
    log.info("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
