"""Draws what the art pack lacks for towns: doorways, roofs, chimneys, stalls, signs and bars.

Everything leans up and to the left like the rest of the pack: what is `h` pixels
high is drawn `h` pixels further left and further up than the ground it stands on.
"""

import random

from PIL import Image, ImageDraw

T, BIG = 32, 64
OUTLINE = (30, 20, 14)


def shade(color, factor):
    return tuple(max(0, min(255, round(c * factor))) for c in color[:3])


def shaded(image, factor):
    out = image.copy()
    out.putdata([(*shade(p, factor), p[3]) for p in image.get_flattened_data()])
    return out


def turned(image):
    """A wall that runs from west to east, as one that runs from north to south: the art mirrors at the diagonal."""
    return image.transpose(Image.Transpose.TRANSPOSE)


# ------------------------------------------------------------------ doorways


def doorway(wall, frame=(96, 62, 32), upright=False):
    """An opening in a wall. `wall` runs from west to east, unless it is upright."""
    image = turned(wall) if upright else wall.copy()
    d = ImageDraw.Draw(image)
    tall, left, right = 25, 36, 59  # the opening, along the foot of the wall
    lean = lambda x, h: (x - h, 63 - h)  # noqa: E731
    hole = [lean(left, 0), lean(right, 0), lean(right, tall), lean(left, tall)]
    d.polygon(hole, fill=(0, 0, 0, 0))
    d.polygon([lean(left, 0), lean(left, tall), (lean(left, tall)[0] + 4, lean(left, tall)[1]), (left + 4, 63)], fill=shade(frame, 0.55))  # how thick the wall is
    for x in (left, right):
        d.line([lean(x, 0), lean(x, tall)], fill=frame, width=3)
    d.line([lean(left, tall), lean(right, tall)], fill=shade(frame, 1.25), width=3)
    return turned(image) if upright else image


# --------------------------------------------------------------------- roofs
# A roof tile lies one storey up, so its picture covers the tile to the upper left. The
# picture is 64 x 64: the tile is the lower right quarter, the rest is for the eaves.


def slope_pieces(tile, ridge=None):
    """North slope, south slope, ridge in the middle, and north and south slopes with half a ridge."""
    ridge = ridge or shade(tile.resize((1, 1)).getpixel((0, 0)), 1.35)
    north, south = shaded(tile, 0.66), shaded(tile, 1.04)

    def capped(image, top, height):
        image = image.copy()
        d = ImageDraw.Draw(image)
        for i in range(height):
            fade = 1.15 - 0.5 * i / max(1, height - 1)
            d.line((0, top + i, 31, top + i), fill=shade(ridge, fade))
        for y in (top - 1, top + height):
            d.line((0, y, 31, y), fill=shade(ridge, 0.3))
        for x in range(7, 32, 8):
            d.line((x, top, x, top + height - 1), fill=shade(ridge, 0.6))
        return image

    middle = north.copy()
    middle.paste(south.crop((0, 16, 32, 32)), (0, 16))
    return [north, south, capped(middle, 13, 6), capped(north, 29, 3), capped(south, 0, 3)]


def flat_pieces(tile):
    return [tile] * 5


def eaves(color):
    """West, north, east, south and the north-west corner: boards that close a sloped roof."""
    light, dark = shade(color, 1.15), shade(color, 0.6)
    pieces = []
    for box, bright in (((24, 32, 31, 63), light), ((32, 24, 63, 31), dark), ((61, 32, 63, 63), dark), ((32, 60, 63, 63), light), ((24, 24, 31, 31), color)):
        image = Image.new("RGBA", (BIG, BIG))
        d = ImageDraw.Draw(image)
        x1, y1, x2, y2 = box
        d.rectangle(box, fill=bright)
        if y2 - y1 > x2 - x1:
            d.line((x1, y1, x1, y2), fill=OUTLINE)
            d.line((x2, y1, x2, y2), fill=shade(bright, 0.6))
        elif x2 - x1 > y2 - y1:
            d.line((x1, y1, x2, y1), fill=shade(bright, 1.3) if y1 > 40 else OUTLINE)
            d.line((x1, y2, x2, y2), fill=OUTLINE if y1 > 40 else shade(bright, 0.6))
        else:
            d.line((x1, y1, x2, y1), fill=OUTLINE)
            d.line((x1, y1, x1, y2), fill=OUTLINE)
        pieces.append(image)
    return pieces


