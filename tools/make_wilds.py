"""Invents a hundred monsters and fifty bosses, and ten wild regions for them to live in. Under the last
one lie five more floors, with fifty monsters and twenty-five bosses.

    server\\.venv\\Scripts\\python tools\\make_wilds.py --overwrite

Everything follows from the numbers in REGIONS: the monsters come from the same
generator as in the studio (server/game/generator.py), and the maps are dug here.
The same seeds always give the same world. Afterwards it all belongs to the studio
and the map editor; running this again replaces what it has made, including any
changes to it, and leaves the rest of the content alone.
"""

import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
sys.path.insert(0, str(ROOT / "server"))

from beings import RARE_GEAR, spoils  # noqa: E402
from cave import Cave, reachable  # noqa: E402
from ways import TWINS, merged, open_gate, read, twinned, write  # noqa: E402

from game import generator  # noqa: E402

KINDS, BOSSES = 10, 5  # in each region
LEECHES = ("bloodstone", "moonstone", "blood_pendant", "moon_pendant")  # spoils() gives the stones out, and nobody here has the pendants
LATER = ("fire_bolt", "steel_bolt")  # made after the regions, whose loot should stay the same
CELL = 24  # tiles from the middle of one den to the next
COLUMNS = KINDS // 2
WIDTH, HEIGHT = CELL * COLUMNS + 8, CELL * 4 + 8
HUB = "crossing"
GATE = 46, 46  # in the middle of Rivermeet
RESPAWN = {"monster": 45, "boss": 3600}  # seconds; stronger bosses take longer


@dataclass(frozen=True)
class Region:
    key: str
    name: str
    theme: str
    first: int  # level of the weakest monster
    last: int  # and of the strongest
    floor: str
    second: str
    wall: str
    things: tuple[str, ...]


REGIONS = (
    Region("tanglewood", "The Tanglewood", "wildwood", 6, 15, "forest", "mud", "crag_wall", ("fern_mound", "bush", "toadstools", "fallen_log", "fern")),
    Region("hive", "The Hollow Hive", "vermin", 12, 23, "dirt", "dark_dirt", "cave_wall", ("purple_mushroom", "white_mushrooms", "bones", "small_stones")),
    Region("troll_warrens", "The Troll Warrens", "goblinoids", 19, 31, "cave", "gravel", "cave_wall", ("crate", "log_stack", "bones", "barrel", "small_stones")),
    Region("howling_glen", "The Howling Glen", "beasts", 27, 39, "wild_grass", "forest", "crag_wall", ("boulder", "mossy_boulder", "tall_grass", "bush", "bones")),
    Region("scaled_depths", "The Scaled Depths", "reptiles", 35, 49, "sand", "cracked", "crag_wall", ("round_boulder", "rust_rock", "bones", "flat_stones", "cactus")),
    Region("bone_catacombs", "The Bone Catacombs", "undead", 44, 59, "mossy_cobble", "slabs", "slate_wall", ("tomb", "bones", "broken_tablet", "small_stones", "bones")),
    Region("hexers_maze", "The Hexers' Maze", "arcane", 54, 71, "marble", "flagstone", "castle_wall", ("bookshelf", "tablet", "crystal_rock", "small_stones")),
    Region("abyss_mouth", "The Mouth of the Abyss", "demons", 65, 84, "obsidian", "cracked", "crag_wall", ("dark_rock", "fire_basin", "bones", "small_stones")),
    Region("fallen_choir", "The Fallen Choir", "celestials", 78, 98, "marble", "slabs", "castle_wall", ("bust", "tall_pillar", "small_stones", "broken_tablet")),
    Region("worlds_end", "World's End", "demons", 92, 115, "cracked", "obsidian", "crag_wall", ("crystal_rock", "dark_pillar", "bones", "flat_stones")),
)  # fmt: skip

