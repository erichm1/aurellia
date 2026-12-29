"""Builds the Tidewrack, a drowned town with a tide, for level 365 to 400, and the lair of its boss.

    server\\.venv\\Scripts\\python tools\\make_tidewrack.py --overwrite

It is two maps on top of each other. At low water you walk over the bed of the sea
between the houses and through their doors; at high water only the roofs are left,
with rafts between them. content/tides.json says that the two take turns, and how
fast. Both are made from the same outlines, so every house is under its own roof.

The way in is a portal in the Wayfarers' Crossing, so run this again after
tools/make_wilds.py, which builds that hall anew.

Everything belongs to the studio and the map editor after this. Running it again
replaces what it has made before, including any changes to it, and leaves the rest
of the content alone. That is why it asks for --overwrite.
"""

import random
import sys

from beings import area, boss, creature, drop, hit, look, mend, phase, shot, spoils
from cave import CONTENT, MAPS, Cave, reachable
from ways import merged, open_gate, read, twinned, write

LOW, HIGH, LAIR = "tidewrack", "tidewrack_high", "undertow"
NAMES = {LOW: "The Tidewrack", HIGH: "The Tidewrack at high water", LAIR: "The Undertow"}
HUB, GATE = "crossing", (32, 28)  # where the portal stands
LEVEL = 355  # nobody weaker gets in
SECONDS, WARN = 120, 15  # from one turn of the tide to the next, and the warning before it
SEED = 4242
WIDTH, HEIGHT = 96, 143
RESPAWN = 45  # seconds
SEA_WALL, HOUSE_WALL, HOUSE, BED = "crag_wall", "brick_wall", "slabs", "dirt"

# --------------------------------------------------------------- outlines
#
# Corners of rectangles, left, top, right and bottom, inclusive.

SEA = [(4, 4, 86, 27), (5, 28, 86, 58), (12, 58, 86, 84), (10, 84, 86, 104), (12, 104, 90, 121), (12, 121, 76, 132), (12, 132, 50, 138)]
HOUSES = {
    "gate": [(13, 15, 46, 21), (23, 12, 34, 23)],
    "east": [(55, 10, 78, 28)],
    "hall": [(14, 35, 24, 55), (36, 35, 46, 55), (14, 44, 46, 55)],
    "chapel": [(55, 38, 76, 55)],
    "long": [(20, 63, 31, 77), (20, 76, 43, 93), (18, 90, 33, 102)],
    "inn": [(56, 64, 76, 88), (49, 70, 58, 81)],
    "yard": [(21, 109, 40, 131)],
    "wharf": [(47, 99, 67, 108), (47, 107, 62, 117), (47, 116, 67, 127)],
    "well": [(72, 107, 83, 117)],
}
DOORS = [  # the middle of each, in a wall
    (28, 12), (29, 23), (66, 10), (64, 28), (55, 19), (30, 44), (30, 55), (14, 49), (66, 38), (55, 47), (66, 55), (43, 85), (20, 70), (26, 102), (49, 76), (66, 88), (76, 76),
    (31, 131), (30, 109), (40, 120), (67, 122), (47, 112), (57, 99), (72, 112),
]  # fmt: skip
RAFTS = [  # the raft itself, and the planks that lead to it from both sides
    ((48, 16, 53, 20), (46, 17, 55, 19)), ((63, 31, 68, 35), (64, 28, 66, 38)), ((48, 47, 53, 51), (46, 48, 55, 50)), ((22, 57, 27, 61), (23, 55, 25, 63)), ((66, 57, 71, 62), (67, 55, 69, 64)),
    ((61, 91, 66, 96), (62, 88, 64, 99)), ((25, 104, 30, 107), (26, 102, 28, 109)), ((41, 115, 46, 119), (40, 116, 47, 118)), ((64, 110, 70, 114), (62, 111, 72, 113)),
]  # fmt: skip
ENTRANCE, WAY_OUT, TRADER = (28, 18), (28, 14), (18, 18)
DOWN, BACK_UP = (78, 111), (78, 113)  # to the boss, and where you come out again
LAIR_SIZE, LAIR_IN, LAIR_OUT, THRONE = 45, (22, 36), (22, 38), (22, 15)


def tiles(rectangles):
    return {(x, y) for x1, y1, x2, y2 in rectangles for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)}


