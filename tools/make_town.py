"""Builds the town of Rivermeet on the starter map: walls, gates, streets, houses with rooms and roofs, and the floors upstairs.

    server\\.venv\\Scripts\\python tools\\make_town.py --overwrite

It replaces everything inside the town's walls, and the map upstairs, so running it again
throws away what was changed there in the map editor. The country around the town, its people
and the portals stay as they are.
"""

import math
import random
import sys

from town import Town
from ways import merged, read, write

if "--overwrite" not in sys.argv:
    sys.exit("This replaces the town of Rivermeet, including any edits. Add --overwrite to go on.")

X1, Y1, X2, Y2 = 27, 21, 61, 66  # the town wall
PORTALS = (46, 46), (50, 36), (50, 44)
CHAPEL_CHEST = 41, 29

town = Town.load("starter", 11)
rng = random.Random(23)
town.clear("grass", X1 - 1, Y1 - 1, X2, Y2 + 1, keep=PORTALS)
for y in range(36, 46):  # the river, where a house used to stand in it
    for x in range(X2 + 1, 66):
        town.ground[y][x] = "water" if abs(x - 68 - round(4 * math.sin(y / 9))) <= 2 else "grass"
        town.objects[y][x] = ""
for x, y in PORTALS:
    town.ground[y][x] = "cobble"

# Streets first, and then what stands along them.
town.fill("cobble", 39, 37, 50, 55)
town.fill("cobble", 36, 45, 52, 48)
town.path("flagstone", (47, Y1 - 1), (47, Y2 + 1), wide=2)
town.path("flagstone", (X1 - 1, 47), (X2, 47), wide=2)
town.fill("cobble", 41, 39, 49, 48)
town.path("pebbles", (32, 30), (38, 30))
town.path("pebbles", (36, 30), (36, 37))
town.path("pebbles", (41, 27), (47, 27))
town.path("pebbles", (40, 27), (40, 27))
town.path("pebbles", (33, 45), (33, 47))
town.path("pebbles", (33, 49), (33, 51))
town.path("pebbles", (38, 49), (38, 59), (33, 59))
town.path("pebbles", (43, 35), (43, 37))
town.path("pebbles", (49, 28), (55, 28))
town.path("pebbles", (49, 35), (59, 35), (59, 45))
town.path("pebbles", (49, 59), (50, 59))
town.path("pebbles", (46, 59), (47, 59))
town.path("pebbles", (54, 44), (54, 46))

town.town_wall(X1, Y1, X2, Y2)
town.tower(X1 - 1, Y1 - 1, X1 + 3, Y1 + 3, (X1 + 3, Y1 + 1), furniture=(("crate", 1, 1), ("barrel", 1, 3)))
town.tower(X2 - 4, Y2 - 3, X2, Y2 + 1, (X2 - 4, Y2 - 1), furniture=(("crate", 1, 1), ("big_crate", 3, 3)))
town.tower(X1 - 1, Y2 - 3, X1 + 3, Y2 + 1, (X1 + 3, Y2 - 1), furniture=(("barrel", 1, 1), ("log_stack", 1, 3)))
town.gate(46, Y1 - 1, 49, Y1 + 2, "flagstone", upright=True)
town.gate(46, Y2 - 2, 49, Y2 + 1, "flagstone", upright=True)
town.gate(X1 - 1, 46, X1 + 2, 49, "flagstone", upright=False)
town.gate(X2 - 3, 46, X2, 49, "flagstone", upright=False)

# -------------------------------------------------------------------- houses
# Each has its own walls, floors and roof. What two storeys have, `UPSTAIRS` below continues.

