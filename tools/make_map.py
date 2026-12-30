"""Builds the starter map from scratch.

    server\\.venv\\Scripts\\python tools\\make_map.py --overwrite

The map belongs to the map editor after this, so running it again throws away
every change made there. That is why it asks for --overwrite. Run tools/make_town.py
after it, which builds the town.
"""

import json
import math
import random
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "content" / "maps" / "starter.json"
if TARGET.exists() and "--overwrite" not in sys.argv:
    sys.exit(f"{TARGET} exists. Add --overwrite to replace it, including any edits.")

rng = random.Random(7)
W = H = 96
terrain = [["grass"] * W for _ in range(H)]
objects = [[""] * W for _ in range(H)]


def fill(kind, x1, y1, x2, y2):
    for y in range(y1, y2 + 1):
        for x in range(x1, x2 + 1):
            terrain[y][x] = kind


def blob(kind, cx, cy, rx, ry, rough=0.18):
    """A round patch with an uneven rim."""
    for y in range(max(0, cy - ry - 2), min(H, cy + ry + 3)):
        for x in range(max(0, cx - rx - 2), min(W, cx + rx + 3)):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1 + rng.uniform(-rough, rough):
                terrain[y][x] = kind


def put(name, *spots):
    for x, y in spots:
        objects[y][x] = name


# Woods, dry land and meadows first; everything else goes on top.
for cx, cy, rx, ry in ((10, 33, 10, 11), (9, 62, 9, 10), (28, 12, 9, 8), (52, 86, 12, 8), (10, 88, 9, 7), (57, 12, 8, 8)):
    blob("forest", cx, cy, rx, ry)
for cx, cy, rx, ry in ((20, 47, 7, 5), (48, 68, 8, 5), (47, 20, 7, 5), (80, 47, 7, 5)):
    blob("meadow", cx, cy, rx, ry)

for y in range(H):  # river, winding north to south
    middle = 68 + round(4 * math.sin(y / 9))
    fill("water", middle - 2, y, middle + 2, y)
blob("sand", 25, 77, 12, 8, 0.1)
blob("water", 25, 77, 10, 6, 0.05)

fill("dirt", 4, 47, 91, 48)
fill("dirt", 47, 4, 48, 91)
fill("dirt", 25, 47, 26, 68)
for x in range(W):
    for y in (47, 48):
        if 60 < x < 76 and abs(x - 68 - round(4 * math.sin(y / 9))) <= 3:
            terrain[y][x] = "planks"
fill("cobble", 40, 40, 55, 55)

# Goblin camp in the north-east, graveyard in the south-east, both joined to the road.
blob("dirt", 84, 19, 9, 8, 0.1)
fill("dirt", 83, 27, 84, 46)
fill("dirt", 83, 49, 84, 72)
fill("mossy_cobble", 77, 72, 89, 84)
put("campfire_spit", (84, 19))
put("hay", (79, 14), (88, 14))
put("crate_stack", (91, 20))
put("log_stack", (77, 19))
put("crate", (81, 13))
put("barrel", (86, 12))
put("banner", (82, 15), (87, 16))
put("tomb", (80, 75), (83, 75), (86, 75), (80, 79), (86, 79))
put("reaper_statue", (81, 73), (87, 73))
for x in range(77, 90):  # crumbled walls
    if x not in (82, 83, 84, 85, 79, 88):
        objects[72][x] = "stone_wall"
    if x not in (81, 86):
        objects[84][x] = "stone_wall"
for y in range(73, 84):
    if y not in (77, 78, 81):
        objects[y][77] = objects[y][89] = "stone_wall"

# A dragon's hollow in the north-west, open to the south.
blob("obsidian", 11, 11, 8, 7, 0.08)
for y in range(H):
    for x in range(24):
        if y < 24 and terrain[y][x] != "obsidian" and any(
            0 <= x + a < W and 0 <= y + b < H and terrain[y + b][x + a] == "obsidian" for a in (-1, 0, 1) for b in (-1, 0, 1)
        ):
            objects[y][x] = "" if y > 11 and 8 <= x <= 14 else rng.choice(("dark_rock", "slate_rock", "dark_rock"))
put("bones", (7, 9), (14, 8), (10, 14), (15, 12))
put("fire_basin", (7, 16), (16, 16))

put("fountain", (48, 43))
put("depot", (51, 41), (53, 41))
put("lamp", (41, 45), (54, 45), (41, 52), (54, 52))


def house(x1, y1, x2, y2, door_x, south, walls, floor, *furniture):
    fill(floor, x1, y1, x2, y2)
    door = door_x, y2 if south else y1
    for y in range(y1, y2 + 1):
        for x in range(x1, x2 + 1):
            if x not in (x1, x2) and y not in (y1, y2):
                continue
            side = (y2 - y1) // 2 + y1
            window = y == side or y in (y1, y2) and x in (door_x - 2, door_x + 2) and x1 < x < x2
            objects[y][x] = f"{walls}_window" if window else f"{walls}_wall"
    objects[door[1]][door[0]] = f"{walls}_door" if walls in ("timber", "stone") else ""
    for name, dx, dy in furniture:
        objects[y1 + dy][x1 + dx] = name