def around(tile):
    return {(tile[0] + a, tile[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)} - {tile}


SHAPES = {name: tiles(parts) for name, parts in HOUSES.items()}
EDGES = {name: {tile for tile in shape if around(tile) - shape} for name, shape in SHAPES.items()}


def finish(cave, key, start, keep):
    """Nothing may stand in the way of anybody, and nothing may be out of reach."""
    there = reachable(cave, start)
    assert set(keep) <= there, (key, set(keep) - there)
    solid = {name for name, kind in read("tileset.json")["objects"].items() if kind.get("blocked")}
    floor = {(x, y) for y in range(cave.height) for x in range(cave.width) if cave.ground[y][x] not in ("", "water") and cave.objects[y][x] not in solid}
    assert floor <= there, (key, "cannot be reached", sorted(floor - there)[:9])
    cave.save(key)


def at_low_water():
    cave = Cave(WIDTH, HEIGHT, SEED)
    for part in SEA:
        cave.room(*part, BED)
    for floor, share in (("sand", 0.08), ("dark_dirt", 0.10)):
        cave.patch(floor, share)
    for _ in range(70):  # puddles that the sea has left
        x, y, wide, high = cave.rng.randrange(WIDTH), cave.rng.randrange(HEIGHT), cave.rng.uniform(1.2, 3.6), cave.rng.uniform(1.0, 2.6)
        for a, b in tiles([(x - 4, y - 3, x + 4, y + 3)]):
            if 0 <= a < WIDTH and 0 <= b < HEIGHT and cave.ground[b][a] and ((a - x) / wide) ** 2 + ((b - y) / high) ** 2 <= 1:
                cave.ground[b][a] = "shallows"
    cave.wall(SEA_WALL, BED)
    for name, shape in SHAPES.items():
        for x, y in shape:
            cave.ground[y][x] = HOUSE
        for x, y in EDGES[name]:
            cave.objects[y][x] = HOUSE_WALL
    walls = set().union(*EDGES.values())
    for x, y in DOORS:
        assert (x, y) in walls, (x, y)
        for tile in {(x, y), *around((x, y))} & walls:
            cave.objects[tile[1]][tile[0]] = ""
    inside = set().union(*(SHAPES[name] - EDGES[name] for name in SHAPES))
    for x, y in sorted(inside):  # what the sea has left in the houses
        if cave.rng.random() < 0.16 and (x, y) not in SHAPES["gate"]:
            cave.ground[y][x] = "mossy_cobble"
    cave.put("stairs_up", WAY_OUT)
    cave.put("stairs_down", DOWN)
    cave.put("brazier", (25, 14), (31, 14))
    cave.put("depot", (25, 21), (32, 21))
    cave.put("dark_pillar", (60, 15), (60, 23), (73, 15), (73, 23), (60, 43), (60, 50), (71, 43), (71, 50), (26, 114), (35, 114), (26, 126), (35, 126), (61, 69), (71, 69), (61, 84), (71, 84), (25, 82), (37, 82), (25, 88))
    keep = [ENTRANCE, WAY_OUT, TRADER, DOWN, BACK_UP, *DOORS, *((x, y) for _, x, y, *_ in LOW_HOMES)]
    dry = {tile for tile in inside}
    # The rubble differs between the houses and the open bed of the sea.
    bed, houses = ("rock", "rock2", "slate_rock", "round_boulder", "bones", "small_stones", "fern", "tall_grass", "tall_grass", "fallen_log"), ("barrel", "crate", "broken_tablet", "bones", "small_stones", "chair")
    cave.scatter(("*",), 0.05, keep)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if cave.objects[y][x] == "*":
                cave.objects[y][x] = cave.rng.choice(houses if (x, y) in dry else bed)
    finish(cave, LOW, ENTRANCE, keep)


def at_high_water():
    cave = Cave(WIDTH, HEIGHT, SEED + 1)
    for part in SEA:
        cave.room(*part, "water")
    cave.wall(SEA_WALL, "water")
    for name, shape in SHAPES.items():
        for x, y in shape:
            cave.ground[y][x] = "mossy_cobble" if name == "gate" else "grass"
    for name, shape in SHAPES.items():  # a trail of bare stone over each roof
        if name in ("gate", "well"):
            continue
        x, y = cave.rng.choice(sorted(shape - EDGES[name]))
        for _ in range(len(shape) // 3):
            if (x, y) in shape:
                cave.ground[y][x] = "gravel"
            x, y = cave.rng.choice(sorted(around((x, y)) & (shape - EDGES[name]) or {(x, y)}))
    for raft, planks in RAFTS:
        for part, floor in ((planks, "dark_planks"), (raft, "planks")):
            for x, y in tiles([part]):
                if cave.ground[y][x] == "water":
                    cave.ground[y][x] = floor
        cave.put("barrel", raft[:2])
        cave.put("crate", (raft[2], raft[3]))
    cave.put("stairs_up", WAY_OUT)
    cave.put("stairs_down", DOWN)
    cave.put("brazier", (25, 14), (31, 14))
    cave.put("depot", (25, 21), (32, 21))
    keep = [ENTRANCE, WAY_OUT, TRADER, DOWN, BACK_UP, *((x, y) for _, x, y, *_ in HIGH_HOMES)]
    keep += [((x1 + x2) // 2, (y1 + y2) // 2) for _, (x1, y1, x2, y2) in RAFTS]
    cave.scatter(("*",), 0.06, keep)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if cave.objects[y][x] == "*":
                stone = cave.ground[y][x] in ("water", "planks", "dark_planks")
                cave.objects[y][x] = "" if stone else cave.rng.choice(("pillar", "low_wall", "small_stones", "tall_grass", "fern", "fern", "bones", "sprouts", "mossy_boulder", "bush"))
    finish(cave, HIGH, ENTRANCE, keep)


def lair():
    cave = Cave(LAIR_SIZE, LAIR_SIZE, SEED + 2)
    cave.chamber(22, 20, 17, 15, "slabs")
    cave.room(20, 32, 24, 39, "slabs")
    there = reachable(cave, LAIR_IN)
    for y in range(LAIR_SIZE):  # the ragged edge leaves a few tiles behind on their own
        for x in range(LAIR_SIZE):
            cave.ground[y][x] = cave.ground[y][x] if (x, y) in there else ""
    for y in range(LAIR_SIZE):
        for x in range(LAIR_SIZE):
            far = ((x - 22) / 17) ** 2 + ((y - 20) / 15) ** 2
            if cave.ground[y][x] and 0.42 < far < 0.62 and y < 33:
                cave.ground[y][x] = "shallows"
    cave.wall("slate_wall", "slabs")
    cave.put("stairs_up", LAIR_OUT)
    cave.put("fire_basin", (20, 34), (24, 34))
    cave.put("tall_pillar", (12, 14), (32, 14), (12, 26), (32, 26))
    cave.scatter(("bones", "small_stones", "broken_tablet"), 0.03, [LAIR_IN, LAIR_OUT, THRONE])
    finish(cave, LAIR, LAIR_IN, [LAIR_IN, LAIR_OUT, THRONE])


# ------------------------------------------------------ who lives there

LOW_HOMES = [  # monster, where, how far around it, and how many
    # On the bed of the sea.
    ("tidewrack_crawler", 9, 20, 4, 4), ("tidewrack_crawler", 50, 23, 4, 4), ("tidewrack_crawler", 82, 34, 4, 4), ("tidewrack_brute", 50, 40, 4, 4), ("tidewrack_brute", 9, 42, 4, 4), ("tidewrack_kelp", 40, 66, 5, 5),
    ("tidewrack_kelp", 15, 66, 3, 3), ("tidewrack_brute", 81, 62, 4, 4), ("tidewrack_crawler", 49, 92, 4, 4), ("tidewrack_kelp", 80, 95, 5, 5), ("tidewrack_brute", 15, 112, 3, 4), ("tidewrack_crawler", 43, 134, 4, 4), ("tidewrack_kelp", 72, 124, 3, 4),
    # In the houses.
    ("tidewrack_sentinel", 66, 19, 6, 6), ("tidewrack_archivist", 30, 50, 6, 6), ("tidewrack_anchor", 66, 47, 6, 5), ("tidewrack_sentinel", 26, 72, 4, 4), ("tidewrack_archivist", 30, 85, 6, 6), ("tidewrack_anchor", 66, 76, 7, 6),
    ("tidewrack_sentinel", 31, 120, 7, 6), ("tidewrack_archivist", 57, 104, 4, 4), ("tidewrack_anchor", 57, 121, 4, 4),
]  # fmt: skip
HIGH_HOMES = [
    ("tidewrack_gull", 61, 16, 5, 5), ("tidewrack_deckhand", 72, 22, 5, 5), ("tidewrack_phantom", 19, 41, 4, 4), ("tidewrack_deckhand", 25, 50, 4, 4), ("tidewrack_phantom", 40, 48, 5, 5), ("tidewrack_siren", 61, 46, 5, 4), ("tidewrack_harpooner", 71, 47, 5, 4),
    ("tidewrack_gull", 26, 70, 5, 5), ("tidewrack_harpooner", 34, 84, 6, 6), ("tidewrack_siren", 25, 96, 5, 4), ("tidewrack_serpent", 67, 70, 6, 5), ("tidewrack_harpooner", 66, 82, 5, 5), ("tidewrack_siren", 53, 76, 3, 3),
    ("tidewrack_phantom", 31, 115, 5, 5), ("tidewrack_serpent", 31, 125, 5, 5), ("tidewrack_gull", 57, 104, 4, 4), ("tidewrack_serpent", 56, 121, 5, 5),
]  # fmt: skip
GEAR = [f"bloodroot_{part}" for part in ("blade", "axe", "bow", "crossbow", "staff", "rod", "fists", "plate", "helm")]

MONSTERS = [
    creature("tidewrack_crawler", "Silt Crawler", 365, look("centipede", "#b08a5a", 60, 135), [area("silt_jet", "NATURE", "LINE", 6, 0.9, 1.5, 8000, 1300, 6), hit("pincers", "PHYSICAL", 0.5, 1.0, 1800)], {"NATURE": 40, "ICE": 25, "ARCANE": -25}, step=250),
    creature("tidewrack_gull", "Wrack Gull", 368, look("bird", "#dfe9f2", 45, 125), [area("dive", "PHYSICAL", "CIRCLE", 1, 0.9, 1.5, 7000, 1200, 6), hit("beak", "PHYSICAL", 0.45, 0.95, 1500)], {"ICE": 30, "FIRE": -25}, tough=0.85, armored=0.7, step=210),
    creature("tidewrack_brute", "Barnacle Brute", 371, look("troll", "#6f8f86", 60, 140), [area("belly_flop", "PHYSICAL", "NOVA", 3, 1.0, 1.7, 9000, 1600), hit("fist", "PHYSICAL", 0.6, 1.15, 2200)], {"PHYSICAL": 25, "ICE": 25, "NATURE": -25}, tough=1.6, armored=1.5, step=390),
    creature("tidewrack_deckhand", "Lost Deckhand", 374, look("cultist", "#4f7fa8", 60, 118), [area("mop_up", "ICE", "CONE", 3, 0.9, 1.5, 8000, 1300), hit("boathook", "PHYSICAL", 0.5, 1.05, 1800)], {"ICE": 35, "HOLY": -35}, tough=1.05, step=290),
    creature("tidewrack_kelp", "Kelp Strangler", 377, look("treant", "#3f8f5a", 60, 120), [area("tangle", "NATURE", "EACH", 1, 0.8, 1.3, 9500, 1500), hit("lash", "NATURE", 0.55, 1.05, 2000)], {"NATURE": 60, "ICE": 20, "FIRE": -35}, tough=1.3, armored=1.0, step=360),
    creature("tidewrack_phantom", "Tide Phantom", 380, look("ghost", "#59d0e8", 60, 115), [mend(0.08, 0.15, 12000), area("undertow", "ICE", "RING", 4, 1.0, 1.6, 8500, 1400), hit("cold_hand", "ICE", 0.5, 1.05, 1900)], {"ICE": 60, "PHYSICAL": 20, "FIRE": -25}, armored=0.5, step=280),
    creature("tidewrack_archivist", "Drowned Archivist", 384, look("sage", "#5aa0a8", 60, 115), [area("wet_ink", "ARCANE", "CIRCLE", 2, 1.0, 1.6, 8500, 1500, 6, linger=2000), shot("page", "ARCANE", 0.45, 0.9)], {"ARCANE": 45, "ICE": 20, "HOLY": -25}, tough=0.9, armored=0.5, distance=5),
    creature("tidewrack_siren", "Storm Siren", 387, look("valkyrie", "#8f7bff", 55, 112), [area("shriek", "HOLY", "CONE", 5, 1.0, 1.7, 8500, 1400), shot("spark", "ARCANE", 0.45, 0.9)], {"ARCANE": 35, "HOLY": 35, "NATURE": -25}, tough=0.9, armored=0.6, distance=5),
    creature("tidewrack_sentinel", "Brine Sentinel", 390, look("skeleton", "#8fd0c0", 50, 130), [area("rust_storm", "PHYSICAL", "NOVA", 2, 1.0, 1.6, 9000, 1500), hit("trident", "ICE", 0.55, 1.1, 2000)], {"PHYSICAL": 20, "ICE": 40, "HOLY": -35}, tough=1.3, armored=1.5, step=340),
    creature("tidewrack_harpooner", "Reef Harpooner", 393, look("lizard", "#ff9a6a", 55, 128), [area("cast_net", "NATURE", "CIRCLE", 2, 0.9, 1.5, 9000, 1500, 6), shot("harpoon", "PHYSICAL", 0.5, 1.0, 2600, 7)], {"ICE": 25, "PHYSICAL": 10, "ARCANE": -20}, tough=1.05, armored=0.9, distance=5),
    creature("tidewrack_anchor", "Anchorback", 397, look("dread_beast", "#5f7f98", 60, 92), [area("drop_anchor", "PHYSICAL", "CROSS", 5, 1.1, 1.8, 9000, 1500), hit("chain", "PHYSICAL", 0.6, 1.2, 2100)], {"PHYSICAL": 25, "ICE": 25, "ARCANE": -25}, tough=1.55, armored=1.5, step=360, worth=1.05),
    creature("tidewrack_serpent", "Squall Serpent", 400, look("serpent", "#4fb0ff", 60, 130), [area("waterspout", "ICE", "LINE", 7, 1.1, 1.8, 8500, 1400, 7), hit("coil", "PHYSICAL", 0.6, 1.15, 1900)], {"ICE": 55, "NATURE": 20, "FIRE": -20}, tough=1.3, armored=1.1, step=270),
]  # fmt: skip

BOSSES = [
    boss("tidewrack_nerith", "Nerith, the Undertow", 420, look("serpent", "#1fb8c8", 65, 210, "#4fe0ff"), [
        area("maelstrom", "ICE", "RING", 7, 1.7, 2.5, 11000, 1800), area("breaker", "ICE", "CONE", 6, 1.7, 2.5, 8000, 1500), area("whirlpools", "ICE", "EACH", 2, 1.5, 2.2, 9500, 1500, linger=3000, phase=1),
        area("riptide", "ARCANE", "CROSS", 8, 1.8, 2.6, 11000, 1700, phase=2), area("the_flood", "ICE", "NOVA", 6, 2.0, 2.9, 15000, 2300, phase=3), hit("fangs", "PHYSICAL", 0.8, 1.45),
    ], [
        phase(85, 110, 105, "You came down with the water. You will not go up with it.", "tidewrack_phantom", 4, True), phase(60, 125, 110, "Listen. It is turning.", "tidewrack_sentinel", 4), phase(35, 140, 120, "EBB.", "tidewrack_serpent", 3, True), phase(12, 165, 135, "FLOW!"),
    ], {"ICE": 60, "PHYSICAL": 15, "FIRE": -20}, GEAR, last=True, enrage=1200),
]  # fmt: skip


def with_spoils(monster):
    """What such a level should leave, as everywhere else in the wild."""
    kind = random.Random(f"{LOW}/{monster['key']}")
    big = monster.get("is_boss", False)
    known = {row["item"] for row in monster["loot"]}
    more = [row for row in spoils(monster["level"], big, kind) if row["item"] not in known]
    if big:
        more += [drop(f"{prefix}_{part}", 4, rank=1) for prefix in ("ascendant", "riven") for part in ("axe", "crossbow", "rod", "fists", "helm") if f"{prefix}_{part}" not in {row["item"] for row in more}]
    return monster | {"loot": twinned(monster["loot"] + more)}


def ferryman(key, greeting):
    goods = (("health_potion", 54), ("large_health_potion", 135), ("small_mana_potion", 15), ("mana_potion", 54), ("arrow", 3), ("fire_arrow", 9), ("steel_arrow", 15), ("bolt", 9), ("fire_bolt", 12), ("steel_bolt", 21), ("arcane_rune", 105))
    return {
        "key": key, "name": "Pell the Ferryman", "look": look("farmer", "#5f8fa8", 40), "x": TRADER[0], "y": TRADER[1], "direction": 2, "greeting": greeting, "bank": True, "buys": True,
        "sells": [{"item": item, "price": price} for item, price in goods],
        "topics": [
            {"ask": "What is this place?", "say": "A harbour town, once. Then the sea came for a visit, and now it comes every two minutes. You get used to it. The town did not."},
            {"ask": "What happens when the water rises?", "say": "It lifts you up to the nearest roof, and whatever lies on the ground with you. When it falls you are back down in the mud. It does you no harm. What lives up there will."},
            {"ask": "How do I get across?", "say": "At low water you walk, and go in through the doors. At high water you take my rafts, from roof to roof."},
            {"ask": "Is there a boss?", "say": "In the old well in the south-east, stairs lead down, whatever the water does. Nerith is what pulls at it. Bring friends."},
        ],
    }  # fmt: skip


def places():
    def spawns(homes, seconds=RESPAWN):
        return [{"monster": who, "x": x, "y": y, "radius": radius, "amount": amount, "respawn_seconds": seconds} for who, x, y, radius, amount in homes]

    def side(key, homes, people):
        return {
            "key": key, "name": NAMES[key], "kind": "CAVE", "file": f"maps/{key}.json", "towns": [],
            "zones": [{"key": f"{key}_gate", "kind": "SAFE", "x1": 13, "y1": 12, "x2": 46, "y2": 23}],
            "links": [
                {"kind": "STAIRS", "x": WAY_OUT[0], "y": WAY_OUT[1], "to_map": HUB, "to_x": GATE[0], "to_y": GATE[1] + 2},
                {"kind": "STAIRS", "x": DOWN[0], "y": DOWN[1], "to_map": LAIR, "to_x": LAIR_IN[0], "to_y": LAIR_IN[1]},
            ],
            "chests": [], "spawns": spawns(homes), "npcs": people,
        }  # fmt: skip

    return [
        side(LOW, LOW_HOMES, [ferryman("pell", "Mind your boots. It was water a moment ago, and it will be again.")]),
        side(HIGH, HIGH_HOMES, [ferryman("pell_high", "Up here, up here! Stay on the roofs and off the edge.")]),
        {
            "key": LAIR, "name": NAMES[LAIR], "kind": "CAVE", "file": f"maps/{LAIR}.json", "towns": [], "zones": [], "chests": [], "npcs": [],
            "links": [{"kind": "STAIRS", "x": LAIR_OUT[0], "y": LAIR_OUT[1], "to_map": LOW, "to_x": BACK_UP[0], "to_y": BACK_UP[1]}],
            "spawns": spawns([("tidewrack_nerith", *THRONE, 0, 1)], 7200),
        },
    ]  # fmt: skip


def main():
    if (MAPS / f"{LOW}.json").exists() and "--overwrite" not in sys.argv:
        sys.exit("The Tidewrack exists. Add --overwrite to replace it, including any edits.")
    at_low_water()
    at_high_water()
    lair()
    world = read("world.json")
    world["maps"] = merged(world["maps"], places())
    open_gate(world, LOW, GATE, to=ENTRANCE, level=LEVEL, hall=HUB)
    guide = next(npc for entry in world["maps"] if entry["key"] == HUB for npc in entry["npcs"] if npc["key"] == "odalys")
    ask = "Why is the floor wet over there?"
    if all(topic["ask"] != ask for topic in guide["topics"]):
        guide["topics"].append({"ask": ask, "say": "That door leads to the Tidewrack, from level 365. The sea goes in and out of that town every two minutes. Fight in the streets while you can, and on the roofs when you must."})
    write("world.json", world)
    made = [with_spoils(monster) for monster in (*MONSTERS, *BOSSES)]
    write("monsters.json", merged(read("monsters.json"), made))
    tide = {
        "low": LOW, "high": HIGH, "seconds": SECONDS, "warn": WARN,
        "rises": "The water rises and carries you up to the roofs.", "falls": "The water falls and sets you down on the bed of the sea.",
    }  # fmt: skip
    others = [entry for entry in read("tides.json") if entry["low"] != LOW] if (CONTENT / "tides.json").exists() else []
    write("tides.json", [*others, tide])
    print(f"{len(MONSTERS)} monsters, {len(BOSSES)} boss, {len(LOW_HOMES)} + {len(HIGH_HOMES)} places where they live, in {CONTENT.name}")


main()
