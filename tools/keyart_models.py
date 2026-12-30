"""Vhorazul and the maws as they are in the picture of the login page: the creatures of nightmares.py, sculpted in detail.

They take the same calls as those: `limb` through points of (forward, side, up, radius), `ball` and `skin`.
"""

import math

from creatures import ramp
from nightmares import COAL, EMBER, GUMS, HORN, NIGHT, VOID

HIDE = ramp("08060f", "120d1e", "1e1632", "2e2149", "443066", "644890", "8f6cc0")
WEB = ramp("0c0716", "160d26", "241538", "38204f", "4e2c66")
ASH = ramp("0e0706", "1c0c09", "34140d", "521f11", "763018", "9c4a24", "c87440")
DEPTH = ramp("050a14", "0a1424", "12233a", "1c3854", "2c5676", "4a7e9c", "7cb0c4")
PALE = ramp("12242e", "24485a", "4c7a88", "86b0b4")
LAVA = ramp("a02404", "e8540c", "ff9a24", "ffe08a")
ABYSS = ramp("0a4a48", "12908a", "3ae0cc", "c8fff4")
TOOTH = ramp("3c3222", "7a6a4c", "b8a67e", "e6d8b4")


def both(draw):
    for side in (-1, 1):
        draw(side)


def spike(m, points, colors=None, part=None, **more):
    return m.limb(points, colors or HORN, part, rough=0.2, **more)


def lord(m):
    """Vhorazul: lean, winged and crowned, with his claws spread and a hole where the heart was."""
    both(lambda s: m.limb([(0, 5.5 * s, 31, 6), (4, 8.5 * s, 21, 5.2), (-2, 9 * s, 11, 3.4), (2, 9.5 * s, 1, 3)], HIDE))
    body = m.limb([(0, 0, 31, 6.2), (0, 0, 37, 5.6), (0, 0, 42, 6.6), (0, 0, 48, 8.4), (0, 0, 54, 9), (-1, 0, 58, 7.2)], HIDE)

    def trunk(s):
        m.limb([(-1, 8 * s, 55, 5.2), (0, 7.4 * s, 47, 4), (0.5, 5 * s, 39, 2.8)], HIDE, body)  # the broad back
        m.limb([(5.6, 1.6 * s, 54.6, 3.2), (4.8, 6.4 * s, 55.6, 4.2), (2, 11 * s, 57, 3.6)], HIDE, body)  # the chest
        for z, wide in ((45.4, 2.2), (41.6, 2.1), (37.8, 2), (34, 1.9)):
            m.ball((5.2 - (45 - z) * 0.05, 2 * s, z), wide, HIDE, body)
        for n in range(4):  # ribs under the skin
            m.limb([(6.6, 4.6 * s, 49.6 - n * 2.3, 0.75), (4.4, 7.6 * s, 50.4 - n * 2.5, 0.85), (1, 9.2 * s, 51.4 - n * 2.7, 0.7)], HIDE, body)
        m.limb([(-2, 0, 63, 3.6), (-1.6, 5 * s, 61, 3.6), (-1, 10.6 * s, 59.4, 3.4)], HIDE, body)  # the shoulders
        # An arm, held out, with the claws spread.
        m.ball((-0.4, 13.4 * s, 57.4), 5.3, HIDE, body)
        arm = m.limb([(0, 14.6 * s, 55.6, 4.2), (-0.6, 18.4 * s, 50.6, 4.1), (-1, 22.6 * s, 45.4, 2.8)], HIDE)
        m.ball((1.6, 18 * s, 51.6), 3.4, HIDE, arm)
        m.limb([(-1, 22.6 * s, 45.4, 2.9), (2, 25 * s, 41.6, 3.6), (6, 27.4 * s, 37.4, 2.3), (8, 28.4 * s, 35.6, 2)], HIDE, arm)
        spike(m, [(-2, 23.4 * s, 45, 1.6), (-5, 27 * s, 47.6, 1), (-7, 29.6 * s, 51.6, 0.15)])
        hand = m.limb([(8, 28.4 * s, 35.6, 2.3), (10, 29 * s, 33.4, 2.5)], HIDE)
        for n, spread in enumerate((-3.4, -1.2, 1.2, 3.4)):
            long = 1 - abs(spread) * 0.06
            m.limb([(10.8, 29 * s + spread * 0.55, 32.4, 1.1), (13.4, 29.2 * s + spread, 30.6 - n % 2 * 0.4, 0.95), (15, 29.2 * s + spread * 1.3, 27.6 * long, 0.8)], HIDE, hand)
            spike(m, [(15, 29.2 * s + spread * 1.3, 27.6 * long, 0.75), (15.4, 29 * s + spread * 1.42, 24.6 * long, 0.5), (14.4, 28.8 * s + spread * 1.4, 21.4 * long, 0.08)], TOOTH, hand)
        m.limb([(9.4, 27.2 * s, 34, 1.1), (12.4, 25.2 * s, 33, 0.9)], HIDE, hand)
        spike(m, [(12.4, 25.2 * s, 33, 0.8), (14.8, 24.6 * s, 30.8, 0.08)], TOOTH, hand)
        for f, side, z, tall in ((-1, 12, 61.4, 9), (-1.6, 15.6, 60, 7.4), (-1, 8.6, 62.4, 6)):  # spikes on the shoulders
            spike(m, [(f, side * s, z, 1.7), (f - 2, (side + 2) * s, z + tall * 0.55, 1.1), (f - 1, (side + 2.6) * s, z + tall, 0.1)])

    both(trunk)
    both(wing(m))
    neck = m.limb([(-1, 0, 60, 4.6), (2, 0, 64, 4), (3, 0, 67, 3.8)], HIDE)
    both(lambda s: m.limb([(5.4, 1 * s, 60, 0.9), (5.6, 2.6 * s, 66, 0.8)], HIDE, neck))  # sinews
    skull(m)


