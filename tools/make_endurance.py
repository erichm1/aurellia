"""Digs the rooms of the endurance mode, and writes its first numbers (content/endurance.json).

    server\\.venv\\Scripts\\python tools\\make_endurance.py --overwrite

The rooms are used in turn. What lives in them is chosen while the game runs, see
server/game/endurance.py.
"""

import json
import sys

from cave import CONTENT, Cave, reachable
from ways import merged, open_gate, read, write

KEY = "endless_stair"
GATE = 50, 44  # in the middle of Rivermeet
CELL, COLUMNS, RADIUS = 30, 4, 8
THEMES = (  # ground, wall, things
    ("cave", "cave_wall", ("bones", "small_stones", "crate")), ("wild_grass", "crag_wall", ("fern", "tall_grass", "boulder")),
    ("mossy_cobble", "slate_wall", ("bones", "broken_tablet", "tomb")), ("sand", "crag_wall", ("bones", "flat_stones", "cactus")),
    ("marble", "castle_wall", ("bust", "small_stones", "tablet")), ("mud", "cave_wall", ("toadstools", "purple_mushroom", "bones")),
    ("obsidian", "crag_wall", ("dark_rock", "bones", "small_stones")), ("slabs", "slate_wall", ("bones", "crystal_rock", "broken_tablet")),
)  # fmt: skip
NUMBERS = {"level": 8, "step": 2, "bonus": 10, "monsters": 3, "most": 10, "champion_every": 5}


def main() -> None:
    if (CONTENT / "endurance.json").exists() and "--overwrite" not in sys.argv:
        sys.exit("The rooms exist. Add --overwrite to replace them, including any edits.")
    cave = Cave(CELL * COLUMNS + 4, CELL * -(-len(THEMES) // COLUMNS) + 4, 808)
    rooms, links = [(2 + CELL // 2 + CELL * (n % COLUMNS), 2 + CELL // 2 + CELL * (n // COLUMNS)) for n in range(len(THEMES))], []
    for (x, y), (floor, _, _) in zip(rooms, THEMES, strict=True):
        cave.chamber(x, y, 12, 12, floor)
    cave.wall("cave_wall", "cave")
    for n, ((x, y), (_, wall, things)) in enumerate(zip(rooms, THEMES, strict=True)):
        landing, gate, way_out = (x, y + 8), (x, y - 9), (x - 3, y + 9)
        cave.put("portal", gate)
        cave.put("stairs_up", way_out)
        around = [(px, py) for py in range(y - CELL // 2, y + CELL // 2) for px in range(x - CELL // 2, x + CELL // 2)]
        for px, py in around:
            if cave.objects[py][px] == "cave_wall":
                cave.objects[py][px] = wall
            elif cave.ground[py][px] and not cave.objects[py][px] and cave.rng.random() < 0.03:
                if min(max(abs(px - a), abs(py - b)) for a, b in (landing, gate, way_out, (x, y))) > 2:
                    cave.objects[py][px] = cave.rng.choice(things)
        there = reachable(cave, landing)
        assert {gate, way_out, (x, y)} <= there and len(there) > 250, n
        next_x, next_y = rooms[(n + 1) % len(rooms)]
        links.append({"kind": "PORTAL", "x": gate[0], "y": gate[1], "to_map": KEY, "to_x": next_x, "to_y": next_y + 8})
        links.append({"kind": "STAIRS", "x": way_out[0], "y": way_out[1], "to_map": "starter", "to_x": GATE[0], "to_y": GATE[1] + 1})
    cave.save(KEY)
    world = read("world.json")
    world["maps"] = merged(world["maps"], [{
        "key": KEY, "name": "The Endless Stair", "kind": "DUNGEON", "file": f"maps/{KEY}.json", "towns": [], "zones": [], "links": links, "chests": [], "spawns": [], "npcs": [],
        "dungeon": {"level": NUMBERS["level"], "max_players": 1, "minutes": 240, "lockout_minutes": 0},
    }])  # fmt: skip
    open_gate(world, KEY, GATE, to=(rooms[0][0], rooms[0][1] + 8), level=NUMBERS["level"])
    write("world.json", world)
    data = {"map": KEY, **NUMBERS, "rooms": [[x, y, RADIUS] for x, y in rooms]}
    (CONTENT / "endurance.json").write_text(json.dumps(data) + "\n", "utf-8", newline="\n")
    print(f"{len(rooms)} rooms")


main()
