"""Builds the Catacombs of Rathmoor: one floor for level 305 to 360, with three bosses.

    server\\.venv\\Scripts\\python tools\\make_catacombs.py --overwrite

A pillared nave in the middle, two wings that mirror each other, and a row of nine
cells along the southern passage. The way in is a portal in the Wayfarers' Crossing,
so run this again after tools/make_wilds.py, which builds that hall anew.

Everything belongs to the studio and the map editor after this. Running it again
replaces what it has made before, including any changes to it, and leaves the rest
of the content alone. That is why it asks for --overwrite.
"""

import random
import sys

from beings import area, boss, creature, drop, hit, look, mend, phase, shot, spoils
from cave import CONTENT, MAPS, Cave, reachable
from ways import merged, open_gate, read, twinned, write

KEY, NAME = "rathmoor", "The Catacombs of Rathmoor"
HUB, GATE = "crossing", (18, 28)  # where the portal stands
LEVEL = 295  # nobody weaker gets in
SEED = 909
WIDTH, HEIGHT = 135, 107
MIDDLE = 67  # everything left of it is there on the right as well
STONE, HALL, RUBBLE, WALL = "slabs", "flagstone", "mud", "slate_wall"
CELLS = (9, 23, 38, 52, 67)  # the middles of the cells in the south, up to the one in the centre
ENTRANCE = MIDDLE, 97
WAY_OUT = MIDDLE, 101
RESPAWN = 60  # seconds

# --------------------------------------------------------------- the map


def mirrored(x):
    return 2 * MIDDLE - x


def dig():
    cave = Cave(WIDTH, HEIGHT, SEED)

    def both(x1, y1, x2, y2, floor=STONE):
        cave.room(x1, y1, x2, y2, floor)
        cave.room(mirrored(x2), y1, mirrored(x1), y2, floor)

    # The nave: square in the north, and pointed towards its door in the south.
    cave.room(55, 4, 79, 62, HALL)
    for row in range(63, 73):
        half = max(2, 12 - (row - 62))
        cave.room(MIDDLE - half, row, MIDDLE + half, row, HALL)
    cave.room(MIDDLE - 2, 73, MIDDLE + 2, 80, HALL)
    # The passages around both wings.
    both(5, 80, MIDDLE, 83)
    both(5, 28, 8, 83)
    both(5, 28, 54, 31)
    # A crossing on the way to the nave, with a small chapel above and a square hall below.
    for row in range(-6, 7):
        both(39 - (7 - abs(row)), 30 + row, 39 + (7 - abs(row)), 30 + row)
    both(26, 4, 40, 11)
    both(38, 12, 40, 24)
    both(38, 36, 40, 80)
    both(30, 51, 46, 64)
    # The great room in the corner, and two rooms whose door is at the back.
    both(5, 4, 19, 19)
    both(9, 20, 14, 27)
    for top, bottom in ((35, 45), (54, 65)):
        both(13, top, 26, bottom)
        both(24, bottom + 1, 26, bottom + 2)
        both(9, bottom + 3, 26, bottom + 6)
    for middle in CELLS:
        both(middle - 1, 84, middle + 1, 87)
        both(middle - 4, 88, middle + 4, 102)

    for floor, share in ((RUBBLE, 0.05), ("mossy_cobble", 0.07)):
        cave.patch(floor, share)
    cave.room(MIDDLE - 4, 88, MIDDLE + 4, 102, "red_carpet")
    cave.wall(WALL, STONE)

    cave.put("stairs_up", WAY_OUT)
    cave.put("depot", (MIDDLE - 3, 101), (MIDDLE + 3, 101))
    cave.put("brazier", (MIDDLE - 3, 89), (MIDDLE + 3, 89))
    cave.put("dark_pillar", *((MIDDLE, y) for y in range(16, 60, 3)))  # they part the nave, but not its northern end
    cave.put("tomb", *((x, y) for x in (60, 74) for y in range(16, 60, 6)))
    cave.put("fire_basin", (61, 6), (73, 6), (57, 38), (77, 38), (63, 66), (71, 66))
    for x, y in ((32, 53), (32, 62), (44, 53), (44, 62), (7, 6), (17, 6), (28, 6)):
        cave.put("reaper_statue", (x, y), (mirrored(x), y))
    keep = [ENTRANCE, WAY_OUT, TRADER, *((x, y) for _, x, y, *_ in homes())]
    cave.scatter(("bones", "bones", "small_stones", "broken_tablet", "barrel", "crate", "tomb"), 0.035, keep)
    there = reachable(cave, ENTRANCE)
    assert set(keep) <= there, set(keep) - there
    floor = {(x, y) for y in range(HEIGHT) for x in range(WIDTH) if cave.ground[y][x] and not cave.objects[y][x]}
    assert floor <= there, "Some of it cannot be reached."
    cave.save(KEY)