def wing(m):
    def draw(s):
        root, elbow, wrist = (-5, 5 * s, 57), (-9, 17 * s, 66), (-9, 30 * s, 84)
        tips = [(-9, 60 * s, 92), (-11, 63 * s, 62), (-13, 52 * s, 37), (-13, 36 * s, 24), (-9, 13 * s, 32)]
        web = m.new_part()
        for a, b in zip(tips, tips[1:]):
            m.skin((wrist, a, b), WEB, web)
        m.skin((wrist, tips[-1], elbow), WEB, web)
        m.skin((elbow, tips[-1], root), WEB, web)
        bone = m.limb([(*root, 3), (*elbow, 2.3), (*wrist, 2)], HIDE)
        m.ball(wrist, 2.5, HIDE, bone)
        for tip in tips[:-1]:
            knee = tuple((a * 0.55 + b * 0.45) for a, b in zip(wrist, tip))
            m.limb([(wrist[0], wrist[1], wrist[2], 1.6), (knee[0] + 1, knee[1], knee[2] + 0.8, 1.15), (*tip, 0.55)], HIDE, bone)
            m.ball(knee, 1.45, HIDE, bone)
            spike(m, [(*tip, 0.6), (tip[0], tip[1] + (tip[1] - wrist[1]) * 0.07, tip[2] + (tip[2] - wrist[2]) * 0.07 - 1, 0.08)], TOOTH)
        spike(m, [(-8, 30 * s, 86, 1.7), (-6, 28.6 * s, 91, 1.2), (-2, 25 * s, 95.4, 0.12)], TOOTH)

    return draw