def battlements(color):
    """The same places, for a flat roof with a parapet."""
    light, side = shade(color, 1.2), shade(color, 0.62)
    pieces = []

    def merlon(d, x, y, w, h):
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=light, outline=shade(color, 0.42))
        d.line((x + 1, y + h - 1, x + w - 1, y + h - 1), fill=side)
        d.line((x + w - 1, y + 1, x + w - 1, y + h - 1), fill=side)

    for name in ("W", "N", "E", "S", "NW"):
        image = Image.new("RGBA", (BIG, BIG))
        d = ImageDraw.Draw(image)
        if name in "WE":
            x = 23 if name == "W" else 54
            d.rectangle((x, 32, x + 9, 63), fill=color)
            d.line((x + 9 if name == "W" else x, 32, x + 9 if name == "W" else x, 63), fill=side)
            for y in (33, 49):
                merlon(d, x, y, 10, 10)
        elif name in "NS":
            y = 23 if name == "N" else 54
            d.rectangle((32, y, 63, y + 9), fill=color)
            d.line((32, y + 9 if name == "N" else y, 63, y + 9 if name == "N" else y), fill=side)
            for x in (33, 49):
                merlon(d, x, y, 10, 10)
        else:
            merlon(d, 22, 22, 11, 11)
        pieces.append(image)
    return pieces


def placed(tile):
    image = Image.new("RGBA", (BIG, BIG))
    image.paste(tile, (T, T))
    return image


def thatch(seed=3):
    rng = random.Random(seed)
    image = Image.new("RGBA", (T, T), (150, 118, 58, 255))
    d = ImageDraw.Draw(image)
    for row in range(4):
        for x in range(32):
            base = shade((176, 142, 72), rng.uniform(0.72, 1.15))
            d.line((x, row * 8, x, row * 8 + 7), fill=base)
        d.line((0, row * 8 + 7, 31, row * 8 + 7), fill=(96, 70, 32))
        for x in range(rng.randrange(3), 32, 3):
            d.point((x, row * 8 + 6), fill=(96, 70, 32))
    return image


def recolored(tile, color):
    """The same relief in another colour."""
    values = [sum(p[:3]) / 3 for p in tile.get_flattened_data()]
    middle = sum(values) / len(values)
    out = Image.new("RGBA", tile.size)
    out.putdata([(*shade(color, v / middle), 255) for v in values])
    return out


def chimney(stone):
    """Stands on a roof tile, so it is one storey up as well."""
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    foot, tall, size = (44, 44), 13, 13
    x, y = foot
    d.polygon([(x - tall, y + size - tall), (x + size - tall, y + size - tall), (x + size, y + size), (x, y + size)], fill=shade(stone, 0.95), outline=OUTLINE)
    d.polygon([(x + size - tall, y - tall), (x + size, y), (x + size, y + size), (x + size - tall, y + size - tall)], fill=shade(stone, 0.6), outline=OUTLINE)
    for h in (4, 8):
        d.line([(x + 1 - h, y + size - h), (x + size - h, y + size - h), (x + size - h, y - h + 1)], fill=shade(stone, 0.45))
    d.rectangle((x - tall, y - tall, x + size - tall, y + size - tall), fill=shade(stone, 1.25), outline=OUTLINE)
    d.rectangle((x - tall + 4, y - tall + 4, x + size - tall - 4, y + size - tall - 4), fill=(20, 16, 14))
    return image


# ------------------------------------------------------------------- streets


def stall(cloth):
    """A market stand: goods on a counter, under a striped cloth."""
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    wood, white = (134, 92, 50), (236, 228, 208)
    d.polygon([(26, 52), (55, 52), (63, 60), (63, 63), (34, 63), (26, 55)], fill=shade(wood, 0.6), outline=OUTLINE)
    d.rectangle((26, 40, 54, 53), fill=wood, outline=OUTLINE)
    for i, color in enumerate(((196, 58, 44), (226, 172, 60), (104, 158, 62), (196, 58, 44), (168, 112, 60))):
        d.ellipse((29 + i * 5, 46, 33 + i * 5, 50), fill=color, outline=shade(color, 0.5))
    for x, y in ((62, 62), (33, 62)):
        d.line((x, y, x - 24, y - 24), fill=shade(wood, 0.7), width=2)
    for i in range(6):
        x = 6 + i * 6
        color = cloth if i % 2 == 0 else white
        d.rectangle((x, 14, x + 5, 34), fill=color)
        d.rectangle((x, 14, x + 5, 17), fill=shade(color, 1.15))
        d.pieslice((x, 31, x + 5, 38), 0, 180, fill=shade(color, 0.78))
    d.line((6, 13, 41, 13), fill=OUTLINE)
    d.line((5, 14, 5, 34), fill=OUTLINE)
    d.line((42, 14, 42, 34), fill=OUTLINE)
    return image


