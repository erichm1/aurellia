"""The creatures of the island of Nhalgrim and the training dummy, modelled like those in creatures.py."""

import math

from creatures import BONE, STAND, SWING, humanoid_legs, mirrored, ramp, wings

DEEP = ramp("0a1022", "121c38", "1c2c52", "28406e", "38588c", "5078ac", "76a0cc")
DEEP_BELLY = ramp("28406e", "4a6a94", "7494b4", "a0bccc")
EMBER = ramp("240a08", "42120c", "661c10", "8c2c16", "b0421e", "d0642c", "e88c48")
EMBER_BELLY = ramp("8c2c16", "c05a24", "e88c48", "f8c070")
GUMS = ramp("3c0410", "640a18", "901422", "b82c34")
FANG = ramp("a89a78", "d8ccac", "f6f0dc")
HORN = ramp("1c1614", "3a302a", "5c4e42", "867462", "ac9a84")
IRON = ramp("1c1e22", "30343a", "484e56", "666e78", "8a929c", "b2bac4", "d6dce2")
RUST = ramp("3a1c0e", "5a2e16", "7c4420", "9c5c2c", "bc7a3e")
BRASS = ramp("4a340e", "74561a", "a07c28", "c8a23e", "e8cc70")
COAL = ramp("ff6a14", "ffa42c", "ffe07a")
PALE = ramp("2a2632", "443e4e", "665e70", "8c8494", "b2acb8", "d6d2da")
RAGS = ramp("140e1a", "221828", "34263c", "483650", "5e4a66")
NIGHT = ramp("06040c", "100a1c", "1c1230", "2c1c48", "422a66", "603e8c", "8a60b8")
SICKLY = ramp("1c4a1e", "3a8a30", "72d048", "c8ff8a")
VOID = ramp("3a0a5a", "7a1cb0", "c050f0", "f4c0ff")