def skull(m):
    head = m.limb([(1.5, 0, 70.6, 5), (4.4, 0, 70.4, 4.7)], HIDE)
    m.limb([(6, 0, 68.4, 3.2), (9.4, 0, 66.9, 2.3), (11, 0, 66.2, 1.7)], HIDE, head)  # the muzzle
    m.limb([(6.4, 0, 72.6, 1.3), (9.6, 0, 69.3, 0.8), (11.6, 0, 67.4, 0.6)], HIDE, head)  # a ridge along it
    mouth = m.limb([(5.4, -1.8, 63.6, 2), (7.4, 0, 63.4, 2.3), (5.4, 1.8, 63.6, 2)], GUMS[:2])

    def half(s):
        m.limb([(9.6, 0.9 * s, 69.5, 1), (8.4, 3 * s, 71.4, 1.3), (5, 5.2 * s, 73.8, 1.3)], HIDE, head)  # the brow
        m.limb([(8.6, 2.6 * s, 67, 1.3), (6, 4.6 * s, 67.6, 1.7), (2.4, 5.2 * s, 67.6, 1.8)], HIDE, head)  # the cheek
        m.limb([(1.6, 4.4 * s, 66.6, 1.8), (4, 4 * s, 62.8, 1.7), (8.4, 1.8 * s, 60.4, 1.3), (9.4, 0, 60.2, 1.3)], HIDE)  # the jaw
        for f, side, z, r in ((9.5, 2, 69.2, 0.62), (8.4, 3.35, 70.1, 0.55), (6.9, 4.7, 71.4, 0.45)):
            m.ball((f, side * s, z), r, VOID[1:], head)
        for n in range(5):  # the teeth
            a = 0.12 + n * 0.30
            f, side = 6 + 4.8 * math.cos(a), 3.3 * math.sin(a)
            spike(m, [(f, side * s, 65.6, 0.55), (f + 0.3, side * s, 65.4 - (3.2 if n == 1 else 1.9), 0.08)], TOOTH, mouth)
            spike(m, [(f - 0.8, side * 0.9 * s, 61, 0.5), (f - 0.6, side * 0.9 * s, 61 + (2.6 if n == 2 else 1.6), 0.08)], TOOTH, mouth)
        # The crown: horns that sweep out and up.
        ringed = {"rings": (3, HORN[1:3])}
        spike(m, [(0, 3.8 * s, 73.4, 2.1), (-2, 9.6 * s, 76.6, 2), (-2, 14.6 * s, 82.6, 1.6), (1, 16.4 * s, 90, 0.9), (4, 14.6 * s, 96.4, 0.1)], **ringed)
        spike(m, [(1.4, 2.2 * s, 74.8, 1.7), (-1, 5 * s, 81, 1.5), (0, 6.6 * s, 88, 0.9), (3, 5.6 * s, 94.6, 0.1)], **ringed)
        spike(m, [(0, 5 * s, 70.6, 1.5), (-2, 9.6 * s, 71, 1.2), (-1, 13 * s, 74, 0.6), (1, 14 * s, 77.4, 0.08)])
        spike(m, [(3.4, 4.2 * s, 63.4, 1), (3.6, 7 * s, 60.6, 0.6), (5, 7.8 * s, 57.6, 0.08)])

    both(half)
    spike(m, [(3.6, 0, 74.6, 1.4), (2, 0, 80, 1), (4, 0, 86, 0.1)])


