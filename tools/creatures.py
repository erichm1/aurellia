"""Models the creatures the sprite pack shows from one side only, so they turn and walk like all the others.

The pack looks at the world from the south-east: height leans up and to the left, faces
are seen walking south and east, backs walking north and west. Every creature here is a
small model made of balls and skins, in the colours of the pack's own picture. It is
drawn in that view for each way it can face: standing, left step, right step.

Models look along `f`, with `s` to their right and `z` up; one unit is one pixel.
"""

import math
import random

from PIL import Image

SIZE = 64
ROOM = 24  # drawn with this much around the frame, then moved until it fits
LEAN = 0.55  # how far height moves things up and to the left
HEADINGS = {"north": ((0, -1), (1, 0)), "east": ((1, 0), (0, 1)), "south": ((0, 1), (-1, 0)), "west": ((-1, 0), (0, -1))}
LIGHT = (-0.52, -0.6, 0.61)
INK = (0, 0, 0)

STAND, LEFT, RIGHT = 0, 1, 2
SWING = {STAND: 0, LEFT: 1, RIGHT: -1}


def ramp(*colors):
    return [tuple(int(c[i : i + 2], 16) for i in (0, 2, 4)) for c in colors]


# From dark to light, taken from the pack's pictures.
VIOLET = ramp("300e3d", "47145a", "581a71", "6c1f89", "7c249d", "a93cd2")
WEB = ramp("1c0826", "300e3d", "3d124e", "47145a", "581a71")
SNAKE = ramp("220e04", "391907", "48240d", "5f2c0e", "71411c", "8e5c2e", "a87640")
BELLY = ramp("8e5c1e", "a8821e", "b88d2c", "cea440", "dfbd5e")
TROLL = ramp("20282a", "36423b", "39524f", "4e6159", "5b7a75", "759995", "8cb7b2")
LEATHER = ramp("2f1d14", "40241a", "512917", "6a3820", "80472a")
FUR = ramp("402318", "56321e", "633b2b", "70422f", "7c4a36", "906248", "a36a4b")
MUZZLE = ramp("725334", "906c48", "b48f72", "cfae8c")
BARK = ramp("301e12", "42302a", "553f36", "5f473e", "6b4f45", "846153", "956e58")
TWIG = ramp("4d3626", "6b4f3a", "846153", "b98a6d")
SCALES = ramp("461f0b", "643213", "80441a", "9c5621", "b56b2b", "c67b31", "e09a48")
CREST = ramp("8c6a4b", "c59147", "d4ab62", "e7cf97")
SKIN = ramp("2c2a2a", "454242", "555050", "6a6666", "858181")
CLAW = ramp("8c8c8c", "c8c8c8", "f4f4f4")
BONE = ramp("422e1b", "554839", "70523c", "8e835f", "a8946e", "c1a084", "dcd0b0")
GLOW = ramp("06312a", "0b564a", "0a8c7c", "14c4b4")
SHADE = ramp("0c0c0c", "141413", "1c1d1d", "24231f", "2e302e", "444444", "5e5f5f")
SPIKE = ramp("2e302e", "444444", "6a6a6a", "8f8f8d")
MASK = ramp("786f56", "938c5e", "b3a060", "cbb36e", "e2cd8c")
NAIL = ramp("786f56", "a8966a", "cbb36e")