# Under World's End, each reached from the one above. The stairs let nobody down who is far too weak.
FLOORS = (
    Region("worlds_end_2", "World's End: The Buried Host", "undead", 116, 140, "slabs", "mossy_cobble", "slate_wall", ("tomb", "bones", "broken_tablet", "small_stones", "bones")),
    Region("worlds_end_3", "World's End: The Drowned Library", "arcane", 141, 170, "flagstone", "marble", "castle_wall", ("bookshelf", "tablet", "crystal_rock", "small_stones")),
    Region("worlds_end_4", "World's End: The Broken Heaven", "celestials", 171, 205, "slabs", "marble", "castle_wall", ("bust", "tall_pillar", "small_stones", "broken_tablet")),
    Region("worlds_end_5", "World's End: The Wyrm Roots", "reptiles", 206, 250, "cracked", "sand", "crag_wall", ("round_boulder", "rust_rock", "bones", "flat_stones")),
    Region("worlds_end_6", "World's End: The Last Dark", "demons", 251, 300, "obsidian", "cracked", "crag_wall", ("dark_rock", "fire_basin", "dark_pillar", "bones")),
)  # fmt: skip
STAIRS_FROM = 10  # levels below the weakest monster of a floor


# ------------------------------------------------------------- creatures


def spread(first: int, last: int, count: int) -> list[int]:
    """Levels at even distances."""
    return [round(first + (last - first) * i / (count - 1)) for i in range(count)]


def fresh(taken: set[str], looks: set[str], start: int, **wanted) -> dict:
    """The first invention from `start` on whose name nobody has yet, and which looks like no other of its kind in the region."""
    for seed in range(start, start + 2000):
        made = generator.generate(seed, **wanted)
        appearance = made["look"]["sprite"] + made["look"].get("tint", "")
        if made["key"] not in taken and appearance not in looks:
            taken.add(made["key"])
            looks.add(appearance)
            return made
    raise SystemExit(f"Nothing new is left in {wanted['theme']} at level {wanted['level']}.")


def inhabitants(region: Region, number: int, taken: set[str], goods) -> tuple[list[dict], list[dict]]:
    rng, monsters, bosses = random.Random(f"wilds/{region.key}"), [], []
    looks, boss_looks = set(), set()  # a boss is larger and glows, so it may share its colours with an ordinary monster
    for i, level in enumerate(spread(region.first, region.last, KINDS)):
        monsters.append(fresh(taken, looks, number * 10_000 + i * 100, level=level, theme=region.theme, goods=goods))
    helpers = [(monster["key"], monster["level"]) for monster in monsters]
    for i, level in enumerate(spread(region.first + 3, region.last + 4, BOSSES)):
        bosses.append(fresh(taken, boss_looks, number * 10_000 + 5000 + i * 100, level=level, boss=True, theme=region.theme, helpers=helpers, goods=goods))
    for made in (*monsters, *bosses):
        known = {row["item"] for row in made["loot"]}
        made["loot"] += [row for row in spoils(made["level"], made["is_boss"], rng) if row["item"] not in known]
        made["loot"] = twinned(made["loot"])
    return monsters, bosses


# ------------------------------------------------------------------ maps


def dens(rng: random.Random) -> tuple[list[tuple[int, int]], list[tuple[int, int, int]]]:
    """Where everybody lives. Monsters have two rows, there and back, each a little stronger than the one before.
    Bosses have dead ends above and below, as (x, y, the den in front of it)."""
    middle = lambda column, row: (  # noqa: E731
        4 + CELL // 2 + CELL * column + rng.randint(-1, 1), 4 + CELL // 2 + CELL * row + rng.randint(-1, 1),
    )  # fmt: skip
    there = [middle(column, 1) for column in range(COLUMNS)]
    back = [middle(column, 2) for column in reversed(range(COLUMNS))]
    above = [(*middle(column, 0), column) for column in range(0, COLUMNS, 2)]
    below = [(*middle(column, 3), KINDS - 1 - column) for column in range(1, COLUMNS, 2)]
    return there + back, sorted(above + below, key=lambda den: den[2])


