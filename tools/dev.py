"""Starts everything for local play: API, game server and client. Ctrl+C stops it all.

    server\\.venv\\Scripts\\python tools\\dev.py
"""

import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER, CLIENT = ROOT / "server", ROOT / "client"
sys.path.insert(0, str(SERVER))
from config import env  # noqa: E402

MANAGE = [sys.executable, "-u", "manage.py"]
START_AGAIN = 3  # what the game's exit code is after a restart planned in the staff panel


def relay(name: str, process: subprocess.Popen) -> None:
    for line in process.stdout:
        print(f"{name:<6} | {line}", end="", flush=True)


def in_use(port: int) -> bool:
    # Windows lets Django share a port that another program already uses, and
    # requests then reach either one. So check before starting anything.
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family) as probe:
            probe.settimeout(0.5)
            if probe.connect_ex((host, port)) == 0:
                return True
    return False


def stop(process: subprocess.Popen) -> None:
    """Stops a process and its children; on Windows terminate() would leave the children running."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()


def start(name: str, command: list[str], folder: Path) -> subprocess.Popen:
    process = subprocess.Popen(
        command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"
    )
    threading.Thread(target=relay, args=(name, process), daemon=True).start()
    return process


def main() -> int:
    if env.create():
        print("Made the file .env with a secret key for this computer.")
    env.load()
    if env.public():
        print("GAME_MODE=public in .env makes this computer a public server. Use tools/serve.py instead.")
        return 1
    ports = {"api": env.number("API_PORT", 8100), "game": env.number("GAME_PORT", 8101), "client": env.number("CLIENT_PORT", 5173)}
    busy = [str(port) for port in ports.values() if in_use(port)]
    if busy:
        print(f"Port {', '.join(busy)} is already in use. Is the game already running?")
        return 1
    node = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
    if not Path(node).exists() or not (CLIENT / "node_modules").exists():
        print("Install Node.js, then run `npm install` in the client folder.")
        return 1
    if subprocess.run([*MANAGE, "prepare"], cwd=SERVER).returncode:
        return 1  # it has said why

    commands = {
        "api": ([*MANAGE, "runserver", "--noreload", f"127.0.0.1:{ports['api']}"], SERVER),
        "game": ([*MANAGE, "rungame"], SERVER),
        "client": ([node, "node_modules/vite/bin/vite.js"], CLIENT),
    }
    running = {name: start(name, *command) for name, command in commands.items()}

    code = 0
    try:
        while all(p.poll() is None for p in running.values()):
            time.sleep(0.3)
            if running["game"].poll() == START_AGAIN:
                print("Starting the game again.")
                running["game"] = start("game", *commands["game"])
        stopped = next(name for name, p in running.items() if p.poll() is not None)
        print(f"{stopped} stopped, shutting down.")
        code = 1
    except KeyboardInterrupt:
        print("Stopping. Saving characters...")  # the console sends Ctrl+C to the children too
    for name in ("client", "api"):
        stop(running[name])
    try:
        running["game"].wait(10 if code == 0 else 0.1)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        stop(running["game"])
    return code


if __name__ == "__main__":
    sys.exit(main())