house(29, 38, 37, 44, 33, True, "timber", "dark_planks", ("bed", 2, 2), ("chest", 3, 1), ("table", 6, 3), ("bookshelf", 7, 1), ("chair", 6, 4))
house(58, 37, 63, 44, 60, True, "brick", "planks", ("stove", 2, 1), ("barrel", 4, 1), ("woven_table", 4, 4))
house(29, 52, 37, 58, 33, False, "timber", "dark_planks", ("straw_bed", 2, 4), ("straw_bed", 4, 4), ("keg", 7, 2), ("small_table", 6, 5))
house(40, 28, 46, 34, 43, True, "stone", "marble", ("lectern", 3, 2), ("pale_guardian", 2, 2), ("pale_guardian", 5, 2))

# The jail, a zone in world.json. It has no door: staff put people in and time lets them out.
fill("mossy_cobble", 51, 29, 57, 33)
for y in range(29, 34):
    for x in range(51, 58):
        if x in (51, 57) or y in (29, 33):
            objects[y][x] = "stone_window" if (x, y) in ((53, 33), (55, 33)) else "stone_wall"
put("straw_bed", (52, 30))
put("bones", (56, 30))

fill("dirt", 33, 45, 33, 51)
fill("dirt", 60, 45, 60, 46)
fill("dirt", 43, 35, 43, 39)
fill("dirt", 34, 47, 40, 48)
put("crate", (41, 41))
put("barrel", (42, 41), (54, 41))
put("big_crate", (54, 54))
put("blueberry", (41, 54))


def open_ground(x, y):
    return all(
        0 <= x + a < W and 0 <= y + b < H and terrain[y + b][x + a] in ("grass", "forest", "meadow") and not objects[y + b][x + a]
        for a in (-1, 0, 1)
        for b in (-1, 0, 1)
    )


TREES = {
    "grass": ("oak", "oak", "round_tree", "birch", "old_tree", "apple_tree", "bush", "berry_bush", "rock", "boulder"),
    "forest": ("pine", "pine", "cypress", "beech", "old_tree", "maple", "thicket", "fallen_log", "mossy_boulder"),
    "meadow": ("bright_tree", "bush", "blueberry", "stacked_tree", "rock2"),
}
PLANTS = {
    "grass": ("clover", "sprouts", "daisies", "blue_flower", "yellow_flower", "leaves"),
    "forest": ("fern", "toadstools", "red_mushrooms", "leaves", "tall_grass"),
    "meadow": ("white_flowers", "tulips", "violets", "daisies"),
}
for _ in range(1500):
    x, y = rng.randrange(1, W - 1), rng.randrange(2, H - 1)
    in_town = 26 < x < 65 and 26 < y < 60
    edge = min(x, y, W - 1 - x, H - 1 - y)
    if open_ground(x, y) and rng.random() < (0.05 if in_town else 0.9 if edge < 6 else 0.28):
        objects[y][x] = "blossom" if in_town and rng.random() < 0.4 else rng.choice(TREES[terrain[y][x]])
for _ in range(700):
    x, y = rng.randrange(W), rng.randrange(H)
    if terrain[y][x] in PLANTS and not objects[y][x]:
        objects[y][x] = rng.choice(PLANTS[terrain[y][x]])
for _ in range(14):
    x, y = rng.randrange(17, 34), rng.randrange(71, 84)
    if terrain[y][x] == "water":
        objects[y][x] = "lily"

# The way down into the mine in the west, and the entrance to the crypt in the east.
fill("dirt", 4, 41, 13, 46)
fill("gravel", 6, 42, 10, 46)
for y in range(41, 47):
    for x in range(4, 14):
        objects[y][x] = ""
for x, y in ((5, 42), (5, 43), (6, 41), (7, 41), (8, 41), (9, 41), (10, 41), (11, 42), (11, 43)):
    put("slate_rock" if (x + y) % 2 else "dark_rock", (x, y))
put("crate", (10, 44))
put("barrel", (6, 44))
put("lantern", (12, 45))
for x, y in ((82, 80), (84, 80)):
    objects[y][x] = ""
put("stairs_down", (8, 43), (83, 82))
put("treasure_chest", (79, 16), (41, 29))

names = lambda grid: [name for row in grid for name in row]  # noqa: E731
palette = ["", *sorted({*names(terrain), *names(objects)} - {""})]
index = {name: i for i, name in enumerate(palette)}
data = {
    "width": W, "height": H, "palette": palette,
    "ground": [index[n] for n in names(terrain)], "objects": [index[n] for n in names(objects)],
}  # fmt: skip
TARGET.write_text(json.dumps(data, separators=(",", ":")), "utf-8")
print(f"{W} x {H} map, {len(palette) - 1} kinds of tile")