def dig(region: Region, number: int, monsters: list[dict], bosses: list[dict], up: tuple[str, int, int], below: Region | None = None):
    """`up` is where the stairs at the entrance lead. With a floor below there are stairs down as well, at the far end.
    Returns the map, where somebody arrives from above, and where from below."""
    cave = Cave(WIDTH, HEIGHT, 5000 + number)
    homes, lairs = dens(cave.rng)
    for x, y in homes:
        cave.chamber(x, y, cave.rng.randint(8, 9), cave.rng.randint(7, 8), region.floor)
    for x, y, _ in lairs:
        cave.chamber(x, y, 8, 7, region.second)
    for here, there in zip(homes, homes[1:]):
        cave.tunnel(here, there, region.floor)
    for x, y, front in lairs:
        cave.tunnel(homes[front], (x, y), region.second)
    cave.patch(region.second, 0.25)
    cave.wall(region.wall, region.floor)
    x, y = homes[0]
    way_out, arrival = (x - 5, y), (x - 3, y)
    x, y = homes[COLUMNS - 1]
    down, back = (x + 5, y), (x + 3, y)
    ways = [way_out, arrival] + ([down, back] if below else [])
    cave.put("stairs_up", way_out)
    if below:
        cave.put("stairs_down", down)
    cave.scatter(region.things, 0.05, [*ways, *homes, *((x, y) for x, y, _ in lairs)])
    assert {*ways, *homes, *((x, y) for x, y, _ in lairs)} <= reachable(cave, arrival), region.key
    cave.save(region.key)
    spawn = lambda monster, x, y, radius, amount, seconds: {  # noqa: E731
        "monster": monster["key"], "x": x, "y": y, "radius": radius, "amount": amount, "respawn_seconds": seconds,
    }  # fmt: skip
    links = [{"kind": "STAIRS", "x": way_out[0], "y": way_out[1], "to_map": up[0], "to_x": up[1], "to_y": up[2]}]
    if below:  # to where everybody arrives; filled in once that floor has been dug
        links.append({"kind": "STAIRS", "x": down[0], "y": down[1], "to_map": below.key, "to_x": 0, "to_y": 0, "level": below.first - STAIRS_FROM})
    return {
        "key": region.key, "name": region.name, "kind": "CAVE", "file": f"maps/{region.key}.json", "towns": [], "zones": [],
        "links": links,
        "chests": [], "npcs": [],
        "spawns": [
            *(spawn(monster, *home, 6, 5, RESPAWN["monster"]) for monster, home in zip(monsters, homes, strict=True)),
            *(spawn(boss, x, y, 0, 1, RESPAWN["boss"] + 900 * n) for n, (boss, (x, y, _)) in enumerate(zip(bosses, lairs, strict=True))),
        ],
    }, arrival, back  # fmt: skip


def hub_spot(number: int) -> tuple[int, int]:
    """Where the portal of a region stands: two rows of five."""
    return 13 + number % 5 * 6, 12 + number // 5 * 9


