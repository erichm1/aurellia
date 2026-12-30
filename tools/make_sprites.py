"""Cuts the sprites the game uses out of tools/art/opentibia and describes them in content/tileset.json.

    server\\.venv\\Scripts\\python tools\\make_sprites.py

The art is the Open Tibia Sprite Pack (CC BY 4.0, see content/CREDITS.md). To add
a sprite, name its cell below and run this again: the game, the server and the
editors all read tileset.json. Names are stored in maps and monsters, so never
rename one that is in use.
"""

import json
from pathlib import Path

import buildings
import creatures
import headgear
import nightmares
from PIL import Image, ImageDraw

creatures.CREATURES |= nightmares.NIGHTMARES
ROOT = Path(__file__).resolve().parents[1]
ART, OUT = ROOT / "tools" / "art" / "opentibia", ROOT / "content"
T, BIG = 32, 64
COLUMNS = 16


def load(name):
    """Magenta is the pack's transparent colour."""
    image = Image.open(ART / f"{name}.png").convert("RGBA")
    image.putdata([(0, 0, 0, 0) if p[0] > 247 and p[1] < 8 and p[2] > 247 else p for p in image.get_flattened_data()])
    return image


SHEETS = {
    "tiles": "otsp_tiles_01", "nature": "otsp_nature_01", "walls": "otsp_walls_01", "rocks": "otsp_walls_02", "town": "otsp_town_01",
    "gear": "otsp_equipment_01", "misc": "otsp_misc_01",
    "c1": "otsp_creatures_01", "c2": "otsp_creatures_02", "c3": "otsp_creatures_03", "nogard": "Nogard", "galiant": "Galiant",
}  # fmt: skip
SHEETS = {key: load(name) for key, name in SHEETS.items()}


def cell(sheet, row, column, size=T):
    return SHEETS[sheet].crop((column * T, row * T, column * T + size, row * T + size))


