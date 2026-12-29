"""Draws the icon of the Windows client from the game's own sprites (Open Tibia Sprite Pack, see content/CREDITS.md).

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


icon = Image.new("RGBA", (SIDE, SIDE))
draw = ImageDraw.Draw(icon)
draw.rounded_rectangle((4, 4, SIDE - 5, SIDE - 5), 44, fill="#1d2a23", outline="#d9a441", width=10)
for name, scale in (("lion_shield", 7),):
    picture = sprite(name, scale)
    icon.alpha_composite(picture, ((SIDE - picture.width) // 2, (SIDE - picture.height) // 2))
BUILD.mkdir(parents=True, exist_ok=True)
icon.save(BUILD / "icon.png")
icon.save(BUILD / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
