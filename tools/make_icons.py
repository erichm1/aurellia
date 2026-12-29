"""Draws content/sprites/icons.png, the spell icons."""

import math
from pathlib import Path

from PIL import Image, ImageDraw

CONTENT = Path(__file__).resolve().parents[1] / "content"
T = 32


def shade(color, amount):
    return tuple(max(0, min(255, c + amount)) for c in color)


def icon(index):
    fire, ice, nature, holy, steel = (232, 112, 44), (126, 200, 236), (120, 190, 82), (246, 214, 110), (206, 212, 220)
    back = (steel, holy, holy, steel, steel, steel, fire, ice, fire, nature, nature, nature, steel, steel, steel, holy, ice, fire, nature, holy)[index]
    image = Image.new("RGBA", (T, T), (*shade(back, -150), 255))
    d = ImageDraw.Draw(image)
    d.ellipse((3, 3, 28, 28), fill=shade(back, -110))
    if index == 0:  # sword
        d.line((8, 24, 24, 8), fill=back, width=4)
        d.line((8, 17, 15, 24), fill=(170, 120, 60), width=3)
    elif index == 1:  # cross
        d.rectangle((13, 7, 18, 24), fill=back)
        d.rectangle((7, 13, 24, 18), fill=back)
    elif index == 2:  # speed
        for x in (6, 13, 20):
            d.line((x, 8, x + 6, 16, x, 24), fill=back, width=3)
    elif index == 3:  # whirl
        for r, a in ((11, 20), (7, 200), (3, 60)):
            d.arc((16 - r, 16 - r, 16 + r, 16 + r), a, a + 250, fill=back, width=3)
    elif index in (4, 5):  # arrows
        for dx in (0,) if index == 4 else (-7, 0, 7):
            if index == 4:
                d.line((7, 25, 24, 8), fill=back, width=2)
                d.polygon([(26, 6), (18, 9), (23, 14)], fill=back)
                d.line((7, 25, 7, 20), fill=(210, 90, 70), width=2)
                d.line((7, 25, 12, 25), fill=(210, 90, 70), width=2)
            else:
                d.line((16 + dx, 6 + abs(dx) // 2, 16 + dx, 22 + abs(dx) // 2), fill=back, width=2)
                d.polygon([(13 + dx, 20 + abs(dx) // 2), (19 + dx, 20 + abs(dx) // 2), (16 + dx, 26 + abs(dx) // 2)], fill=back)
    elif index == 6:  # flame
        d.polygon([(9, 21), (11, 13), (14, 16), (17, 5), (20, 13), (23, 11), (24, 21), (16, 27)], fill=back)
        d.polygon([(13, 22), (17, 13), (20, 22), (16, 25)], fill=(252, 218, 110))
    elif index == 7:  # snowflake
        for a in range(0, 180, 60):
            x, y = 11 * math.cos(math.radians(a + 30)), 11 * math.sin(math.radians(a + 30))
            d.line((16 - x, 16 - y, 16 + x, 16 + y), fill=back, width=3)
    elif index == 8:  # explosion
        points = [(16 + r * math.cos(i * math.pi / 8), 16 + r * math.sin(i * math.pi / 8)) for i in range(16) for r in ((12, 6)[i % 2],)]
        d.polygon(points, fill=back)
        d.ellipse((12, 12, 20, 20), fill=(252, 226, 130))
    elif index == 9:  # thorn whip
        d.arc((6, 6, 26, 26), 100, 360, fill=back, width=3)
        for x, y in ((7, 10), (15, 4), (24, 9), (6, 19)):
            d.polygon([(x, y), (x + 4, y + 1), (x + 1, y + 5)], fill=shade(back, 50))
    elif index == 10:  # spikes
        for x, h in ((5, 11), (11, 18), (18, 14), (23, 9)):
            d.polygon([(x, 26), (x + 3, 26 - h), (x + 6, 26)], fill=(182, 146, 98), outline=(96, 70, 44))
    elif index == 12:  # broken shield
        d.polygon([(8, 7), (24, 7), (23, 18), (16, 26), (9, 18)], fill=back)
        d.line((18, 6, 13, 14, 19, 17, 14, 26), fill=shade(back, -150), width=2)
    elif index == 13:  # shockwave
        for r in (4, 8, 12):
            d.arc((16 - r, 18 - r // 2, 16 + r, 18 + r // 2), 0, 360, fill=back, width=2)
        d.line((16, 4, 16, 18), fill=(214, 90, 70), width=3)
    elif index == 14:  # three arrows fanning out
        for x, y in ((6, 9), (16, 5), (26, 9)):
            d.line((16, 26, x, y), fill=back, width=2)
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(214, 90, 70))
    elif index == 15:  # eye of the storm
        d.ellipse((5, 10, 27, 22), outline=back, width=2)
        d.ellipse((12, 11, 20, 21), fill=back)
        d.line((16, 3, 16, 8), fill=back, width=2)
        d.line((16, 24, 16, 29), fill=back, width=2)
    elif index == 16:  # ice spear
        d.polygon([(26, 5), (22, 14), (9, 25), (7, 23), (18, 10)], fill=back)
        d.line((24, 7, 9, 23), fill=(238, 250, 255), width=1)
    elif index == 17:  # falling star
        d.line((5, 5, 18, 18), fill=(252, 218, 110), width=4)
        d.line((11, 4, 20, 15), fill=(200, 80, 40), width=2)
        d.ellipse((14, 14, 26, 26), fill=back, outline=(252, 226, 130), width=2)
    elif index == 18:  # roots
        for x in (8, 13, 19, 24):
            d.line((16, 27, x, 16, x + (3 if x < 16 else -3), 6), fill=back, width=2)
    elif index == 19:  # rebirth
        d.arc((6, 6, 26, 26), 300, 240, fill=back, width=3)
        d.polygon([(11, 3), (19, 6), (12, 12)], fill=back)
        d.rectangle((14, 12, 17, 21), fill=(255, 250, 220))
        d.rectangle((11, 15, 20, 18), fill=(255, 250, 220))
    else:  # flower
        for a in range(0, 360, 72):
            x, y = 16 + 7 * math.cos(math.radians(a - 90)), 16 + 7 * math.sin(math.radians(a - 90))
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(236, 150, 180))
        d.ellipse((12, 12, 20, 20), fill=holy)
    d.rectangle((0, 0, T - 1, T - 1), outline=shade(back, -60))
    return image


def ultimate(base, tint):
    """An icon for the wheel of destiny: like another one, in another color and with a golden ring."""
    image = icon(base) if isinstance(base, int) else base.copy()
    pixels = image.load()
    for x in range(T):
        for y in range(T):
            r, g, b, a = pixels[x, y]
            light = max(r, g, b)
            pixels[x, y] = tuple((c * 2 + light * t // 255) // 3 for c, t in zip((r, g, b), tint, strict=True)) + (a,)
    d = ImageDraw.Draw(image)
    d.ellipse((1, 1, T - 2, T - 2), outline=(246, 214, 110), width=2)
    for x, y in ((16, 1), (30, 16), (16, 30), (1, 16)):
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 236, 170))
    return image


RED, GREEN, BLUE, GOLD, VIOLET = (255, 90, 70), (110, 235, 120), (110, 180, 255), (255, 215, 110), (205, 130, 255)
# One row for each class, in the order of wheel.json.
ULTIMATES = [
    (12, RED), (1, RED), (13, GOLD), (3, GREEN),
    (15, GREEN), (14, GOLD), (5, RED), (1, GREEN),
    (17, VIOLET), (8, RED), (16, BLUE), (7, VIOLET),
    (18, GREEN), (19, GOLD), (10, GREEN), (11, VIOLET),
]  # fmt: skip
COUNT = 20


def fist(index):
    """The icons of the monk, after all the others so that those keep their numbers."""
    back, dark = ((236, 170, 84), (96, 52, 20)) if index != 2 else ((150, 226, 236), (30, 74, 92))
    image = Image.new("RGBA", (T, T), (*shade(back, -170), 255))
    d = ImageDraw.Draw(image)
    d.ellipse((3, 3, 28, 28), fill=shade(back, -125))
    if index == 1:  # a kick through the air
        d.arc((5, 5, 27, 27), 180, 20, fill=(255, 236, 190), width=3)
        d.line((9, 25, 15, 16, 25, 13), fill=back, width=5)
        d.polygon([(23, 8), (28, 13), (24, 17)], fill=back)
    else:
        for i in range(3 if index == 3 else 1):  # one fist, or a flurry of them
            x, y = ((9, 10), (5, 5), (15, 17))[i] if index == 3 else (8, 9)
            size = 9 if index == 3 else 15
            d.rounded_rectangle((x, y, x + size, y + size - 2), 3, fill=back, outline=dark)
            for k in range(1, 4):
                d.line((x + k * size // 4, y + 1, x + k * size // 4, y + size // 2), fill=dark)
            d.line((x + 2, y + size - 5, x + size - 4, y + size - 5), fill=dark)
        if index == 2:  # the force that goes out from it
            for r in (12, 14):
                d.arc((16 - r, 16 - r, 16 + r, 16 + r), 300, 60, fill=(230, 252, 255), width=2)
                d.arc((16 - r, 16 - r, 16 + r, 16 + r), 120, 240, fill=(230, 252, 255), width=2)
    d.rectangle((0, 0, T - 1, T - 1), outline=shade(back, -60))
    return image


# Fist, kick, force, flurry; then ultimates for the wheel of the monk, and one for each class that comes with a level.
LATER = [fist(i) for i in range(4)]
sheet = Image.new("RGBA", (T * (COUNT + len(ULTIMATES) + len(LATER) + 9), T))
for index in range(COUNT):
    sheet.paste(icon(index), (index * T, 0))
for index, (base, tint) in enumerate(ULTIMATES):
    sheet.paste(ultimate(base, tint), ((COUNT + index) * T, 0))
MORE = [
    (LATER[0], RED), (LATER[3], GREEN), (LATER[2], BLUE), (LATER[1], GOLD),
    (icon(13), VIOLET), (icon(15), VIOLET), (icon(8), VIOLET), (icon(18), VIOLET), (LATER[2], VIOLET),
]  # fmt: skip
for index, image in enumerate([*LATER, *(ultimate(*entry) for entry in MORE)]):
    sheet.paste(image, ((COUNT + len(ULTIMATES) + index) * T, 0))
sheet.save(CONTENT / "sprites" / "icons.png")