def run(row, column, count):
    """Consecutive cells, continuing on the next row."""
    return [((row * 16 + column + i) // 16, (row * 16 + column + i) % 16) for i in range(count)]


# --------------------------------------------------------------------- ground
# order: a terrain with `edges` spills over neighbours of a lower order.
# edges: where the pieces for N, E, S, W, NW, NE, SW, SE are.
# pattern: the tiles repeat as a block this wide and high instead of at random.


def edges(n, e, s, w, nw):
    return [n, e, s, w, *run(*nw, 4)]


TERRAINS = {
    "grass": ("Grass", 50, run(6, 10, 4), edges((26, 12), (26, 14), (27, 0), (27, 2), (27, 4)), {}),
    "meadow": ("Meadow", 45, run(6, 6, 4), edges((25, 12), (25, 14), (26, 0), (26, 2), (26, 4)), {}),
    "forest": ("Forest floor", 55, run(5, 0, 8), edges((24, 12), (25, 0), (25, 2), (25, 5), (25, 8)), {}),
    "wild_grass": ("Wild grass", 48, run(2, 9, 12), edges((22, 8), (22, 9), (22, 10), (22, 11), (22, 12)), {}),
    "sand": ("Sand", 30, [(6, 15)], edges((28, 12), (28, 14), (29, 0), (29, 2), (29, 4)), {}),
    "gravel": ("Gravel", 28, run(7, 6, 5), edges((29, 12), (29, 13), (29, 14), (29, 15), (30, 0)), {}),
    "cracked": ("Cracked earth", 26, run(7, 11, 5), edges((30, 8), (30, 10), (30, 12), (30, 14), (31, 0)), {}),
    "mud": ("Mossy mud", 24, run(11, 4, 8), edges((33, 0), (33, 1), (33, 2), (33, 3), (33, 4)), {}),
    "dirt": ("Dirt", 22, run(11, 12, 8), edges((33, 12), (33, 13), (33, 14), (33, 15), (34, 0)), {}),
    "dark_dirt": ("Dark dirt", 20, run(10, 12, 8), edges((32, 4), (32, 5), (32, 6), (32, 7), (32, 8)), {}),
    "cave": ("Cave floor", 10, run(10, 4, 8), None, {}),
    "obsidian": ("Black rock", 10, run(12, 4, 8), None, {}),
    "cobble": ("Cobblestone", 10, [(14, 8), (14, 9)], None, {}),
    "mossy_cobble": ("Mossy cobblestone", 10, [(14, 13), (14, 14), (14, 15), (15, 0), (15, 1)], None, {}),
    "pebbles": ("Pebble road", 10, run(13, 3, 9), None, {}),
    "flagstone": ("Flagstones", 10, run(14, 1, 4), None, {}),
    "slabs": ("Stone slabs", 10, run(17, 12, 4), None, {}),
    "marble": ("Marble", 10, run(18, 0, 4), None, {}),
    "dark_planks": ("Dark planks", 10, [(17, 10)], None, {}),
    "planks": ("Light planks", 10, [(17, 9)], None, {}),
    "stone_brick": ("Stone bricks", 10, [(17, 8)], None, {}),
    "red_carpet": ("Red carpet", 10, [(18, 4)], None, {}),
    "gold_carpet": ("Golden carpet", 10, [(17, 11)], None, {}),
    "brick_floor": ("Brick floor", 10, [(17, 7)], None, {}),
    "brown_tiles": ("Brown tiles", 10, [(19, 4)], None, {}),
    "grey_tiles": ("Grey tiles", 10, [(19, 5)], None, {}),
    "dark_tiles": ("Dark tiles", 10, [(18, 5)], None, {}),
    "blue_tiles": ("Old blue tiles", 10, run(16, 3, 4), None, {}),
    "herringbone": ("White herringbone", 10, [(14, 5)], None, {}),
    "river_stones": ("River stones", 10, run(13, 13, 4), None, {}),
    "old_boards": ("Old boards", 10, [(18, 10)], None, {}),
    "scorched": ("Scorched ground", 10, run(15, 2, 9), None, {}),
    "red_clay": ("Red clay", 10, [(13, 0), (13, 1)], None, {}),
    "water": ("Water", 0, [(r, c) for r in range(54, 62) for c in range(8)], None, {"blocked": True, "pattern": [8, 8]}),
    "magma": ("Magma", 0, [(18, 6), (18, 7)], None, {"blocked": True}),
    "shallows": ("Shallow water", 5, [(15, 11)], None, {}),
}

ground, terrains = [], {}


def add_ground(at):
    ground.append(cell("tiles", *at))
    return len(ground) - 1


for name, (label, order, tiles, border, extra) in TERRAINS.items():
    terrains[name] = {"label": label, "order": order, "tiles": [add_ground(at) for at in tiles], **extra}
    if border:
        terrains[name]["edges"] = [add_ground(at) for at in border]


# -------------------------------------------------------------------- objects
# Every object is drawn 64 x 64 with its bottom right corner on its tile, so
# tall things lean up and to the left, as in Tibia.

BLOCKS = {"blocked": True}
WALL = {"blocked": True, "opaque": True}
WALL_SETS = {  # vertical, horizontal, pole, corner; then windows, doors
    "timber": ("Timber", [(16, 10), (16, 12), (16, 14), (18, 0)], [(18, 10), (18, 12)], [(18, 4), (18, 8)]),
    "stone": ("Old stone", [(0, 0), (0, 2), (0, 4), (0, 6)], [(0, 8), (0, 10)], [(0, 12), (0, 14)]),
    "brick": ("Grey brick", [(4, 0), (4, 2), (4, 4), (4, 6)], [(4, 10), (4, 14)], None),
    "sandstone": ("Sandstone", [(8, 4), (8, 6), (8, 8), (8, 10)], [(8, 12), (8, 14)], None),
    "castle": ("Castle", [(6, 0), (6, 2), (6, 4), (6, 6)], [(8, 0), (8, 2)], None),
    "slate": ("Slate", [(12, 0), (12, 2), (12, 4), (12, 6)], None, None),
    "plaster": ("Plaster", [(24, 0), (24, 2), (24, 4), (24, 6)], [(24, 8), (24, 10)], None),
    "oak": ("Oak and plaster", [(32, 4), (32, 6), (32, 8), (34, 0)], [(34, 12), (34, 14)], None),
    "manor": ("Manor", [(46, 12), (46, 14), (48, 0), (48, 2)], [(48, 4), (48, 6)], None),
    "ashlar": ("White stone", [(48, 8), (48, 12), (50, 0), (50, 2)], None, None),
    "marble": ("Marble", [(52, 8), (52, 10), (52, 12), (54, 2)], [(54, 10), (54, 12)], None),
    "palace": ("Palace", [(56, 6), (56, 8), (56, 10), (56, 12)], [(56, 14), (58, 0)], None),
    "panel": ("Wood panel", [(38, 14), (40, 0), (40, 2), (40, 4)], None, None),
    "prison": ("Prison", [(50, 4), (50, 6), (50, 8), (50, 10)], None, None),
}
OBJECTS = {
    "Trees": ("nature", BIG, BLOCKS, {
        "oak": ("Oak", 15, 8), "round_tree": ("Round tree", 15, 6), "golden_tree": ("Golden tree", 15, 0), "pine": ("Pine", 15, 4),
        "cypress": ("Cypress", 15, 10), "maple": ("Maple", 15, 12), "old_tree": ("Old tree", 21, 4), "beech": ("Beech", 23, 4),
        "birch": ("Birch", 21, 14), "blossom": ("Blossom tree", 21, 6), "apple_tree": ("Apple tree", 19, 0), "autumn_tree": ("Autumn tree", 33, 0),
        "stacked_tree": ("Layered tree", 33, 4), "blue_tree": ("Blue layered tree", 33, 6), "big_trunk": ("Ancient trunk", 17, 6),
        "bright_tree": ("Bright tree", 31, 12), "dead_tree": ("Dead tree", 33, 2), "bare_tree": ("Bare tree", 23, 2), "palm": ("Palm", 35, 4),
        "cactus": ("Cactus", 35, 6), "giant_mushroom": ("Giant mushroom", 37, 0), "purple_mushroom": ("Purple mushroom", 37, 2),
    }),
    "Bushes and rocks": ("nature", BIG, BLOCKS, {
        "bush": ("Bush", 23, 6), "blueberry": ("Blueberry bush", 23, 8), "berry_bush": ("Red berry bush", 23, 10), "thicket": ("Thicket", 37, 4),
        "fern_mound": ("Fern mound", 17, 0), "fallen_log": ("Fallen log", 37, 7), "boulder": ("Boulder", 45, 4), "slate_rock": ("Slate rock", 45, 6),
        "mossy_boulder": ("Mossy boulder", 45, 8), "teal_boulder": ("Teal boulder", 45, 10), "round_boulder": ("Round boulder", 45, 12),
        "crystal_rock": ("Crystal rock", 45, 14),
    }),
    "Small rocks": ("nature", T, BLOCKS, {
        "rock": ("Rock", 43, 0), "rock2": ("Pale rock", 43, 2), "rust_rock": ("Rusty rock", 43, 6), "dark_rock": ("Dark rock", 43, 12),
        "ore_rock": ("Ore rock", 44, 8), "ice_rock": ("Ice rock", 44, 12),
    }),
    "Plants": ("nature", T, {"flat": True}, {
        "blue_flower": ("Blue flower", 0, 1), "white_flowers": ("White flowers", 1, 12), "daisies": ("Daisies", 1, 11), "violets": ("Violets", 1, 14),
        "yellow_flower": ("Yellow flower", 4, 10), "clover": ("Clover", 3, 5), "leaves": ("Leaves", 4, 12), "sprouts": ("Sprouts", 3, 7),
        "red_mushrooms": ("Red mushrooms", 5, 8), "toadstools": ("Toadstools", 5, 12), "white_mushrooms": ("White mushrooms", 5, 13),
        "tulips": ("Red blooms", 5, 11), "fern": ("Fern", 5, 14), "tall_grass": ("Tall grass", 6, 7), "lily": ("Water lily", 5, 1),
        "small_stones": ("Small stones", 39, 6), "flat_stones": ("Flat stones", 40, 2), "bones": ("Bones", 44, 10),
    }),
    "Village": ("town", BIG, BLOCKS, {
        "fountain": ("Fountain", 14, 8), "dry_fountain": ("Dry fountain", 14, 10), "well": ("Well", 14, 14), "fire_basin": ("Fire basin", 14, 6),
        "lamp": ("Street lamp", 18, 6), "lantern": ("Lantern post", 18, 12), "campfire_spit": ("Cooking fire", 18, 4), "crate": ("Crate", 3, 8),
        "big_crate": ("Big crate", 3, 12), "crate_stack": ("Crate stack", 12, 6), "log_pile": ("Log pile", 12, 8), "log_stack": ("Log stack", 14, 2),
        "hay": ("Hay bale", 3, 14), "chest": ("Chest", 3, 4), "gold_chest": ("Golden chest", 3, 0), "depot": ("Depot chest", 3, 0), "keg": ("Keg", 24, 2), "table": ("Table", 24, 10),
        "woven_table": ("Woven table", 24, 12), "desk": ("Desk", 3, 10), "bed": ("Bed", 26, 2), "straw_bed": ("Straw bed", 26, 6), "stove": ("Stove", 26, 10),
        "wide_bed": ("Bed, sideways", 26, 4), "cabinet": ("Glass cabinet", 28, 2), "tall_cabinet": ("Glass cabinet, sideways", 28, 4),
        "knight_statue": ("Statue of a knight", 49, 1), "guard_statue": ("Statue of a guard", 49, 5), "wide_shelf": ("Bookshelf, sideways", 28, 0),
        "lectern": ("Lectern", 22, 2), "banner": ("Green banner", 20, 14), "bookshelf": ("Bookshelf", 26, 14),
    }),
    "Ruins": ("town", BIG, BLOCKS, {
        "pillar": ("Pillar", 10, 8), "tall_pillar": ("Tall pillar", 10, 10), "dark_pillar": ("Dark pillar", 10, 4), "tomb": ("Tomb", 14, 4),
        "bust": ("Stone bust", 16, 0), "reaper_statue": ("Grim statue", 16, 4), "guardian": ("Guardian statue", 16, 8), "pale_guardian": ("Pale guardian", 16, 12),
        "hooded_statue": ("Hooded statue", 18, 0), "mummy": ("Bound remains", 22, 14), "brazier": ("Torch post", 20, 12),
    }),
    "Small things": ("town", T, BLOCKS, {
        "barrel": ("Barrel", 1, 7), "box": ("Straw box", 1, 6), "chair": ("Chair", 0, 3), "armchair": ("Armchair", 0, 15), "small_table": ("Small table", 1, 1),
        "campfire": ("Campfire", 8, 0), "acid_pit": ("Acid pit", 8, 1), "tablet": ("Stone tablet", 8, 2), "broken_tablet": ("Broken tablet", 8, 3),
        "cushion": ("Cushion stool", 8, 6),
    }),
}  # fmt: skip

objects, kinds = [], {}


def add_object(sheet, row, column, size=BIG):
    image = Image.new("RGBA", (BIG, BIG))
    image.paste(cell(sheet, row, column, size), (BIG - size, BIG - size))
    objects.append(image)
    return len(objects) - 1


def add_picture(image):
    """A drawn 32 x 32 or 64 x 64 image, or one put together from several cells."""
    full = Image.new("RGBA", (BIG, BIG))
    full.paste(image, (BIG - image.width, BIG - image.height))
    objects.append(full)
    return len(objects) - 1


for name, (label, wall, window, door) in WALL_SETS.items():
    frames = [add_object("walls", *at) for at in wall]
    kinds[f"{name}_wall"] = {"label": f"{label} wall", "group": "Walls", "set": name, "frames": frames, **WALL}
    if window:
        frames = [add_object("walls", *at) for at in window]
        kinds[f"{name}_window"] = {"label": f"{label} window", "group": "Walls", "set": name, "frames": frames, **BLOCKS}
    if door:
        frames = [add_object("walls", *at) for at in door]
        kinds[f"{name}_door"] = {"label": f"{label} doorway", "group": "Walls", "set": name, "frames": frames}
    else:
        frames = [add_picture(buildings.doorway(cell("walls", *at, BIG), upright=i == 0)) for i, at in enumerate(wall[:2])]
        kinds[f"{name}_door"] = {"label": f"{label} doorway", "group": "Walls", "set": name, "frames": frames}
fence = [add_object("walls", *at) for at in ((6, 8), (6, 10), (6, 12), (6, 14))]
kinds["low_wall"] = {"label": "Low wall", "group": "Walls", "set": "low", "frames": fence, **BLOCKS}
for group, (sheet, size, flags, entries) in OBJECTS.items():
    for name, (label, row, column) in entries.items():
        kinds[name] = {"label": label, "group": group, "frames": [add_object(sheet, row, column, size)], **flags}


kinds["depot"]["depot"] = True  # players standing next to one reach their depot


def rock_corner(vertical, horizontal):
    image = cell("rocks", *vertical, BIG)
    image.alpha_composite(cell("rocks", *horizontal, BIG))
    return add_picture(image)


for name, label, vertical, horizontal, pole in (
    ("cave", "Cave", (58, 4), (58, 8), (58, 12)), ("crag", "Grey rock", (50, 0), (50, 4), (50, 10)),
):  # fmt: skip
    frames = [add_object("rocks", *vertical), add_object("rocks", *horizontal), add_object("rocks", *pole), rock_corner(vertical, horizontal)]
    kinds[f"{name}_wall"] = {"label": f"{label} wall", "group": "Walls", "set": name, "frames": frames, **WALL}


# Ways to other places. The pack has the holes; the rest is drawn here in its colours.
# touch: players click on it, or use it while standing next to it.

DARK, STONE, LIGHT = (18, 15, 14), (112, 106, 98), (158, 150, 138)
WOOD, WOOD_LIGHT, WOOD_DARK = (122, 82, 42), (164, 116, 62), (70, 46, 24)


def stairs(down):
    image = Image.new("RGBA", (T, T), (*DARK, 255))
    d = ImageDraw.Draw(image)
    for i in range(6):
        y, fade = 3 + i * 5, (i if down else 5 - i) * 0.15
        side = i if down else 5 - i
        top, front = ([round(c * (1 - fade)) for c in color] for color in (LIGHT, STONE))
        d.rectangle((3 + side // 2, y, 28 - side // 2, y + 2), fill=tuple(top))
        d.rectangle((3 + side // 2, y + 3, 28 - side // 2, y + 4), fill=tuple(front))
    d.rectangle((0, 0, 31, 31), outline=(52, 48, 44))
    d.rectangle((1, 1, 30, 30), outline=(86, 80, 74))
    return image


def ladder():
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    for y in range(16, 62, 7):
        d.rectangle((38, y, 57, y + 2), fill=WOOD_LIGHT, outline=WOOD_DARK)
    for x in (36, 56):
        d.rectangle((x, 10, x + 3, 63), fill=WOOD, outline=WOOD_DARK)
        d.line((x + 1, 11, x + 1, 62), fill=WOOD_LIGHT)
    return image


def portal():
    image = Image.new("RGBA", (T, T))
    d = ImageDraw.Draw(image)
    d.ellipse((0, 2, 31, 31), fill=(62, 58, 66), outline=(24, 22, 28))
    for i, color in enumerate(((34, 24, 74), (66, 44, 142), (108, 82, 206), (168, 148, 246), (232, 226, 255))):
        d.ellipse((3 + i * 2, 5 + i * 2, 28 - i * 2, 28 - i * 2), fill=color)
    for start in (20, 140, 260):
        d.arc((6, 8, 25, 25), start, start + 60, fill=(214, 202, 255))
    return image


def door():
    """Heavy iron-bound planks filling a gap in a wall that runs from west to east."""
    image = Image.new("RGBA", (BIG, BIG))
    d = ImageDraw.Draw(image)
    d.rectangle((32, 20, 63, 63), fill=WOOD, outline=DARK)
    for x in range(38, 63, 6):
        d.line((x, 21, x, 62), fill=WOOD_DARK)
    for y in (27, 52):
        d.rectangle((32, y, 63, y + 4), fill=(74, 76, 82), outline=(34, 34, 38))
        for x in range(35, 63, 6):
            d.point((x, y + 2), fill=(190, 192, 198))
    d.ellipse((53, 39, 59, 45), fill=(196, 160, 72), outline=DARK)
    d.rectangle((55, 41, 56, 44), fill=DARK)
    return image


kinds |= {
    "stairs_down": {"label": "Stairs down", "group": "Ways", "frames": [add_picture(stairs(True))], "flat": True},
    "stairs_up": {"label": "Stairs up", "group": "Ways", "frames": [add_picture(stairs(False))], "flat": True},
    "hole": {"label": "Hole", "group": "Ways", "frames": [add_object("tiles", 44, 5, T)], "flat": True},
    "grate": {"label": "Grate", "group": "Ways", "frames": [add_object("tiles", 44, 0, T)], "flat": True},
    "portal": {"label": "Portal", "group": "Ways", "frames": [add_picture(portal())], "flat": True},
    "locked_door": {"label": "Locked door", "group": "Ways", "frames": [add_picture(door())]},
    "ladder": {"label": "Ladder", "group": "Ways", "frames": [add_picture(ladder())], **BLOCKS, "touch": True},
    "rope_spot": {"label": "Rope spot", "group": "Ways", "frames": [add_object("tiles", 44, 4, T)], "flat": True, "touch": True},
    "treasure_chest": {"label": "Treasure chest", "group": "Ways", "frames": [add_object("town", 3, 4)], **BLOCKS, "touch": True},
    "treasure_coffer": {"label": "Golden treasure chest", "group": "Ways", "frames": [add_object("town", 3, 0)], **BLOCKS, "touch": True},
}  # fmt: skip

for name in ("ore_rock", "crystal_rock"):  # to dig for ore
    kinds[name]["touch"] = True

# What stands in streets and dungeons, and the roofs. See tools/buildings.py.
kinds |= {
    "bars_wall": {"label": "Iron bars", "group": "Walls", "set": "bars", "frames": [add_picture(image) for image in buildings.bars()], **BLOCKS},
    "stall_red": {"label": "Market stall, red", "group": "Village", "frames": [add_picture(buildings.stall((186, 48, 44)))], **BLOCKS},
    "stall_blue": {"label": "Market stall, blue", "group": "Village", "frames": [add_picture(buildings.stall((52, 86, 160)))], **BLOCKS},
    "stall_green": {"label": "Market stall, green", "group": "Village", "frames": [add_picture(buildings.stall((58, 126, 66)))], **BLOCKS},
    "flower_box": {"label": "Flower box", "group": "Village", "frames": [add_picture(buildings.flower_box())], **BLOCKS},
    "cart": {"label": "Hay cart", "group": "Village", "frames": [add_picture(buildings.cart())], **BLOCKS},
    "bone_heap": {"label": "Heap of bones", "group": "Ruins", "frames": [add_picture(buildings.bone_heap(2, 1))], **BLOCKS},
    "skull_heap": {"label": "Heap of skulls", "group": "Ruins", "frames": [add_picture(buildings.bone_heap(4, 5))], **BLOCKS},
    "great_ribs": {"label": "Ribs of a giant", "group": "Ruins", "frames": [add_picture(buildings.ribs())], **BLOCKS},
}  # fmt: skip

shingles = lambda row, column: cell("tiles", row, column)  # noqa: E731
slate = buildings.recolored(shingles(19, 2), (96, 108, 126))
ROOFS = {  # label, the five pieces of the slopes, the eaves
    "red": ("Red roof", buildings.slope_pieces(shingles(18, 12)), buildings.eaves((118, 58, 34))),
    "crimson": ("Crimson roof", buildings.slope_pieces(shingles(18, 14)), buildings.eaves((112, 30, 26))),
    "blue": ("Blue roof", buildings.slope_pieces(buildings.recolored(shingles(19, 0), (62, 92, 164))), buildings.eaves((66, 72, 104))),
    "brown": ("Brown roof", buildings.slope_pieces(shingles(19, 2)), buildings.eaves((92, 58, 44))),
    "slate": ("Slate roof", buildings.slope_pieces(slate), buildings.eaves((74, 78, 90))),
    "green": ("Green roof", buildings.slope_pieces(buildings.recolored(shingles(18, 12), (74, 124, 88))), buildings.eaves((74, 66, 44))),
    "thatch": ("Thatched roof", buildings.slope_pieces(buildings.thatch()), buildings.eaves((120, 88, 44))),
    "board": ("Boarded roof", buildings.slope_pieces(shingles(18, 10)), buildings.eaves((82, 54, 32))),
    "tower": ("Tower roof", buildings.flat_pieces(shingles(19, 5)), buildings.battlements((128, 130, 136))),
    "black": ("Black tower roof", buildings.flat_pieces(shingles(18, 5)), buildings.battlements((66, 62, 70))),
}
roofs = {}
stack_of_bricks = add_picture(buildings.chimney((150, 92, 70)))
for name, (label, pieces, border) in ROOFS.items():
    # Pieces: north slope, south slope, ridge, north and south slope beside a ridge. Eaves: W, N, E, S and the corner.
    frames = {id(piece): add_picture(buildings.placed(piece)) for piece in pieces}
    roof = {"set": name, "frames": [frames[id(piece)] for piece in pieces], "eaves": [add_picture(image) for image in border]}
    roofs[f"{name}_roof"] = {"label": label, **roof}
    if name not in ("tower", "black"):
        roofs[f"{name}_chimney"] = {"label": f"{label} with a chimney", **roof, "on_top": stack_of_bricks}

# ------------------------------------------------------------------ creatures
# In creatures.png every look is one row of 12 frames: north, east, south, west,
# each standing, left step, right step. The pack lists them south, east, north, west.


def small(sheet, row, column):
    return [(sheet, *at, T) for at in run(row, column, 12)]


def big(sheet, row):
    """Twelve 2 x 2 frames filling two bands of eight."""
    return [(sheet, row + i // 8 * 2, i % 8 * 2, BIG) for i in range(12)]


def columns(sheet, row, column, size=BIG, frames=(0, 1, 2)):
    """One band per walking frame, with the four directions side by side."""
    step = size // T
    return [(sheet, row + frame * step, column + facing * step, size) for facing in range(4) for frame in frames]


def layered(sheet, row, layer):
    """Outfits stacked twelve bands high, with armour and colour masks beside each frame."""
    return [(sheet, row + i * 2, layer * 2, BIG) for i in range(12)]


def nogard(back, right, front, left):
    return [("nogard", row + frame * 2, column, BIG) for row, column in (front, right, back, left) for frame in range(3)]


soldier, warrior = [[layered(s, r, i) for i in range(5)] for s, r in (("c3", 0), ("c2", 18))]
bear = [("c1", 8 + (i // 8) * 2, i % 8 * 2, BIG) for i in (0, 2, 5, 7, 9, 12, 14, 16, 19, 21, 23, 26)]
boar = [("c1", 6, i * 2, BIG) for i in (0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 7, 7)]  # drawn with one step only

# label, frames, colour mask frames, layers drawn on top, masks of those layers
OUTFITS = {
    "soldier": ("Soldier", soldier[0], soldier[1], [], []),
    "knight": ("Knight", soldier[0], soldier[1], [soldier[2], soldier[3]], [soldier[4]]),
    "warrior": ("Warrior", warrior[0], warrior[1], [], []),
    "champion": ("Champion", warrior[0], warrior[1], [warrior[2], warrior[3]], [warrior[4]]),
    "noble": ("Noble", nogard((12, 0), (12, 4), (12, 8), (6, 8)), nogard((12, 2), (12, 6), (12, 10), (6, 10)), [], []),
    "farmer": ("Farmer", nogard((24, 0), (24, 4), (24, 8), (18, 8)), nogard((24, 2), (24, 6), (24, 10), (18, 10)), [], []),
    "hunter": ("Hunter", nogard((18, 0), (18, 2), (18, 4), (18, 6)), None, [], []),
    "wanderer": ("Wanderer", columns("c2", 6, 8), None, [], []),
    "mage": ("Star mage", big("c3", 32), None, [], []),
    "violet_mage": ("Violet mage", big("c3", 36), None, [], []),
    "crimson_mage": ("Crimson mage", big("c3", 40), None, [], []),
    "druid": ("Druid", big("c2", 54), None, [], []),
    "sage": ("Sage", big("c2", 58), None, [], []),
    "wizard": ("Wizard", big("c2", 50), None, [], []),
}
CREATURES = {
    "cat": ("Cat", small("c1", 0, 1)),
    "pig": ("Wild pig", small("c1", 4, 3)),
    "beetle": ("Beetle", small("c2", 0, 1)),
    "bird": ("Bird", small("c2", 1, 0)),
    "larva": ("Larva", [("c2", 4 + f // 2, 10 + f % 2 * 3 + i, T) for f in range(4) for i in range(3)]),
    "wasp": ("Giant wasp", big("c1", 55)),
    "centipede": ("Centipede", big("c1", 59)),
    "boar": ("Boar", boar),
    "bear": ("War bear", bear),
    "goblin": ("Goblin", small("c1", 4, 15)),
    "imp": ("Imp", small("c1", 1, 0)),
    "skeleton": ("Skeleton knight", small("c1", 1, 15)),
    "cultist": ("Skull cultist", small("c1", 2, 11)),
    "ghost": ("Ghost", small("c1", 3, 7)),
    "seraph": ("Seraph", small("c1", 16, 0)),
    "valkyrie": ("Valkyrie", small("c1", 16, 12)),
    "lizard": ("Lizardman", columns("c2", 6, 0, frames=(0, 2, 4))),
    # The pack shows these from one side only, so tools/creatures.py models them.
    "watcher": ("Flying eye", None),
    "serpent": ("Great serpent", None),
    "troll": ("Cave troll", None),
    "brown_bear": ("Brown bear", None),
    "treant": ("Blighted treant", None),
    "dragon": ("Dragon", None),
    "bone_dragon": ("Bone dragon", None),
    "dread_beast": ("Dread beast", None),
    "abyssal_maw": ("Abyssal maw", None),
    "infernal_maw": ("Infernal maw", None),
    "robotron": ("Robotron", None),
    "husher": ("Husher", None),
    "chain_warden": ("Chain warden", None),
    "nightmare_lord": ("Lord of nightmares", None),
    "training_dummy": ("Training dummy", None),
    "exercise_dummy": ("Exercise dummy", None),
}
FLIES = {"bird", "wasp", "watcher"}  # their wings never rest


def frame_image(at):
    sheet, row, column, size = at
    image = Image.new("RGBA", (BIG, BIG))
    image.paste(cell(sheet, row, column, size), (BIG - size, BIG - size))
    return image


def strip(*layers):
    """One row of the sheet, reordered to north, east, south, west."""
    row = Image.new("RGBA", (BIG * 12, BIG))
    for source, target in enumerate((2, 1, 0, 3)):
        for frame in range(3):
            for layer in layers:
                row.alpha_composite(frame_image(layer[source * 3 + frame]), ((target * 3 + frame) * BIG, 0))
    return row


def check(name, image):
    """Everybody turns, and moves when they walk."""
    frames = [image.crop((i * BIG, 0, (i + 1) * BIG, BIG)).tobytes() for i in range(12)]
    if len(set(frames[::3])) < 4:
        raise SystemExit(f"{name} looks the same in two directions")
    for i in range(0, 12, 3):
        if frames[i] in frames[i + 1 : i + 3]:
            raise SystemExit(f"{name} does not move its legs in direction {i // 3}")


def armor():
    """The pack's armour in rows, to be coloured like whatever somebody wears: the helmet, then shoulders and knees, then the backpack,
    then what else there is for heads. The game knows them by this order, see `Figure` in client/src/game/dress.ts."""
    whole, parts = strip(soldier[2]), strip(soldier[1])
    helmet, plates = (Image.new("RGBA", whole.size) for _ in range(2))
    for x in range(whole.width):
        left = x // BIG * BIG
        for y in range(BIG):
            if (pixel := whole.getpixel((x, y)))[3]:
                around = parts.crop((max(left, x - 3), max(0, y - 3), min(left + BIG, x + 4), min(BIG, y + 4))).get_flattened_data()
                head = any(a and r > 127 and g > 127 for r, g, _, a in around)
                (helmet if head else plates).putpixel((x, y), pixel)
    figure = strip(soldier[0])
    for x in range(whole.width):  # a few pixels hang in the air without a helmet
        left = x // BIG * BIG
        for y in range(BIG):
            around = (max(left, x - 1), max(0, y - 1), min(left + BIG, x + 2), min(BIG, y + 2))
            if plates.getpixel((x, y))[3] and sum(a > 0 for part in (plates, figure) for *_, a in part.crop(around).get_flattened_data()) < 2:
                plates.putpixel((x, y), (0, 0, 0, 0))
    return [helmet, plates, strip(soldier[3]), *headgear.rows(helmet, figure, parts, strip(big("c2", 50)))]


rows, masks, looks = [], [], {}
for group, entries in (("outfit", OUTFITS), ("creature", CREATURES)):
    for name, (label, frames, *more) in entries.items():
        mask, over, over_masks = more or (None, [], [])
        image = strip(frames, *over) if frames else creatures.strip(name)
        check(name, image)
        front = image.crop((BIG * 6, 0, BIG * 7, BIG)).getbbox()
        looks[name] = {
            "label": label, "group": group, "row": len(rows), "height": BIG - front[1], "center": (front[0] + front[2]) // 2,
        }  # fmt: skip
        if name in FLIES:
            looks[name]["flies"] = True
        if mask:
            # Armour covers the clothes underneath, so it hides their mask too.
            painted = strip(mask)
            for layer in over:
                hidden = strip(layer).getchannel("A").point(lambda a: 255 if a else 0)
                painted.paste((0, 0, 0, 0), mask=hidden)
            for layer in over_masks:
                painted.alpha_composite(strip(layer))
            looks[name]["mask"] = len(masks)
            masks.append(painted)
        rows.append(image)

# ---------------------------------------------------------------------- items
# One tile each: what lies on the ground and in a backpack.

ITEMS = {
    "Swords": ("gear", {
        "dagger": ("Dagger", 6, 3), "training_sword": ("Training sword", 3, 1), "short_sword": ("Short sword", 0, 12), "sword": ("Sword", 6, 7),
        "longsword": ("Longsword", 0, 13), "broadsword": ("Broadsword", 7, 5), "sabre": ("Sabre", 1, 13), "scimitar": ("Scimitar", 10, 4),
        "greatsword": ("Greatsword", 9, 3), "royal_sword": ("Royal sword", 8, 4), "golden_sword": ("Golden sword", 0, 10),
        "frost_sword": ("Frost sword", 6, 10), "fire_sword": ("Fire sword", 3, 14), "crystal_sword": ("Crystal sword", 8, 8),
        "rune_sword": ("Rune sword", 5, 0), "bone_sword": ("Bone sword", 2, 0), "blood_sword": ("Blood sword", 4, 4),
        "serrated_sword": ("Serrated sword", 1, 12), "red_sword": ("Red sword", 10, 0), "cleaver": ("Cleaver", 10, 6),
    }),
    "Axes": ("gear", {
        "hand_axe": ("Hand axe", 13, 15), "axe": ("Axe", 14, 0), "hatchet": ("Hatchet", 15, 5), "battle_axe": ("Battle axe", 13, 7),
        "double_axe": ("Double axe", 16, 3), "dark_axe": ("Dark axe", 15, 0), "golden_axe": ("Golden axe", 16, 4), "blood_axe": ("Blood axe", 14, 7),
        "frost_axe": ("Frost axe", 17, 1), "reaper": ("Reaper", 16, 12), "scythe": ("Scythe", 13, 13),
    }),
    "Clubs": ("gear", {
        "wooden_club": ("Wooden club", 5, 15), "mace": ("Mace", 11, 3), "hammer": ("Hammer", 11, 7), "iron_ball": ("Iron ball mace", 11, 11),
        "war_hammer": ("War hammer", 12, 4), "golden_hammer": ("Golden hammer", 12, 10), "frost_mace": ("Frost mace", 12, 8), "maul": ("Maul", 11, 14),
        "gilded_maul": ("Gilded maul", 12, 11),
    }),
    "Bows": ("gear", {
        "short_bow": ("Short bow", 18, 12), "bow": ("Bow", 18, 9), "long_bow": ("Long bow", 19, 15), "silver_bow": ("Silver bow", 18, 7),
        "vine_bow": ("Vine bow", 18, 13), "frost_bow": ("Frost bow", 19, 4), "fire_bow": ("Fire bow", 20, 1), "crossbow": ("Crossbow", 19, 0),
        "heavy_crossbow": ("Heavy crossbow", 19, 3),
    }),
    "Ammunition": ("misc", {
        "arrow": ("Arrows", 31, 8), "fire_arrow": ("Burning arrow", 0, 6), "steel_arrow": ("Steel arrow", 2, 1), "bolt": ("Bolt", 1, 2),
    }),
    "Wands and staves": ("gear", {
        "wand": ("Wand", 21, 15), "ember_wand": ("Ember wand", 21, 11), "frost_staff": ("Frost staff", 21, 4), "staff": ("Staff", 21, 0),
        "oak_staff": ("Oak staff", 21, 6), "carved_staff": ("Carved staff", 21, 10), "sceptre": ("Sceptre", 22, 7), "skull_staff": ("Pale staff", 21, 14),
        "vine_staff": ("Vine staff", 22, 11), "star_wand": ("Star wand", 22, 12), "crystal_wand": ("Crystal wand", 23, 1),
    }),
    "Books": ("gear", {
        "spellbook": ("Spellbook", 21, 12), "red_book": ("Red book", 21, 13), "open_book": ("Open book", 21, 3), "star_tome": ("Star tome", 23, 2),
        "moss_tome": ("Moss tome", 23, 3),
    }),
    "Shields": ("gear", {
        "wooden_shield": ("Wooden shield", 24, 5), "plank_shield": ("Plank shield", 25, 4), "round_shield": ("Round shield", 25, 0),
        "iron_shield": ("Iron shield", 25, 8), "tower_shield": ("Tower shield", 25, 7), "crusader_shield": ("Crusader shield", 24, 10),
        "lion_shield": ("Lion shield", 24, 11), "azure_shield": ("Azure shield", 24, 14), "dark_shield": ("Dark shield", 24, 12),
        "bone_shield": ("Bone shield", 25, 14), "sun_shield": ("Sun shield", 25, 15), "steel_shield": ("Steel shield", 26, 8),
    }),
    "Helmets": ("gear", {
        "hood": ("Hood", 28, 7), "leather_cap": ("Leather cap", 27, 2), "iron_helmet": ("Iron helmet", 27, 3), "brass_helmet": ("Brass helmet", 27, 4),
        "soldier_helmet": ("Soldier helmet", 28, 12), "steel_helmet": ("Steel helmet", 30, 13), "viking_helmet": ("Viking helmet", 27, 8),
        "horned_helmet": ("Horned helmet", 28, 10), "crested_helmet": ("Crested helmet", 29, 12), "crusader_helmet": ("Crusader helmet", 29, 1),
        "golden_helmet": ("Golden helmet", 29, 9), "winged_helmet": ("Winged helmet", 28, 1), "demon_helmet": ("Demon helmet", 31, 4),
        "straw_hat": ("Straw hat", 28, 5), "grey_hat": ("Grey hat", 30, 1), "moon_hat": ("Moon hat", 30, 12), "violet_hat": ("Violet hat", 31, 8),
        "crown": ("Crown", 29, 4),
    }),
    "Body": ("gear", {
        "tunic": ("Tunic", 32, 15), "leather_armor": ("Leather armor", 32, 3), "scout_armor": ("Scout armor", 32, 0), "chain_armor": ("Chain armor", 34, 7),
        "scale_armor": ("Scale armor", 36, 2), "brass_armor": ("Brass armor", 33, 1), "plate_armor": ("Plate armor", 33, 2), "knight_armor": ("Knight armor", 33, 0),
        "dark_armor": ("Dark armor", 34, 10), "golden_armor": ("Golden armor", 32, 5), "moss_armor": ("Moss armor", 34, 6), "steel_armor": ("Steel armor", 34, 3),
        "hunter_coat": ("Hunter coat", 35, 8), "ranger_coat": ("Ranger coat", 33, 12), "blue_robe": ("Blue robe", 35, 7), "red_robe": ("Red robe", 35, 6),
        "white_robe": ("White robe", 32, 7), "violet_robe": ("Violet robe", 33, 11), "azure_robe": ("Azure robe", 32, 2),
    }),
    "Legs": ("gear", {
        "leather_legs": ("Leather legs", 39, 2), "green_trousers": ("Green trousers", 39, 7), "scout_legs": ("Scout legs", 39, 0), "chain_legs": ("Chain legs", 39, 8),
        "plate_legs": ("Plate legs", 39, 4), "dark_legs": ("Dark legs", 39, 10), "blue_trousers": ("Blue trousers", 39, 9), "azure_legs": ("Azure legs", 39, 1),
        "golden_legs": ("Golden legs", 39, 3), "gilded_legs": ("Gilded legs", 39, 11),
    }),
    "Boots": ("gear", {
        "leather_boots": ("Leather boots", 41, 10), "sandals": ("Cloth shoes", 41, 0), "fur_boots": ("Fur boots", 41, 1), "blue_boots": ("Blue boots", 41, 2),
        "green_boots": ("Green boots", 41, 3), "golden_boots": ("Golden boots", 41, 4), "dark_boots": ("Dark boots", 41, 5), "winged_boots": ("Winged boots", 41, 6),
        "steel_boots": ("Steel boots", 41, 7), "royal_boots": ("Royal boots", 41, 9),
    }),
    "Bags": ("gear", {
        "satchel": ("Satchel", 42, 2), "backpack": ("Backpack", 42, 0), "red_bag": ("Red bag", 42, 1), "large_backpack": ("Large backpack", 42, 3),
        "travel_backpack": ("Travel backpack", 42, 4),
    }),
    "Jewellery": ("gear", {
        "gold_ring": ("Gold ring", 46, 7), "silver_ring": ("Silver ring", 46, 8), "gem_ring": ("Gem ring", 46, 5), "copper_ring": ("Copper ring", 46, 2),
        "amulet": ("Amulet", 45, 0), "ankh": ("Ankh", 45, 1), "tooth": ("Tooth", 45, 2), "gold_chain": ("Gold chain", 45, 3), "silver_chain": ("Silver chain", 45, 4),
        "pendant": ("Pendant", 45, 5), "fang_necklace": ("Fang necklace", 45, 6), "moon_necklace": ("Moon necklace", 45, 7),
    }),
    "Potions": ("gear", {
        "small_red_potion": ("Small red potion", 44, 5), "red_potion": ("Red potion", 44, 2), "large_red_potion": ("Large red potion", 44, 1),
        "small_blue_potion": ("Small blue potion", 44, 0), "blue_potion": ("Blue potion", 44, 3), "white_potion": ("White potion", 44, 4),
        "flask": ("Flask", 44, 7), "winged_potion": ("Winged red potion", 43, 12), "violet_potion": ("Winged violet potion", 43, 13),
    }),
    "Runes": ("misc", {
        "nature_rune": ("Green rune", 28, 6), "fire_rune": ("Red rune", 28, 7), "ice_rune": ("Blue rune", 28, 8), "arcane_rune": ("Violet rune", 28, 9),
    }),
    "Goods": ("misc", {
        "coins": ("Gold coins", 36, 8), "silver_coins": ("Silver coins", 36, 2), "meat": ("Meat", 33, 10), "drumstick": ("Drumstick", 33, 4),
        "cheese": ("Cheese", 33, 6), "cherry": ("Cherry", 33, 0), "horn": ("Horn", 27, 0), "claw": ("Claw", 27, 5), "stinger": ("Stinger", 27, 11),
        "worm": ("Worm", 26, 5), "shell": ("Shell", 26, 4), "hide": ("Pale hide", 25, 4), "scale": ("Scale", 25, 5), "ember": ("Living ember", 25, 6),
        "web": ("Web", 26, 3), "leaf": ("Clover", 28, 5), "coal": ("Coal", 37, 5), "copper_ore": ("Copper ore", 38, 3), "iron_ore": ("Iron ore", 38, 10),
        "iron_bar": ("Iron bar", 38, 11), "copper_bar": ("Copper bar", 38, 4), "sapphire": ("Sapphire", 39, 1), "aquamarine": ("Aquamarine", 39, 9),
        "ruby": ("Ruby", 40, 1), "emerald": ("Emerald", 40, 9), "amethyst": ("Amethyst", 41, 1), "amber": ("Amber", 41, 3), "diamond": ("Diamond", 41, 5),
        "large_ruby": ("Large ruby", 41, 6), "star_crystal": ("Star crystal", 25, 0),
    }),
}  # fmt: skip

item_images, item_sprites = [], {}
for group, (sheet, entries) in ITEMS.items():
    for name, (label, row, column) in entries.items():
        item_sprites[name] = {"label": label, "group": group, "frame": len(item_images)}
        item_images.append(cell(sheet, row, column))


def add_item(name, label, group, draw):
    image = Image.new("RGBA", (T, T))
    draw(ImageDraw.Draw(image))
    item_sprites[name] = {"label": label, "group": group, "frame": len(item_images)}
    item_images.append(image)


def draw_rope(d):
    for i in range(4):
        box = (6 + i, 8 + i * 3, 25 - i, 21 + i * 2)
        d.ellipse(box, outline=(74, 50, 24), width=3)
        d.arc(box, 200, 340, fill=(204, 168, 106), width=2)
        d.arc(box, 20, 160, fill=(160, 122, 68), width=2)
    d.line((22, 22, 28, 28), fill=(74, 50, 24), width=4)
    d.line((22, 22, 27, 27), fill=(204, 168, 106), width=2)


def draw_key(metal, light, dark):
    def draw(d):
        d.ellipse((4, 4, 15, 15), outline=dark, width=4)
        d.ellipse((5, 5, 14, 14), outline=metal, width=2)
        d.line((13, 13, 26, 26), fill=dark, width=5)
        d.line((13, 13, 25, 25), fill=metal, width=3)
        d.line((13, 12, 24, 23), fill=light)
        for x, y in ((20, 25), (24, 21)):
            d.line((x, y, x + (-4 if x == 20 else 4), y + (4 if x == 20 else -4)), fill=dark, width=4)
            d.line((x, y, x + (-3 if x == 20 else 3), y + (3 if x == 20 else -3)), fill=metal, width=2)

    return draw


add_item("rope", "Rope", "Tools and keys", draw_rope)
add_item("iron_key", "Iron key", "Tools and keys", draw_key((150, 154, 162), (214, 218, 226), (52, 54, 60)))
add_item("bone_key", "Bone key", "Tools and keys", draw_key((206, 196, 168), (240, 234, 214), (92, 80, 58)))
add_item("gold_key", "Golden key", "Tools and keys", draw_key((218, 168, 52), (252, 224, 130), (104, 70, 18)))


def add_tinted(name, label, group, source, tint, share=1.0):
    """Another item in another color: its light and shadow stay, and of its own colors whatever `share` leaves."""
    image = item_images[item_sprites[source]["frame"]].copy()
    pixels = image.load()
    for x in range(T):
        for y in range(T):
            *color, alpha = pixels[x, y]
            light = max(color)
            pixels[x, y] = (*(round(min(255, light * part // 200) * share + own * (1 - share)) for part, own in zip(tint, color)), alpha)
    item_sprites[name] = {"label": label, "group": group, "frame": len(item_images)}
    item_images.append(image)


# What 100 coins of one kind become. The silver ones of the pack are platinum.
add_tinted("crystal_coins", "Crystal coins", "Goods", "silver_coins", (96, 214, 236))
add_tinted("purple_coins", "Purple coins", "Goods", "silver_coins", (184, 84, 236))


def draw_fist(cloth, light, dark, metal=None, claws=None):
    """A fist from the side, wrapped in cloth or leather, with a plate or claws over the knuckles if it has any."""

    def draw(d):
        d.polygon([(3, 21), (9, 15), (17, 23), (11, 29)], fill=cloth, outline=dark)  # the wrist
        for i in range(3):
            d.line((5 + i * 3, 19 - i * 2 + 1, 12 + i * 3, 27 - i * 2), fill=light if i % 2 else dark)
        d.rounded_rectangle((9, 7, 24, 22), 5, fill=cloth, outline=dark)
        for i in range(4):  # fingers
            d.line((13 + i * 3, 8 + i, 17 + i * 2, 13 + i * 2), fill=light)
        d.line((12, 18, 19, 20), fill=dark, width=2)  # the thumb
        d.line((11, 11, 14, 8), fill=light, width=2)
        if metal:
            shine = tuple(min(255, c + 60) for c in metal)
            d.polygon([(16, 5), (21, 5), (27, 11), (27, 17), (23, 18), (22, 12)], fill=metal, outline=dark)
            d.line((18, 6, 25, 12), fill=shine)
        for x, y in ((19, 4), (24, 8), (27, 14)) if claws else ():
            d.polygon([(x - 2, y + 2), (x + 1, y + 4), (x + 4, y - 4)], fill=claws, outline=dark)

    return draw


for name, label, *colors in (
    ("hand_wraps", "Hand wraps", (214, 202, 174), (244, 236, 214), (92, 80, 58)),
    ("leather_knuckles", "Leather knuckles", (150, 96, 50), (200, 144, 88), (62, 36, 16)),
    ("iron_knuckles", "Iron knuckles", (116, 76, 44), (164, 116, 72), (44, 30, 20), (150, 156, 166)),
    ("tiger_claws", "Tiger claws", (196, 120, 40), (240, 176, 84), (66, 36, 12), None, (240, 236, 220)),
    ("steel_gauntlets", "Steel gauntlets", (128, 140, 160), (196, 208, 224), (40, 46, 60), (186, 196, 212)),
    ("ember_fists", "Ember fists", (150, 40, 24), (250, 150, 50), (58, 12, 10), (226, 96, 36), (255, 210, 96)),
    ("spirit_fists", "Spirit fists", (70, 60, 120), (150, 150, 236), (24, 20, 50), (110, 190, 226), (206, 246, 255)),
):
    add_item(name, label, "Fist weapons", draw_fist(*colors))



def draw_scythe(wood, blade, shine, glow=None, teeth=False):
    """A long crooked handle, and a blade that reaches back over it."""
    dark = tuple(c // 4 for c in wood)

    def draw(d):
        handle = [(4, 29), (10, 22), (17, 15), (25, 5)]
        d.line(handle, fill=dark, width=5, joint="curve")
        d.line(handle, fill=wood, width=3, joint="curve")
        d.line([(x, y - 1) for x, y in handle], fill=tuple(min(255, c + 55) for c in wood), width=1)
        for x, y in ((10, 22), (17, 15)):  # what the hands hold
            d.line((x - 1, y - 2, x + 3, y + 2), fill=dark, width=3)
        edge = [(28, 7), (26, 3), (20, 1), (13, 2), (7, 6), (3, 13), (9, 9), (15, 7), (21, 7), (25, 9)]
        d.polygon(edge, fill=blade, outline=tuple(c // 4 for c in blade))
        d.line([(24, 4), (19, 3), (13, 4), (8, 7), (5, 11)], fill=shine, width=1)
        if teeth:
            for x, y in ((8, 9), (13, 7), (18, 7)):
                d.polygon([(x, y), (x + 3, y), (x, y + 4)], fill=shine)
        if glow:
            d.ellipse((23, 3, 28, 8), fill=glow, outline=tuple(c // 3 for c in glow))
            d.point((25, 4), fill=(255, 255, 255))

    return draw


for name, label, *colors in (
    ("bone_sickle", "Bone scythe", (120, 84, 50), (216, 206, 178), (250, 246, 230)),
    ("grave_scythe", "Grave scythe", (92, 66, 46), (128, 138, 150), (214, 222, 232)),
    ("soul_scythe", "Soul scythe", (58, 74, 92), (96, 196, 214), (214, 252, 255), (120, 240, 255)),
    ("mourning_scythe", "Mourning scythe", (62, 48, 66), (142, 120, 172), (222, 206, 246), (186, 110, 255), True),
    ("ascendant_scythe", "Ascendant scythe", (110, 66, 30), (236, 168, 64), (255, 236, 160), (255, 120, 50)),
    ("riven_scythe", "Riven scythe", (52, 50, 96), (122, 116, 236), (214, 210, 255), (120, 220, 255), True),
    ("bloodroot_scythe", "Bloodroot scythe", (72, 32, 28), (196, 38, 52), (255, 150, 140), (150, 255, 110), True),
    ("dreamshard_scythe", "Dreamshard scythe", (60, 30, 84), (206, 96, 255), (250, 214, 255), (120, 255, 240), True),
):
    add_item(name, label, "Scythes", draw_scythe(*colors))

# What the bosses of the ordeals leave: the same eight things in three colors.
for prefix, title, tint in (
    ("ascendant", "Ascendant", (255, 176, 60)), ("riven", "Riven", (132, 120, 255)), ("bloodroot", "Bloodroot", (232, 40, 56)), ("dreamshard", "Dreamshard", (206, 96, 255)),
):  # fmt: skip
    for part, label, group, source in (
        ("blade", "blade", "Swords", "royal_sword"), ("axe", "axe", "Axes", "dark_axe"), ("bow", "bow", "Bows", "silver_bow"),
        ("staff", "staff", "Wands and staves", "carved_staff"), ("fists", "fists", "Fist weapons", "steel_gauntlets"),
        ("plate", "plate", "Body", "knight_armor"), ("helm", "helm", "Helmets", "winged_helmet"), ("ring", "ring", "Jewellery", "gem_ring"),
    ):  # fmt: skip
        add_tinted(f"{prefix}_{part}", f"{title} {label}", group, source, tint, 0.65)

# What gives life and mana back.
add_tinted("bloodstone", "Bloodstone", "Goods", "diamond", (255, 48, 64))
add_tinted("moonstone", "Moonstone", "Goods", "diamond", (176, 128, 255))
add_tinted("blood_pendant", "Blood pendant", "Jewellery", "pendant", (255, 56, 64), 0.7)
add_tinted("moon_pendant", "Moon pendant", "Jewellery", "moon_necklace", (150, 150, 255), 0.7)

# Rods for the wardens and crossbows for the rangers, next to the wands and bows. The first three are the ordeals.
for prefix, title, tint in (
    ("ascendant", "Ascendant", (255, 176, 60)), ("riven", "Riven", (132, 120, 255)), ("bloodroot", "Bloodroot", (232, 40, 56)), ("dreamshard", "Dreamshard", (206, 96, 255)),
    ("mourning", "Mourning", (150, 214, 150)), ("hollow", "Hollow", (196, 206, 224)),
):  # fmt: skip
    if prefix != "hollow":
        add_tinted(f"{prefix}_rod", f"{title} rod", "Wands and staves", "sceptre", tint, 0.75)
    if prefix != "mourning":
        add_tinted(f"{prefix}_crossbow", f"{title} crossbow", "Bows", "crossbow", tint, 0.75)
add_tinted("heavy_crossbow", "Heavy crossbow", "Bows", "crossbow", (150, 158, 170), 0.8)
add_tinted("fire_bolt", "Burning bolt", "Ammunition", "bolt", (255, 120, 40), 0.8)
add_tinted("steel_bolt", "Steel bolt", "Ammunition", "bolt", (190, 202, 220), 0.8)

# Exercise weapons: each in wood, steel, gold and crystal, by how many charges it has.
for prefix, title, tint, share in (("", "Exercise", (206, 150, 92), 0.95), ("durable_", "Durable exercise", (150, 190, 236), 0.95), ("lasting_", "Lasting exercise", (255, 204, 70), 0.95), ("grand_", "Grand exercise", (212, 112, 255), 0.95)):
    for thing, source in (("sword", "training_sword"), ("axe", "hand_axe"), ("club", "mace"), ("wraps", "hand_wraps"), ("shield", "round_shield"), ("bow", "bow"), ("wand", "wand")):
        add_tinted(f"{prefix}exercise_{thing}", f"{title} {thing}", "Exercise weapons", source, tint, share)

for name, label, item in (
    ("sign_weapons", "Sign of a smith", "sword"), ("sign_magic", "Sign of a potion shop", "red_potion"), ("sign_bank", "Sign of a bank", "coins"),
    ("sign_inn", "Sign of an inn", "drumstick"), ("sign_armor", "Sign of an armourer", "chain_armor"), ("sign_books", "Sign of a library", "spellbook"),
):  # fmt: skip
    picture = item_images[item_sprites[item]["frame"]]
    kinds[name] = {"label": label, "group": "Village", "frames": [add_picture(buildings.shop_sign(picture))], **BLOCKS}

# ----------------------------------------------------------------------- save


def grid(images, size, gap=0):
    """With a gap, each tile's edge pixels are repeated around it so scaling never shows seams."""
    pitch = size + 2 * gap
    sheet = Image.new("RGBA", (COLUMNS * pitch, -(-len(images) // COLUMNS) * pitch))
    for i, image in enumerate(images):
        x, y = i % COLUMNS * pitch + gap, i // COLUMNS * pitch + gap
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)) if gap else ():
            sheet.paste(image, (x + dx, y + dy))
        sheet.paste(image, (x, y))
    return sheet


def stack(strips):
    sheet = Image.new("RGBA", (BIG * 12, BIG * len(strips)))
    for i, image in enumerate(strips):
        sheet.paste(image, (0, i * BIG))
    return sheet


sprites = OUT / "sprites"
sheets = {"ground": grid(ground, T, 1), "objects": grid(objects, BIG), "creatures": stack(rows), "masks": stack(masks), "gear": stack(armor()), "items": grid(item_images, T)}
for name, image in sheets.items():
    image.save(sprites / f"{name}.png", optimize=True)
tileset = {"columns": COLUMNS, "ground_tiles": len(ground), "terrains": terrains, "objects": kinds, "roofs": roofs, "looks": looks, "items": item_sprites}
lines = [f' "{key}": {json.dumps(value)}' if not isinstance(value, dict) else
         f' "{key}": {{\n' + ",\n".join(f'  "{k}": {json.dumps(v)}' for k, v in value.items()) + "\n }"
         for key, value in tileset.items()]  # fmt: skip
(OUT / "tileset.json").write_text("{\n" + ",\n".join(lines) + "\n}\n", "utf-8")
print(f"{len(terrains)} terrains, {len(kinds)} objects, {len(looks)} looks ({len(masks)} with colours), {len(item_sprites)} items")
