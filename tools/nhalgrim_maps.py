"""Draws the island of Nhalgrim: the open country, the eight floors of its prison, and the hall beneath the lair."""

import math

from cave import reachable
from town import TILES, Town

SEA = "water"
WIDTH, HEIGHT = 172, 210
SOLID = {name for name, kind in TILES["objects"].items() if kind.get("blocked")}

# The outline of the island, and of the smaller part in the south-west beyond the river. In pixels of a sketch.
MAIN = [
    (620, 110), (700, 120), (780, 95), (830, 150), (900, 160), (905, 115), (960, 140), (1010, 100), (1100, 100), (1140, 130), (1200, 140), (1270, 210), (1260, 300), (1230, 370), (1200, 410),
    (1150, 420), (1165, 500), (1140, 560), (1235, 600), (1190, 660), (1210, 740), (1160, 760), (1165, 830), (1150, 900), (1225, 930), (1220, 1000), (1140, 1030), (1120, 1120), (1060, 1190),
    (1020, 1260), (950, 1300), (870, 1320), (800, 1350), (770, 1310), (720, 1280), (670, 1300), (640, 1290), (590, 1220), (520, 1150), (440, 1110), (370, 1120), (300, 1130), (215, 1130),
    (240, 1060), (240, 960), (300, 890), (370, 850), (390, 780), (410, 700), (370, 660), (340, 610), (260, 550), (280, 470), (330, 460), (370, 430), (440, 330), (470, 230), (540, 160),
]  # fmt: skip
SOUTH = [
    (205, 1165), (300, 1152), (430, 1170), (520, 1210), (580, 1280), (600, 1310), (540, 1350), (580, 1400), (560, 1400), (500, 1370), (400, 1390), (330, 1400), (220, 1400), (190, 1370),
    (215, 1290), (190, 1250), (210, 1200),
]  # fmt: skip


def at(px, py):
    return round(px / 7 - 17), round(py / 7 - 6)


def within(shape, x, y):
    inside = False
    for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1], strict=True):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return inside


CAMP = (9, 178, 28, 191)  # where the ship lies: safe
SHIP = (4, 193, 9, 204)
HAVEN = (28, 73, 54, 88)  # the walled town in the north-west: safe
PRISON = (54, 101, 73, 111)
PRISON_DOOR = (63, 101)
PRISON_STAIRS = (63, 108)
LAIR = at(1062, 962)
LAIR_HOLE = (LAIR[0] + 5, LAIR[1])
LANDING = (13, 187)  # where the portal of the Crossing leads to
WAY_BACK = (11, 187)
TRADERS = {"camp": (18, 181), "haven": (41, 78)}


