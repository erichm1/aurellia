"""A picture of its own for each spell that make_icons.py does not draw itself. One function each, named after the spell."""

import math

from make_menu import outlined
from PIL import Image, ImageDraw

T = 32
WHITE, DARK = (255, 255, 255), (24, 18, 22)
RED, RED_LIGHT, RED_DARK = (214, 48, 46), (255, 128, 108), (134, 22, 30)
GOLD, GOLD_LIGHT, GOLD_DARK = (240, 184, 52), (255, 236, 150), (160, 102, 24)
GREEN, GREEN_LIGHT, GREEN_DARK = (84, 176, 66), (164, 228, 108), (38, 102, 42)
BLUE, BLUE_LIGHT, BLUE_DARK = (66, 142, 226), (164, 218, 255), (30, 72, 148)
STEEL, STEEL_LIGHT, STEEL_DARK = (156, 164, 178), (228, 234, 242), (88, 94, 108)
VIOLET, VIOLET_LIGHT, VIOLET_DARK = (150, 84, 214), (212, 166, 255), (74, 34, 122)
WOOD, WOOD_LIGHT, WOOD_DARK = (146, 94, 48), (194, 140, 80), (90, 56, 30)
SKIN, SKIN_LIGHT, SKIN_DARK = (234, 176, 120), (255, 214, 166), (170, 108, 64)
FIRE, FIRE_LIGHT = (242, 116, 34), (255, 222, 96)


def around(x, y, r, degrees):
    return x + r * math.cos(math.radians(degrees)), y + r * math.sin(math.radians(degrees))