# ------------------------------------------------------ who lives there

TRADER = MIDDLE - 3, 95
GEAR = [f"bloodroot_{part}" for part in ("blade", "axe", "bow", "crossbow", "staff", "rod", "fists", "plate", "helm")]

MONSTERS = [
    creature("rathmoor_hound", "Ashmaw Hound", 305, look("boar", "#ff5a2c", 65, 125), [area("breath", "FIRE", "CONE", 3, 0.9, 1.5, 8000, 1300), hit("bite", "PHYSICAL", 0.45, 0.95, 1500)], {"FIRE": 50, "ICE": -30}, tough=0.85, armored=0.8, step=220),
    creature("rathmoor_guard", "Ossuary Guard", 311, look("skeleton", "#c9b38a", 45, 120), [area("slam", "PHYSICAL", "NOVA", 2, 0.9, 1.5, 9000, 1500), hit("halberd", "PHYSICAL", 0.5, 1.0, 2100)], {"PHYSICAL": 20, "HOLY": -40}, tough=1.3, armored=1.5, step=370),
    creature("rathmoor_crawler", "Drain Crawler", 317, look("centipede", "#86d94f", 55, 130), [area("spray", "NATURE", "LINE", 6, 0.9, 1.5, 8000, 1300, 6), hit("pincers", "NATURE", 0.5, 1.0, 1800)], {"NATURE": 55, "FIRE": -30}, step=260),
    creature("rathmoor_lamplighter", "Drowned Lamplighter", 323, look("ghost", "#7fc8ff", 60, 105), [area("cold_light", "ICE", "CIRCLE", 2, 0.9, 1.5, 8500, 1400, 6), shot("lantern", "ICE", 0.42, 0.85)], {"ICE": 55, "PHYSICAL": 15, "FIRE": -25}, tough=0.85, armored=0.5, distance=5),
    creature("rathmoor_reaper", "Rathmoor Reaper", 330, look("cultist", "#6f6af0", 60, 125), [mend(0.1, 0.18, 11000), area("scythe", "ARCANE", "CONE", 4, 1.0, 1.6, 8000, 1400), hit("touch", "ARCANE", 0.5, 1.05, 2000)], {"ARCANE": 45, "HOLY": -40}, tough=1.15, step=300),
    creature("rathmoor_sister", "Sister of Embers", 336, look("crimson_mage"), [area("pyre", "FIRE", "CIRCLE", 2, 1.0, 1.6, 8500, 1500, 6, linger=2000), shot("ember", "FIRE", 0.45, 0.9)], {"FIRE": 50, "ICE": -25}, tough=0.85, armored=0.5, distance=5),
    creature("rathmoor_juggernaut", "Clockwork Juggernaut", 342, look("troll", "#8f959c", 65, 140), [area("piston", "PHYSICAL", "NOVA", 3, 1.1, 1.8, 9500, 1600), hit("fist", "PHYSICAL", 0.6, 1.2, 2200)], {"PHYSICAL": 25, "NATURE": 40, "ICE": -20}, tough=1.7, armored=1.6, step=400, worth=1.1),
    creature("rathmoor_demon", "Undercroft Demon", 348, look("imp", "#e0452c", 60, 145), [area("brimstone", "FIRE", "LINE", 7, 1.0, 1.7, 8500, 1400, 6), shot("fireball", "FIRE", 0.4, 0.8, 3200, 6), hit("claws", "PHYSICAL", 0.5, 1.05, 1900)], {"FIRE": 60, "HOLY": -30, "ICE": -15}, tough=1.3, armored=1.1),
    creature("rathmoor_breaker", "Gravebreaker", 352, look("dread_beast", "#a35a4a", 55, 90), [area("quake", "PHYSICAL", "NOVA", 3, 1.1, 1.8, 9000, 1500), hit("maul", "PHYSICAL", 0.6, 1.15, 2000)], {"PHYSICAL": 15, "ARCANE": -25}, tough=1.45, armored=1.3, step=340),
    creature("rathmoor_torturer", "Torturer of the Nave", 356, look("lizard", "#b07cff", 60, 130), [area("chains", "ARCANE", "CROSS", 5, 1.0, 1.6, 9000, 1500), hit("hook", "PHYSICAL", 0.55, 1.15, 1800)], {"ARCANE": 40, "HOLY": -30}, tough=1.25, step=280),
    creature("rathmoor_eye", "Eye of the Nave", 360, look("watcher", "#ffb03c", 55, 120), [area("beam", "HOLY", "LINE", 7, 1.1, 1.7, 8000, 1300, 7), shot("glare", "ARCANE", 0.45, 0.9)], {"HOLY": 40, "ARCANE": 30, "PHYSICAL": -15}, tough=1.05, armored=0.6, distance=5),
]  # fmt: skip