def maw(m, step, hide, belly, eyes, horned):
    """A brute that is mostly mouth: it opens from shoulder to shoulder, and walks on its fists as much as on its feet."""
    m.ox, m.oy = 46, 47
    swing, bob = SWING[step], 0 if step == STAND else 1
    gape = 3.5 if step == STAND else 5.5

    def leg(side):
        ahead = swing * side * 5
        lift = 2.2 if ahead > 0 else 0
        part = m.limb([(-7, 6.5 * side, 12, 4.8), (-6 + ahead * 0.6, 7.2 * side, 7 + lift, 4), (-6 + ahead, 7.4 * side, 2.8 + lift, 3.4)], hide)
        for toe in (-2.2, 0, 2.2):
            m.limb([(-3.4 + ahead, 7.4 * side + toe, 2 + lift, 1.2), (-0.8 + ahead, 7.4 * side + toe, 1.2 + lift, 0.7)], FANG, part, rough=0)

    mirrored(leg)
    if horned:  # a tail
        sway = swing * 2.5
        m.limb([(-10, 0, 13, 3.8), (-16, sway * 0.5, 10, 2.8), (-21, sway, 9, 1.9), (-25, sway * 1.4, 12, 1)], hide)
        m.limb([(-25, sway * 1.4, 12, 1.6), (-28, sway * 1.5, 15, 0.6)], HORN)
    back = m.limb([(-9, 0, 15 + bob, 8), (-2, 0, 19 + bob, 10.5), (3, 0, 21 + bob, 10)], hide, rough=0.8)
    # The mouth: the jaw hangs below, the skull above, and all is red in between.
    m.limb([(5, -4.5, 17 + bob, 6), (5, 4.5, 17 + bob, 6)], GUMS, back, rough=0.3)
    jaw = m.new_part()
    m.limb([(6, -7, 10.5 + bob - gape * 0.4, 3.6), (11, -4, 9 + bob - gape * 0.5, 3.8), (12.5, 0, 8.6 + bob - gape * 0.5, 3.9), (11, 4, 9 + bob - gape * 0.5, 3.8), (6, 7, 10.5 + bob - gape * 0.4, 3.6)], belly, jaw, rough=0.4)
    skull = m.new_part()
    m.limb([(4, -7, 25 + bob + gape * 0.3, 4.6), (9, -3.6, 26 + bob + gape * 0.4, 5), (10, 0, 26.6 + bob + gape * 0.4, 5.2), (9, 3.6, 26 + bob + gape * 0.4, 5), (4, 7, 25 + bob + gape * 0.3, 4.6)], hide, skull, rough=0.7)
    if m.face:
        for i, side in enumerate((-6.4, -3.9, -1.3, 1.3, 3.9, 6.4)):
            f = 13.6 - abs(side) * 0.55
            m.limb([(f, side, 21.6 + bob + gape * 0.4, 1.35), (f + 0.6, side, 17.4 + bob + (i % 2) * 1.4, 0.6)], FANG, skull, rough=0)
            m.limb([(f + 1.6, side, 11.4 + bob - gape * 0.4, 1.3), (f + 1.2, side, 15.6 + bob - (i % 2) * 1.4 - gape * 0.2, 0.6)], FANG, jaw, rough=0)
        for side in (-1, 1):
            m.ball((13.4, 4.2 * side, 29.6 + bob + gape * 0.4), 1.7, eyes, skull, rough=0)
            if not horned:
                m.ball((11, 6.6 * side, 31 + bob + gape * 0.3), 1.2, eyes, skull, rough=0)
    if horned:
        mirrored(lambda side: m.limb([(6, 7 * side, 30 + bob, 2.6), (7, 12 * side, 34 + bob, 2.1), (11, 13.5 * side, 39 + bob, 1.4), (15, 12 * side, 42 + bob, 0.7)], HORN, rings=(3, HORN[:2])))
    for f, s, z in ((-11, 0, 22), (-7, 5, 25), (-7, -5, 25), (-3, 0, 30), (1, 5.5, 31), (1, -5.5, 31)):
        m.limb([(f, s, z + bob, 1.9), (f - 4, s * 1.3, z + (8 if horned else 6) + bob, 0.6)], HORN[1:] if horned else DEEP_BELLY, rough=0.2)

    def arm(side):
        ahead = -swing * side * 5.5
        lift = 2 if ahead > 0 else 0
        part = m.limb([(1, 11 * side, 24 + bob, 4.8), (4 + ahead * 0.5, 15 * side, 14 + lift, 3.9), (6 + ahead, 14.5 * side, 5.4 + lift, 4)], hide, rough=0.8)
        for toe in (-2.6, 0, 2.6):
            m.limb([(9 + ahead, 14.5 * side + toe, 4 + lift, 1.4), (12.6 + ahead, 14.5 * side + toe, 1.4 + lift, 0.7)], FANG, part, rough=0)

    mirrored(arm)


def abyssal_maw(m, step):
    maw(m, step, DEEP, DEEP_BELLY, ramp("0a6a5a", "30f0c8", "d0fff0"), horned=False)


def infernal_maw(m, step):
    maw(m, step, EMBER, EMBER_BELLY, COAL, horned=True)