def dot(d, x, y, r, fill):
    d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def cross(d, x, y, r, fill):
    d.rectangle((x - r, y - r // 3, x + r, y + r // 3), fill=fill)
    d.rectangle((x - r // 3, y - r, x + r // 3, y + r), fill=fill)


def heart(d, x, y, r, fill=RED, light=RED_LIGHT):
    h = r // 2
    dot(d, x - h, y - h, h, fill)
    dot(d, x + h, y - h, h, fill)
    d.polygon([(x - r, y - h + 1), (x + r, y - h + 1), (x + r - 1, y + 1), (x, y + r), (x - r + 1, y + 1)], fill=fill)
    d.line((x - r + 2, y - h - 1, x - h, y - r + 2), fill=light)


def leaf(d, x, y, degrees, size=9, fill=GREEN, light=GREEN_LIGHT):
    tip, a, b = around(x, y, size, degrees), around(x, y, size * 0.62, degrees - 38), around(x, y, size * 0.62, degrees + 38)
    d.polygon([(x, y), a, tip, b], fill=fill)
    d.line((x, y, *around(x, y, size - 2, degrees)), fill=light)


def arrow(d, x1, y1, x2, y2, shaft=WOOD_LIGHT, head=STEEL_LIGHT, feather=RED):
    """Points at the second place."""
    way = math.degrees(math.atan2(y2 - y1, x2 - x1))
    d.line((x1, y1, x2, y2), fill=shaft, width=2)
    d.polygon([around(x2, y2, 3, way), around(x2, y2, 4, way + 130), around(x2, y2, 4, way - 130)], fill=head)
    for side in (140, -140):
        d.line((x1, y1, *around(x1, y1, 4, way + side)), fill=feather, width=2)


def flame(d, x, y, r, outer=FIRE, inner=FIRE_LIGHT):
    """Stands on (x, y)."""
    d.polygon([(x - r, y - r), (x - r + 1, y - 2 * r), (x - r // 2, y - 3 * r // 2), (x, y - 3 * r), (x + r // 2, y - 3 * r // 2), (x + r - 1, y - 2 * r), (x + r, y - r), (x + r // 2, y), (x - r // 2, y)], fill=outer)
    d.polygon([(x - r // 2, y - r // 2), (x, y - 3 * r // 2), (x + r // 2, y - r // 2), (x, y)], fill=inner)


def fist(d, x, y, size=12, fill=SKIN, light=SKIN_LIGHT, dark=SKIN_DARK):
    d.rounded_rectangle((x, y, x + size, y + size - 2), 2, fill=fill)
    d.line((x + 1, y, x + size - 1, y), fill=light)
    for i in range(1, 4):
        d.line((x + i * size // 4, y + 1, x + i * size // 4, y + size // 2), fill=dark)
    d.line((x + 1, y + size // 2 + 1, x + size * 2 // 3, y + size // 2 + 1), fill=dark)


def cloud(d, x, y, fill=STEEL_LIGHT, shade=STEEL):
    for dx, dy, r in ((-6, 1, 4), (0, -2, 5), (6, 1, 4)):
        dot(d, x + dx, y + dy, r, fill)
    d.rectangle((x - 7, y + 2, x + 7, y + 5), fill=fill)
    d.line((x - 8, y + 5, x + 8, y + 5), fill=shade)


# --------------------------------------------------------------- healing


def renew(d):
    leaf(d, 7, 26, -45, 25)
    d.line((6, 27, 9, 24), fill=GREEN_DARK, width=2)
    cross(d, 23, 23, 4, WHITE)


def second_wind(d):
    heart(d, 19, 17, 8)
    for y, x in ((10, 6), (15, 3), (20, 6)):
        d.line((x, y, x + 5, y), fill=STEEL_LIGHT, width=2)


def field_dressing(d):
    d.line((8, 24, 24, 8), fill=(236, 206, 164), width=9)
    dot(d, 8, 24, 4, (236, 206, 164))
    dot(d, 24, 8, 4, (236, 206, 164))
    d.polygon([(16, 9), (23, 16), (16, 23), (9, 16)], fill=(255, 244, 222))
    cross(d, 16, 16, 3, RED)
    for x, y in ((7, 23), (9, 26), (22, 7), (25, 9)):
        d.point((x, y), fill=WOOD)


def inner_peace(d):
    for degrees, size in ((-165, 12), (-15, 12), (-135, 13), (-45, 13)):
        leaf(d, 16, 23, degrees, size, (232, 120, 170), (255, 190, 216))
    leaf(d, 16, 23, -90, 16, (255, 176, 206), WHITE)
    d.line((7, 26, 25, 26), fill=BLUE_LIGHT, width=2)


def iron_resolve(d):
    d.polygon([(6, 5), (26, 5), (25, 18), (16, 28), (7, 18)], fill=STEEL)
    d.polygon([(6, 5), (16, 5), (16, 28), (7, 18)], fill=STEEL_LIGHT)
    cross(d, 16, 14, 6, RED)


def deep_mending(d):
    heart(d, 16, 16, 11)
    d.line((18, 6, 14, 12, 18, 17, 15, 25), fill=RED_DARK, width=2)
    for y in (9, 14, 19):
        d.line((12, y + 1, 20, y - 1), fill=(255, 244, 222))


def greater_mend(d):
    d.pieslice((7, 0, 25, 20), 0, 180, fill=GOLD)
    d.ellipse((7, 6, 25, 13), fill=GOLD_DARK)
    d.ellipse((9, 7, 23, 12), fill=BLUE_LIGHT)
    d.line((10, 14, 12, 17), fill=GOLD_LIGHT, width=2)
    d.rectangle((15, 19, 17, 25), fill=GOLD_DARK)
    d.rectangle((10, 25, 22, 27), fill=GOLD)
    cross(d, 16, 5, 3, WHITE)


def greater_renew(d):
    d.pieslice((5, 20, 27, 36), 180, 360, fill=WOOD)
    d.line((16, 21, 16, 9), fill=GREEN_DARK, width=2)
    leaf(d, 16, 17, -150, 12)
    leaf(d, 16, 14, -30, 12)
    leaf(d, 16, 10, -90, 8)
    for x, y in ((7, 7), (25, 5), (26, 18)):
        cross(d, x, y, 2, GOLD_LIGHT)


def mantra_of_healing(d):
    for i in range(12):
        x, y = around(16, 15, 10, i * 30 - 90)
        dot(d, x, y, 2, GOLD if i % 3 else RED)
    d.line((16, 26, 16, 29), fill=RED, width=2)
    cross(d, 16, 15, 4, WHITE)


# ----------------------------------------------------------------- haste


def swift_feet(d):
    d.polygon([(11, 6), (18, 6), (18, 18), (26, 21), (27, 25), (11, 25)], fill=WOOD)
    d.line((12, 7, 12, 24), fill=WOOD_LIGHT)
    d.rectangle((11, 25, 27, 26), fill=WOOD_DARK)
    d.rectangle((11, 6, 18, 8), fill=GOLD)
    for i in range(3):
        d.line((11, 12 + i * 3, 3 + i * 2, 8 + i * 4), fill=WHITE, width=2)


def flowing_step(d):
    for x, y in ((6, 15), (19, 5)):
        d.ellipse((x, y, x + 7, y + 7), fill=SKIN)
        d.ellipse((x + 1, y + 6, x + 6, y + 12), fill=SKIN)
        for i in range(4):
            dot(d, x + i * 2 + 0.5, y - 1 + abs(i - 1) // 2, 1, SKIN_LIGHT)
    d.arc((9, 14, 27, 30), 330, 100, fill=BLUE_LIGHT, width=2)


def quicken(d):
    for y in (4, 25):
        d.rectangle((7, y, 25, y + 2), fill=GOLD)
    d.polygon([(9, 7), (23, 7), (17, 16), (23, 24), (9, 24), (15, 16)], fill=BLUE_LIGHT)
    d.polygon([(11, 10), (21, 10), (16, 16)], fill=GOLD_LIGHT)
    d.polygon([(16, 18), (21, 24), (11, 24)], fill=GOLD_LIGHT)


def battle_rush(d):
    d.polygon([(5, 21), (8, 24), (18, 20), (26, 10), (21, 5), (14, 14)], fill=(238, 222, 186))
    d.line((8, 23, 18, 18, 25, 10), fill=WOOD_LIGHT)
    d.polygon([(19, 6), (22, 3), (29, 11), (25, 12)], fill=GOLD)
    d.line((13, 15, 17, 19), fill=GOLD_DARK, width=2)
    for box in ((20, 14, 28, 22), (17, 13, 31, 27)):
        d.arc(box, 0, 80, fill=RED_LIGHT, width=2)


def gale_step(d):
    for y, x1, x2 in ((6, 5, 27), (11, 7, 25), (16, 10, 22), (21, 12, 20), (26, 15, 18)):
        d.ellipse((x1, y - 2, x2, y + 2), fill=STEEL_LIGHT if y % 2 else GREEN_LIGHT)
        d.arc((x1, y - 2, x2, y + 2), 0, 180, fill=GREEN_DARK)


def time_warp(d):
    dot(d, 16, 16, 12, GOLD)
    dot(d, 16, 16, 9, (240, 236, 250))
    for i in range(12):
        d.point(around(16, 16, 8, i * 30), fill=VIOLET_DARK)
    d.line((16, 16, 16, 9), fill=VIOLET_DARK, width=2)
    d.line((16, 16, 21, 19), fill=VIOLET, width=2)
    d.arc((6, 6, 26, 26), 190, 260, fill=GOLD_LIGHT)


def wild_stride(d):
    d.ellipse((9, 15, 23, 27), fill=WOOD_LIGHT)
    for x, y in ((4, 11), (9, 4), (17, 4), (22, 11)):
        d.ellipse((x, y, x + 6, y + 8), fill=WOOD_LIGHT)
        d.line((x + 3, y - 2, x + 3, y), fill=WHITE)
    d.ellipse((12, 18, 18, 22), fill=(230, 184, 128))


def wind_walk(d):
    cloud(d, 17, 10, WHITE, BLUE_LIGHT)
    for y, x1, x2 in ((19, 5, 24), (23, 9, 28), (27, 4, 18)):
        d.line((x1, y, x2, y), fill=BLUE_LIGHT, width=2)
        d.point((x2 + 1, y - 1), fill=BLUE_LIGHT)


def spirit_burst(d):
    for i in range(8):
        d.polygon([around(16, 16, 14 if i % 2 == 0 else 11, i * 45), around(16, 16, 7, i * 45 + 14), around(16, 16, 7, i * 45 - 14)], fill=BLUE)
    dot(d, 16, 16, 7, BLUE_LIGHT)
    dot(d, 16, 16, 4, WHITE)


# -------------------------------------------------------------- ultimates


def world_cleaver(d):
    d.line((16, 6, 16, 27), fill=WOOD_LIGHT, width=3)
    for side in (-1, 1):
        d.polygon([(16 + 2 * side, 9), (16 + 9 * side, 5), (16 + 11 * side, 12), (16 + 9 * side, 19), (16 + 2 * side, 15)], fill=STEEL)
        d.line((16 + 9 * side, 5, 16 + 11 * side, 12, 16 + 9 * side, 19), fill=WHITE, width=1)
    d.rectangle((14, 9, 18, 15), fill=RED)


def undying_will(d):
    flame(d, 16, 21, 6)
    heart(d, 16, 20, 7)


def shield_of_ages(d):
    d.polygon([(8, 6), (24, 6), (24, 18), (16, 27), (8, 18)], fill=GOLD_DARK)
    d.polygon([(10, 8), (22, 8), (22, 17), (16, 24), (10, 17)], fill=BLUE_DARK)
    for i in range(8):
        d.line((16, 14, *around(16, 14, 6, i * 45)), fill=GOLD)
    dot(d, 16, 14, 3, GOLD_LIGHT)


def thousand_cuts(d):
    for x1, y1, x2, y2 in ((8, 20, 20, 6), (10, 25, 26, 8), (17, 26, 26, 16)):
        d.polygon([(x1, y1), ((x1 + x2) / 2 - 2, (y1 + y2) / 2 - 2), (x2, y2), ((x1 + x2) / 2 + 1, (y1 + y2) / 2 + 1)], fill=STEEL_LIGHT)
    d.line((8, 10, 24, 22), fill=RED, width=2)


def heartseeker(d):
    heart(d, 16, 17, 9)
    arrow(d, 6, 25, 24, 8, GOLD_LIGHT, WHITE, GREEN_LIGHT)
    d.line((12, 19, 15, 17), fill=RED_DARK, width=2)


def golden_volley(d):
    d.arc((2, 5, 22, 27), 290, 70, fill=WOOD_LIGHT, width=3)
    d.line((15, 6, 9, 16, 15, 26), fill=WHITE)
    arrow(d, 9, 16, 25, 16, GOLD, GOLD_LIGHT, GOLD)


def skyfall(d):
    cloud(d, 16, 10, (150, 156, 180), STEEL_DARK)
    for x, y in ((9, 22), (16, 25), (23, 22)):
        d.line((x, 16, x, y), fill=GOLD_LIGHT, width=2)
        d.polygon([(x - 2, y - 1), (x + 3, y - 1), (x, y + 3)], fill=RED_LIGHT)


def second_spring(d):
    d.line((16, 26, 16, 15), fill=GREEN_DARK, width=2)
    leaf(d, 16, 25, -150, 9)
    leaf(d, 16, 25, -30, 9)
    d.polygon([(10, 6), (13, 9), (16, 4), (19, 9), (22, 6), (22, 13), (19, 17), (13, 17), (10, 13)], fill=(240, 96, 150))
    d.line((12, 9, 12, 13), fill=(255, 190, 216))


def singularity(d):
    d.ellipse((4, 11, 28, 21), fill=VIOLET)
    d.ellipse((6, 13, 26, 19), fill=VIOLET_LIGHT)
    dot(d, 16, 16, 6, (8, 4, 14))
    d.arc((9, 9, 23, 23), 180, 360, fill=FIRE_LIGHT, width=1)
    d.arc((4, 10, 28, 21), 20, 160, fill=VIOLET_LIGHT, width=2)


def meteor(d):
    for x, y, color in ((25, 5, RED), (27, 10, FIRE), (20, 4, FIRE)):
        d.polygon([(x, y), (9, 15), (17, 23)], fill=color)
    d.polygon([(23, 8), (11, 16), (16, 21)], fill=FIRE_LIGHT)
    dot(d, 12, 20, 6, (112, 78, 66))
    dot(d, 10, 18, 2, (164, 122, 100))
    dot(d, 14, 22, 1, (70, 44, 40))


def absolute_zero(d):
    for x, top, w, color in ((9, 13, 3, BLUE), (23, 12, 3, BLUE), (16, 4, 4, BLUE_LIGHT)):
        d.polygon([(x, top), (x + w, top + 5), (x + w - 1, 26), (x - w + 1, 26), (x - w, top + 5)], fill=color)
        d.line((x - 1, top + 3, x - 1, 24), fill=WHITE)


def prism_wave(d):
    d.line((4, 18, 12, 16), fill=WHITE, width=2)
    for i, color in enumerate((RED, GOLD, GREEN_LIGHT, BLUE, VIOLET_LIGHT)):
        d.line((18, 14 + i, 28, 9 + i * 3), fill=color, width=2)
    d.polygon([(15, 6), (23, 23), (7, 23)], fill=BLUE_LIGHT)
    d.polygon([(15, 10), (20, 21), (10, 21)], fill=(226, 244, 255))


def wrath_of_the_wild(d):
    fur, light = (122, 128, 118), (196, 202, 186)
    d.polygon([(7, 5), (13, 10), (19, 10), (25, 5), (26, 16), (20, 23), (16, 27), (12, 23), (6, 16)], fill=fur)
    d.polygon([(16, 13), (20, 21), (16, 26), (12, 21)], fill=light)
    for side in (-1, 1):
        d.polygon([(16 + 3 * side, 16), (16 + 7 * side, 13), (16 + 6 * side, 17)], fill=GREEN_LIGHT)
    d.rectangle((15, 23, 17, 25), fill=DARK)


def world_tree(d):
    d.polygon([(14, 14), (18, 14), (18, 22), (23, 27), (9, 27), (14, 22)], fill=WOOD)
    for x, y, r in ((9, 12, 5), (23, 12, 5), (16, 8, 6), (16, 14, 4)):
        dot(d, x, y, r, GREEN)
    for x, y in ((8, 10), (15, 5), (22, 10)):
        d.line((x, y, x + 3, y), fill=GREEN_LIGHT)
    for x, y in ((11, 14), (17, 11), (24, 14)):
        d.rectangle((x, y, x + 1, y + 1), fill=GOLD_LIGHT)


def mountain_rises(d):
    d.polygon([(4, 25), (11, 12), (18, 25)], fill=(110, 92, 76))
    d.polygon([(9, 25), (18, 5), (28, 25)], fill=(146, 122, 98))
    d.polygon([(18, 5), (28, 25), (19, 25)], fill=(104, 84, 68))
    d.polygon([(18, 5), (22, 13), (19, 11), (17, 14), (14, 13)], fill=WHITE)


def miracle(d):
    d.ellipse((8, 4, 24, 10), outline=GOLD, width=2)
    d.polygon([(16, 8), (18, 16), (26, 18), (18, 20), (16, 28), (14, 20), (6, 18), (14, 16)], fill=GOLD_LIGHT)
    dot(d, 16, 18, 2, WHITE)


def dragons_fist(d):
    flame(d, 16, 27, 8, RED, FIRE)
    fist(d, 10, 13, 12)


def hundred_hands(d):
    for i, top in enumerate((9, 6, 7, 10)):
        d.rounded_rectangle((9 + i * 4, top, 11 + i * 4, 20), 1, fill=SKIN)
        d.point((10 + i * 4, top), fill=SKIN_LIGHT)
    d.rounded_rectangle((9, 15, 23, 26), 3, fill=SKIN)
    d.line((9, 21, 5, 16), fill=SKIN, width=3)
    d.arc((12, 17, 22, 25), 180, 300, fill=SKIN_DARK)


def perfect_harmony(d):
    dot(d, 16, 16, 10, WHITE)
    d.pieslice((6, 6, 26, 26), 90, 270, fill=DARK)
    dot(d, 16, 11, 5, WHITE)
    dot(d, 16, 21, 5, DARK)
    dot(d, 16, 11, 1, DARK)
    dot(d, 16, 21, 1, WHITE)


def heavens_kick(d):
    d.polygon([(19, 3), (9, 17), (15, 17), (11, 28), (24, 13), (17, 13), (22, 4)], fill=GOLD)
    d.line((18, 5, 11, 16, 17, 16), fill=WHITE)


def cataclysm(d):
    for x1, x2 in ((13, 9), (16, 16), (19, 23)):
        d.line((x1, 12, x2, 5), fill=FIRE_LIGHT, width=2)
        dot(d, x2, 5, 1, RED_LIGHT)
    d.polygon([(12, 12), (20, 12), (28, 26), (4, 26)], fill=(98, 72, 64))
    d.polygon([(12, 12), (20, 12), (18, 17), (19, 22), (15, 19), (13, 16)], fill=FIRE)
    d.line((14, 13, 18, 13), fill=FIRE_LIGHT)


def hail_of_arrows(d):
    for x, y in ((14, 6), (21, 9), (27, 13)):
        arrow(d, x, y, x - 6, y + 12, GOLD_LIGHT, WHITE, RED)


def inferno(d):
    flame(d, 9, 26, 5, RED, FIRE)
    flame(d, 23, 26, 5, RED, FIRE)
    flame(d, 16, 27, 7)


def natures_fury(d):
    for r, start in ((11, 200), (7, 20), (3, 200)):
        d.arc((16 - r, 16 - r, 16 + r, 16 + r), start, start + 230, fill=GREEN_LIGHT, width=2)
    for degrees in (10, 130, 250):
        x, y = around(16, 16, 9, degrees)
        leaf(d, x, y, degrees + 70, 8, GREEN, WHITE)


def thousand_fists(d):
    for i in range(5):
        x, y = around(16, 16, 8, i * 72 - 90)
        fist(d, round(x) - 3, round(y) - 3, 7)


# ----------------------------------------------------------- necromancers

BONE, BONE_LIGHT, BONE_DARK = (222, 212, 184), (255, 250, 232), (140, 126, 98)
GHOST, GHOST_LIGHT = (120, 226, 170), (214, 255, 226)


def skull(d, x, y, r, fill=BONE, light=BONE_LIGHT, eyes=DARK):
    d.ellipse((x - r, y - r, x + r, y + r - 1), fill=fill)
    d.rectangle((x - r // 2, y + r // 2, x + r // 2, y + r + 1), fill=fill)
    d.arc((x - r + 1, y - r + 1, x + r - 1, y + r - 2), 190, 280, fill=light)
    e = max(1, r // 3)
    for side in (-1, 1):
        d.ellipse((x + side * r // 2 - e, y - e + 1, x + side * r // 2 + e, y + e + 1), fill=eyes)
    for i in range(-1, 2):
        d.line((x + i * r // 3, y + r - 1, x + i * r // 3, y + r + 1), fill=DARK)


def bone(d, x1, y1, x2, y2, width=3, fill=BONE, light=BONE_LIGHT):
    d.line((x1, y1, x2, y2), fill=fill, width=width)
    way = math.degrees(math.atan2(y2 - y1, x2 - x1))
    for x, y, turned in ((x1, y1, 180), (x2, y2, 0)):
        for side in (45, -45):
            dot(d, *around(x, y, 2, way + turned + side), 2, fill)
    d.line((x1, y1 - 1, x2, y2 - 1), fill=light)


def hand(d, x, y, fill=BONE, light=BONE_LIGHT, dark=BONE_DARK):
    """A hand of bones that comes up out of the ground."""
    d.line((x, y + 12, x, y + 5), fill=dark, width=4)
    d.line((x, y + 12, x, y + 5), fill=fill, width=2)
    d.ellipse((x - 4, y, x + 4, y + 7), fill=fill)
    for degrees, length in ((-165, 7), (-120, 10), (-92, 11), (-64, 10), (-20, 7)):
        d.line((x, y + 3, *around(x, y + 3, length, degrees)), fill=fill, width=2)
        dot(d, *around(x, y + 3, length, degrees), 1, light)


def bone_dart(d):
    d.polygon([(27, 5), (17, 9), (22, 15)], fill=BONE_LIGHT)
    d.line((8, 24, 22, 10), fill=BONE, width=4)
    d.line((8, 23, 22, 9), fill=BONE_LIGHT)
    for x, y in ((5, 20), (10, 27), (4, 27)):
        dot(d, x, y, 2, BONE_DARK)


def raise_skeleton(d):
    d.pieslice((3, 21, 29, 35), 180, 360, fill=(82, 58, 40))
    hand(d, 16, 9)
    d.line((5, 25, 27, 25), fill=(128, 94, 62))


def grave_mend(d):
    heart(d, 16, 14, 9, GHOST, GHOST_LIGHT)
    bone(d, 9, 26, 23, 26)
    cross(d, 16, 13, 3, WHITE)


def shadow_walk(d):
    for i, shade in enumerate(((52, 38, 84), (96, 74, 150), (168, 142, 226))):
        x = 5 + i * 6
        d.polygon([(x + 4, 6), (x + 9, 10), (x + 8, 25), (x + 4, 22), (x, 26), (x + 1, 11)], fill=shade)
    for x in (19, 23):
        d.point((x, 12), fill=WHITE)


def corpse_explosion(d):
    for i in range(8):
        d.polygon([around(16, 16, 14, i * 45), around(16, 16, 7, i * 45 - 18), around(16, 16, 7, i * 45 + 18)], fill=GREEN if i % 2 else GREEN_LIGHT)
    skull(d, 16, 15, 7)


def flay(d):
    for i in range(3):
        d.arc((3 + i * 6, -4 + i, 21 + i * 6, 34 + i), 110, 220, fill=RED if i != 1 else RED_LIGHT, width=3)
    for x, y in ((24, 21), (27, 26), (22, 27)):
        dot(d, x, y, 2, RED_DARK)


def raise_mage(d):
    d.polygon([(16, 2), (25, 13), (26, 29), (6, 29), (7, 13)], fill=VIOLET_DARK)
    d.line((16, 3, 24, 13, 25, 28), fill=VIOLET)
    skull(d, 16, 14, 6, eyes=VIOLET_LIGHT)
    dot(d, 26, 7, 3, VIOLET_LIGHT)
    dot(d, 26, 7, 1, WHITE)


def soul_harvest(d):
    d.line((7, 28, 22, 6), fill=WOOD_LIGHT, width=2)
    d.polygon([(25, 8), (22, 3), (14, 2), (6, 7), (3, 14), (10, 9), (18, 8)], fill=STEEL_LIGHT)
    heart(d, 23, 21, 6, GHOST, GHOST_LIGHT)


def ghost_stride(d):
    d.ellipse((13, 4, 27, 18), fill=GHOST)
    d.polygon([(13, 11), (27, 11), (26, 26), (22, 22), (19, 27), (15, 22), (6, 27)], fill=GHOST)
    for x in (18, 23):
        dot(d, x, 11, 1, DARK)
    for y, x in ((8, 5), (14, 3), (20, 5)):
        d.line((x, y, x + 6, y), fill=GHOST_LIGHT, width=2)


def revive(d):
    d.rounded_rectangle((8, 5, 24, 28), 7, fill=STEEL_DARK)
    d.rounded_rectangle((9, 6, 22, 28), 6, fill=STEEL)
    for r, color in ((6, GREEN_DARK), (4, GHOST), (2, GHOST_LIGHT)):
        dot(d, 16, 15, r, color)
    d.line((16, 13, 16, 3), fill=GHOST_LIGHT, width=2)
    d.polygon([(16, 1), (12, 6), (20, 6)], fill=GHOST_LIGHT)
    d.line((5, 28, 27, 28), fill=GREEN, width=2)


def legion(d):
    for x, y, r in ((7, 11, 4), (25, 11, 4), (16, 8, 5)):
        skull(d, x, y, r)
    for x in (6, 16, 26):
        d.line((x, 18, x, 28), fill=BONE, width=2)
        for y in (20, 23):
            d.line((x - 3, y, x + 3, y), fill=BONE_LIGHT)
    d.line((3, 29, 29, 29), fill=GREEN_LIGHT, width=2)


def reapers_toll(d):
    d.arc((3, 3, 29, 29), 150, 60, fill=GHOST, width=3)
    d.line((9, 28, 21, 8), fill=WOOD_LIGHT, width=2)
    d.polygon([(24, 10), (21, 5), (14, 4), (7, 8), (3, 15), (10, 11), (17, 10)], fill=BONE_LIGHT)
    for x, y in ((26, 17), (22, 23), (28, 24)):
        dot(d, x, y, 2, GHOST_LIGHT)


def army_of_the_dead(d):
    d.pieslice((1, 20, 31, 38), 180, 360, fill=(62, 46, 36))
    for x, y in ((8, 12), (24, 12), (16, 6)):
        hand(d, x, y)


def bone_spear(d):
    bone(d, 6, 26, 19, 13, 4)
    d.polygon([(29, 3), (15, 10), (22, 17)], fill=BONE_LIGHT)
    d.line((28, 4, 19, 13), fill=BONE_DARK)
    for degrees in (100, 170):
        d.line((*around(12, 20, 5, degrees), *around(12, 20, 10, degrees)), fill=RED, width=2)


def deaths_bargain(d):
    skull(d, 11, 12, 7)
    heart(d, 22, 21, 7)
    d.line((5, 24, 10, 28), fill=GOLD_LIGHT, width=2)
    d.line((22, 5, 27, 9), fill=GOLD_LIGHT, width=2)


def plague_wind(d):
    for y, size in ((8, 18), (15, 23), (22, 17)):
        d.line((4, y, size, y), fill=GREEN_LIGHT, width=2)
        d.arc((size - 5, y - 7, size + 5, y + 1), 270, 90, fill=GREEN_LIGHT, width=2)
    skull(d, 9, 15, 5, GREEN_LIGHT, WHITE)
    for x, y in ((24, 26), (28, 20), (14, 28)):
        dot(d, x, y, 1, GREEN)


#: What a tile is coloured like, where the spell belongs.
BACKS = {
    "wood": (90, 58, 30), "steel": (62, 66, 78), "red": (96, 24, 26), "fire": (104, 44, 14), "gold": (96, 72, 16),
    "green": (24, 72, 34), "blue": (22, 54, 98), "violet": (58, 28, 92), "teal": (16, 76, 82), "rose": (98, 34, 66), "grave": (44, 58, 48), "dusk": (52, 40, 78),
}  # fmt: skip


def picture(draw, back: str, ring: bool = False) -> Image.Image:
    """With a golden ring for the ultimate spells."""
    color = BACKS[back]
    tile = Image.new("RGBA", (T, T), tuple(c * 6 // 10 for c in color) + (255,))
    d = ImageDraw.Draw(tile)
    d.ellipse((2, 2, 29, 29), fill=color)
    layer = Image.new("RGBA", (T, T))
    draw(ImageDraw.Draw(layer))
    if ring:
        d.ellipse((1, 1, T - 2, T - 2), outline=(246, 214, 110), width=2)
        for x, y in ((16, 1), (30, 16), (16, 30), (1, 16)):
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 236, 170))
    tile.alpha_composite(outlined(layer))
    d.rectangle((0, 0, T - 1, T - 1), outline=tuple(min(255, c + 60) for c in color))
    return tile


#: By the number of the icon in icons.png. Those after 48 came later.
ULTIMATES = {
    20: (world_cleaver, "red"), 21: (undying_will, "steel"), 22: (shield_of_ages, "gold"), 23: (thousand_cuts, "green"),
    24: (heartseeker, "green"), 25: (golden_volley, "gold"), 26: (skyfall, "red"), 27: (second_spring, "teal"),
    28: (singularity, "violet"), 29: (meteor, "red"), 30: (absolute_zero, "blue"), 31: (prism_wave, "violet"),
    32: (wrath_of_the_wild, "green"), 33: (world_tree, "gold"), 34: (mountain_rises, "teal"), 35: (miracle, "rose"),
    40: (dragons_fist, "red"), 41: (hundred_hands, "green"), 42: (perfect_harmony, "teal"), 43: (heavens_kick, "blue"),
    44: (cataclysm, "violet"), 45: (hail_of_arrows, "violet"), 46: (inferno, "fire"), 47: (natures_fury, "violet"), 48: (thousand_fists, "violet"),
    77: (legion, "violet"), 78: (army_of_the_dead, "grave"), 79: (bone_spear, "red"), 80: (deaths_bargain, "rose"), 81: (plague_wind, "teal"),
}  # fmt: skip
LATER = {
    49: (renew, "green"), 50: (second_wind, "steel"), 51: (field_dressing, "green"), 52: (inner_peace, "teal"), 53: (iron_resolve, "red"),
    54: (deep_mending, "wood"), 55: (greater_mend, "violet"), 56: (greater_renew, "teal"), 57: (mantra_of_healing, "blue"),
    58: (swift_feet, "green"), 59: (flowing_step, "teal"), 60: (quicken, "violet"), 61: (battle_rush, "red"), 62: (gale_step, "teal"),
    63: (time_warp, "blue"), 64: (wild_stride, "green"), 65: (wind_walk, "steel"), 66: (spirit_burst, "violet"),
    67: (bone_dart, "dusk"), 68: (raise_skeleton, "grave"), 69: (grave_mend, "grave"), 70: (shadow_walk, "steel"), 71: (corpse_explosion, "red"),
    72: (flay, "dusk"), 73: (raise_mage, "steel"), 74: (soul_harvest, "dusk"), 75: (ghost_stride, "dusk"), 76: (revive, "dusk"), 82: (reapers_toll, "red"),
}  # fmt: skip
