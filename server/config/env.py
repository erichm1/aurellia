"""The settings of this computer. Whatever is secret or differs from one computer to another is in the
file .env of the project, which is never published. .env.example explains all of it.

What is already set in the environment comes first.
"""

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / ".env.example"


def file() -> Path | None:
    """ENV_FILE names another one, or none at all if it is empty, as for the tests."""
    name = os.environ.get("ENV_FILE")
    return None if name == "" else ROOT / (name or ".env")


def load() -> None:
    """Lines of NAME=VALUE. What has no value counts as not there."""
    path = file()
    if path is None or not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if (value := value.strip().strip("\"'")) and not line.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value)


def create() -> bool:
    """Makes the file for playing on this computer, with a secret of its own, if there is none yet."""
    path = file()
    if path is None or path.exists():
        return False
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    path.touch(0o600)
    path.write_text("\n".join(f"{line}{secrets.token_urlsafe(60)}" if line == "DJANGO_SECRET_KEY=" else line for line in lines) + "\n", encoding="utf-8")
    return True


def text(name: str, usual: str = "") -> str:
    return os.environ.get(name, "").strip() or usual


def needed(name: str) -> str:
    if value := text(name):
        return value
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(f"{name} is not set. Copy .env.example to .env in the folder of the project and fill it in.")


def number(name: str, usual: int) -> int:
    return int(text(name, str(usual)))


def switch(name: str, usual: bool) -> bool:
    return text(name, str(int(usual))) == "1"


def place(name: str, usual: Path) -> Path:
    """A folder or a file. Without a drive or a slash in front it is inside the project."""
    return ROOT / text(name, str(usual))


def public() -> bool:
    """Whether this computer is a public server and not one to play and build on."""
    if (mode := text("GAME_MODE", "local").lower()) not in ("local", "public"):
        raise SystemExit(f"GAME_MODE in .env is {mode}. It has to be local or public.")
    return mode == "public"
