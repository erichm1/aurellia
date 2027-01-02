"""Draws client/src/ui/menu.png, the icons of the menu: pictures of items where one fits, the others drawn here.

    server\\.venv\\Scripts\\python tools\\make_menu.py

The order is that of MENU_ICONS in client/src/ui/Sidebar.tsx.
"""

import math
from pathlib import Path

from make_icon import sprite
from PIL import Image, ImageDraw

SHEET = Path(__file__).resolve().parents[1] / "client" / "src" / "ui" / "menu.png"
T = 32
OUTLINE = (16, 13, 11, 255)
GOLD, GOLD_LIGHT, GOLD_DARK = (222, 168, 48), (255, 226, 120), (150, 98, 24)
STEEL, STEEL_LIGHT, STEEL_DARK = (142, 150, 162), (214, 220, 228), (84, 90, 102)
PAPER, PAPER_LIGHT, PAPER_DARK, INK = (222, 196, 142), (244, 226, 180), (164, 130, 80), (92, 62, 36)
WOOD, WOOD_LIGHT, WOOD_DARK = (134, 86, 44), (176, 120, 66), (88, 54, 28)
RED, RED_LIGHT, RED_DARK = (200, 50, 40), (244, 112, 88), (128, 26, 26)
GREEN, GREEN_LIGHT, GREEN_DARK = (74, 156, 58), (138, 210, 92), (38, 96, 40)
BLUE, BLUE_LIGHT, BLUE_DARK = (58, 118, 204), (128, 186, 246), (30, 66, 132)
BONE, BONE_DARK = (232, 224, 200), (170, 156, 126)