def robotron(m, step):
    """A guard that somebody built: a boiler on two legs, with a hammer for one hand and a claw for the other."""
    m.ox, m.oy = 47, 48
    swing, bob = SWING[step], 0 if step == STAND else 0.8

    def leg(side):
        ahead = swing * side * 5.5
        lift = 2.5 if ahead > 0 else 0
        part = m.limb([(0, 5.6 * side, 13, 2.6), (ahead * 0.6 + 1, 6 * side, 8 + lift * 0.6, 2.2), (ahead, 6 * side, 4 + lift, 2.6)], IRON[:5], rough=0.2)
        m.ball((ahead * 0.5 + 1.6, 6 * side, 8.6 + lift * 0.6), 2.8, BRASS, part, rough=0.2)
        m.limb([(ahead - 2, 6 * side, 2 + lift, 2.7), (ahead + 4, 6 * side, 2 + lift, 2.7)], RUST, part, rough=0.4)

    mirrored(leg)
    m.limb([(0, -4, 14 + bob, 3.4), (0, 4, 14 + bob, 3.4)], IRON[:4], rough=0.2)
    body = m.limb([(0, 0, 19 + bob, 9), (0, 0, 24 + bob, 10), (0, 0, 29 + bob, 9.2)], IRON, rough=0.25)
    for z, r in ((17.5, 9), (30.5, 9.1)):  # hoops around the boiler
        ring = [(math.cos(a * math.pi / 8) * r, math.sin(a * math.pi / 8) * r, z + bob, 1.2) for a in range(17)]
        m.limb(ring, BRASS, body, rough=0.2)
    if m.face:  # the furnace door
        m.limb([(9.6, -2.6, 23 + bob, 2.4), (9.6, 2.6, 23 + bob, 2.4)], IRON[:2], body, rough=0)
        for s, z in ((-2.6, 23.6), (0, 23), (2.6, 23.6), (-1.2, 21.6), (1.4, 21.8)):
            m.ball((11.4, s, z + bob), 1.2, COAL, body, rough=0.4)
        for s in (-6.4, 6.4):
            m.dot((8.4, s, 28 + bob), (240, 220, 150), 5)
    pipe = m.limb([(-7, 5, 30 + bob, 2), (-8, 5, 38 + bob, 2), (-8, 5, 42 + bob, 2.6)], RUST, rough=0.5)
    m.ball((-8, 5, 44 + bob), 1.8, ramp("0c0a0a", "1a1614"), pipe, rough=0)
    head = m.limb([(1, 0, 35 + bob, 5), (2, 0, 38 + bob, 5.2)], IRON[1:], rough=0.2)
    m.limb([(0, 0, 42 + bob, 2.2), (0, 0, 45.5 + bob, 0.9)], BRASS, head, rough=0.2)
    if m.face:
        m.limb([(6.4, -3, 38 + bob, 1.6), (7.4, 0, 38 + bob, 1.7), (6.4, 3, 38 + bob, 1.6)], IRON[:2], head, rough=0)
        for s in (-1, 0, 1):
            m.dot((9, s, 38.4 + bob), (255, 74, 40), 5)
        m.dot((9.2, 0, 39.2 + bob), (255, 200, 140), 5)

    def arm(side):
        ahead = -swing * side * 5
        joint = m.ball((0, 11 * side, 30 + bob), 4, BRASS, rough=0.2)
        part = m.limb([(0, 12 * side, 29 + bob, 2.6), (ahead * 0.5 + 1, 14 * side, 22 + bob, 2.2), (ahead + 3, 13.6 * side, 15 + bob, 2.6)], IRON[:5], joint, rough=0.2)
        if side > 0:
            m.limb([(ahead + 3.5, 13.6 * side, 13 + bob, 2), (ahead + 4, 13.6 * side, 8 + bob, 2)], IRON[:4], part, rough=0.2)
            m.limb([(ahead + 0.5, 13.6 * side, 7 + bob, 3.6), (ahead + 7.5, 13.6 * side, 7 + bob, 3.6)], RUST, rough=0.5)
        else:
            for toe in (-2.6, 0, 2.6):
                m.limb([(ahead + 4, 13.6 * side + toe, 12.5 + bob, 1.6), (ahead + 7, 13.6 * side + toe * 1.3, 9 + bob, 1.4), (ahead + 6, 13.6 * side + toe * 0.7, 5.6 + bob, 0.9)], IRON[2:], part, rough=0.1)

    mirrored(arm)