BOSSES = [
    boss("rathmoor_castellan", "Osric, the Keyless Castellan", 356, look("skeleton", "#ffd86a", 55, 185, "#ffd86a"), [
        area("lockdown", "PHYSICAL", "RING", 6, 1.4, 2.1, 11000, 1800), area("sweep", "PHYSICAL", "CONE", 5, 1.3, 2.0, 7500, 1400), area("turn_the_key", "HOLY", "CROSS", 7, 1.5, 2.2, 12000, 1700, phase=1), hit("mace", "PHYSICAL", 0.65, 1.25),
    ], [phase(75, 110, 100, "Guards! To me!", "rathmoor_guard", 4, True), phase(35, 135, 120, "I lost the keys. I did not lose the DOOR!")], {"PHYSICAL": 15, "HOLY": 20, "ARCANE": -20}, GEAR),
    boss("rathmoor_matron", "Mother Cinder", 360, look("violet_mage", "#ff5a2c", 60, 185, "#ff7a3c"), [
        area("rain_of_embers", "FIRE", "EACH", 2, 1.3, 1.9, 9500, 1500, linger=3000), area("wall_of_fire", "FIRE", "LINE", 8, 1.4, 2.1, 8000, 1500), area("furnace", "FIRE", "NOVA", 5, 1.6, 2.3, 14000, 2100, phase=1), shot("ember", "FIRE", 0.5, 0.95, 3000, 8),
    ], [phase(70, 110, 105, "Sisters, we have guests. Warm them.", "rathmoor_sister", 4, True), phase(30, 135, 115, "Everything here burned once. It can burn again!")], {"FIRE": 60, "ICE": -25}, GEAR),
    boss("rathmoor_ravener", "Ghorvax, the Ravener", 380, look("dread_beast", "#e0452c", 65, 200, "#ff3a1c"), [
        area("devour", "PHYSICAL", "CONE", 6, 1.7, 2.5, 8000, 1500), area("collapse", "PHYSICAL", "EACH", 2, 1.5, 2.2, 9000, 1500, linger=3000), area("shockwave", "ARCANE", "RING", 7, 1.7, 2.5, 12000, 1900, phase=1),
        area("nave_falls", "FIRE", "CROSS", 8, 1.8, 2.6, 11000, 1700, phase=2), area("ravening", "PHYSICAL", "NOVA", 6, 2.0, 2.9, 15000, 2300, phase=3), hit("jaws", "PHYSICAL", 0.8, 1.45),
    ], [
        phase(85, 110, 105, "*Something behind the altar wakes up*", "rathmoor_hound", 6, True), phase(60, 125, 110, "HUNGRY.", "rathmoor_torturer", 4), phase(35, 140, 120, "STILL. HUNGRY.", "rathmoor_breaker", 4, True), phase(12, 165, 135, "*The pillars begin to shake*"),
    ], {"PHYSICAL": 20, "FIRE": 25, "HOLY": -20}, GEAR, last=True, enrage=1200),
]  # fmt: skip


def homes():
    """Monster, where, how far around it, how many, and how many seconds until they are back."""
    found = []
    pairs = [
        # The cells, weaker ones next to the entrance.
        *(("rathmoor_" + who, middle, 95, 6, 5) for who, middle in zip(("lamplighter", "crawler", "guard", "hound"), CELLS)),
        ("rathmoor_reaper", 19, 60, 6, 5), ("rathmoor_sister", 20, 40, 5, 5), ("rathmoor_juggernaut", 38, 58, 6, 5),
        ("rathmoor_demon", 34, 8, 6, 5), ("rathmoor_breaker", 12, 13, 6, 4), ("rathmoor_guard", 39, 30, 5, 3),
    ]  # fmt: skip
    for who, x, y, radius, amount in pairs:
        found += [(who, x, y, radius, amount, RESPAWN), (who, mirrored(x), y, radius, amount, RESPAWN)]
    for y, who in ((52, "rathmoor_torturer"), (38, "rathmoor_eye"), (24, "rathmoor_torturer")):
        found += [(who, 63, y, 6, 4, RESPAWN), (who, 71, y, 6, 4, RESPAWN)]
    return [*found, ("rathmoor_castellan", 12, 9, 0, 1, 5400), ("rathmoor_matron", mirrored(12), 9, 0, 1, 5400), ("rathmoor_ravener", MIDDLE, 9, 0, 1, 7200)]


