"""What people wear on their heads, for the figure of the pack: one row of twelve frames each, in grey, to be coloured like the item.

The pack has a helmet and pointed hats. Wings, horns, crests and crowns are made here as shapes in space and then drawn the way the
pack leans, so that they are in the right place from every side and what is behind the head is hidden by it."""

import math

from PIL import Image

BIG = 64
# Where east, south and up go on the screen. They are as long as half a head is wide, deep and high.
EAST, SOUTH, UP = (5.6, -1.6), (-1.0, 5.4), (-4.4, -5.4)
# Which way is forward and which is to the right, in east and south, for somebody who looks north, east, south and west.
FACING = (((0, -1), (1, 0)), ((1, 0), (0, 1)), ((0, 1), (-1, 0)), ((-1, 0), (0, -1)))
CENTER = ((36.0, 35.5), (34.5, 35.0), (35.5, 35.0), (36.0, 36.5))
EDGE = (16, 14, 14, 255)


def spot(facing, right, forward, up):
    """A point around the head on the screen, and how near it is to us. Everything is seen from the south, the east and above."""
    (fe, fs), (re, rs) = FACING[facing]
    east, south = right * re + forward * fe, right * rs + forward * fs
    x = CENTER[facing][0] + east * EAST[0] + south * SOUTH[0] + up * UP[0]
    y = CENTER[facing][1] + east * EAST[1] + south * SOUTH[1] + up * UP[1]
    return x, y, east + south + up * 0.6