def husher(m, step):
    """Thin, pale and on all fours, without eyes. It listens."""
    m.ox, m.oy = 45, 47
    swing, bob = SWING[step], 0 if step == STAND else 1
    for f, s, bend in ((9, 6, 4), (9, -6, 4), (-9, 6, -4), (-9, -6, -4)):
        side = 1 if s > 0 else -1
        ahead = swing * side * (1 if f > 0 else -1) * 6
        lift = 2.5 if ahead > 0 else 0
        part = m.limb([(f * 0.8, s * 0.7, 17 + bob, 3), (f + bend + ahead * 0.4, s * 1.9, 20 + lift, 2.1), (f + ahead, s * 1.7, 2.6 + lift, 1.7)], PALE, rough=0.4)
        for toe in (-2, 0, 2):
            m.limb([(f + ahead + 0.5, s * 1.7 + toe * 0.5, 2 + lift, 1), (f + ahead + 4.4, s * 1.7 + toe, 1 + lift, 0.6)], HORN, part, rough=0)
    body = m.limb([(-9, 0, 17 + bob, 5), (-2, 0, 19 + bob, 5.4), (6, 0, 19 + bob, 6)], PALE, rough=0.5)
    m.limb([(-9, 0, 22 + bob, 1), (-4, 0, 24.4 + bob, 1.3), (2, 0, 25 + bob, 1.3), (7, 0, 24.6 + bob, 1)], BONE[3:], body, rings=(3, PALE[:2]), rough=0.2)
    for f in (-5, -1, 3):
        mirrored(lambda side, f=f: m.limb([(f, 2 * side, 24 + bob, 0.7), (f + 1, 5.6 * side, 19 + bob, 0.7)], PALE[:3], body, rough=0))
    sway = swing * 2
    m.limb([(-13, 0, 17 + bob, 2.4), (-19, sway, 19, 1.5), (-24, sway * 1.6, 25, 0.8)], PALE[:5])
    head = m.limb([(10, 0, 21 + bob, 4), (14, 0, 22 + bob, 4.6), (18, 0, 20 + bob, 3.6), (21, 0, 18 + bob, 2.4)], PALE[1:], rough=0.3)
    mirrored(lambda side: m.limb([(12, 4 * side, 24 + bob, 1.6), (9, 9 * side, 29 + bob, 1.8), (4, 11 * side, 33 + bob, 0.8)], PALE[1:5], head))  # ears like sails
    if m.face:
        m.limb([(19.6, -2.2, 17 + bob, 1), (22.4, 0, 16.4 + bob, 1), (19.6, 2.2, 17 + bob, 1)], GUMS[:2], head, rough=0)
        for s in (-1.8, 0, 1.8):
            m.dot((23 - abs(s), s, 16.4 + bob), (246, 240, 220), 5)


def warden(m, step):
    """The gaoler of the lower floors: a robe, a cage for a head with a light in it, and chains."""
    m.ox, m.oy = 47, 48
    swing, bob = SWING[step], 0 if step == STAND else 0.8
    hem = [(math.cos(a * math.pi / 7) * 9 + swing * 1.5 * math.cos(a), math.sin(a * math.pi / 7) * 9.5, 3 + (a % 2) * 1.4, 2.4) for a in range(15)]
    robe = m.limb(hem, RAGS[:4], rough=0.8)
    mirrored(lambda side: m.limb([(swing * side * 5 + 2, 4 * side, 2 + (2 if swing * side > 0 else 0), 2.6), (swing * side * 5 + 5, 4 * side, 1.8 + (2 if swing * side > 0 else 0), 2)], IRON[:5]))
    m.limb([(0, 0, 6, 8.6), (0, 0, 14 + bob, 7.6), (0, 0, 23 + bob, 6.6), (0, 0, 30 + bob, 7)], RAGS, robe, rough=0.9)
    mirrored(lambda side: m.limb([(0, 5 * side, 32 + bob, 4), (0, 9 * side, 31 + bob, 3.6)], IRON, rough=0.2))
    if m.face:
        m.limb([(7, -5, 29 + bob, 1), (8.6, 0, 22 + bob, 1.1), (7.6, 4, 15 + bob, 1), (8, 0, 9 + bob, 1)], IRON[3:], rings=(2, IRON[:2]), rough=0)
    m.ball((1, 0, 40 + bob), 4, SICKLY, rough=0.3)
    cage = m.new_part()
    for a in range(8):
        angle = a * math.pi / 4 + 0.2
        c, s = math.cos(angle) * 5.6, math.sin(angle) * 5.6
        m.limb([(1 + c * 0.7, s * 0.7, 35 + bob, 0.8), (1 + c, s, 40 + bob, 0.8), (1 + c * 0.6, s * 0.6, 45 + bob, 0.8)], IRON[2:], cage, rough=0)
    m.limb([(1, 0, 46 + bob, 2.6), (1, 0, 49 + bob, 1.2)], IRON[1:], cage, rough=0.2)

    def arm(side):
        ahead = -swing * side * 4
        part = m.limb([(0, 9 * side, 30 + bob, 3.4), (3 + ahead * 0.6, 12 * side, 24 + bob, 3.2), (7 + ahead, 11.5 * side, 20 + bob, 3.6)], RAGS[1:], rough=0.8)
        m.ball((9.6 + ahead, 11.5 * side, 20 + bob), 2.2, PALE[1:], part)
        if side > 0:
            m.limb([(9.6 + ahead, 11.5 * side, 34 + bob, 1), (9.6 + ahead, 11.5 * side, 6 + bob, 1)], HORN[1:], rough=0.2)
            m.limb([(9.6 + ahead, 11.5 * side, 36 + bob, 2.4), (13 + ahead, 11.5 * side, 40 + bob, 1.2), (9.6 + ahead, 11.5 * side, 43 + bob, 0.7)], IRON[2:], rough=0.1)
        else:
            m.limb([(9.6 + ahead, 11.5 * side, 18 + bob, 1), (10 + ahead + swing, 12 * side, 11 + bob, 1.1), (10 + ahead + swing * 2, 12 * side, 6 + bob, 2.4)], IRON[2:], rings=(2, IRON[:2]), rough=0)

    mirrored(arm)