def crossing(arrivals: list[tuple[int, int]]) -> dict:
    """The hall from which all the regions can be reached."""
    cave = Cave(50, 40, 77)
    cave.room(9, 9, 41, 31, "flagstone")
    cave.wall("stone_wall", "flagstone")
    links = []
    for number, (region, arrival) in enumerate(zip(REGIONS, arrivals, strict=True)):
        x, y = hub_spot(number)
        cave.put("portal", (x, y))
        cave.put("lantern", (x - 1, y - 1), (x + 1, y - 1))
        links.append({"kind": "PORTAL", "x": x, "y": y, "to_map": region.key, "to_x": arrival[0], "to_y": arrival[1], "level": max(1, region.first - 2)})
    cave.put("stairs_up", (25, 30))
    cave.put("depot", (11, 28), (11, 30))
    links.append({"kind": "STAIRS", "x": 25, "y": 30, "to_map": "starter", "to_x": GATE[0], "to_y": GATE[1] + 1})
    cave.save(HUB)
    signs = "; ".join(f"{region.name}, from level {region.first}" for region in REGIONS)
    return {
        "key": HUB, "name": "The Wayfarers' Crossing", "kind": "CAVE", "file": f"maps/{HUB}.json", "towns": [],
        "zones": [{"key": "crossing_hall", "kind": "SAFE", "x1": 8, "y1": 8, "x2": 42, "y2": 32}], "links": links, "chests": [], "spawns": [],
        "npcs": [
            {
                "key": "odalys", "name": "Odalys", "look": {"sprite": "hunter"}, "x": 31, "y": 28, "direction": 6, "greeting": "Ten doors, and I have been through eight. Ask me about the other two when I am braver.",
                "bank": True, "buys": True,
                "sells": [
                    {"item": "small_health_potion", "price": 15}, {"item": "health_potion", "price": 54}, {"item": "large_health_potion", "price": 135}, {"item": "small_mana_potion", "price": 15},
                    {"item": "mana_potion", "price": 54}, {"item": "arrow", "price": 3}, {"item": "fire_arrow", "price": 9}, {"item": "steel_arrow", "price": 15}, {"item": "bolt", "price": 9}, {"item": "fire_bolt", "price": 12}, {"item": "steel_bolt", "price": 21},
                ],
                "topics": [
                    {"ask": "Where do the doors lead?", "say": f"The weakest first, from the upper left: {signs}."[:600]},
                    {"ask": "Are there bosses?", "say": "Five behind every door, each at the end of a way that leads nowhere else. If you walk into a dead end, you were warned."},
                    {"ask": "What is under World's End?", "say": f"More of it. {len(FLOORS)} floors, one under the other: {'; '.join(f'{floor.name.split(': ')[1]}, from level {floor.first}' for floor in FLOORS)}. The stairs are at the far end of each, and turn away whoever would only die there."},
                ],
            }
        ],
    }  # fmt: skip


# ----------------------------------------------------------------- write


def main() -> None:
    if (CONTENT / "maps" / f"{HUB}.json").exists() and "--overwrite" not in sys.argv:
        sys.exit("The wild regions exist. Add --overwrite to replace them, including any edits.")
    world, known, items = read("world.json"), read("monsters.json"), read("items.json")
    mine = {spawn["monster"] for entry in world["maps"] if entry["key"] in {region.key for region in (*REGIONS, *FLOORS)} for spawn in entry["spawns"]}
    known = [monster for monster in known if monster["key"] not in mine]
    special = (*(prefix for _, prefix, _ in RARE_GEAR), *TWINS.values(), *LATER)  # twinned() gives those out
    goods = [(i["key"], i["value"], i["kind"], i.get("level_required", 1)) for i in items if not i["key"].startswith(special) and not i["key"].endswith(LEECHES) and i.get("slot") != "AMMO" and not i.get("exercise")]
    taken, monsters, maps, arrivals = {monster["key"] for monster in known}, [], [], []
    for number, region in enumerate(REGIONS):
        ordinary, bosses = inhabitants(region, number, taken, goods)
        monsters += [*ordinary, *bosses]
        x, y = hub_spot(number)
        entry, arrival, back = dig(region, number, ordinary, bosses, (HUB, x, y + 2), FLOORS[0] if region is REGIONS[-1] else None)
        maps.append(entry)
        arrivals.append(arrival)
    for number, floor in enumerate(FLOORS):
        ordinary, bosses = inhabitants(floor, 100 + number, taken, goods)
        monsters += [*ordinary, *bosses]
        above = maps[-1]
        entry, arrival, deeper = dig(floor, 100 + number, ordinary, bosses, (above["key"], *back), FLOORS[number + 1] if number + 1 < len(FLOORS) else None)
        above["links"][1] |= {"to_x": arrival[0], "to_y": arrival[1]}
        maps.append(entry)
        back = deeper
    world["maps"] = merged(world["maps"], [crossing(arrivals), *maps])
    open_gate(world, HUB, GATE, to=(25, 28))
    write("world.json", world)
    write("monsters.json", known + monsters)
    print(f"{sum(not m['is_boss'] for m in monsters)} monsters and {sum(m['is_boss'] for m in monsters)} bosses in {len(REGIONS)} regions and {len(FLOORS)} floors")


main()