def jaws(m, hide, light, throat, eyes, horned):
    """A brute that is mostly mouth."""
    both(lambda s: m.limb([(-9, 9 * s, 14, 7), (-4, 12 * s, 7, 5), (-3, 12 * s, 2, 4)], hide))
    body = m.limb([(-10, 0, 21, 11), (-3, 0, 27, 13), (2, 0, 30, 12)], hide)
    m.ball((7, 0, 25), 9.4, throat, m.new_part())

    def row(high, low, reach, wide, colors, part, thick):
        for n in range(24):
            a, b = (-1.35 + 2.7 * (n + k) / 24 for k in (0, 1))
            m.limb([(8 + reach * math.cos(t), wide * math.sin(t), high + (low - high) * abs(math.sin(t)) ** 2, thick) for t in (a, b)], colors, part)

    # The upper half of the head, wide and flat, and the jaw that has fallen open.
    skull = m.limb([(5, -10, 33, 5.4), (12, -6, 36, 5.6), (14, 0, 36.8, 5.8), (12, 6, 36, 5.6), (5, 10, 33, 5.4)], hide)
    chin = m.limb([(4, -11.4, 21, 4), (11, -9.4, 15, 4), (17.4, -4.6, 12, 4), (19, 0, 11.4, 4.2), (17.4, 4.6, 12, 4), (11, 9.4, 15, 4), (4, 11.4, 21, 4)], hide)
    m.limb([(12, -8.6, 12.4, 2.4), (18, -3, 9, 2.6), (18, 3, 9, 2.6), (12, 8.6, 12.4, 2.4)], light, chin)
    row(32.6, 29.6, 11, 11, GUMS, skull, 1.5)
    row(15.6, 20.6, 11.6, 11.4, GUMS, chin, 1.5)
    for n in range(13):
        a = -1.22 + 2.44 * n / 12
        f, s, edge = 8 + 11.6 * math.cos(a), 11.4 * math.sin(a), abs(math.sin(a)) ** 2
        long = 8.6 if n in (3, 9) else 5.6 if n % 2 else 4.2
        spike(m, [(f, s, 32.4 - 3 * edge, 1.25), (f + 0.7, s * 0.99, 32 - 3 * edge - long * 0.55, 0.85), (f - 0.4, s * 0.95, 32 - 3 * edge - long, 0.1)], TOOTH, skull)
        long = 8 if n in (2, 10) else 5 if n % 2 == 0 else 3.6
        spike(m, [(f + 0.4, s * 1.02, 15.4 + 5 * edge, 1.25), (f + 1.2, s * 1.03, 16 + 5 * edge + long * 0.55, 0.85), (f + 0.2, s, 16 + 5 * edge + long, 0.1)], TOOTH, chin)

    def half(s):
        m.limb([(19.2, 1.2 * s, 37.4, 1.7), (16.8, 5.6 * s, 40, 2.2), (11, 10 * s, 41.6, 2.2)], hide, skull)  # the brow
        m.ball((18.7, 4 * s, 37.2), 1.05, eyes, skull)
        if not horned:
            m.ball((16.2, 7.4 * s, 38), 0.8, eyes, skull)
        m.ball((20, 1.3 * s, 35.6), 0.8, hide[:1], skull)
        for f, side, z, tall in ((-3, 5, 39, 9), (-9, 6, 33, 8), (-1, 11, 38, 7), (-13, 3, 28, 7), (2, 2.4, 41, 6)):
            spike(m, [(f, side * s, z, 1.8), (f - 3, (side + 1.6) * s, z + tall * 0.6, 1.1), (f - 4, (side + 2) * s, z + tall, 0.1)], HORN if horned else light)
        if horned:
            spike(m, [(6, 8 * s, 40, 3.4), (2, 15 * s, 43.4, 3.3), (3, 21.4 * s, 49, 2.7), (8, 24 * s, 56.6, 1.9), (14.6, 22.4 * s, 63, 1), (18.6, 20 * s, 66, 0.1)], rings=(3, HORN[1:3]))
        else:  # fins that stand out behind the jaw
            for n, (side, z) in enumerate(((22, 40), (24, 33), (22, 26))):
                spike(m, [(1, 11 * s, 33 - n * 3, 1.2), (-2, (side - 4) * s, z - 1, 0.7), (-4, side * s, z + 1, 0.1)], light)
                if n:
                    m.skin(((1, 11 * s, 33 - n * 3), (-4, side * s, z + 1), (-4, (22, 24)[n - 1] * s, (40, 33)[n - 1] + 1)), hide[1:5])
        for f, side, z in ((13, 10.6, 17), (18, 6, 12.6), (6, 12.6, 22)):
            spike(m, [(f, side * s, z, 1.3), (f + 1.6, (side + 2) * s, z - 2, 0.7), (f + 2, (side + 2.6) * s, z - 4.6, 0.08)], HORN, chin)
        # An arm it leans on.
        arm = m.limb([(0, 14 * s, 34, 7), (1, 18 * s, 29, 6.6), (3, 21 * s, 21, 5)], hide)
        m.ball((4.6, 18.6 * s, 26), 4.4, hide, arm)
        m.limb([(3, 21 * s, 21, 4.8), (8, 21.4 * s, 14, 6), (12, 20.4 * s, 7, 4.6), (14, 20 * s, 4.4, 4.4)], hide, arm)
        spike(m, [(0, 24 * s, 21, 1.8), (-4, 27 * s, 23, 1.1), (-7, 28 * s, 26.6, 0.1)], HORN, arm)
        for n, spread in enumerate((-4, -1.4, 1.4, 4)):
            m.limb([(15.6, 20 * s + spread * 0.8, 4.4, 1.9), (19, 20 * s + spread * 1.15, 3.6, 1.6)], hide, arm)
            spike(m, [(19, 20 * s + spread * 1.15, 3.8, 1.35), (22, 20 * s + spread * 1.3, 3, 0.9), (24.6, 20 * s + spread * 1.35, 0.4, 0.1)], TOOTH, arm)

    both(half)


def infernal(m):
    jaws(m, ASH, EMBER[2:], LAVA, COAL, True)


def abyssal(m):
    jaws(m, DEPTH, PALE, ABYSS, ABYSS[1:], False)


GLOWING = {VOID[0], VOID[1], COAL[0], LAVA[0], ABYSS[0], ABYSS[1]}
SCULPTED = {"lord": lord, "infernal": infernal, "abyssal": abyssal}