def nightmare(m, step):
    """The lord of the island: a crown of horns, tattered wings, a hole where the heart was, and six eyes."""
    m.ox, m.oy = 47, 49
    swing, bob = SWING[step], 0 if step == STAND else 1
    m.limb([(-6, 0, 12 + bob, 4.4), (-12, swing * 1.5, 8, 3.4), (-18, swing * 3, 6, 2.4), (-23, swing * 4, 9, 1.4)], NIGHT)
    humanoid_legs(m, step, NIGHT[:6], 15, 5, 4.2, 5.5, FANG[1])
    wings(m, step, (-3, 5, 29 + bob), HORN[1:], NIGHT[2:5], FANG, 15, 14)
    body = m.limb([(0, 0, 16 + bob, 6.8), (0, 0, 23 + bob, 7.4), (1, 0, 30 + bob, 9)], NIGHT, rough=0.6)
    mirrored(lambda side: m.ball((0, 8 * side, 32 + bob), 5, NIGHT, body))
    mirrored(lambda side: m.limb([(0, 9 * side, 36 + bob, 2.2), (-2, 13 * side, 42 + bob, 0.7)], HORN[1:], rough=0.2))
    if m.face:
        m.ball((8.6, 0, 27 + bob), 4, VOID[:2], body, rough=0.4)
        m.ball((10.6, 0, 27 + bob), 2.6, VOID[1:], body, rough=0.4)
        for z in (20, 33):
            mirrored(lambda side, z=z: m.limb([(8, 1.5 * side, z + bob, 0.9), (6.4, 5.4 * side, z + 1 + bob, 0.8)], BONE[4:], body, rough=0))

    def arm(side):
        ahead = -swing * side * 5
        part = m.limb([(1, 11 * side, 31 + bob, 3.8), (3 + ahead * 0.5, 14.5 * side, 22 + bob, 3), (6 + ahead, 14 * side, 14 + bob, 3.2)], NIGHT, rough=0.6)
        for toe in (-2.4, 0, 2.4):
            m.limb([(8 + ahead, 14 * side + toe * 0.7, 12.6 + bob, 1.4), (11 + ahead, 14 * side + toe, 8 + bob, 1), (10 + ahead, 14 * side + toe * 0.8, 4.6 + bob, 0.6)], FANG, part, rough=0)

    mirrored(arm)
    head = m.limb([(4, 0, 38 + bob, 5.4), (7, 0, 38 + bob, 5)], NIGHT[1:], rough=0.5)
    for s, tall in ((0, 11), (4, 9), (-4, 9), (7, 6), (-7, 6)):  # the crown
        m.limb([(2.5, s * 0.8, 42 + bob, 1.7), (1, s * 1.15, 42 + tall * 0.6 + bob, 1.3), (3, s * 1.3, 42 + tall + bob, 0.6)], HORN[1:], head, rough=0.2)
    if m.face:
        for s, z in ((2.2, 40), (4, 38.4), (2, 37.6)):
            mirrored(lambda side, s=s, z=z: m.ball((11.2 - s * 0.3, s * side, z + bob), 0.9, VOID[1:], head, rough=0))
        m.limb([(10.6, -2.4, 34.6 + bob, 0.8), (11.8, 0, 34 + bob, 0.9), (10.6, 2.4, 34.6 + bob, 0.8)], GUMS, head, rough=0)