town.house(  # the chapel
    (40, 28, 46, 34), [(42, 34), (43, 34)], "stone", "marble", "slate",
    (("treasure_chest", 1, 1), ("lectern", 3, 1), ("pale_guardian", 2, 1), ("pale_guardian", 5, 1), ("lamp", 1, 5), ("lamp", 5, 5)),
    rooms=[("red_carpet", 42, 30, 43, 33)],
)  # fmt: skip
town.house(  # the bank, with the depot
    (50, 38, 56, 43), [(54, 43)], "marble", "herringbone", "blue",
    (("depot", 1, 3), ("depot", 3, 3), ("depot", 5, 1), ("cabinet", 2, 1), ("knight_statue", 5, 4)),
    rooms=[("red_carpet", 54, 40, 54, 42)],
)  # fmt: skip
town.house(  # Brann's smithy
    (51, 49, 57, 54), [(51, 52)], "brick", "brick_floor", "brown",
    (("stove", 5, 1), ("fire_basin", 5, 3), ("barrel", 4, 1), ("crate", 1, 1), ("table", 3, 4), ("log_stack", 5, 4)), chimney=(56, 51),
)  # fmt: skip
town.house(  # Mirelle's shop
    (39, 49, 45, 54), [(45, 52)], "plaster", "dark_planks", "green",
    (("bookshelf", 2, 1), ("cabinet", 5, 1), ("keg", 1, 3), ("small_table", 3, 3), ("flower_box", 1, 4)), rooms=[("gold_carpet", 42, 51, 44, 52)],
)  # fmt: skip
town.house(  # the inn, "The Dry Oar": a taproom, a kitchen, and rooms upstairs
    (29, 38, 37, 44), [(33, 44)], "timber", "dark_planks", "red",
    (("keg", 1, 1), ("keg", 2, 1), ("stairs_up", 7, 1), ("table", 2, 4), ("chair", 3, 4), ("table", 6, 4), ("chair", 7, 4), ("chair", 6, 5)),
    chimney=(31, 41),
)  # fmt: skip
town.house(  # beds for whoever has no money for the inn
    (29, 52, 37, 58), [(33, 52)], "timber", "planks", "thatch",
    (("straw_bed", 1, 2), ("straw_bed", 3, 2), ("straw_bed", 1, 5), ("straw_bed", 3, 5), ("stove", 7, 1), ("small_table", 6, 3), ("chair", 7, 3), ("chest", 7, 5)),
    chimney=(36, 54),
)  # fmt: skip
town.house(  # a merchant's house
    (29, 31, 35, 36), [(35, 34)], "manor", "planks", "crimson",
    (("bookshelf", 2, 1), ("stairs_up", 5, 1), ("table", 2, 3), ("chair", 3, 3), ("armchair", 1, 4)), rooms=[("gold_carpet", 32, 33, 34, 35)], chimney=(31, 34),
)  # fmt: skip
town.house(  # two rooms: a kitchen and a bedroom
    (32, 24, 39, 29), [(36, 29)], "oak", "planks", "brown",
    (("bed", 1, 2), ("chest", 2, 1), ("stove", 6, 1), ("barrel", 5, 1), ("table", 6, 3), ("chair", 6, 4)),
    inner=[(35, 25, 35, 28, (35, 27))], rooms=[("red_carpet", 33, 27, 34, 28)], chimney=(38, 26),
)  # fmt: skip
town.house((41, 22, 45, 26), [(43, 26)], "plaster", "old_boards", "thatch", (("wide_bed", 2, 1), ("chest", 3, 1), ("small_table", 1, 3)), chimney=(42, 24))
town.house(  # the watch
    (51, 22, 59, 27), [(54, 27)], "brick", "stone_brick", "slate",
    (("straw_bed", 1, 2), ("straw_bed", 1, 4), ("guard_statue", 4, 1), ("table", 6, 3), ("chair", 7, 3), ("crate", 5, 1), ("stairs_up", 7, 1)),
)  # fmt: skip
town.house(  # the jail: no door, staff put people in and time lets them out
    (51, 29, 57, 33), [], "stone", "mossy_cobble", "slate", (("straw_bed", 1, 2), ("bones", 5, 1)),
)  # fmt: skip
town.house(  # a family
    (39, 56, 45, 62), [(45, 59)], "brick", "planks", "red",
    (("bed", 1, 2), ("bed", 2, 2), ("chest", 3, 1), ("stove", 5, 1), ("table", 3, 5), ("chair", 4, 5), ("bookshelf", 2, 4)), chimney=(44, 58),
)  # fmt: skip
town.house(  # the scholar's house, with a library upstairs
    (51, 56, 58, 62), [(51, 59)], "oak", "dark_planks", "blue",
    (("bookshelf", 2, 1), ("lectern", 2, 5), ("stairs_up", 5, 1), ("table", 4, 4), ("chair", 5, 4), ("stove", 6, 5)), chimney=(57, 59),
)  # fmt: skip
town.house((32, 60, 37, 64), [(35, 60)], "timber", "old_boards", "thatch", (("straw_bed", 1, 2), ("keg", 4, 1), ("small_table", 3, 3)))