def island():
    land = Town(WIDTH, HEIGHT, 7707)
    rng = land.rng
    main, south = ([(px / 7 - 17, py / 7 - 6) for px, py in shape] for shape in (MAIN, SOUTH))
    waves = [(rng.uniform(0.05, 0.16), rng.uniform(0.05, 0.16), rng.uniform(0, 6.3)) for _ in range(6)]
    noise = lambda x, y, k=0: sum(math.sin(a * x * (1 + k * 0.7) + b * y * (1 - k * 0.3) + c + k) for a, b, c in waves) / 6  # noqa: E731
    for y in range(HEIGHT):
        for x in range(WIDTH):
            ragged = 0.9 * math.sin(x * 1.7 + y * 0.6) + 0.7 * math.sin(y * 2.1 - x * 0.8)
            if not (within(main, x + ragged, y + ragged * 0.7) or within(south, x + ragged, y + ragged * 0.7)):
                land.ground[y][x] = SEA
                continue
            n = noise(x, y) + 0.25 * noise(x, y, 3)
            valley = y > at(0, 895)[1]
            land.ground[y][x] = ("gravel" if n > 0.16 else "cracked" if n > -0.12 else "dark_dirt") if valley else ("dark_dirt" if n > 0.1 else "gravel" if n > -0.2 else "mud")
    is_land = lambda x, y: 0 <= x < WIDTH and 0 <= y < HEIGHT and land.ground[y][x] != SEA  # noqa: E731
    for y in range(2, HEIGHT - 2):  # a rocky shore
        for x in range(2, WIDTH - 2):
            if is_land(x, y) and not all(is_land(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)):
                land.ground[y][x] = "gravel"
                if rng.random() < 0.4:
                    land.objects[y][x] = rng.choice(("dark_rock", "rock", "dark_rock", "boulder"))

    def line(points, half, put):
        """Everything within `half` tiles of a line through these points of the sketch."""
        spots = [(px / 7 - 17, py / 7 - 6) for px, py in points]
        for (ax, ay), (bx, by) in zip(spots, spots[1:], strict=False):
            for i in range(round(math.dist((ax, ay), (bx, by)) * 2) + 1):
                t = i / max(1, round(math.dist((ax, ay), (bx, by)) * 2))
                cx, cy = ax + (bx - ax) * t, ay + (by - ay) * t
                for y in range(math.floor(cy - half), math.ceil(cy + half) + 1):
                    for x in range(math.floor(cx - half), math.ceil(cx + half) + 1):
                        if 1 <= x < WIDTH - 1 and 1 <= y < HEIGHT - 1 and math.dist((x, y), (cx, cy)) <= half:
                            put(x, y)

    def water(x, y):
        land.ground[y][x], land.objects[y][x] = SEA, ""

    def cliff(x, y):
        if land.ground[y][x] != SEA:
            land.ground[y][x], land.objects[y][x] = "gravel", "crag_wall"

    def void(x, y):
        land.ground[y][x], land.objects[y][x] = "", ""

    def path(x, y):
        if land.ground[y][x] not in ("", SEA) and land.objects[y][x] != "castle_wall":
            land.ground[y][x], land.objects[y][x] = "pebbles", ""

    # The river, the cliffs that part the ruined city from the valley, and the two black ravines.
    line([(185, 1140), (300, 1141), (430, 1140), (520, 1180), (600, 1255), (665, 1325)], 2.2, water)
    line([(372, 812), (480, 830), (600, 872), (692, 902)], 1.8, cliff)
    line([(895, 902), (1000, 880), (1100, 886), (1175, 896)], 1.8, cliff)
    for px, py, rx, ry in ((525, 275, 5, 6), (545, 330, 5, 4), (470, 390, 5, 4), (440, 450, 6, 5), (400, 495, 5, 3)):
        cx, cy = at(px, py)
        for y in range(cy - ry - 1, cy + ry + 2):
            for x in range(cx - rx - 1, cx + rx + 2):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1 + 0.3 * math.sin(x * 2.3 + y * 1.7):
                    void(x, y)
    # The valley: ridges that run from the south-west to the north-east, with ways through them.
    for k, (px, py) in enumerate(((330, 960), (400, 1000), (470, 1040), (540, 1085), (600, 1130), (650, 1180), (700, 1225), (770, 1260), (860, 1270), (940, 1240), (560, 960), (640, 1000), (720, 1050), (800, 1100), (880, 1130))):
        length = 70 + (k * 37) % 60
        line([(px - length * 0.45, py + length * 0.5), (px - 8, py + 8)], 1.0, cliff)
        line([(px + 26, py - 30), (px + 26 + length * 0.4, py - 30 - length * 0.42)], 1.0, cliff)

    # The great wall, with its gate.
    left, right = at(690, 902), at(897, 902)
    gate = at(792, 902)
    for x in range(left[0] - 1, right[0] + 2):
        for y in (left[1], left[1] + 1):
            land.ground[y][x], land.objects[y][x] = "slabs", "castle_wall"
    land.gate(gate[0] - 3, gate[1] - 2, gate[0] + 2, gate[1] + 3, "slabs", upright=True, roof="black")

    # The lair: a green hollow, open to the west.
    cx, cy = LAIR
    for y in range(cy - 9, cy + 10):
        for x in range(cx - 18, cx + 19):
            d = ((x - cx) / 15) ** 2 + ((y - cy) / 6.5) ** 2
            if d < 1.0:
                land.ground[y][x], land.objects[y][x] = "wild_grass", ""
            elif d < 1.45:
                land.ground[y][x], land.objects[y][x] = "gravel", "crag_wall"
    for x in range(cx - 20, cx - 10):
        for y in range(cy, cy + 3):
            land.ground[y][x], land.objects[y][x] = "wild_grass", ""

    # A volcano in the east of the city.
    vx, vy = at(1030, 745)
    for y in range(vy - 9, vy + 10):
        for x in range(vx - 10, vx + 11):
            d = math.dist((x * 0.92, y), (vx * 0.92, vy)) + 0.6 * math.sin(x * 1.9 + y)
            if d < 3.4:
                land.ground[y][x], land.objects[y][x] = "magma", ""
            elif d < 8.5:
                land.ground[y][x] = "scorched" if d < 6.8 else "obsidian"
                land.objects[y][x] = "dark_rock" if d > 7.6 and rng.random() < 0.45 else ""

    # The cistern in the north-east: basins between broken pillars.
    qx, qy = at(1050, 215)
    land.clear("slabs", qx - 13, qy - 6, qx + 13, qy + 7)
    for bx in (-9, 0, 9):
        for by in (-3, 4):
            land.fill("shallows", qx + bx - 3, qy + by - 1, qx + bx + 3, qy + by + 1)
            land.fill(SEA, qx + bx - 1, qy + by, qx + bx + 1, qy + by)
    for x in range(qx - 13, qx + 14, 4):
        for y in (qy - 6, qy + 7):
            land.objects[y][x] = rng.choice(("pillar", "tall_pillar", "pillar", "dark_pillar"))

    # Pits of the old mines.
    mx, my = at(1010, 470)
    for dx, dy in ((-9, -2), (2, -4), (9, 3), (-3, 5)):
        for y in range(my + dy - 3, my + dy + 4):
            for x in range(mx + dx - 4, mx + dx + 5):
                d = math.dist((x, y), (mx + dx, my + dy))
                if is_land(x, y) and d < 3.8:
                    land.ground[y][x], land.objects[y][x] = "cave", "" if d < 2.6 or rng.random() < 0.6 else rng.choice(("rust_rock", "dark_rock", "crate", "log_pile"))

    ruins(land, rng)
    haven(land)
    camp(land)
    prison_house(land)

    # Roads, which also open whatever stands in the way.
    road = [LANDING, (19, 186), (24, 184), at(300, 1300), at(300, 1175), at(300, 1108), at(300, 1040), at(420, 960), at(560, 905), (left[0] + 6, left[1] + 7), (gate[0], gate[1] + 6)]
    roads = [
        road, [(gate[0], gate[1] + 6), (gate[0], gate[1] - 8), at(770, 760), at(700, 700), at(560, 690), (HAVEN[2] + 6, 81), (HAVEN[2] + 1, 81)],
        [at(560, 690), (PRISON_DOOR[0], PRISON_DOOR[1] - 5), (PRISON_DOOR[0], PRISON_DOOR[1] - 1)],
        [at(770, 760), at(840, 640), at(900, 560), at(1000, 540), at(1010, 440), at(1040, 330), at(1050, 275)], [at(900, 560), at(930, 700), at(960, 800)],
        [(gate[0], gate[1] + 6), at(860, 1000), at(930, 975), (cx - 19, cy + 1), (cx - 9, cy + 1)], [at(860, 1000), at(900, 1110), at(990, 1190)], [at(700, 700), at(690, 560), at(720, 400), at(700, 260), at(720, 170)],
        [at(720, 400), at(880, 330), at(1000, 250)], [at(420, 960), at(560, 1040), at(700, 1130), at(820, 1200)], [at(860, 1000), at(700, 1130)],
    ]  # fmt: skip
    for stops in roads:
        for a, b in zip(stops, stops[1:], strict=False):
            for i in range(math.dist(a, b).__ceil__() * 2 + 1):
                t = i / (math.dist(a, b).__ceil__() * 2 or 1)
                x, y = round(a[0] + (b[0] - a[0]) * t + 0.7 * math.sin(i * 0.22)), round(a[1] + (b[1] - a[1]) * t)
                for ox in (0, 1):
                    for oy in (0, 1):
                        inside = any(x1 <= x + ox <= x2 and y1 <= y + oy <= y2 for x1, y1, x2, y2 in (HAVEN, PRISON, CAMP))
                        if not inside and not (gate[0] - 3 <= x + ox <= gate[0] + 2 and gate[1] - 2 <= y + oy <= gate[1] + 3):
                            if land.ground[y + oy][x + ox] == SEA and stops is road:
                                land.ground[y + oy][x + ox] = "planks"
                            else:
                                path(x + ox, y + oy)
    bx = at(300, 0)[0]  # the bridge
    for y in range(at(0, 1100)[1], at(0, 1190)[1]):
        for x in range(bx - 1, bx + 3):
            if land.ground[y][x] in (SEA, "planks"):
                land.ground[y][x], land.objects[y][x] = "planks", ""

    decorate(land, rng)
    there = reachable(land, LANDING)
    # What nobody can get to is rock, so that nothing is ever put there.
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if land.ground[y][x] not in ("", SEA) and land.objects[y][x] not in SOLID and (x, y) not in there:
                land.objects[y][x] = "crag_wall" if land.roofs[y][x] == "" else "crate"
    return land, there