STRAW = ramp("6a4a14", "8c6820", "b08a30", "ccaa48", "e4c868", "f4e298")
SACK = ramp("4a3420", "6c4e30", "8e6c44", "ac8a5c", "c6a678", "dcc298")
OAKEN = ramp("2e1a0c", "4a2c14", "68401e", "86562a", "a4703a", "c08c52")
ROPE = ramp("4a3a20", "7a6236", "a88c54")
PAINT = ramp("6a1410", "9a221a", "c43a2c", "e05a44")
CHALK = ramp("a89c84", "d0c6ae", "f0e8d4")


STEEL = ramp("20262e", "3a434f", "5a6674", "8492a2", "b4c0cc", "e2eaf0")
CLOTH = ramp("141c44", "202e6a", "30469a", "4862c4", "7088e0", "a4b6f4")
GILT = ramp("5a3a0a", "8c6014", "c08c22", "ecbc48", "ffe490")


def exercise(m, step):
    """For exercise weapons only: padded in blue on a stone foot, with an iron band, a golden target and a helmet without a face. Its arms are bare."""
    m.ox, m.oy, m.lean = 42, 50, (0.3, 0.7)
    swing, lean = SWING[step], SWING[step] * 1.3
    foot = m.limb([(0, 0, 1.5, 9.5), (0, 0, 3, 9.2)], STEEL[:4], rough=0.8)
    m.limb([(0, 0, 4, 6.4), (0, 0, 5.4, 6)], STEEL[1:5], foot, rough=0.8)
    m.limb([(0, 0, 5, 2.8), (0, 0, 14, 2.8)], STEEL[1:], rough=0.3)
    body = m.limb([(0, 0, 14, 7.2), (lean * 0.4, 0, 20, 8.6), (lean * 0.7, 0, 26, 8.6), (lean, 0, 30, 6.4)], CLOTH, rough=0.3)
    for z, r, colors in ((14.4, 7.7, GILT), (20, 9, STEEL[2:]), (29.4, 7.2, GILT)):
        m.limb([(math.cos(a * math.pi / 8) * r + lean * (z - 14) / 16, math.sin(a * math.pi / 8) * r, z, 1.1) for a in range(17)], colors, body, rough=0.3)
    if m.face:
        for i, (r, colors) in enumerate(((5.2, GILT), (3.6, CLOTH[:4]), (1.9, GILT[1:]))):
            m.disc((9.4 + lean * 0.5 + i * 0.6, 0, 26.4), r, colors, body)
    high = 27
    m.limb([(lean * 0.8, -15, high - swing, 1.9), (lean * 0.8, 15, high + swing, 1.9)], STEEL[1:], rough=0.3)
    mirrored(lambda side: m.limb([(lean * 0.8, 8.6 * side, high + swing * side, 3.4), (lean * 0.8, 13.4 * side, high + swing * side, 2.8)], CLOTH, rough=0.3))
    mirrored(lambda side: m.ball((lean * 0.8, 16 * side, high + swing * side), 2.1, GILT))
    neck = lean * 1.1
    head = m.limb([(neck, 0, 34.4, 5.4), (neck, 0, 38, 6), (neck, 0, 41, 4.6)], STEEL[1:], rough=0.2)
    m.limb([(math.cos(a * math.pi / 6) * 5.8 + neck, math.sin(a * math.pi / 6) * 5.8, 35, 1) for a in range(13)], GILT, head, rough=0.3)
    m.limb([(neck - 3, 0, 43.4, 1.3), (neck, 0, 46, 1.6), (neck + 3.4, 0, 44, 1.2)], CLOTH[2:], head, rough=0.6)  # a crest
    if m.face:
        for s in range(-4, 5):  # the slit of the visor
            m.dot((neck + 6, s, 39.4), (12, 14, 20), 9)
        for z in (36.4, 34.8):
            m.dot((neck + 6, 0, z), (12, 14, 20), 9)


