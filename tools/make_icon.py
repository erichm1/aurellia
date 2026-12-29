"""Draws the icon of the desktop client from the game's own sprites (Open Tibia Sprite Pack, see content/CREDITS.md).

    server\\.venv\\Scripts\\python tools\\make_icon.py
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "desktop" / "build"
SIDE, SIZE, COLUMNS = 256, 32, 16


def sprite(name: str, scale: int) -> Image.Image:
    frame = json.loads((ROOT / "content" / "tileset.json").read_text("utf-8"))["items"][name]["frame"]
    x, y = frame % COLUMNS * SIZE, frame // COLUMNS * SIZE
    with Image.open(ROOT / "content" / "sprites" / "items.png") as sheet:
        picture = sheet.convert("RGBA").crop((x, y, x + SIZE, y + SIZE))
    picture = picture.crop(picture.getbbox())
    return picture.resize((picture.width * scale, picture.height * scale), Image.NEAREST)


def icon(times: int) -> Image.Image:
    """The picture with 256 pixels to a side, or so many times that."""
    side = SIDE * times
    picture = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(picture)
    draw.rounded_rectangle((4 * times, 4 * times, side - 4 * times - 1, side - 4 * times - 1), 44 * times, fill="#1d2a23", outline="#d9a441", width=10 * times)
    shield = sprite("lion_shield", 7 * times)
    picture.alpha_composite(shield, ((side - shield.width) // 2, (side - shield.height) // 2))
    return picture


BUILD.mkdir(parents=True, exist_ok=True)
icon(2).save(BUILD / "icon.png")  # a Mac wants at least 512 pixels
icon(1).save(BUILD / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