def stroke(image, near, points, light):
    """A line that may get thinner, with a light upper side. `points` are (x, y, nearness, half its width)."""
    for (x1, y1, n1, w1), (x2, y2, n2, w2) in zip(points, points[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        for y in range(max(0, int(min(y1, y2) - 4)), min(BIG, int(max(y1, y2) + 5))):
            for x in range(max(0, int(min(x1, x2) - 4)), min(BIG, int(max(x1, x2) + 5))):
                px, py = x + 0.5 - x1, y + 0.5 - y1
                part = min(1, max(0, (px * dx + py * dy) / length**2))
                ox, oy = px - dx * part, py - dy * part
                wide = w1 + (w2 - w1) * part
                if math.hypot(ox, oy) > wide:
                    continue
                depth = n1 + (n2 - n1) * part
                if (x, y) in near and near[x, y] > depth + 0.15:
                    continue
                near[x, y] = depth
                side = -(ox * 0.6 + oy * 0.8) / max(0.6, wide)  # the light comes from the upper left
                value = max(40, min(250, round(light + 48 * side)))
                image.putpixel((x, y), (value, value, value, 255))


def outline(image):
    done = image.copy()
    for y in range(BIG):
        for x in range(BIG):
            if image.getpixel((x, y))[3]:
                continue
            if any(0 <= x + i < BIG and 0 <= y + j < BIG and image.getpixel((x + i, y + j))[3] for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                done.putpixel((x, y), EDGE)
    return done


def curve(facing, points, widths, steps=10):
    """A smooth line through space: a Bezier curve with three or four points."""
    result = []
    for n in range(steps + 1):
        t = n / steps
        layer = list(points)
        while len(layer) > 1:
            layer = [tuple(a + (b - a) * t for a, b in zip(p, q)) for p, q in zip(layer, layer[1:])]
        result.append((*spot(facing, *layer[0]), widths[0] + (widths[1] - widths[0]) * t))
    return result


def wings(facing, image, near):
    # One on each side: feathers close together, the longest in front, their tips in a row that slopes down to the back.
    sweep = 0.25 if facing in (0, 3) else 1  # towards us they would be nothing but a lump
    for side in (-1, 1):
        for n, (out, back, high) in enumerate(((1.28, -0.95, 0.45), (1.38, -0.82, 0.85), (1.46, -0.62, 1.25), (1.5, -0.36, 1.62))):
            back *= sweep
            root = (side * 0.95, n * 0.08, n * 0.12)
            bend = (side * (out * 0.8 + 0.3), back * 0.45, root[2] + (high - root[2]) * 0.4)
            stroke(image, near, curve(facing, (root, bend, (side * out, back, high)), (1.5, 0.95)), 212 - n % 2 * 62)
    for y in range(1, BIG - 1):  # no holes between them
        for x in range(1, BIG - 1):
            beside = [spot for spot in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if spot in near]
            if (x, y) not in near and len(beside) > 2:
                near[x, y] = near[beside[0]]
                image.putpixel((x, y), (95, 95, 95, 255))


def horns(facing, image, near):
    for side in (-1, 1):
        stroke(image, near, curve(facing, ((side * 0.8, 0, 0.35), (side * 1.9, 0.05, 0.3), (side * 1.95, 0.1, 1.1), (side * 1.55, 0.15, 1.75)), (1.9, 0.5), 14), 175)


def crest(facing, image, near):
    # From the brow over the top and down the back, in tufts.
    for n in range(15):
        turn = math.radians(38 + n * 10)
        forward, up = math.cos(turn), math.sin(turn)
        base = (0, forward * 0.85, up * 0.95 + 0.05)
        tip = (0, forward * 1.38 - 0.12, up * 1.5 + 0.05)
        stroke(image, near, [(*spot(facing, *base), 1.0), (*spot(facing, *tip), 1.1)], 185 - n % 2 * 45)


def crown(facing, image, near):
    ring = [math.tau * n / 24 for n in range(25)]
    at = lambda turn, wide, up: spot(facing, math.sin(turn) * wide, math.cos(turn) * wide, up)
    for y in range(BIG):  # the cloth inside
        for x in range(BIG):
            if math.hypot(*(a - b for a, b in zip((x + 0.5, y + 0.5), at(0, 0, 0.42)))) < 3.9:
                image.putpixel((x, y), (70, 70, 70, 255))
    for high in (0.2, 0.34):
        stroke(image, near, [(*at(turn, 0.8, high), 0.95) for turn in ring], 150 if high < 0.3 else 200)
    for n in range(7):
        turn = math.tau * n / 7
        stroke(image, near, [(*at(turn, 0.82, 0.4), 1.1), (*at(turn, 0.9, 0.85), 0.55)], 220)


def shifts(helmet):
    """How far the head moves in every frame, compared to standing still."""
    boxes = [helmet.crop((n * BIG, 0, (n + 1) * BIG, BIG)).getbbox() for n in range(12)]
    return [(boxes[n][0] - boxes[n // 3 * 3][0], boxes[n][1] - boxes[n // 3 * 3][1]) for n in range(12)]


def row(draw, helmet, on_hair=False):
    """One kind of ornament for all frames. The helmet hides what is behind it."""
    result = Image.new("RGBA", (BIG * 12, BIG))
    moved = shifts(helmet)
    for facing in range(4):
        image, near = Image.new("RGBA", (BIG, BIG)), {}
        draw(facing, image, near)
        head = helmet.crop((facing * 3 * BIG, 0, (facing * 3 + 1) * BIG, BIG))
        if not on_hair:
            for (x, y), depth in near.items():
                if depth < 0.55 and head.getpixel((x, y))[3]:
                    image.putpixel((x, y), (0, 0, 0, 0))
        edged = outline(image)
        for y in range(BIG):
            for x in range(BIG):
                if edged.getpixel((x, y)) == EDGE and head.getpixel((x, y))[3] and near.get((x, y), 1) < 0.55 and not on_hair:
                    edged.putpixel((x, y), (0, 0, 0, 0))
        for step in range(3):
            n = facing * 3 + step
            result.alpha_composite(shifted(edged, *moved[n]), (n * BIG, 0))
    return result


def shifted(image, dx, dy):
    moved = Image.new("RGBA", image.size)
    moved.paste(image, (dx, dy))
    return moved


# Which pixels of the pack's wizards are their hat, looking north, east, south and west, and how far it has to go to fit our figure.
HATS = (
    (lambda x, y: y <= 33.4 - (x - 14) * 0.31 and not (x > 33 and y < 27), (12, 8)),
    (lambda x, y: x <= (30 if y <= 33 else 27) and y >= 20 - (x < 28) * 9, (7, 5)),
    (lambda x, y: y <= (27 if x > 35 else 28 if x > 33 else 30) and y >= 16 and x >= 19, (7, 7)),
    (lambda x, y: x <= (33 if y <= 24 else 32 if y <= 30 else 30) and y <= 34 - (x < 29) * 1, (8, 11)),
)


def hat(wizard, helmet, figure, mask):
    result = Image.new("RGBA", (BIG * 12, BIG))
    moved = shifts(helmet)
    for facing, (chosen, (right, down)) in enumerate(HATS):
        image = Image.new("RGBA", (BIG, BIG))
        for y in range(BIG):
            for x in range(BIG):
                r, g, b, a = wizard.getpixel((facing * 3 * BIG + x, y))
                if a and chosen(x, y):
                    light = round(r * 0.3 + g * 0.59 + b * 0.11)
                    image.putpixel((x, y), (light, light, light, 255) if light > 30 else EDGE)
        image = shifted(image, right, down)
        for y in range(BIG):  # hair above the brim is inside the hat
            for x in range(BIG):
                r, g, _, a = mask.getpixel((facing * 3 * BIG + x, y))
                above = (x - CENTER[facing][0]) * UP[0] + (y - CENTER[facing][1]) * UP[1] > -4
                if a and r > 127 and g > 127 and above and not image.getpixel((x, y))[3]:
                    image.putpixel((x, y), (62, 62, 62, 255))
        for step in range(3):
            n = facing * 3 + step
            result.alpha_composite(shifted(outline(image), *moved[n]), (n * BIG, 0))
    return result


def hood(helmet, figure, mask):
    """The shape of the helmet, open where the face is and without what hangs at its sides."""
    result = helmet.copy()
    for n in range(12):
        for y in range(BIG):
            for x in range(BIG):
                at = (n * BIG + x, y)
                r, g, b, a = figure.getpixel(at)
                skin = 3 <= n < 9 and a and r > b + 25 and r > 90 and not mask.getpixel(at)[3]
                if skin and result.getpixel(at)[3]:
                    result.putpixel(at, (0, 0, 0, 0))
    return result


def rows(helmet, figure, mask, wizard):
    return [hood(helmet, figure, mask), hat(wizard, helmet, figure, mask), row(crown, helmet, True), row(wings, helmet), row(horns, helmet), row(crest, helmet)]
