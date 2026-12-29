"""Builds the maps under the starter map: two floors of a mine, and a crypt.

    server\\.venv\\Scripts\\python tools\\make_caves.py --overwrite

They belong to the map editor after this, so running it again throws away every
change made there. That is why it asks for --overwrite. What is on them (monsters,
ways, chests) is in content/world.json.
"""

import sys

from cave import MAPS, Cave

NAMES = ("mine_upper", "mine_lower", "crypt")
if any((MAPS / f"{name}.json").exists() for name in NAMES) and "--overwrite" not in sys.argv:
    sys.exit("The cave maps exist. Add --overwrite to replace them, including any edits.")


def mine(name, seed, chambers, tunnels, water=()):
    cave = Cave(64, 64, seed)
    for cx, cy, rx, ry in chambers:
        cave.chamber(cx, cy, rx, ry)
    for a, b in tunnels:
        cave.tunnel(chambers[a][:2], chambers[b][:2])
    cave.patch("dark_dirt", 0.35)
    for cx, cy, rx, ry in water:
        cave.chamber(cx, cy, rx, ry, "water")
    cave.wall("cave_wall", "cave")
    return cave


upper = mine(
    "mine_upper", 11,
    [(10, 10, 6, 5), (27, 11, 7, 5), (47, 13, 9, 7), (13, 31, 7, 7), (33, 33, 8, 7), (54, 33, 6, 8), (17, 52, 9, 6), (45, 53, 9, 6)],
    [(0, 1), (1, 2), (0, 3), (3, 4), (2, 5), (4, 5), (3, 6), (4, 7), (5, 7)],
)  # fmt: skip
ways = [(10, 7), (10, 9), (46, 53), (45, 55), (34, 33), (33, 35), (52, 10), (40, 13), (51, 15), (18, 55)]
upper.put("stairs_up", (10, 7))
upper.put("hole", (46, 53), (34, 33))
upper.put("treasure_chest", (52, 10), (18, 55))
upper.put("crate", (7, 9), (41, 10))
upper.put("barrel", (13, 8), (42, 10))
upper.put("campfire", (50, 16))
upper.put("log_stack", (28, 8))
upper.scatter(("rock", "ore_rock", "rust_rock", "small_stones", "small_stones", "bones", "flat_stones"), 0.05, ways)
upper.save("mine_upper")

lower = mine(
    "mine_lower", 12,
    [(45, 51, 7, 6), (34, 33, 8, 6), (14, 13, 8, 6), (48, 14, 9, 7), (16, 50, 9, 7), (54, 34, 6, 6), (13, 32, 6, 6)],
    [(0, 1), (1, 3), (3, 2), (1, 6), (6, 2), (0, 5), (5, 3), (6, 4), (4, 0)],
    [(17, 53, 4, 2)],
)  # fmt: skip
ways = [(45, 48), (45, 50), (34, 33), (34, 35), (10, 11), (52, 10), (48, 14), (14, 13)]
lower.put("ladder", (45, 48))
lower.put("rope_spot", (34, 33))
lower.put("treasure_chest", (52, 10))
lower.put("treasure_coffer", (10, 11))
lower.put("crystal_rock", (11, 15), (18, 11), (43, 17))
lower.scatter(("rock", "ore_rock", "dark_rock", "small_stones", "bones", "purple_mushroom", "toadstools", "white_mushrooms"), 0.06, ways)
lower.save("mine_lower")

crypt = Cave(48, 72, 13)
for room in ((19, 59, 29, 68), (16, 44, 32, 53), (4, 34, 14, 46), (34, 34, 44, 46), (17, 26, 31, 34), (13, 4, 35, 18)):
    crypt.room(*room, "mossy_cobble")
for hall in ((23, 53, 25, 60), (14, 44, 17, 46), (32, 44, 35, 46), (12, 28, 18, 30), (30, 28, 36, 30), (10, 28, 12, 36), (36, 28, 38, 36), (23, 18, 25, 27)):
    crypt.room(*hall, "slabs")
crypt.room(22, 5, 26, 17, "red_carpet")
crypt.wall("slate_wall", "mossy_cobble")
crypt.put("stairs_up", (24, 67))
crypt.put("treasure_coffer", (24, 4))
crypt.put("portal", (32, 6))
crypt.put("tomb", (21, 61), (28, 61), (18, 46), (18, 51), (31, 46), (31, 51), (6, 37), (6, 41), (6, 45), (43, 37), (43, 41), (43, 45), (15, 6), (15, 16), (34, 16))
crypt.put("brazier", (21, 65), (28, 65), (19, 28), (30, 28), (20, 7), (29, 7), (20, 15), (29, 15))
crypt.put("reaper_statue", (21, 58 + 2), (28, 46), (20, 32), (29, 32))
crypt.put("pillar", (18, 11), (31, 11))
crypt.scatter(("bones", "small_stones", "broken_tablet"), 0.03, [(24, 66), (24, 65), (24, 5), (32, 7), (24, 10)])
crypt.save("crypt")