def dummy(m, step):
    """A sack of straw on a post, with a shield on one arm and a wooden sword on the other. It sways when it is hit."""
    m.ox, m.oy, m.lean = 42, 50, (0.3, 0.7)
    swing, lean = SWING[step], SWING[step] * 1.5
    for f, s in ((9, 0), (-9, 0), (0, 9), (0, -9)):  # the foot
        m.limb([(0, 0, 1.6, 2.4), (f, s, 1.2, 2.1)], OAKEN, rough=0.4)
    m.limb([(0, 0, 2, 2.6), (0, 0, 13, 2.6)], OAKEN, rough=0.5)
    for a in range(10):  # straw hangs out below
        way = a * math.pi / 5
        m.limb([(math.cos(way) * 4, math.sin(way) * 4.6, 13, 1.7), (math.cos(way) * 6, math.sin(way) * 7, 7.6, 0.8)], STRAW, rough=1.2)
    body = m.limb([(0, 0, 14.5, 7), (lean * 0.4, 0, 20, 8.4), (lean * 0.7, 0, 26, 8.2), (lean, 0, 29, 6)], SACK, rough=0.5)
    for z, r in ((14.6, 7.4), (28.4, 7)):
        m.limb([(math.cos(a * math.pi / 8) * r + lean * (z - 14) / 16, math.sin(a * math.pi / 8) * r, z, 1) for a in range(17)], ROPE, body, rough=0.8)
    if m.face:  # a target on its chest
        for i, (r, colors) in enumerate(((5.6, PAINT), (3.8, CHALK), (2, PAINT))):
            m.disc((9 + lean * 0.5 + i * 0.6, 0, 27.5), r, colors, body)
    high = 26.5
    m.limb([(lean * 0.8, -14, high - swing, 1.8), (lean * 0.8, 14, high + swing, 1.8)], OAKEN, rough=0.4)
    mirrored(lambda side: m.limb([(lean * 0.8, 9 * side, high + swing * side, 2.8), (lean * 0.8, 13.4 * side, high + swing * side, 1.5)], STRAW, rough=1.2))
    neck = lean * 1.1
    head = m.limb([(neck, 0, 34, 5.2), (neck, 0, 37, 5.8), (neck, 0, 39, 4.8)], SACK[1:], rough=0.5)
    m.limb([(math.cos(a * math.pi / 6) * 4.6 + neck, math.sin(a * math.pi / 6) * 4.6, 31.4, 1) for a in range(13)], ROPE, head, rough=0.8)
    for f, s in ((0, 0), (1.4, 2), (-1.4, 1.6), (-1, -2)):  # straw for hair
        m.limb([(neck + f, s, 42.6, 1.3), (neck + f * 2, s * 2.2, 46.6, 0.6)], STRAW[1:], head, rough=1)
    if m.face:
        for side in (-1, 1):  # two crosses for eyes
            for a, b in ((0, 0), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                m.dot((neck + 6, 2.7 * side + a, 42.4 + b), (38, 22, 14), 9)
        for s in range(-3, 4):  # a stitched mouth
            m.dot((neck + 6, s, 38 + (s % 2) * 0.9), (70, 40, 24), 9)
    # A round shield on its left, a wooden sword on its right: they swing as it turns.
    ahead, up = 4 + swing * 2.4, 23 - swing
    shield = m.disc((ahead, -14.5, up), 7.4, OAKEN[1:], rough=0.5)
    for i, (r, colors) in enumerate(((6, PAINT), (2.4, IRON[3:]))):
        m.disc((ahead + 0.8 + i, -14.5, up), r, colors, shield)
    ahead, up = 3 - swing * 3, 24 + swing
    sword = m.limb([(ahead, 14.6, up, 1.3), (ahead, 14.6, up + 4, 1.3)], OAKEN[:4], rough=0.3)
    m.limb([(ahead, 11.6, up + 4.6, 1.2), (ahead, 17.6, up + 4.6, 1.2)], OAKEN[:4], sword, rough=0.3)
    m.limb([(ahead, 14.6, up + 6, 1.8), (ahead + 2, 15, up + 14, 1.7), (ahead + 2.4, 15.1, up + 17, 0.8)], OAKEN[2:], sword, rough=0.3)


NIGHTMARES = {
    "training_dummy": dummy, "exercise_dummy": exercise,
    "abyssal_maw": abyssal_maw, "infernal_maw": infernal_maw, "robotron": robotron, "husher": husher, "chain_warden": warden, "nightmare_lord": nightmare,
}  # fmt: skip