def ruins(land, rng):
    """What is left of the city: broken houses along streets that nobody sweeps."""
    x1, y1, x2, y2 = *at(565, 440), *at(905, 850)
    built = []
    for _ in range(900):
        w, h = rng.randrange(6, 12), rng.randrange(6, 10)
        x, y = rng.randrange(x1, x2 - w), rng.randrange(y1, y2 - h)
        if any(x <= bx2 + 2 and bx1 <= x + w + 2 and y <= by2 + 2 and by1 <= y + h + 2 for bx1, by1, bx2, by2 in (*built, (*PRISON[:2], PRISON[2], PRISON[3]), HAVEN)):
            continue
        if any(land.ground[b][a] in ("", SEA) or land.objects[b][a] for b in range(y, y + h + 1) for a in range(x, x + w + 1)):
            continue
        built.append((x, y, x + w, y + h))
        walls, floor = rng.choice((("sandstone", "brown_tiles"), ("stone", "mossy_cobble"), ("brick", "grey_tiles"), ("ashlar", "slabs"), ("prison", "old_boards")))
        whole = rng.random() < 0.3  # some still have their roof
        door = (x + w // 2, y + h)
        land.house((x, y, x + w, y + h), [door], walls, floor, rng.choice(("board", "slate", "brown")) if whole else None)
        if whole:
            land.objects[y + 1][x + 1] = rng.choice(("bone_heap", "crate", "barrel"))
            continue
        for b in range(y, y + h + 1):
            for a in range(x, x + w + 1):
                if (a in (x, x + w) or b in (y, y + h)) and rng.random() < 0.3:
                    land.objects[b][a] = ""
                    land.ground[b][a] = floor
                elif x < a < x + w and y < b < y + h and rng.random() < 0.12:
                    land.objects[b][a] = rng.choice(("small_stones", "bones", "rock", "bone_heap", "flat_stones"))


def haven(land):
    """The last town of the island, behind its own wall."""
    x1, y1, x2, y2 = HAVEN
    land.clear("gravel", x1 - 1, y1 - 1, x2 + 2, y2 + 1)
    land.fill("flagstone", x1 + 1, 80, x2, 82)
    land.fill("cobble", 36, 77, 46, 84)
    land.town_wall(x1, y1, x2, y2, "slate")
    land.gate(x2 - 2, 79, x2 + 1, 83, "flagstone", upright=False, walls="slate", roof="black")
    land.house((29, 74, 35, 79), [(35, 77)], "brick", "stone_brick", "slate", (("depot", 1, 1), ("depot", 2, 3), ("depot", 3, 1), ("knight_statue", 5, 4)))
    land.house((37, 74, 45, 79), [(41, 79)], "timber", "dark_planks", "brown", (("stove", 7, 1), ("cabinet", 2, 1), ("table", 6, 3), ("chair", 7, 3), ("keg", 1, 3)), chimney=(44, 76))
    land.house((47, 74, 52, 78), [(49, 78)], "stone", "planks", "thatch", (("straw_bed", 1, 2), ("straw_bed", 3, 2), ("chest", 4, 1)))
    land.house((29, 83, 35, 87), [(32, 83)], "stone", "planks", "thatch", (("straw_bed", 1, 2), ("small_table", 3, 3), ("barrel", 5, 1)))
    land.house((47, 83, 53, 87), [(49, 83)], "brick", "brick_floor", "slate", (("fire_basin", 5, 2), ("crate", 1, 2), ("log_stack", 5, 3)), chimney=(52, 85))
    land.house((38, 84, 44, 87), [(41, 84)], "timber", "old_boards", "board", (("straw_bed", 1, 2), ("chest", 5, 2)))
    for name, spots in {"lamp": ((37, 82), (46, 82), (37, 80)), "brazier": ((50, 79),), "stall_blue": ((45, 83),), "well": ((41, 81),), "crate_stack": ((46, 75),), "banner": ((36, 78),)}.items():
        for x, y in spots:
            if not land.objects[y][x]:
                land.objects[y][x] = name


def camp(land):
    """Tents, a palisade and the ship that brought everybody here."""
    x1, y1, x2, y2 = CAMP
    land.clear("dark_dirt", x1, y1, x2, y2)
    sx1, sy1, sx2, sy2 = SHIP
    for y in range(sy1, sy2 + 1):
        for x in range(sx1, sx2 + 1):
            land.ground[y][x], land.objects[y][x] = "planks", ""
            if x in (sx1, sx2) or y == sy2:
                land.objects[y][x] = "panel_wall"
    for x in (sx1, sx2):
        for y in (sy1, sy1 + 1):
            land.objects[y][x] = "panel_wall"
    for y in range(y2 - 1, sy1 + 1):  # the gangway
        for x in range(sx1 + 2, sx1 + 5):
            land.ground[y][x], land.objects[y][x] = "planks", ""
    land.objects[sy2 - 2][sx1 + 1], land.objects[sy2 - 2][sx1 + 3], land.objects[sy1 + 4][sx2 - 1] = "crate", "barrel", "crate_stack"
    land.house((20, 178, 26, 182), [(23, 182)], "timber", "old_boards", "thatch", (("straw_bed", 1, 2), ("straw_bed", 3, 2), ("chest", 5, 1)))
    land.house((10, 178, 15, 182), [(15, 180)], "timber", "old_boards", "board", (("depot", 1, 1), ("depot", 3, 1), ("depot", 1, 3)))
    for name, spots in {"campfire_spit": ((19, 185),), "crate": ((17, 180), (25, 187)), "barrel": ((16, 183), (26, 188)), "cart": ((23, 190),), "log_pile": ((21, 188),), "lamp": ((17, 189), (27, 184)), "cushion": ((21, 185), (18, 187))}.items():
        for x, y in spots:
            if not land.objects[y][x]:
                land.objects[y][x] = name


def prison_house(land):
    """The part of the prison that can be seen."""
    x1, y1, x2, y2 = PRISON
    land.clear("gravel", x1 - 2, y1 - 3, x2 + 2, y2 + 1)
    land.fill("slabs", x1 - 1, y1 - 3, x2 + 1, y1 - 1)
    land.house(PRISON, [PRISON_DOOR, (PRISON_DOOR[0] + 1, y1)], "prison", "grey_tiles", "black", (
        ("bars_wall", 3, 3), ("bars_wall", 3, 4), ("bars_wall", 3, 5), ("skull_heap", 1, 4), ("bone_heap", 17, 2), ("brazier", 6, 2), ("brazier", 13, 2), ("desk", 15, 6), ("chair", 16, 6), ("reaper_statue", 6, 8), ("reaper_statue", 13, 8),
    ))  # fmt: skip
    land.objects[PRISON_STAIRS[1]][PRISON_STAIRS[0]] = "stairs_down"
    for x in (x1 + 3, x2 - 3):
        land.objects[y1 - 2][x] = "guard_statue"


def decorate(land, rng):
    """Dead trees, bones and rocks, thicker or thinner from place to place. Never where they could block a way."""
    bones_from = at(860, 1000)
    for y in range(3, HEIGHT - 3):
        for x in range(3, WIDTH - 3):
            if land.roofs[y][x] or any(x1 - 1 <= x <= x2 + 1 and y1 - 1 <= y <= y2 + 1 for x1, y1, x2, y2 in (CAMP, HAVEN, PRISON, SHIP)):
                continue
            around = [(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            if any(land.ground[b][a] in ("", SEA, "planks", "pebbles", "slabs", "magma") or land.objects[b][a] in SOLID for a, b in around) or land.objects[y][x]:
                continue
            graveyard = x > bones_from[0] and y > bones_from[1]
            luck = rng.random()
            if land.ground[y][x] == "wild_grass":
                if luck < 0.1:
                    land.objects[y][x] = rng.choice(("fern", "tall_grass", "toadstools", "purple_mushroom", "giant_mushroom"))
            elif luck < (0.09 if graveyard else 0.035):
                land.objects[y][x] = rng.choice(("great_ribs", "bone_heap", "skull_heap", "bone_heap", "great_ribs") if graveyard else ("dead_tree", "bare_tree", "boulder", "slate_rock", "dead_tree", "bone_heap"))
            elif luck < 0.12:
                land.objects[y][x] = rng.choice(("bones", "small_stones", "flat_stones"))


# -------------------------------------------------------------------- prison
# One plan for all floors, as (x1, y1, x2, y2) in tiles. Every floor is turned or mirrored another way.

PLAN_W, PLAN_H = 110, 101
ROOMS = [
    (10, 4, 97, 7), (10, 4, 14, 91), (95, 4, 98, 89), (10, 86, 97, 89), (30, 4, 33, 89), (30, 43, 97, 46), (63, 4, 66, 46), (52, 46, 55, 89),  # corridors
    (18, 11, 25, 17), (20, 6, 23, 12), (19, 21, 25, 31), (15, 24, 19, 27), (19, 37, 25, 47), (15, 40, 19, 43), (19, 52, 25, 63), (15, 56, 19, 59), (19, 68, 25, 79), (15, 71, 19, 74),  # cells in the west
    (38, 12, 40, 36), (56, 12, 58, 36), (38, 12, 58, 14), (38, 34, 58, 36), (44, 17, 53, 31), (46, 7, 49, 18), (34, 22, 44, 25), (53, 22, 62, 25), (47, 31, 50, 43),  # the ring
    (72, 13, 90, 36), (79, 7, 82, 13), (79, 36, 82, 43), (67, 22, 72, 25), (90, 22, 95, 25),  # the great cage
    (38, 52, 46, 63), (38, 68, 46, 79), (60, 52, 73, 63), (60, 68, 73, 79), (78, 52, 90, 63), (78, 68, 90, 79),  # cells in the south
    (33, 56, 38, 59), (46, 56, 60, 59), (33, 71, 38, 74), (46, 71, 60, 74), (90, 56, 95, 59), (90, 71, 95, 74),
    (98, 40, 106, 48), (4, 85, 11, 89), (74, 89, 81, 95),  # landings, and a store room
]  # fmt: skip
CAGE = (76, 17, 86, 32)
DOWN, UP = (103, 44), (6, 87)  # stairs, on the two landings
BESIDE_DOWN, BESIDE_UP = (101, 44), (8, 87)
THRONE = (48, 24)  # where a warden waits
CELLS = [
    (22, 14, 2), (22, 26, 3), (22, 42, 3), (22, 57, 4), (22, 73, 4), (48, 13, 5), (48, 35, 5), (74, 24, 3), (88, 24, 3), (81, 24, 4), (42, 57, 3), (42, 73, 3), (66, 57, 4), (66, 73, 4), (84, 57, 4), (84, 73, 4),
    (45, 5, 6), (80, 5, 6), (96, 20, 5), (96, 65, 5), (32, 30, 5), (32, 65, 5), (54, 66, 5), (70, 87, 6), (45, 45, 5), (80, 45, 5), (12, 50, 5), (12, 20, 5), (78, 92, 2),
]  # fmt: skip


def turned(turn, x, y):
    """One of the eight ways to lay the plan."""
    if turn & 1:
        x = PLAN_W - 1 - x
    if turn & 2:
        y = PLAN_H - 1 - y
    return (y, x) if turn & 4 else (x, y)


def prison(floor, turn, theme):
    """`theme`: ground, another ground, walls, what lies about."""
    ground, second, walls, things = theme
    width, height = (PLAN_H, PLAN_W) if turn & 4 else (PLAN_W, PLAN_H)
    cave = Town(width, height, 8800 + floor)

    def box(x1, y1, x2, y2):
        (ax, ay), (bx, by) = turned(turn, x1, y1), turned(turn, x2, y2)
        return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)

    for room in ROOMS:
        cave.room(*box(*room), ground)
    cave.patch(second, 0.12)
    cave.room(*box(44, 17, 53, 31), "red_carpet")
    for landing in ((98, 40, 106, 48), (4, 85, 11, 89)):
        cave.room(*box(*landing), "slabs")
    cave.wall(walls, ground)
    x1, y1, x2, y2 = CAGE
    bars = [(x, y) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1) if x in (x1, x2) or y in (y1, y2)]
    cave.put("bars_wall", *(turned(turn, x, y) for x, y in bars if x not in (80, 81, 82) and y not in (23, 24, 25)))
    for x, y in ((25, 22), (25, 31), (25, 37), (25, 47)):
        cave.objects[turned(turn, x, y)[1]][turned(turn, x, y)[0]] = "bars_wall"
    cave.put("stairs_up", turned(turn, *UP))
    cave.put("stairs_down" if floor < 8 else "reaper_statue", turned(turn, *DOWN))
    cave.put("brazier", *(turned(turn, x, y) for x, y in ((45, 18), (52, 18), (45, 30), (52, 30), (99, 41), (99, 47), (10, 86))))
    keep = [turned(turn, *spot) for spot in (DOWN, UP, BESIDE_DOWN, BESIDE_UP, THRONE, *((x, y) for x, y, _ in CELLS))]
    cave.scatter(things, 0.045, keep)
    there = reachable(cave, turned(turn, *BESIDE_UP))
    assert set(keep) - {turned(turn, *DOWN)} <= there, (floor, set(keep) - there)
    lost = {(x, y) for y in range(height) for x in range(width) if cave.ground[y][x] and cave.objects[y][x] not in SOLID} - there
    assert not lost, (floor, sorted(lost)[:5])
    return cave, box


# ------------------------------------------------------------ the last hall

HALL_WIDTH, HALL_HEIGHT = 60, 72
HALL_IN, HALL_OUT, HALL_LORD = (30, 63), (30, 66), (30, 22)


def hall():
    """A round hall beneath the lair, with a gate room where nothing follows."""
    cave = Town(HALL_WIDTH, HALL_HEIGHT, 6661)
    cave.chamber(30, 24, 22, 19, "scorched")
    cave.chamber(30, 24, 17, 14, "obsidian")
    cave.chamber(30, 24, 8, 7, "dark_tiles")
    cave.room(27, 42, 33, 58, "dark_tiles")
    cave.room(22, 58, 38, 67, "slabs")
    for x, y in ((16, 14), (44, 14), (13, 26), (47, 26), (18, 36), (42, 36)):
        for b in range(y - 1, y + 2):
            for a in range(x - 1, x + 2):
                if cave.ground[b][a]:
                    cave.ground[b][a] = "magma"
    cave.wall("slate_wall", "obsidian")
    cave.put("dark_pillar", (21, 18), (39, 18), (19, 29), (41, 29), (26, 36), (34, 36))
    cave.put("skull_heap", (24, 9), (36, 9), (28, 45), (32, 50))
    cave.put("great_ribs", (25, 13), (38, 34))
    cave.put("fire_basin", (27, 56), (33, 56), (24, 60), (36, 60))
    cave.put("depot", (24, 65), (36, 65))
    cave.put("portal", HALL_OUT)
    there = reachable(cave, HALL_IN)
    assert HALL_LORD in there
    return cave