# ------------------------------------------------------------------- streets

town.objects[43][48] = "fountain"
for name, spots in {
    "lamp": ((41, 40), (49, 40), (41, 44), (31, 46), (38, 46), (56, 46), (46, 38), (46, 50), (50, 56), (46, 63), (49, 26), (40, 36)),
    "stall_red": ((40, 42),), "stall_blue": ((40, 45),), "stall_green": ((36, 50),),
    "crate": ((37, 51),), "barrel": ((41, 42), (38, 44), (50, 54)), "cart": ((30, 50),), "hay": ((31, 51),), "well": ((59, 38),),
    "sign_weapons": ((50, 51),), "sign_magic": ((46, 54),), "sign_bank": ((52, 44),), "sign_inn": ((35, 45),), "sign_books": ((50, 61),),
    "flower_box": ((35, 37), (42, 35), (45, 35), (30, 45), (31, 45), (52, 34), (55, 34), (41, 48), (43, 48), (57, 44)),
    "tomb": ((38, 32), (38, 34), (38, 36)), "knight_statue": ((44, 40),), "banner": ((50, 27), (50, 29)), "log_pile": ((59, 53),),
    "crate_stack": ((59, 55),), "big_crate": ((59, 51),), "brazier": ((50, 23), (46, 61), (49, 61)),
}.items():
    for x, y in spots:
        assert not town.objects[y][x], (name, x, y, town.objects[y][x])
        town.objects[y][x] = name