class Model:
    def __init__(self, heading, seed=1):
        self.forward, self.right = HEADINGS[heading]
        self.ox, self.oy = 46, 46
        self.lean = LEAN, LEAN  # less to the left for what is tall and thin, or it seems to fall over
        self.face = heading != "north"  # from behind there are no eyes to see
        self.color = {}
        self.depth = {}
        self.part = {}
        self.noise = random.Random(seed)
        self.parts = 0

    def view(self, f, s, z):
        (fx, fy), (rx, ry) = self.forward, self.right
        x, y = f * fx + s * rx, f * fy + s * ry
        return ROOM + self.ox + x - self.lean[0] * z, ROOM + self.oy + y - self.lean[1] * z, z + LEAN * (x + y)

    def new_part(self):
        """What belongs to different parts gets a dark line in between."""
        self.parts += 1
        return self.parts

    def put(self, x, y, depth, color, part):
        if depth > self.depth.get((x, y), -1e9):
            self.depth[x, y], self.color[x, y], self.part[x, y] = depth, color, part

    def ball(self, at, radius, colors, part=None, rough=0.5, dim=0.0):
        """`rough` breaks up the shading like fur or scales, `dim` darkens it."""
        cx, cy, middle = self.view(*at)
        part = part or self.new_part()
        for y in range(math.floor(cy - radius), math.ceil(cy + radius) + 1):
            for x in range(math.floor(cx - radius), math.ceil(cx + radius) + 1):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                rest = radius * radius - dx * dx - dy * dy
                if rest < 0:
                    continue
                dz = math.sqrt(rest)
                light = (dx * LIGHT[0] + dy * LIGHT[1] + dz * LIGHT[2]) / radius if radius > 1.2 else 0.55
                self.put(x, y, middle + dz, self.shade(colors, light - dim, rough), part)

    def shade(self, colors, light, rough):
        level = (light * 0.62 + 0.3) * len(colors) + (self.noise.random() - 0.5) * rough * 2
        return colors[max(0, min(len(colors) - 1, int(level)))]

    def limb(self, points, colors, part=None, rough=0.5, dim=0.0, rings=None):
        """A row of balls through points of (f, s, z, radius). `rings` are colours for every few of them."""
        part = part or self.new_part()
        count = 0
        for a, b in zip(points, points[1:]):
            steps = max(1, round(math.dist(a[:3], b[:3]) / 0.9))
            for i in range(steps + 1):
                t = i / steps
                f, s, z, r = (a[k] + (b[k] - a[k]) * t for k in range(4))
                count += 1
                self.ball((f, s, z), r, rings[1] if rings and count % rings[0] == 0 else colors, part, rough, dim)
        return part

    def skin(self, corners, colors, part=None, rough=0.4, dim=0.0):
        """A flat triangle, such as a piece of a wing."""
        part = part or self.new_part()
        a, b, c = (self.view(*corner) for corner in corners)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) < 0.5:
            return part
        for y in range(math.floor(min(p[1] for p in (a, b, c))), math.ceil(max(p[1] for p in (a, b, c))) + 1):
            for x in range(math.floor(min(p[0] for p in (a, b, c))), math.ceil(max(p[0] for p in (a, b, c))) + 1):
                px, py = x + 0.5, y + 0.5
                v = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / area
                w = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / area
                if v >= -0.02 and w >= -0.02 and v + w <= 1.02:
                    self.put(x, y, a[2] + v * (b[2] - a[2]) + w * (c[2] - a[2]), self.shade(colors, 0.55 - v * 0.35 - dim, rough), part)
        return part

    def disc(self, at, radius, colors, part=None, rough=0.3, dim=0.0):
        """A flat round plate that looks the way the model does."""
        f, s, z = at
        part = part or self.new_part()
        rim = [(f, s + math.cos(a * math.pi / 8) * radius, z + math.sin(a * math.pi / 8) * radius) for a in range(17)]
        for a, b in zip(rim, rim[1:]):
            self.skin((a, b, at), colors, part, rough, dim)
        return part

    def dot(self, at, color, reach=1.5):
        """One pixel, such as an eye, if nothing is in front of it."""
        if not self.face:
            return
        x, y, depth = self.view(*at)
        x, y = math.floor(x), math.floor(y)
        if depth + reach >= self.depth.get((x, y), 1e9):
            self.color[x, y] = color
            self.part[x, y] = self.part.get((x, y), 0)

    def picture(self):
        size = SIZE + 2 * ROOM
        image = Image.new("RGBA", (size, size))
        near = ((1, 0), (-1, 0), (0, 1), (0, -1))
        for (x, y), color in self.color.items():
            here, part = self.depth[x, y], self.part[x, y]
            edge = any(self.part.get((x + dx, y + dy), part) != part and self.depth[x + dx, y + dy] > here + 2.2 for dx, dy in near)
            image.putpixel((x, y), (*(tuple(c * 2 // 7 for c in color) if edge else color), 255))
        for y in range(1, size - 1):
            for x in range(1, size - 1):
                if (x, y) not in self.color and any((x + dx, y + dy) in self.color for dx, dy in near):
                    image.putpixel((x, y), (*INK, 255))
        return image


def mirrored(draw):
    for side in (-1, 1):
        draw(side)


# ------------------------------------------------------------------ creatures


def watcher(m, step):
    """An eye that flies: it flaps instead of walking."""
    beat = {STAND: 3, LEFT: 11, RIGHT: -5}[step]
    m.ox, m.oy = 47, 47
    z = 20 + SWING[step]
    m.limb([(-6, 0, z - 2, 2), (-11, 1, z - 6, 1.4), (-15, 0, z - 12, 1), (-19, -2, z - 13, 0.8)], VIOLET, dim=0.2)

    def wing(side):
        root, elbow = (-2, 6 * side, z + 3), (-1, 14 * side, z + 4 + beat * 0.8)
        tips = [(1, 23 * side, z + 1 + beat), (-6, 21 * side, z - 2 + beat * 0.7), (-9, 14 * side, z - 2 + beat * 0.3), (-7, 7 * side, z - 1)]
        web = m.new_part()
        for a, b in zip(tips, tips[1:]):
            m.skin((elbow, a, b), WEB, web)
        m.skin((elbow, tips[-1], root), WEB, web)
        m.limb([(*root, 1.6), (*elbow, 1.4), (*tips[0], 0.8)], VIOLET, web)
        for tip in tips[1:3]:
            m.limb([(*elbow, 0.9), (*tip, 0.6)], VIOLET, web)

    mirrored(wing)
    m.limb([(-3, 0, z + 2, 7), (0, 0, z, 8.2)], VIOLET, rough=0.35)
    m.limb([(-3, 0, z + 8, 3.4), (-4, 0, z + 12, 1.6)], VIOLET)
    eye = m.new_part()
    m.ball((4.6, 0, z + 0.4), 5, ramp("6a8f9c", "8bbecf", "c4e2ea", "ffffff"), eye, rough=0.2)
    if not m.face:
        return
    m.ball((7.4, 0, z + 0.7), 3, ramp("7a1410", "b01c14", "de2c1c"), eye, rough=0.2)
    m.ball((9.4, 0, z + 1), 1.5, ramp("000000", "0c0404"), eye, rough=0)
    m.dot((10.6, -1.2, z + 2.6), (255, 255, 255), 4)


def serpent(m, step):
    """A coil with a raised head. The coil slides round as it creeps along."""
    m.ox, m.oy = 47, 45
    turn, sway = SWING[step] * 0.35, SWING[step] * 2.2
    rings = (7, SNAKE[:4])
    coil = []
    for i in range(27):
        angle = math.pi * 0.95 + turn + i * 0.40
        reach = 14.5 - i * 0.30
        coil.append((math.cos(angle) * reach * 0.95 - 2, math.sin(angle) * reach, 4.6 + i * 0.36, 3 + min(i, 8) * 0.3))
    m.limb([(-18 - abs(sway), sway * 1.5, 1.5, 0.8), (-17, 4 + sway, 2.5, 1.8), coil[0]], SNAKE, rings=rings)
    m.limb(coil, SNAKE, rings=rings, rough=0.9)
    neck = [(-4, 0, 14, 5.6), (-7, sway * 0.5, 22, 5.2), (-4, sway, 30, 4.8), (2, sway, 34, 4.6), (7, sway * 0.6, 33, 4.6)]
    body = m.limb(neck, SNAKE, rings=rings, rough=0.9)
    m.limb([(f + 2.6, s, z - 0.6, r * 0.72) for f, s, z, r in neck[:4]], BELLY, body, rings=(3, BELLY[:3]), rough=0.2)
    m.limb([(9, sway * 0.6, 32, 5.2), (13, sway * 0.6, 30, 4.4), (17, sway * 0.6, 28, 3)], SNAKE[2:], rough=0.8)
    mirrored(lambda side: m.ball((13.5, sway * 0.6 + side * 3.6, 32), 1.2, ramp("201004", "e0b020"), rough=0))
    if step != STAND:
        m.limb([(20, sway * 0.6, 26, 0.6), (24, sway * 0.6, 24, 0.6)], ramp("a01818", "d83030"))


def humanoid_legs(m, step, colors, hip, width, thick, stride, nails):
    def leg(side):
        ahead = SWING[step] * side * stride
        lift = 2.5 if ahead > 0 else 0
        part = m.limb([(0, width * side, hip, thick), (ahead * 0.55 + 1, width * side, hip * 0.5 + lift * 0.6, thick * 0.9), (ahead, width * side, 2.6 + lift, thick * 0.8)], colors)
        m.limb([(ahead, width * side, 1.8 + lift, thick * 0.7), (ahead + 3.5, width * side, 1.6 + lift, thick * 0.6)], colors, part)
        for toe in (-1.4, 0, 1.4):
            m.dot((ahead + 3.5 + thick * 0.6, width * side + toe, 1.6 + lift), nails, 3)

    mirrored(leg)


def troll(m, step):
    m.ox, m.oy = 48, 49
    swing = SWING[step]
    bob = 0 if step == STAND else 1
    humanoid_legs(m, step, TROLL[:6], 13, 4.6, 3.9, 5.5, TROLL[-1])
    body = m.limb([(0, 0, 14 + bob, 6.6), (0, 0, 21 + bob, 7.8), (0, 0, 28 + bob, 8.4)], TROLL)
    mirrored(lambda side: m.ball((0, 7 * side, 30 + bob), 5, TROLL, body))
    m.limb([(0, 0, 12 + bob, 7.2), (0, 0, 15.5 + bob, 7.6)], LEATHER)
    m.limb([(6.4, 6.4, 19 + bob, 2), (8, 0, 24 + bob, 2), (5.6, -6.8, 31 + bob, 2), (0, -8, 34 + bob, 1.8), (-6, -5, 30 + bob, 2), (-8, 0, 24 + bob, 2), (-5.4, 6, 19 + bob, 2)], LEATHER)

    def arm(side):
        ahead = -swing * side * 5
        part = m.limb([(0, 10 * side, 30 + bob, 3.6), (ahead * 0.5, 12.4 * side, 22 + bob, 2.7), (ahead + 1.5, 12 * side, 15 + bob, 2.3)], TROLL)
        m.ball((ahead + 2, 12 * side, 13 + bob), 2.8, TROLL[1:], part)

    mirrored(arm)
    head = m.limb([(3, 0, 38 + bob, 5.6), (5, 0, 39 + bob, 5.6)], TROLL[1:])
    m.limb([(-1.5, 0, 41 + bob, 5), (-2.5, 0, 36 + bob, 4.8)], TROLL[:3], head)  # hair
    m.limb([(10, 0, 39 + bob, 1.3), (10.8, 0, 37 + bob, 1.6)], TROLL[3:], head)  # nose
    mirrored(lambda side: m.limb([(2.5, 5 * side, 39 + bob, 1.6), (1, 7.4 * side, 41 + bob, 1)], TROLL, head))
    for side in (-1, 1):
        m.dot((10.4, 2.4 * side, 41.4 + bob), (24, 10, 10), 6)
        m.dot((10.4, 2.4 * side, 40.4 + bob), (232, 34, 26), 6)
        m.dot((9.6, 2 * side, 34.6 + bob), (240, 236, 214), 6)


def beast_legs(m, step, colors, spots, hip, thick, stride, nails, forward=2.5):
    """Four legs, of which those across from each other move together."""
    for f, s in spots:
        side = 1 if s > 0 else -1
        ahead = SWING[step] * side * (1 if f > 0 else -1) * stride
        lift = 2 if ahead > 0 else 0
        part = m.limb([(f, s, hip, thick), (f + ahead * 0.5, s * 1.08, hip * 0.5 + lift * 0.5, thick * 0.82), (f + ahead, s * 1.08, 2.2 + lift, thick * 0.72)], colors)
        m.limb([(f + ahead + forward * 0.4, s * 1.08, 1.8 + lift, thick * 0.72), (f + ahead + forward, s * 1.08, 1.5 + lift, thick * 0.6)], colors, part)
        for toe in (-1.5, 0, 1.5):
            m.limb([(f + ahead + forward + thick * 0.5, s * 1.08 + toe, 1.2 + lift, 0.6)] * 2, nails, part, rough=0)


def brown_bear(m, step):
    m.ox, m.oy = 44, 45
    bob = 0 if step == STAND else 0.8
    beast_legs(m, step, FUR[:6], [(8, 6.6), (8, -6.6), (-8, 7), (-8, -7)], 11, 4.6, 5, MUZZLE[2:])
    m.limb([(-10, 0, 14 + bob, 8), (-5, 0, 15.5 + bob, 9.8), (2, 0, 17 + bob, 9.4), (7, 0, 19.5 + bob, 8.8)], FUR, rough=0.9)
    nod = SWING[step] * 0.8
    head = m.limb([(13, nod, 19 + bob, 6.6), (16.5, nod, 18 + bob, 6.2)], FUR[1:], rough=0.7)
    m.limb([(20.5, nod, 16 + bob, 3.8), (24, nod, 15 + bob, 2.8)], MUZZLE, head, rough=0.3)
    m.ball((26.4, nod, 16.4 + bob), 1.4, ramp("0c0808", "201818"), head, rough=0)
    mirrored(lambda side: m.ball((11.5, nod + 5.4 * side, 24.5 + bob), 2.6, FUR[1:], rough=0.3))
    mirrored(lambda side: m.dot((21.2, nod + 3.2 * side, 21.4 + bob), (10, 8, 8), 5))
    m.ball((-18.4, 0, 16 + bob), 2.2, FUR)


def treant(m, step):
    """Hunched, on root legs, with branches instead of hair."""
    m.ox, m.oy = 47, 48
    swing = SWING[step]
    bob = 0 if step == STAND else 1

    def leg(side):
        ahead = swing * side * 6
        lift = 2.5 if ahead > 0 else 0
        part = m.limb([(-3, 5 * side, 20, 3.8), (ahead * 0.5 + 2, 8 * side, 11 + lift, 2.8), (ahead - 2, 7.5 * side, 3 + lift, 2.4)], BARK, rough=0.9)
        for f, s in ((5, 0), (2, 4), (2, -3.5), (-4, 1)):
            m.limb([(ahead - 2, 7.5 * side, 3 + lift, 1.9), (ahead - 2 + f, 7.5 * side + s, 1 + lift, 0.9)], BARK, part)

    mirrored(leg)
    m.limb([(-3, 0, 19 + bob, 6), (-2, 0, 27 + bob, 7.4), (2, 0, 35 + bob, 8.4)], BARK, rough=1)

    def arm(side):
        ahead = -swing * side * 5
        hand = (ahead + 9, 12 * side, 13 + bob)
        part = m.limb([(2, 9 * side, 36 + bob, 4), (ahead * 0.4 + 3, 14 * side, 26 + bob, 2.8), (*hand, 2.2)], BARK, rough=0.9)
        for f, s in ((4, 0), (2.5, 3), (2.5, -3)):
            m.limb([(*hand, 1.4), (hand[0] + f, hand[1] + s, hand[2] - 5, 0.8)], TWIG, part)

    mirrored(arm)
    for f, s, tip_f, tip_s, tip_z in ((0, 5, -4, 9, 50), (0, -5, -5, -9, 49), (-3, 1, -9, 2, 48), (-4, -4, -13, -6, 42), (-4, 5, -13, 7, 42)):
        m.limb([(f, s, 39 + bob, 1.7), (tip_f, tip_s, tip_z + bob, 0.8)], TWIG)
    head = m.limb([(9, 0, 36 + bob, 5.4), (13, 0, 33 + bob, 4.8), (16, 0, 30 + bob, 3.2)], BARK, rough=0.9)
    for s, tip_f, tip_s, tip_z in ((3, 6, 10, 46), (-3, 6, -10, 46), (1, 7, 3, 48), (-2, 5, -4, 47)):
        m.limb([(9, s, 40 + bob, 1.4), (tip_f, tip_s, tip_z + bob, 0.7)], TWIG, head)
    mirrored(lambda side: m.dot((16.4, 2.6 * side, 35.4 + bob), (238, 176, 60), 4))
    mirrored(lambda side: m.dot((15.6, 3.6 * side, 35.6 + bob), (20, 8, 4), 4))


def wings(m, step, root, bones, skin, claws, spread, height, ribs=True):
    """Bat wings, held up beside the body and beating with the steps."""
    beat = {STAND: 0, LEFT: 5, RIGHT: -4}[step]
    f, s, z = root

    def wing(side):
        base = (f, s * side, z)
        wrist = (f + 1, (s + spread * 0.55) * side, z + height + beat * 0.7)
        tips = [(f - 3, (s + spread) * side, z + height * 0.55 + beat), (f - 9, (s + spread * 0.82) * side, z + beat * 0.6), (f - 13, (s + spread * 0.45) * side, z - 2 + beat * 0.2), (f - 12, s * 0.8 * side, z - 1)]
        web = m.new_part()
        if skin:
            for a, b in zip(tips, tips[1:]):
                m.skin((wrist, a, b), skin, web)
            m.skin((wrist, tips[-1], base), skin, web)
        m.limb([(*base, 2.2), (*wrist, 1.7)], bones, web)
        for tip in tips[: 3 if ribs else 2]:
            m.limb([(*wrist, 1.3), (*tip, 0.8)], bones, web)
            m.ball(tip, 1.1, claws, web, rough=0)
        m.limb([(*wrist, 1.2), (wrist[0] + 2, wrist[1], wrist[2] + 3, 0.7)], claws, web, rough=0)

    mirrored(wing)


def dragon(m, step):
    m.ox, m.oy = 43, 46
    bob, sway = (0 if step == STAND else 0.8), SWING[step] * 2.4
    crest = (4, CREST)
    m.limb([(-9, 0, 13 + bob, 5.4), (-15, sway * 0.4, 12, 3.8), (-20, sway, 12, 2.6), (-24, sway * 1.6, 15, 1.7), (-26, sway * 2, 19, 0.9)], SCALES, rings=crest)
    beast_legs(m, step, SCALES, [(7, 6.5), (7, -6.5), (-8, 7), (-8, -7)], 10, 4, 4.5, CLAW)
    m.limb([(-9, 0, 13 + bob, 6.4), (-2, 0, 14 + bob, 8), (6, 0, 15 + bob, 7.2)], SCALES, rough=0.7)
    m.limb([(-8, 0, 20 + bob, 1.4), (-2, 0, 22.4 + bob, 1.5), (5, 0, 23 + bob, 1.5)], CREST, rings=(3, SCALES[2:5]))
    wings(m, step, (3, 5, 20 + bob), SCALES[2:], SKIN, CLAW, 17, 15)
    neck = m.limb([(8, 0, 18 + bob, 5.6), (13, sway * 0.2, 23 + bob, 4.4), (16, sway * 0.3, 27 + bob, 3.8)], SCALES, rings=crest)
    head = m.limb([(17, sway * 0.3, 28 + bob, 4.4), (21, sway * 0.3, 27 + bob, 3.8), (26, sway * 0.3, 25 + bob, 2.6)], SCALES[1:], neck)
    mirrored(lambda side: m.limb([(16, sway * 0.3 + 2.5 * side, 31 + bob, 1.3), (10, sway * 0.3 + 4.5 * side, 35 + bob, 0.7)], CLAW, head))
    mirrored(lambda side: m.dot((22, sway * 0.3 + 2.8 * side, 29.6 + bob), (255, 232, 96), 4))
    mirrored(lambda side: m.dot((28, sway * 0.3 + 1.4 * side, 26 + bob), (40, 14, 4), 4))


def bone_dragon(m, step):
    m.ox, m.oy = 43, 46
    bob, sway = (0 if step == STAND else 0.8), SWING[step] * 2.4
    joints = (3, BONE[:3])
    m.limb([(-9, 0, 15 + bob, 2.6), (-15, sway * 0.4, 14, 2.2), (-20, sway, 15, 1.8), (-24, sway * 1.6, 18, 1.4), (-25, sway * 2, 23, 0.8)], BONE, rings=joints)
    beast_legs(m, step, BONE, [(7, 6), (7, -6), (-8, 6), (-8, -6)], 12, 2.4, 4.5, BONE[4:], forward=3.5)
    m.limb([(-5, 0, 13 + bob, 4), (4, 0, 14 + bob, 4.6)], GLOW, rough=1.2)
    m.limb([(-10, 0, 18 + bob, 2.6), (-2, 0, 20 + bob, 2.8), (8, 0, 20 + bob, 2.8)], BONE, rings=joints)
    for f in (-6, -2, 2, 6):
        mirrored(lambda side, f=f: m.limb([(f, 1.5 * side, 20 + bob, 1.1), (f + 0.5, 6.6 * side, 15 + bob, 1.1), (f + 1, 3 * side, 9 + bob, 0.9)], BONE[2:]))
    wings(m, step, (4, 3, 21 + bob), BONE[1:], None, BONE[4:], 18, 15)
    neck = m.limb([(9, 0, 20 + bob, 2.8), (13, sway * 0.2, 25 + bob, 2.4), (16, sway * 0.3, 29 + bob, 2.4)], BONE, rings=joints)
    head = m.limb([(18, sway * 0.3, 30 + bob, 4), (22, sway * 0.3, 28 + bob, 3.2), (27, sway * 0.3, 25 + bob, 2)], BONE[2:], neck)
    for lean in (2.5, 5.5):
        mirrored(lambda side, lean=lean: m.limb([(16, sway * 0.3 + 2.4 * side, 33 + bob, 1.2), (12, sway * 0.3 + lean * side, 40 + bob, 0.7)], BONE[2:], head))
    mirrored(lambda side: m.ball((21.6, sway * 0.3 + 2.4 * side, 30 + bob), 1.3, GLOW[2:], head, rough=0))


def dread_beast(m, step):
    """A black ape with a mask of bone: it goes on its knuckles."""
    m.ox, m.oy = 46, 47
    swing = SWING[step]
    bob = 0 if step == STAND else 1

    def leg(side):
        ahead = swing * side * 5
        lift = 2 if ahead > 0 else 0
        part = m.limb([(-9, 6 * side, 13, 5), (-9 + ahead * 0.6, 7 * side, 7 + lift, 4), (-9 + ahead, 7 * side, 2.6 + lift, 3.2)], SHADE, rough=0.9)
        for toe in (-2, 0, 2):
            m.limb([(-7 + ahead, 7 * side + toe, 1.8 + lift, 1.1), (-4 + ahead, 7 * side + toe, 1.2 + lift, 0.8)], NAIL, part)

    mirrored(leg)
    m.limb([(-10, 0, 16 + bob, 7), (-3, 0, 21 + bob, 8.6), (5, 0, 26 + bob, 9)], SHADE, rough=1)

    def arm(side):
        ahead = -swing * side * 5
        lift = 2 if ahead > 0 else 0
        part = m.limb([(6, 9 * side, 26 + bob, 5), (8 + ahead * 0.5, 12.5 * side, 15 + lift, 4), (9 + ahead, 12 * side, 5 + lift, 3.6)], SHADE, rough=0.9)
        for toe in (-2.4, 0, 2.4):
            m.limb([(12 + ahead, 12 * side + toe, 3.4 + lift, 1.3), (15 + ahead, 12 * side + toe, 1.4 + lift, 0.8)], NAIL, part)

    mirrored(arm)
    for f, s, z in ((-9, 0, 23), (-6, 5, 26), (-6, -5, 26), (-2, 0, 30), (0, 6, 33), (0, -6, 33), (4, 2, 35), (4, -3, 35)):
        m.limb([(f, s, z + bob, 1.7), (f - 5, s * 1.35, z + 8 + bob, 0.7)], SPIKE)
    head = m.limb([(12, 0, 29 + bob, 6), (14, 0, 27 + bob, 5.6)], SHADE, rough=0.8)
    m.limb([(9, 0, 33 + bob, 5), (12, 0, 33.4 + bob, 3.6)], SHADE, head, rough=0.9)  # the mane, which hides the mask from behind
    if not m.face:
        return
    m.limb([(17, 0, 29.4 + bob, 4), (18.4, 0, 26 + bob, 3.8), (20, 0, 22 + bob, 2.6)], MASK, head, rough=0.3)
    mirrored(lambda side: m.ball((21, 2 * side, 27.4 + bob), 1.2, ramp("0a3c10", "2ce03c"), head, rough=0))
    m.dot((22.4, 0, 22 + bob), (20, 18, 10), 5)


CREATURES = {
    "watcher": watcher, "serpent": serpent, "troll": troll, "brown_bear": brown_bear, "treant": treant, "dragon": dragon,
    "bone_dragon": bone_dragon, "dread_beast": dread_beast,
}  # fmt: skip


def strip(name):
    """A row of the creature sheet: north, east, south, west, each standing, left step, right step."""
    row = Image.new("RGBA", (SIZE * 12, SIZE))
    for i, heading in enumerate(HEADINGS):
        steps = []
        for step in (STAND, LEFT, RIGHT):
            model = Model(heading)
            CREATURES[name](model, step)
            steps.append(model.picture())
        boxes = [step.getbbox() for step in steps]
        left, top = (fit(min(b[k] for b in boxes), max(b[k + 2] for b in boxes)) for k in (0, 1))
        for k, step in enumerate(steps):
            row.paste(step.crop((left, top, left + SIZE, top + SIZE)), ((i * 3 + k) * SIZE, 0))
    return row


def fit(low, high):
    """Where the frame starts: in its usual place, or as far over as it takes to cut nothing off."""
    if high - low > SIZE:
        raise SystemExit(f"{high - low} pixels do not fit a frame of {SIZE}")
    return min(max(ROOM, high - SIZE), low)