def item(name: str) -> Image.Image:
    """The picture of an item, in the middle."""
    picture, icon = sprite(name, 1), Image.new("RGBA", (T, T))
    icon.alpha_composite(picture, ((T - picture.width) // 2, (T - picture.height) // 2))
    return icon


def outlined(icon: Image.Image) -> Image.Image:
    """With a dark line around it, like the items."""
    alpha, around = icon.getchannel("A"), Image.new("RGBA", (T, T))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        around.paste(OUTLINE, (dx, dy), alpha)
    around.alpha_composite(icon)
    return around


def battle(d, icon):
    sword = sprite("sword", 1)
    at = (T - sword.width) // 2, (T - sword.height) // 2
    icon.alpha_composite(sword.transpose(Image.FLIP_LEFT_RIGHT), at)
    icon.alpha_composite(sword, at)


def skills(d, icon):
    for i, (width, color, light) in enumerate(((20, RED, RED_LIGHT), (13, GREEN, GREEN_LIGHT), (17, BLUE, BLUE_LIGHT))):
        y = 5 + i * 8
        d.rectangle((3, y, 28, y + 5), fill=STEEL_DARK)
        d.rectangle((4, y + 1, 27, y + 4), fill=(34, 32, 32))
        d.rectangle((4, y + 1, 4 + width, y + 4), fill=color)
        d.line((4, y + 1, 4 + width, y + 1), fill=light)


def character(d, icon):
    skin, skin_dark, hair, hair_light = (232, 180, 130), (190, 134, 90), (104, 62, 30), (146, 94, 48)
    d.ellipse((4, 20, 27, 40), fill=BLUE)
    d.chord((4, 20, 27, 40), 180, 250, fill=BLUE_LIGHT)
    d.rectangle((13, 17, 18, 22), fill=skin_dark)
    d.polygon([(12, 21), (19, 21), (16, 26)], fill=skin)
    d.ellipse((9, 3, 22, 19), fill=hair)
    d.ellipse((11, 7, 20, 19), fill=skin)
    d.chord((9, 2, 22, 14), 180, 360, fill=hair)
    d.line((12, 4, 17, 3), fill=hair_light)
    for x in (13, 18):
        d.point([(x, 12), (x, 13)], fill=INK)
    d.line((14, 16, 17, 16), fill=skin_dark)


def tree(d, icon):
    d.polygon([(14, 18), (18, 18), (18, 26), (21, 29), (11, 29), (14, 26)], fill=WOOD)
    d.line((14, 19, 14, 27), fill=WOOD_LIGHT)
    for x, y, r in ((9, 14, 6), (22, 14, 6), (16, 8, 6), (16, 15, 6)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=GREEN_DARK)
    for x, y, r in ((9, 13, 5), (22, 13, 5), (16, 7, 5), (16, 14, 5)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=GREEN)
    for x, y in ((6, 10), (13, 4), (19, 10), (12, 11)):
        d.line((x, y, x + 3, y), fill=GREEN_LIGHT)
        d.point((x + 1, y + 1), fill=GREEN_LIGHT)
    for x, y in ((9, 15), (16, 9), (23, 14), (17, 17)):  # what you have learned
        d.rectangle((x, y, x + 1, y + 1), fill=GOLD_LIGHT)


def wheel(d, icon):
    d.ellipse((2, 2, 29, 29), fill=GOLD)
    for i, color in enumerate((RED, GOLD_LIGHT, GREEN, BLUE_LIGHT, BLUE, (146, 76, 190))):
        d.pieslice((4, 4, 27, 27), i * 60 - 90, i * 60 - 30, fill=color)
    for i in range(6):
        a = math.radians(i * 60 - 90)
        d.line((15.5, 15.5, 15.5 + 11 * math.cos(a), 15.5 + 11 * math.sin(a)), fill=GOLD_DARK)
    d.ellipse((12, 12, 19, 19), fill=GOLD_DARK)
    d.ellipse((13, 13, 18, 18), fill=GOLD_LIGHT)


def quests(d, icon):
    d.rectangle((7, 5, 24, 26), fill=PAPER)
    d.line((8, 6, 8, 25), fill=PAPER_LIGHT)
    for y in (3, 25):
        d.rounded_rectangle((4, y, 27, y + 4), 2, fill=PAPER_DARK)
        d.line((6, y + 1, 25, y + 1), fill=PAPER_LIGHT)
    d.polygon([(14, 9), (18, 9), (17, 17), (15, 17)], fill=RED)
    d.rectangle((15, 19, 17, 21), fill=RED)


def skull(d, x, y):
    d.ellipse((x, y, x + 17, y + 14), fill=BONE)
    d.rectangle((x + 4, y + 11, x + 13, y + 18), fill=BONE)
    d.chord((x, y, x + 17, y + 14), 20, 100, fill=BONE_DARK)
    for dx in (3, 10):
        d.ellipse((x + dx, y + 5, x + dx + 4, y + 10), fill=(40, 20, 20))
        d.point((x + dx + 2, y + 7), fill=RED_LIGHT)
    d.polygon([(x + 8, y + 13), (x + 9, y + 11), (x + 10, y + 13)], fill=(40, 20, 20))
    for dx in (6, 8, 11):
        d.line((x + dx, y + 16, x + dx, y + 18), fill=BONE_DARK)


def bosses(d, icon):
    skull(d, 7, 11)
    d.polygon([(7, 12), (6, 3), (11, 8), (16, 1), (21, 8), (26, 3), (25, 12)], fill=GOLD)
    d.line((7, 12, 25, 12), fill=GOLD_DARK)
    d.line((8, 10, 24, 10), fill=GOLD_LIGHT)
    for x in (10, 16, 22):
        d.point((x, 11), fill=RED)


def tracker(d, icon):
    d.ellipse((4, 4, 27, 27), outline=RED, width=3)
    d.arc((4, 4, 27, 27), 180, 280, fill=RED_LIGHT, width=1)
    for box in ((15, 1, 16, 10), (15, 21, 16, 30), (1, 15, 10, 16), (21, 15, 30, 16)):
        d.rectangle(box, fill=STEEL_LIGHT)
    d.rectangle((14, 14, 17, 17), fill=RED_LIGHT)


def analyser(d, icon):
    d.rectangle((3, 4, 28, 27), fill=STEEL_DARK)
    d.rectangle((5, 6, 26, 25), fill=(26, 34, 40))
    for y in (11, 16, 21):
        d.line((5, y, 26, y), fill=(48, 60, 68))
    for i, h in enumerate((5, 8, 6, 11)):
        d.rectangle((7 + i * 5, 25 - h, 9 + i * 5, 25), fill=GREEN_DARK if i % 2 else GREEN)
    d.line((6, 18, 11, 14, 16, 16, 25, 8), fill=GOLD_LIGHT, width=2)


def pets(d, icon):
    fur, light = (178, 116, 62), (222, 164, 102)
    d.ellipse((8, 14, 23, 28), fill=fur)
    d.ellipse((11, 16, 18, 21), fill=light)
    for x, y in ((2, 11), (8, 4), (17, 4), (23, 11)):
        d.ellipse((x, y, x + 6, y + 8), fill=fur)
        d.rectangle((x + 2, y + 2, x + 3, y + 3), fill=light)


def achievements(d, icon):
    for x in (3, 20):
        d.ellipse((x, 5, x + 8, 15), outline=GOLD_DARK, width=2)
    d.pieslice((7, -8, 24, 20), 0, 180, fill=GOLD)
    d.rectangle((7, 3, 24, 7), fill=GOLD)
    d.rectangle((9, 5, 10, 13), fill=GOLD_LIGHT)
    d.line((7, 3, 24, 3), fill=GOLD_LIGHT)
    d.rectangle((21, 5, 22, 12), fill=GOLD_DARK)
    d.rectangle((14, 19, 17, 24), fill=GOLD_DARK)
    d.rectangle((9, 24, 22, 28), fill=WOOD)
    d.line((9, 24, 22, 24), fill=WOOD_LIGHT)
    d.polygon([(16, 6), (17, 9), (20, 9), (18, 11), (19, 14), (16, 12), (13, 14), (14, 11), (12, 9), (15, 9)], fill=(255, 246, 200))


def calendar(d, icon):
    d.rectangle((4, 6, 27, 28), fill=PAPER_LIGHT)
    d.rectangle((4, 6, 27, 12), fill=RED)
    d.line((4, 6, 27, 6), fill=RED_LIGHT)
    d.line((4, 28, 27, 28), fill=PAPER_DARK)
    for x in (9, 21):
        d.rectangle((x, 3, x + 1, 9), fill=STEEL_LIGHT)
        d.line((x + 1, 4, x + 1, 9), fill=STEEL_DARK)
    for row, y in enumerate((15, 19, 23)):
        for column, x in enumerate((7, 12, 17, 22)):
            d.rectangle((x, y, x + 2, y + 2), fill=GOLD if (row, column) == (1, 2) else PAPER_DARK)
    d.rectangle((16, 18, 20, 22), outline=RED_DARK)


def bots(d, icon):
    d.line((15, 3, 15, 8), fill=STEEL, width=2)
    d.ellipse((13, 1, 18, 5), fill=RED_LIGHT)
    for x in (2, 26):
        d.rectangle((x, 14, x + 3, 20), fill=STEEL_DARK)
    d.rounded_rectangle((5, 8, 26, 27), 3, fill=STEEL)
    d.line((8, 8, 23, 8), fill=STEEL_LIGHT)
    d.line((5, 11, 5, 24), fill=STEEL_LIGHT)
    d.rectangle((8, 12, 23, 19), fill=(26, 34, 40))
    for x in (10, 18):
        d.rectangle((x, 14, x + 3, 17), fill=(96, 226, 246))
        d.point((x, 14), fill=(230, 255, 255))
    d.rectangle((10, 22, 21, 24), fill=STEEL_DARK)
    for x in (12, 15, 18):
        d.line((x, 22, x, 24), fill=STEEL_LIGHT)


def cam(d, icon):
    d.polygon([(21, 14), (29, 9), (29, 24), (21, 19)], fill=STEEL_DARK)
    d.line((29, 9, 29, 24), fill=STEEL)
    d.rounded_rectangle((2, 9, 21, 24), 2, fill=STEEL)
    d.line((4, 9, 19, 9), fill=STEEL_LIGHT)
    d.ellipse((5, 11, 15, 21), fill=(26, 34, 40))
    d.ellipse((8, 14, 12, 18), fill=BLUE)
    d.point((9, 15), fill=(230, 255, 255))
    d.rectangle((17, 11, 19, 13), fill=RED_LIGHT)
    d.rectangle((6, 5, 14, 8), fill=STEEL_DARK)


def hotkeys(d, icon):
    for x, y in ((2, 3), (17, 3), (9, 17)):
        d.rounded_rectangle((x, y, x + 12, y + 12), 2, fill=STEEL_DARK)
        d.rounded_rectangle((x + 1, y, x + 11, y + 9), 2, fill=STEEL_LIGHT)
    d.line((8, 5, 8, 10), fill=INK, width=2)  # 1
    d.point((6, 6), fill=INK)
    d.line((21, 5, 24, 5, 24, 7, 21, 8, 21, 10, 25, 10), fill=INK)  # 2
    d.polygon([(12, 22), (15, 19), (18, 22)], fill=RED)
    d.line((15, 22, 15, 24), fill=RED, width=2)


def options(d, icon):
    for i in range(8):
        a = math.radians(i * 45)
        x, y = 15.5 + 11.5 * math.cos(a), 15.5 + 11.5 * math.sin(a)
        d.ellipse((x - 2.6, y - 2.6, x + 2.6, y + 2.6), fill=STEEL)
    d.ellipse((5, 5, 26, 26), fill=STEEL)
    d.arc((5, 5, 26, 26), 180, 290, fill=STEEL_LIGHT, width=2)
    d.arc((5, 5, 26, 26), 10, 100, fill=STEEL_DARK, width=2)
    d.ellipse((10, 10, 21, 21), fill=STEEL_DARK)
    d.ellipse((11, 11, 20, 20), fill=OUTLINE)
    d.ellipse((12, 12, 19, 19), fill=(0, 0, 0, 0))


def map_(d, icon):
    for i, color in enumerate((PAPER, PAPER_DARK, PAPER)):
        x, drop = 3 + i * 9, (0, 3)[i % 2]
        d.polygon([(x, 5 + drop), (x + 8, 8 - drop), (x + 8, 28 - drop), (x, 25 + drop)], fill=color)
    d.polygon([(4, 18), (10, 16), (11, 26), (4, 24)], fill=GREEN)
    d.line((14, 8, 16, 13, 13, 18, 17, 24), fill=BLUE, width=2)
    for x in range(5, 11, 3):
        d.point([(x, 12), (x + 1, 12)], fill=INK)
    d.line((21, 10, 27, 16), fill=RED, width=2)
    d.line((27, 10, 21, 16), fill=RED, width=2)


def helper(d, icon):
    """A heart with a sword across it: it heals and attacks."""
    d.ellipse((3, 5, 16, 18), fill=RED)
    d.ellipse((15, 5, 28, 18), fill=RED)
    d.polygon([(4, 15), (27, 15), (16, 28), (15, 28)], fill=RED)
    d.arc((4, 6, 15, 17), 170, 290, fill=RED_LIGHT, width=2)
    d.line((8, 21, 15, 28), fill=RED_DARK)
    d.rectangle((8, 11, 11, 20), fill="white")
    d.rectangle((5, 14, 14, 17), fill="white")
    d.line((17, 24, 28, 6), fill=OUTLINE, width=6)
    d.line((18, 23, 28, 6), fill=STEEL, width=3)
    d.line((18, 21, 27, 6), fill=STEEL_LIGHT)
    d.line((14, 19, 23, 25), fill=GOLD, width=2)
    d.line((17, 25, 15, 29), fill=WOOD_LIGHT, width=3)


def tour(d, icon):
    d.ellipse((3, 3, 28, 28), fill=BLUE)
    d.arc((3, 3, 28, 28), 170, 300, fill=BLUE_LIGHT, width=2)
    d.arc((3, 3, 28, 28), 0, 110, fill=BLUE_DARK, width=2)
    d.arc((10, 7, 21, 17), 180, 80, fill="white", width=3)
    d.rectangle((14, 16, 16, 19), fill="white")
    d.rectangle((14, 22, 16, 24), fill="white")


def leave(d, icon):
    d.rectangle((3, 2, 20, 29), fill=WOOD_DARK)
    d.rectangle((6, 5, 17, 29), fill=(24, 20, 18))
    d.polygon([(6, 5), (13, 8), (13, 31), (6, 29)], fill=WOOD)
    d.line((7, 7, 7, 28), fill=WOOD_LIGHT)
    d.rectangle((10, 18, 11, 19), fill=GOLD_LIGHT)
    d.polygon([(15, 14), (22, 14), (22, 9), (30, 16), (22, 23), (22, 18), (15, 18)], fill=GREEN)
    d.line((16, 14, 22, 14), fill=GREEN_LIGHT)
    d.line((23, 11, 28, 15), fill=GREEN_LIGHT)


ICONS = [
    "plate_armor", "backpack", battle, skills, character, "star_wand", tree, wheel, quests, bosses, "open_book", tracker, analyser,
    "lion_shield", pets, achievements, calendar, "coins", bots, helper, cam, hotkeys, options, "crown", map_, tour, leave,
]  # fmt: skip


def main() -> None:
    sheet = Image.new("RGBA", (T * len(ICONS), T))
    for i, what in enumerate(ICONS):
        if isinstance(what, str):
            icon = item(what)
        else:
            icon = Image.new("RGBA", (T, T))
            what(ImageDraw.Draw(icon), icon)
            icon = outlined(icon)
        sheet.paste(icon, (i * T, 0))
    sheet.save(SHEET, optimize=True)


if __name__ == "__main__":
    main()