PLANTS = ("daisies", "blue_flower", "yellow_flower", "clover", "tulips", "violets", "white_flowers")
open_grass = lambda x, y: town.ground[y][x] == "grass" and not town.objects[y][x]  # noqa: E731
PEOPLE = {(npc["x"], npc["y"]) for npc in next(m for m in read("world.json")["maps"] if m["key"] == "starter")["npcs"]}
for y in range(Y1 + 1, Y2):
    for x in range(X1 + 1, X2):
        around = [(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
        if all(open_grass(*at) for at in around) and rng.random() < 0.3:
            town.objects[y][x] = rng.choice(("blossom", "round_tree", "birch", "apple_tree", "bush", "blueberry", "berry_bush"))
        elif open_grass(x, y) and rng.random() < 0.2:
            town.objects[y][x] = rng.choice(PLANTS)

# The road outside goes on as it was. Nothing stands in front of a gate.
for x, y in ((47, 18), (48, 18), (47, 19), (48, 19), (47, 68), (48, 68), (24, 47), (24, 48), (25, 47), (25, 48), (62, 66), (62, 67), (63, 67)):
    town.objects[y][x] = ""

# ------------------------------------------------------------ training yard
# Outside the old wall and with one of its own. It is no safe zone, or nobody could hit the dummies; no monster gets in.

YARD = 51, Y2, 67, 78
DUMMIES = [(x, y) for y in (70, 73, 76) for x in (55, 59, 63)]
yx1, yy1, yx2, yy2 = YARD
town.clear("sand", yx1, Y2 + 2, yx2, yy2)
town.clear("sand", X2 + 1, yy1, yx2, Y2 + 1)
town.fill("sand", yx1, Y2 + 1, X2, Y2 + 1)  # also beneath the wall of the tower, beside which it is seen
for x in range(yx1, X2 - 4):
    town.objects[Y2 + 1][x] = ""
for x in range(yx1, yx2 + 1):
    town.put_wall(x, yy2, "castle")
for y in range(yy1, yy2 + 1):
    town.put_wall(yx2, y, "castle")
for y in range(yy1 + 1, yy2 + 1):
    town.put_wall(yx1, y, "castle")
for x in range(X2 + 1, yx2 + 1):
    town.put_wall(x, yy1, "castle")
for x, y in DUMMIES:
    town.fill("dirt", x - 1, y - 1, x + 1, y + 1)
# Behind it, through a gap in its wall, the court for exercise weapons.
COURT = 59, yy2, 67, 85
EXERCISE = [(x, y) for y in (80, 83) for x in (61, 65)]
cx1, cy1, cx2, cy2 = COURT
town.clear("flagstone", cx1, cy1, cx2, cy2)
for x in range(cx1, cx2 + 1):
    town.put_wall(x, cy1, "castle")
    town.put_wall(x, cy2, "castle")
for y in range(cy1, cy2 + 1):
    town.put_wall(cx1, y, "castle")
    town.put_wall(cx2, y, "castle")
for x in (62, 63, 64):
    town.objects[cy1][x] = ""
for x, y in EXERCISE:
    town.fill("planks", x - 1, y - 1, x + 1, y + 1)
town.objects[84][63] = "brazier"
town.gate(52, Y2 - 1, 55, Y2 + 1, "flagstone", upright=True)
for x in range(49, 56):
    town.objects[Y2 - 3][x] = ""
town.path("flagstone", (49, Y2 - 3), (53, Y2 - 3))
town.path("flagstone", (53, Y2 - 3), (53, Y2 + 2), wide=2)
town.objects[Y2 - 2][53] = town.objects[Y2 - 2][54] = ""
for name, spots in {
    "banner": ((52, 63), (55, 63)), "brazier": ((52, 72), (66, 72)), "hay": ((52, 76), (66, 68), (65, 68)), "barrel": ((66, 77),),
    "log_stack": ((52, 77),), "crate": ((64, 68),), "big_crate": ((52, 75),), "guard_statue": ((62, 67), (66, 67)),
}.items():
    for x, y in spots:
        town.objects[y][x] = name

# ------------------------------------------------------------------ upstairs
# The same place seen from above: the town below cannot be reached, and its other roofs are still on.

upstairs = Town.load("starter", 12)
upstairs.ground, upstairs.objects, upstairs.roofs = ([row[:] for row in grid] for grid in (town.ground, town.objects, town.roofs))
for row in upstairs.objects:
    for x, name in enumerate(row):
        if name in ("portal", "stairs_up", "stairs_down", "depot", "treasure_chest"):
            row[x] = ""
UPSTAIRS = {  # house: walls, floor, furniture, walls inside, where the stairs are
    "inn": ((29, 38, 37, 44), "timber", "planks", (("bed", 1, 2), ("bed", 1, 5), ("chest", 2, 1), ("small_table", 5, 5), ("bed", 7, 5)),
            [(29, 41, 33, 41, None), (33, 39, 33, 43, None), (33, 39, 33, 39, (33, 39)), (33, 42, 33, 42, (33, 42)), (34, 41, 37, 41, (35, 41))], (36, 39)),
    "merchant": ((29, 31, 35, 36), "manor", "planks", (("wide_bed", 2, 1), ("cabinet", 3, 4), ("armchair", 1, 3)), [], (34, 32)),
    "watch": ((51, 22, 59, 27), "brick", "planks", (("straw_bed", 1, 2), ("straw_bed", 3, 2), ("straw_bed", 1, 4), ("chest", 4, 4), ("crate", 5, 4)), [], (58, 23)),
    "scholar": ((51, 56, 58, 62), "oak", "dark_planks", (("bookshelf", 2, 1), ("bookshelf", 4, 1), ("wide_shelf", 6, 4), ("desk", 2, 4), ("chair", 3, 4), ("cabinet", 5, 5)), [], (56, 57)),
}  # fmt: skip
for box, walls, floor, furniture, inner, stairs in UPSTAIRS.values():
    upstairs.house(box, [], walls, floor, None, furniture, inner=inner)
    upstairs.objects[stairs[1]][stairs[0]] = "stairs_down"

for y, row in enumerate(town.objects):  # through an open door you see the floor of the house, which lies beneath the wall beside it
    for x, name in enumerate(row):
        if name.endswith("_door"):
            for a, b in ((x - 1, y), (x, y - 1)):
                if town.objects[b][a].endswith("_wall"):
                    town.ground[b][a] = town.ground[y][x]

town.save("starter")
upstairs.save("rivermeet_upstairs")

# --------------------------------------------------------------------- world

DRILL_MASTER = {
    "key": "harl", "name": "Harl", "look": {"sprite": "soldier"}, "x": 57, "y": 68, "direction": 4,
    "greeting": "Pick a dummy and hit it. It does not mind, and it is still standing tomorrow.", "bank": False, "buys": False, "sells": [],
    "topics": [
        {"ask": "How do I train here?", "say": "Choose a dummy as your target and stay in reach. Swords, axes, clubs, fists, bows and crossbows all get better with every hit, exactly as in a real fight. Arrows and bolts are not lost, you pull them out again."},
        {"ask": "Can I train magic?", "say": "Hit a dummy with a wand or a rod and your magic grows. Casting spells works as well: it is the mana you spend that teaches you."},
        {"ask": "Why does it hit me?", "say": "Because you would never learn to block otherwise. It strikes whoever trains on it, near or far, and every blow teaches shielding, with or without a shield. It holds back, so it will never knock you out."},
        {"ask": "What is behind the yard?", "say": "The court, with the blue dummies. They are for exercise weapons only, the ones the store sells for crowns. Use one there and it swings by itself, a charge every two seconds, and you learn seven times as fast as out here. They do not hit back, so bring a shield of that kind too, if you want to learn blocking."},
        {"ask": "Can I destroy one?", "say": "People tried. It mends itself in a second. There is no experience, gold or loot in straw either. For that you have to go outside."},
    ],
}  # fmt: skip
world = read("world.json")
start = next(entry for entry in world["maps"] if entry["key"] == "starter")
zone = next(zone for zone in start["zones"] if zone["key"] == "rivermeet_town")
zone.update(x1=X1 - 1, y1=Y1 - 1, x2=X2, y2=Y2 + 1)
MOVED = {(47, 20): (42, 12), (48, 68): (40, 74)}  # what used to live where the wall is now, and not next to the wasps
for spawn in start["spawns"]:
    if spawn["monster"] == "meadow_larva":
        spawn["x"], spawn["y"] = MOVED.get((spawn["x"], spawn["y"]), (spawn["x"], spawn["y"]))
start["spawns"] = [spawn for spawn in start["spawns"] if spawn["monster"] not in ("training_dummy", "exercise_dummy")]
start["spawns"] += [{"monster": "training_dummy", "x": x, "y": y, "radius": 0, "amount": 1, "respawn_seconds": 5} for x, y in DUMMIES]
start["spawns"] += [{"monster": "exercise_dummy", "x": x, "y": y, "radius": 0, "amount": 1, "respawn_seconds": 5} for x, y in EXERCISE]
start["npcs"] = [npc for npc in start["npcs"] if npc["key"] != "harl"] + [DRILL_MASTER]
start["links"] = [link for link in start["links"] if link["to_map"] != "rivermeet_upstairs"]
back = []
for *_, (x, y) in UPSTAIRS.values():
    start["links"].append({"kind": "STAIRS", "x": x, "y": y, "to_map": "rivermeet_upstairs", "to_x": x, "to_y": y + 1})
    back.append({"kind": "STAIRS", "x": x, "y": y, "to_map": "starter", "to_x": x, "to_y": y + 1})
above = {
    "key": "rivermeet_upstairs", "name": "Rivermeet, upstairs", "kind": "OVERWORLD", "file": "maps/rivermeet_upstairs.json", "towns": [],
    "zones": [{"key": "rivermeet_upstairs", "kind": "SAFE", "x1": X1 - 1, "y1": Y1 - 1, "x2": X2, "y2": Y2 + 1}],
    "links": back, "chests": [], "spawns": [], "npcs": [], "veins": [],
}  # fmt: skip
world["maps"] = merged(world["maps"], [above])
write("world.json", world)
