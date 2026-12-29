"""How something looks: a sprite, recoloured and resized by a few numbers.

The client paints it (client/src/game/art.ts). The sprites are listed in
content/tileset.json; a look only ever names one of them.
"""

import functools
import json
import re

from django.conf import settings

COLOR = re.compile(r"#[0-9a-f]{6}")
MIN_SCALE, MAX_SCALE = 50, 250


class LookError(ValueError):
    pass


@functools.lru_cache(maxsize=4)
def _read(path, _changed):
    return json.loads(path.read_text("utf-8"))


def tileset() -> dict:
    path = settings.CONTENT_DIR / "tileset.json"
    return _read(path, path.stat().st_mtime_ns)


def color(value) -> str:
    if not isinstance(value, str) or not COLOR.fullmatch(value.lower()):
        raise LookError("Colours must look like #a1b2c3.")
    return value.lower()


def _number(value, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise LookError(f"{name} must be a whole number from {low} to {high}.")
    return value


def clean_outfit(value) -> dict:
    """What a player may wear: any outfit and four colours, nothing else."""
    if not isinstance(value, dict) or set(value) - {"sprite", "colors"}:
        raise LookError("That outfit is not valid.")
    sprite = tileset()["looks"].get(value["sprite"]) if isinstance(value.get("sprite"), str) else None
    if sprite is None or sprite["group"] != "outfit":
        raise LookError("Choose one of the outfits.")
    clean = {"sprite": value["sprite"]}
    if "mask" in sprite and value.get("colors"):
        clean["colors"] = _colors(value["colors"])
    return clean


def _colors(value) -> list[str]:
    if not isinstance(value, list) or len(value) != 4:
        raise LookError("An outfit has four colours.")
    return [color(entry) for entry in value]


def clean_look(value) -> dict:
    """What an editor may give a class or a monster. Leaves out anything that has no effect."""
    if not isinstance(value, dict) or set(value) - {"sprite", "colors", "tint", "strength", "scale", "aura"}:
        raise LookError("That look is not valid.")
    if not isinstance(value.get("sprite"), str) or value["sprite"] not in tileset()["looks"]:
        raise LookError("Choose a sprite.")
    clean = {"sprite": value["sprite"]}
    if value.get("colors") and "mask" in tileset()["looks"][value["sprite"]]:
        clean["colors"] = _colors(value["colors"])
    if value.get("tint"):
        clean["tint"] = color(value["tint"])
        clean["strength"] = _number(value.get("strength", 60), 0, 100, "Tint strength")
    if value.get("aura"):
        clean["aura"] = color(value["aura"])
    if value.get("scale", 100) != 100:
        clean["scale"] = _number(value["scale"], MIN_SCALE, MAX_SCALE, "Size")
    return clean