def with_spoils(monster):
    """What such a level should leave, as everywhere else in the wild."""
    kind = random.Random(f"{KEY}/{monster['key']}")
    big = monster.get("is_boss", False)
    known = {row["item"] for row in monster["loot"]}
    more = [row for row in spoils(monster["level"], big, kind) if row["item"] not in known]
    if monster["key"] == "rathmoor_ravener":
        more += [drop(f"{prefix}_{part}", 4, rank=1) for prefix in ("ascendant", "riven") for part in ("blade", "bow", "staff", "fists", "plate") if f"{prefix}_{part}" not in {row["item"] for row in more}]
    return monster | {"loot": twinned(monster["loot"] + more)}


def place():
    spawns = [{"monster": who, "x": x, "y": y, "radius": radius, "amount": amount, "respawn_seconds": seconds} for who, x, y, radius, amount, seconds in homes()]
    return {
        "key": KEY, "name": NAME, "kind": "CAVE", "file": f"maps/{KEY}.json", "towns": [],
        "zones": [{"key": "rathmoor_gate", "kind": "SAFE", "x1": MIDDLE - 5, "y1": 88, "x2": MIDDLE + 5, "y2": 103}],
        "links": [{"kind": "STAIRS", "x": WAY_OUT[0], "y": WAY_OUT[1], "to_map": HUB, "to_x": GATE[0], "to_y": GATE[1] + 2}],
        "chests": [], "spawns": spawns,
        "npcs": [
            {
                "key": "tamsin", "name": "Tamsin", "look": {"sprite": "sage"}, "x": TRADER[0], "y": TRADER[1], "direction": 2, "greeting": "Mind the step. And the hounds. And, well, everything after the hounds.",
                "bank": True, "buys": True,
                "sells": [
                    {"item": "health_potion", "price": 54}, {"item": "large_health_potion", "price": 135}, {"item": "small_mana_potion", "price": 15}, {"item": "mana_potion", "price": 54}, {"item": "arrow", "price": 3}, {"item": "fire_arrow", "price": 9},
                    {"item": "steel_arrow", "price": 15}, {"item": "bolt", "price": 9}, {"item": "fire_bolt", "price": 12}, {"item": "steel_bolt", "price": 21}, {"item": "arcane_rune", "price": 105},
                ],
                "topics": [
                    {"ask": "What is this place?", "say": "Rathmoor buried its dead here, then its secrets, then its machines. The city is gone. The machines still walk their rounds."},
                    {"ask": "Which way should I go?", "say": "The cells left and right of us are the easy part. The wings get worse the further north you go. Straight ahead is the nave, and nobody goes straight ahead."},
                    {"ask": "Are there bosses?", "say": "Three. Osric guards the north-western corner, Mother Cinder the north-eastern one. Ghorvax sleeps at the northern end of the nave. Bring friends for that one."},
                ],
            }
        ],
    }  # fmt: skip


def main():
    if (MAPS / f"{KEY}.json").exists() and "--overwrite" not in sys.argv:
        sys.exit("The catacombs exist. Add --overwrite to replace them, including any edits.")
    dig()
    world = read("world.json")
    world["maps"] = merged(world["maps"], [place()])
    open_gate(world, KEY, GATE, to=ENTRANCE, level=LEVEL, hall=HUB)
    guide = next(npc for entry in world["maps"] if entry["key"] == HUB for npc in entry["npcs"] if npc["key"] == "odalys")
    ask = "Is there anything worse than World's End?"
    if all(topic["ask"] != ask for topic in guide["topics"]):
        guide["topics"].append({"ask": ask, "say": f"The single door in the south. {NAME}, from level 305. Come back with a team, or come back very strong."})
    write("world.json", world)
    made = [with_spoils(monster) for monster in (*MONSTERS, *BOSSES)]
    write("monsters.json", merged(read("monsters.json"), made))
    print(f"{len(MONSTERS)} monsters, {len(BOSSES)} bosses, {len(homes())} places where they live, in {CONTENT.name}")


main()