def shop_sign(picture):
    """A board on a post, with what is sold there."""
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    wood = (110, 74, 40)
    d.line((60, 61, 32, 33), fill=OUTLINE, width=5)
    d.line((60, 61, 32, 33), fill=wood, width=3)
    d.line((32, 33, 14, 33), fill=OUTLINE, width=4)
    d.line((32, 33, 14, 33), fill=wood, width=2)
    d.rectangle((11, 37, 30, 55), fill=(178, 136, 82), outline=OUTLINE)
    d.rectangle((12, 38, 29, 39), fill=(206, 166, 108))
    for x in (14, 27):
        d.line((x, 34, x, 37), fill=(70, 70, 74))
    small = picture.crop(picture.getbbox() or (0, 0, 32, 32))
    small.thumbnail((15, 14), Image.Resampling.LANCZOS)
    image.alpha_composite(small, (21 - small.width // 2, 47 - small.height // 2))
    return image


def flower_box():
    rng = random.Random(5)
    image = Image.new("RGBA", (T, T))
    d = ImageDraw.Draw(image)
    d.polygon([(3, 17), (24, 17), (30, 23), (30, 30), (9, 30), (3, 24)], fill=(92, 60, 32), outline=OUTLINE)
    d.rectangle((3, 15, 25, 23), fill=(126, 84, 46), outline=OUTLINE)
    for _ in range(26):
        x, y = rng.randrange(3, 24), rng.randrange(7, 18)
        d.ellipse((x, y, x + 3, y + 3), fill=shade((62, 126, 48), rng.uniform(0.7, 1.2)))
    for _ in range(11):
        x, y = rng.randrange(4, 23), rng.randrange(6, 15)
        color = rng.choice(((226, 74, 92), (246, 208, 84), (236, 236, 244), (178, 108, 214)))
        d.rectangle((x, y, x + 2, y + 2), fill=color)
        d.point((x + 1, y + 1), fill=(255, 240, 170))
    return image


def cart():
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    wood = (138, 98, 54)
    d.line((8, 58, 24, 50), fill=OUTLINE, width=4)
    d.line((8, 58, 24, 50), fill=wood, width=2)
    d.polygon([(20, 30), (50, 30), (62, 42), (62, 54), (32, 54), (20, 42)], fill=shade(wood, 0.62), outline=OUTLINE)
    d.rectangle((20, 26, 50, 42), fill=wood, outline=OUTLINE)
    d.rectangle((23, 29, 47, 39), fill=(206, 174, 84))
    for x in range(24, 47, 3):
        d.line((x, 29, x + 1, 38), fill=(172, 136, 56))
    for x in (28, 50):
        d.ellipse((x, 45, x + 14, 60), fill=shade(wood, 0.5), outline=OUTLINE)
        d.ellipse((x + 5, 50, x + 9, 55), fill=(178, 178, 184), outline=OUTLINE)
    return image


# ------------------------------------------------------------------ dungeons


def bars():
    """Iron bars that join like walls: north to south, west to east, a post, and a corner."""
    iron, light = (74, 78, 88), (150, 156, 170)

    def flat(corner=False):
        image = Image.new("RGBA", (BIG, BIG))
        d = ImageDraw.Draw(image)
        for x in range(34 if not corner else 60, 63, 7):
            d.line((x, 61, x - 28, 33), fill=OUTLINE, width=4)
            d.line((x, 61, x - 28, 33), fill=iron, width=2)
            d.line((x - 1, 60, x - 28, 33), fill=light)
        for h in (6, 24):
            d.line((32 - h, 61 - h, 63 - h, 61 - h), fill=OUTLINE, width=4)
            d.line((32 - h, 61 - h, 63 - h, 61 - h), fill=iron, width=2)
        return image

    across = flat()
    post = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(post)
    d.line((61, 61, 31, 31), fill=OUTLINE, width=6)
    d.line((61, 61, 31, 31), fill=iron, width=4)
    d.line((60, 60, 31, 31), fill=light)
    down = turned(across)
    corner = down.copy()
    corner.alpha_composite(across)
    corner.alpha_composite(post)
    return [down, across, post, corner]


def bone_heap(seed, skulls):
    rng = random.Random(seed)
    image = Image.new("RGBA", (T, T))
    d = ImageDraw.Draw(image)
    bone = (214, 204, 178)
    for _ in range(9):
        x, y = rng.randrange(3, 24), rng.randrange(14, 28)
        a, b = rng.randrange(-7, 8), rng.randrange(-4, 5)
        d.line((x, y, x + a, y + b), fill=OUTLINE, width=4)
        d.line((x, y, x + a, y + b), fill=shade(bone, rng.uniform(0.75, 1.05)), width=2)
    for i in range(skulls):
        x, y = 4 + (i * 9) % 20 + rng.randrange(3), 10 + (i % 2) * 7 + rng.randrange(3)
        d.ellipse((x, y, x + 9, y + 8), fill=bone, outline=OUTLINE)
        d.rectangle((x + 2, y + 7, x + 7, y + 10), fill=shade(bone, 0.9), outline=OUTLINE)
        for dx in (2, 6):
            d.rectangle((x + dx, y + 3, x + dx + 1, y + 5), fill=(26, 18, 16))
    return image


def ribs():
    """What is left of something enormous."""
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    bone = (206, 196, 168)
    d.line((10, 50, 60, 56), fill=OUTLINE, width=8)
    d.line((10, 50, 60, 56), fill=shade(bone, 0.8), width=5)
    for i in range(5):
        x = 12 + i * 10
        size = (20, 26, 28, 24, 16)[i]
        for color, width in ((OUTLINE, 6), (shade(bone, 1.05 - i * 0.04), 3)):
            d.arc((x - 6, 50 - size, x + 12, 52 + i), 150, 330, fill=color, width=width)
    return image
