"""Builds the three ordeals: their maps, monsters, bosses, equipment and quests.

    server\\.venv\\Scripts\\python tools\\make_ordeals.py --overwrite

Everything belongs to the studio and the map editor after this. Running it again
replaces what it has made before, including any changes to it, and leaves the
rest of the content alone. That is why it asks for --overwrite.
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
sys.path.insert(0, str(ROOT / "server"))

from beings import area, boss, creature, drop, hit, look, mend, phase, shot  # noqa: E402
from cave import Cave, reachable  # noqa: E402
from ways import merged, open_gate, read, write  # noqa: E402

from game import rules  # noqa: E402
from game.generator import nice  # noqa: E402

if (CONTENT / "ordeals.json").exists() and "--overwrite" not in sys.argv:
    sys.exit("The ordeals exist. Add --overwrite to replace them, including any edits.")

# ------------------------------------------------------------- equipment


def equipment(prefix, title, level, element, flavor):
    """Ten things of one kind. The ring is only for finishing the quest."""
    value = nice(3.2 * level**2)
    common = {"kind": "EQUIPMENT", "level_required": level, "tier_class": 4, "enchant_slots": 3, "most_plus": 15, "sockets": 4, "most_stage": 3}
    more = lambda base, each: round(base + each * (level - 30))  # noqa: E731
    bonus = more(8, 0.35)
    leech = (level - 10) // 15  # percent

    def piece(part, name, **extra):
        words = {"key": f"{prefix}_{part}", "name": f"{title} {name}", "description": flavor[part], "sprite": f"{prefix}_{part}"}
        return words | {"value": value} | extra.pop("slot_of", {}) | common | extra

    weapon = lambda skill, attack, **extra: {"slot": "MAIN_HAND", "weapon_skill": skill, "attack": attack, "element": element} | extra  # noqa: E731
    return [
        piece("blade", "Blade", **weapon("SWORD", more(36, 1.15)), vocations=["vanguard"], bonuses={"STRENGTH": bonus, "VITALITY": bonus // 2, "LIFE_LEECH": leech, "MANA_LEECH": 1}),
        piece("axe", "Axe", **weapon("AXE", more(45, 1.4), two_handed=True), vocations=["vanguard"], bonuses={"STRENGTH": bonus + bonus // 2, "LIFE_LEECH": leech + 1, "MANA_LEECH": 1}),
        piece("bow", "Bow", **weapon("DISTANCE", more(26, 0.85), two_handed=True, attack_range=9, ammo="ARROW"), vocations=["ranger"], bonuses={"DEXTERITY": bonus + bonus // 2, "LIFE_LEECH": leech - 1, "MANA_LEECH": 1}),
        piece("crossbow", "Crossbow", **weapon("DISTANCE", more(27, 0.85), two_handed=True, attack_range=9, ammo="BOLT"), vocations=["ranger"], bonuses={"DEXTERITY": bonus + bonus // 2, "LIFE_LEECH": leech - 1, "MANA_LEECH": 1}),
        piece("staff", "Wand", **weapon("MAGIC", more(25, 0.85), attack_range=5), vocations=["arcanist"], bonuses={"INTELLIGENCE": bonus + bonus // 2, "LIFE_LEECH": 1, "MANA_LEECH": leech}),
        piece("rod", "Rod", **weapon("MAGIC", more(25, 0.85), attack_range=5), vocations=["warden"], bonuses={"INTELLIGENCE": bonus + bonus // 2, "LIFE_LEECH": 1, "MANA_LEECH": leech}),
        piece("fists", "Fists", **weapon("MELEE", more(45, 1.4), two_handed=True), vocations=["monk"], bonuses={"STRENGTH": bonus, "DEXTERITY": bonus // 2, "LIFE_LEECH": leech, "MANA_LEECH": 1}),
        piece("plate", "Plate", slot="CHEST", armor=more(21, 0.6), resist={element: 10, "PHYSICAL": 4}, bonuses={"VITALITY": bonus, "DEFENSE": bonus // 2}),
        piece("helm", "Helm", slot="HEAD", armor=more(9, 0.3), resist={element: 8}, bonuses={"VITALITY": bonus // 2, "LUCK": bonus // 2}) | {"sockets": 3},
        {
            "key": f"{prefix}_ring", "name": f"{title} Ring", "description": flavor["ring"], "sprite": f"{prefix}_ring", "kind": "EQUIPMENT", "value": value, "slot": "RING",
            "level_required": level, "bonuses": {"STRENGTH": bonus // 2, "DEXTERITY": bonus // 2, "INTELLIGENCE": bonus // 2, "LUCK": bonus // 2, "LIFE_LEECH": leech - 1, "MANA_LEECH": leech - 1},
            "resist": {element: 12}, "most_plus": 15, "sockets": 2, "most_stage": 1,
        },
    ]  # fmt: skip


# ------------------------------------------------------------------ maps


def lair(key, name, back, level, theme, seed, minutes, lockout, players=5):
    """One boss and its hall. `back` is the map and the tile that the way out leads to."""
    cave = Cave(38, 44, seed)
    floor, second, wall, things, pillars = theme
    cave.chamber(19, 16, 14, 12, floor)
    cave.room(17, 26, 21, 36, second)
    cave.chamber(19, 37, 6, 4, second)
    cave.room(17, 14, 21, 18, second)
    cave.wall(wall, floor)
    for x, y in ((11, 11), (27, 11), (11, 21), (27, 21)):
        cave.put(pillars, (x, y))
    cave.put("portal", (19, 39))
    cave.put("brazier", (15, 37), (23, 37))
    cave.scatter(things, 0.04, [(19, 39), (19, 37), (19, 13), (19, 28)])
    assert {(19, 37), (19, 39), (19, 13)} <= reachable(cave, (19, 37)), key
    cave.save(key)
    to_map, to_x, to_y = back
    return {
        "key": key, "name": name, "kind": "DUNGEON", "file": f"maps/{key}.json", "towns": [], "zones": [],
        "links": [{"kind": "PORTAL", "x": 19, "y": 39, "to_map": to_map, "to_x": to_x, "to_y": to_y}], "chests": [], "spawns": [], "npcs": [],
        "dungeon": {"level": level, "max_players": players, "minutes": minutes, "lockout_minutes": lockout},
    }  # fmt: skip


def field(key, name, areas, seed, home, middle):
    """A round of areas about a middle. Each has its own ground, creatures, and at its far end the way to its boss."""
    size, n = 108, len(areas)
    c = size // 2
    cave = Cave(size, size, seed)
    spots = []
    for i, spot in enumerate(areas):
        turn = 2 * math.pi * (i / n) - math.pi / 2
        way = math.cos(turn), math.sin(turn)
        x, y = round(c + 37 * way[0]), round(c + 37 * way[1])
        spots.append((x, y, way))
        cave.chamber(x, y, 12, 11, spot["floor"])
    cave.chamber(c, c, 10, 9, middle["floor"])
    for i, (x, y, _) in enumerate(spots):
        cave.tunnel((c, c), (x, y), middle["floor"])
        nx, ny, _ = spots[(i + 1) % n]
        cave.tunnel((x, y), (nx, ny), areas[i]["floor"])
    for (x, y, way), spot in zip(spots, areas, strict=True):
        if spot.get("pool"):  # off to the sides, never in the way
            for side in (-1, 1):
                cave.chamber(round(x - side * way[1] * 6), round(y + side * way[0] * 6), 3, 2, spot["pool"])
    cave.wall(middle["wall"], middle["floor"])
    keep, links, zones, spawns, back = [(c, c), (c, c + 5), (c, c - 5), (c, c - 3)], [], [], [], {}
    for (x, y, way), spot in zip(spots, areas, strict=True):
        gate = round(x + way[0] * 8), round(y + way[1] * 8)
        landing = round(x + way[0] * 5), round(y + way[1] * 5)
        keep += [gate, landing, (x, y)]
        for tile in (gate, landing):
            cave.objects[tile[1]][tile[0]] = ""
        cave.put("portal", gate)
        links.append({"kind": "PORTAL", "x": gate[0], "y": gate[1], "to_map": spot["lair"], "to_x": 19, "to_y": 36, "quest": home["quest"]})
        back[spot["lair"]] = (key, *landing)
        zones.append({"key": spot["key"], "kind": "QUEST", "x1": x - 6, "y1": y - 6, "x2": x + 6, "y2": y + 6})
        for monster, amount in spot["monsters"]:
            spawns.append({"monster": monster, "x": x, "y": y, "radius": 9, "amount": amount, "respawn_seconds": 60})
        around = [(px, py) for px in range(x - 11, x + 12) for py in range(y - 10, y + 11)]
        for px, py in around:  # every area has things of its own
            open_floor = all(cave.ground[py + b][px + a] not in ("", "water") and not cave.objects[py + b][px + a] for a in (-1, 0, 1) for b in (-1, 0, 1))
            if open_floor and all(max(abs(px - a), abs(py - b)) > 2 for a, b in keep) and cave.rng.random() < 0.07:
                cave.objects[py][px] = cave.rng.choice(spot["things"])
    cave.put("stairs_up", (c, c + 5))
    cave.put("portal", (c, c - 5))
    links.append({"kind": "PORTAL", "x": c, "y": c - 5, "to_map": home["throne"], "to_x": 19, "to_y": 36, "quest": home["quest"]})
    back[home["throne"]] = (key, c, c - 3)
    links.append({"kind": "STAIRS", "x": c, "y": c + 5, "to_map": "threshold", "to_x": home["x"], "to_y": home["y"]})
    cave.scatter(middle["things"], 0.03, keep)
    there = reachable(cave, (c, c))
    wanted = {(link["x"], link["y"]) for link in links} | {tuple(spot[1:]) for spot in back.values()} | {(x, y) for x, y, _ in spots}
    assert wanted <= there, (key, wanted - there)
    cave.save(key)
    return {
        "key": key, "name": name, "kind": "CAVE", "file": f"maps/{key}.json", "towns": [], "zones": zones, "links": links, "chests": [], "spawns": spawns, "npcs": [],
    }, back  # fmt: skip


# ----------------------------------------------------------- the ordeals

STONE = ("slabs", "mossy_cobble", "slate_wall", ("bones", "small_stones", "broken_tablet"), "pillar")
BLACK = ("obsidian", "cracked", "crag_wall", ("bones", "small_stones", "flat_stones"), "dark_pillar")
ROOTS = ("mud", "dark_dirt", "cave_wall", ("bones", "small_stones", "purple_mushroom", "toadstools"), "giant_mushroom")
MARBLE = ("marble", "slabs", "castle_wall", ("small_stones", "broken_tablet"), "tall_pillar")

SEALS = [  # key, name, lair, look, theme, attacks, phases, resistances
    (
        "tharzun", "Tharzun the Lash", "The Lashing Pit", look("dread_beast", "#e0452c", 55, 135, "#ff7a3c"), BLACK,
        [area("fire_whip", "FIRE", "LINE", 8, 1.5, 2.2, 7000), area("ring_of_embers", "FIRE", "RING", 6, 1.4, 2.1, 12000, 1900, phase=1, linger=3000), shot("ember", "FIRE", 0.4, 0.8, 4500), hit("lash", "PHYSICAL", 0.6, 1.15)],
        [phase(60, 115, 110, "Dance for me!"), phase(25, 130, 125, "FASTER!")], {"FIRE": 60, "ICE": -30},
    ),
    (
        "gulmora", "Gulmora the Swollen", "The Brood Cellar", look("centipede", "#86d94f", 55, 180, "#b6cf3e"), ROOTS,
        [area("burst_boils", "NATURE", "EACH", 2, 1.2, 1.8, 9000, linger=4000), area("belch", "NATURE", "CONE", 5, 1.5, 2.2, 8000, phase=1), hit("bite", "NATURE", 0.6, 1.1)],
        [phase(70, 110, 100, "*Something moves under her skin*", "vault_spawnling", 5), phase(35, 125, 110, "*Her children scream*", "vault_spawnling", 6)], {"NATURE": 70, "FIRE": -30},
    ),
    (
        "ophirax", "Ophirax, Keeper of Chains", "The Chain Hall", look("skeleton", "#8f959c", 50, 175, "#ffd86a"), STONE,
        [area("chain_sweep", "PHYSICAL", "NOVA", 3, 1.5, 2.3, 9000), area("drag", "PHYSICAL", "CROSS", 7, 1.4, 2.1, 11000, 1700, phase=1), hit("shackle", "PHYSICAL", 0.6, 1.2)],
        [phase(75, 110, 105, "My chains hold me up. Break them, if you can.", "chain_anchor", 4, True), phase(35, 125, 115, "Again!", "chain_anchor", 4, True)], {"PHYSICAL": 25, "HOLY": -30},
    ),
    (
        "vexiel", "Vexiel the Many-Eyed", "The Gallery of Eyes", look("watcher", "#b07cff", 55, 165, "#d063d8"), MARBLE,
        [area("stare", "ARCANE", "CROSS", 8, 1.5, 2.2, 8000, 1500), area("blink_of_an_eye", "ARCANE", "EACH", 1, 1.3, 1.9, 7000, 1100, phase=1), shot("glare", "ARCANE", 0.45, 0.9, 3500, 8), hit("bite", "PHYSICAL", 0.5, 1.0)],
        [phase(65, 115, 110, "I saw you come. I saw you die."), phase(30, 135, 120, "LOOK AT ME!")], {"ARCANE": 60, "PHYSICAL": -10},
    ),
    (
        "skarn", "Skarn Everwinter", "The Frozen Oubliette", look("troll", "#7fc8ff", 65, 150, "#a9e4f5"), STONE,
        [area("avalanche", "ICE", "RING", 7, 1.5, 2.2, 11000, 2000), area("ice_breath", "ICE", "CONE", 5, 1.4, 2.1, 7500, linger=3000), area("deep_freeze", "ICE", "NOVA", 4, 1.7, 2.4, 14000, 2000, phase=2), hit("fist", "PHYSICAL", 0.65, 1.2, 2200)],
        [phase(60, 115, 100, "Cold is only the end of moving."), phase(25, 140, 110, "BE STILL!")], {"ICE": 75, "FIRE": -40},
    ),
    (
        "mordrin", "Mordrin the Blasphemer", "The Broken Chapel", look("cultist", "#ffd86a", 55, 160, "#fff0b0"), MARBLE,
        [mend(0.7, 1.0, 16000, 1), area("false_judgement", "HOLY", "EACH", 2, 1.3, 2.0, 9000), area("black_mass", "HOLY", "NOVA", 4, 1.5, 2.2, 12000, 1900, phase=1), shot("curse", "HOLY", 0.5, 0.95, 3000, 7), hit("staff", "PHYSICAL", 0.45, 0.9)],
        [phase(70, 110, 105, "Pray. It is funnier when you pray.", "vault_zealot", 3, True), phase(30, 130, 115, "NOBODY IS LISTENING!")], {"HOLY": 70, "ARCANE": -30},
    ),
    (
        "azhkar", "Azhkar, the Last Seal", "The Seventh Door", look("dragon", "#6f6af0", 60, 160, "#ff7a3c"), BLACK,
        [area("twofold_breath", "FIRE", "CONE", 6, 1.6, 2.3, 8000), area("star_lines", "ARCANE", "CROSS", 8, 1.5, 2.2, 10000, 1700, phase=1), area("falling_sky", "ARCANE", "EACH", 2, 1.4, 2.0, 12000, linger=3000, phase=2), hit("claw", "PHYSICAL", 0.65, 1.25)],
        [phase(70, 115, 105, "Six have failed. I am the seventh."), phase(40, 125, 115, "Then let it open!", "vault_zealot", 4), phase(15, 150, 130, "HE WILL NOT THANK YOU!")], {"FIRE": 45, "ARCANE": 45, "HOLY": -25},
    ),
]  # fmt: skip
SOULS = [
    (
        "malice", "Malice of Veshnar", "The Cage of Malice", look("imp", "#e0452c", 60, 190, "#ff3a1c"), BLACK,
        [area("inner_fire", "FIRE", "NOVA", 4, 1.5, 2.2, 9000, linger=3000), area("spite_ray", "FIRE", "LINE", 8, 1.6, 2.3, 7500, phase=1), shot("cinder", "FIRE", 0.5, 0.9, 3500), hit("claw", "PHYSICAL", 0.65, 1.2)],
        [phase(80, 115, 105, "As long as the cages stand, so do I.", "burning_cage", 4, True), phase(50, 130, 110, "More cages!", "burning_cage", 5, True), phase(20, 150, 130, "I need no cage!")], {"FIRE": 60, "ICE": -25},
    ),
    (
        "avarice", "Avarice of Veshnar", "The Hall of Mirrors", look("serpent", "#ffd86a", 60, 170, "#ffb03c"), MARBLE,
        [area("golden_coil", "HOLY", "RING", 6, 1.5, 2.2, 10000, 1900), area("shards", "HOLY", "EACH", 1, 1.4, 2.0, 7000, 1200), hit("fangs", "NATURE", 0.65, 1.25)],
        [phase(75, 115, 110, "All of it is mine. You are mine.", "greed_maw", 3, True), phase(40, 130, 120, "MINE!", "greed_maw", 4)], {"HOLY": 50, "NATURE": 30, "PHYSICAL": -10},
    ),
    (
        "spite", "Spite of Veshnar", "The Flooded Sanctum", look("ghost", "#5b8fe0", 60, 185, "#7fc8ff"), STONE,
        [area("undertow", "ICE", "CROSS", 8, 1.5, 2.2, 9000, 1600), area("drowning", "ICE", "EACH", 2, 1.3, 2.0, 11000, linger=5000), area("tide", "ICE", "RING", 7, 1.5, 2.2, 13000, 2000, phase=1), shot("chill", "ICE", 0.5, 0.95, 3000, 7), hit("touch", "ICE", 0.5, 1.0)],
        [phase(65, 120, 110, "The water rises for everyone."), phase(30, 140, 125, "SINK!", "drowned_choir", 4)], {"ICE": 70, "HOLY": -30},
    ),
    (
        "cruelty", "Cruelty of Veshnar", "The Crater's Heart", look("dread_beast", "#a35a4a", 60, 180, "#ff3a1c"), BLACK,
        [area("quake", "PHYSICAL", "CROSS", 8, 1.7, 2.5, 9000, 1600), area("stomp", "PHYSICAL", "NOVA", 4, 1.7, 2.4, 10000), area("rend", "PHYSICAL", "CONE", 4, 1.5, 2.2, 6500, 1200, phase=1), hit("maul", "PHYSICAL", 0.75, 1.4)],
        [phase(60, 125, 115, "Does it hurt? Tell me how it hurts."), phase(25, 160, 130, "SCREAM!")], {"PHYSICAL": 25, "ARCANE": -25},
    ),
    (
        "hatred", "Hatred of Veshnar", "The Pit of Hatred", look("bone_dragon", "#86d94f", 45, 160, "#86d94f"), ROOTS,
        [area("rotting_breath", "NATURE", "CONE", 6, 1.5, 2.3, 7500, linger=4000), area("bone_storm", "PHYSICAL", "EACH", 2, 1.4, 2.1, 10000, phase=1), hit("bite", "PHYSICAL", 0.7, 1.3)],
        [phase(75, 115, 105, "Rise, and hate with me!", "rotting_husk", 5), phase(45, 130, 115, "Again!", "rotting_husk", 6, True), phase(20, 150, 125, "I HATE YOU ALL!")], {"NATURE": 50, "FIRE": -30, "HOLY": -30},
    ),
]  # fmt: skip
BLOOD = [
    (
        "murgoth", "Murgoth, the Root", "Where the Roots End", look("treant", "#a35a4a", 65, 170, "#e0452c"), ROOTS,
        [area("roots", "NATURE", "LINE", 8, 1.6, 2.3, 6500, 1200), area("strangle", "NATURE", "EACH", 2, 1.4, 2.1, 10000, linger=4000), mend(0.8, 1.1, 18000, 1), hit("branch", "PHYSICAL", 0.75, 1.35)],
        [phase(70, 115, 105, "I drank here before your kings had names.", "bloodjaw", 3), phase(35, 135, 115, "DRINK!", "bloodjaw", 4, True)], {"NATURE": 60, "FIRE": -35},
    ),
    (
        "ichora", "Ichora, Mother of the Marsh", "The Rendering Vat", look("larva", "#d063d8", 60, 200, "#e0452c"), ROOTS,
        [area("bile", "NATURE", "CIRCLE", 3, 1.6, 2.3, 7000, linger=5000), area("spray", "NATURE", "RING", 7, 1.5, 2.2, 11000, 1900), area("rupture", "NATURE", "NOVA", 4, 1.8, 2.6, 14000, 2000, phase=2), hit("crush", "PHYSICAL", 0.7, 1.35, 2200)],
        [phase(75, 115, 100, "*The vat begins to boil*", "rendered_thing", 5), phase(40, 130, 110, "*It boils over*", "rendered_thing", 6, True)], {"NATURE": 70, "ICE": -30},
    ),
    (
        "chargoth", "Chargoth, the Pillar", "The Pillar of Gloom", look("lizard", "#6f6af0", 65, 185, "#b07cff"), STONE,
        [area("shadow_lines", "ARCANE", "CROSS", 8, 1.7, 2.4, 8000, 1500), area("gloom", "ARCANE", "EACH", 2, 1.5, 2.2, 9500, linger=4000, phase=1), area("collapse", "PHYSICAL", "NOVA", 4, 1.8, 2.5, 12000, 1900), hit("tail", "PHYSICAL", 0.75, 1.4)],
        [phase(65, 125, 115, "Stand still and be crushed. Run and be crushed."), phase(30, 150, 130, "THE ROOF IS MINE!")], {"ARCANE": 60, "HOLY": -35},
    ),
    (
        "vhemia", "Vhemia, the Pale Light", "The Core of Light", look("seraph", "#f0b8d0", 60, 165, "#fff0b0"), MARBLE,
        [area("glare", "HOLY", "RING", 7, 1.6, 2.4, 9000, 1800), area("needles", "HOLY", "EACH", 1, 1.5, 2.2, 6000, 1100), area("dawn", "HOLY", "CONE", 6, 1.7, 2.4, 10000, 1500, phase=1), shot("ray", "HOLY", 0.55, 1.0, 3000, 8), hit("wing", "PHYSICAL", 0.55, 1.1)],
        [phase(70, 120, 110, "You were warm once. I remember.", "pale_wisp", 5, True), phase(30, 145, 125, "BURN CLEAN!")], {"HOLY": 75, "ARCANE": -35},
    ),
]  # fmt: skip


def bosses_of(rows, gear, levels):
    return [boss(key, name, level, its_look, moves, phases, resist, gear) for (key, name, _, its_look, _, moves, phases, resist), level in zip(rows, levels, strict=True)]


def gear_of(prefix):
    return [f"{prefix}_{part}" for part in ("blade", "axe", "bow", "crossbow", "staff", "rod", "fists", "plate", "helm")]


MONSTERS = [
    # The Seven Vaults
    creature("vault_flayer", "Vault Flayer", 35, look("imp", "#e0452c", 45, 120), [area("burn", "FIRE", "CONE", 3, 0.9, 1.5, 9000, 1400), hit("claw", "PHYSICAL", 0.45, 0.95, 1800)], {"FIRE": 40, "HOLY": -30}, step=280),
    creature("vault_zealot", "Vault Zealot", 36, look("cultist", "#ffb03c", 45), [area("sermon", "HOLY", "CIRCLE", 2, 0.9, 1.5, 9000, 1500, 6), shot("curse", "ARCANE", 0.42, 0.85)], {"ARCANE": 25, "HOLY": 20}, tough=0.85, armored=0.5, distance=4),
    creature("vault_jailer", "Vault Jailer", 38, look("skeleton", "#8f959c", 45, 125), [area("slam", "PHYSICAL", "NOVA", 2, 1.0, 1.7, 9500, 1500), hit("flail", "PHYSICAL", 0.5, 1.05, 2200)], {"PHYSICAL": 10, "HOLY": -35}, tough=1.35, armored=1.6, step=380),
    creature("vault_gazer", "Vault Gazer", 39, look("watcher", "#b07cff", 45), [area("stare", "ARCANE", "LINE", 6, 1.0, 1.6, 8500, 1300, 6), shot("glare", "ARCANE", 0.45, 0.9)], {"ARCANE": 45, "PHYSICAL": -10}, tough=0.9, armored=0.6, distance=5),
    creature("vault_spawnling", "Vault Spawnling", 30, look("centipede", "#86d94f", 55, 80), [hit("bite", "NATURE", 0.35, 0.7, 1800)], {"NATURE": 40, "FIRE": -25}, tough=0.35, helper=True, step=260),
    creature("chain_anchor", "Living Chain", 34, look("skeleton", "#ffd86a", 60, 90), [hit("snap", "PHYSICAL", 0.35, 0.75)], {"PHYSICAL": 20}, tough=0.6, helper=True, step=420),
    creature("stolen_soul", "Stolen Soul", 40, look("ghost", "#ffd86a", 60, 85), [shot("wail", "ARCANE", 0.25, 0.5, 2800, 5)], {"PHYSICAL": 20}, tough=0.6, helper=True, distance=4),
    # The Soulfields
    creature("cell_burner", "Cell Burner", 49, look("imp", "#ff7a3c", 60, 130), [area("flare", "FIRE", "CONE", 4, 0.95, 1.6, 8500, 1400), hit("brand", "FIRE", 0.5, 1.0, 1900)], {"FIRE": 55, "ICE": -30}, tough=1.1, step=290),
    creature("cell_warden", "Cell Warden", 50, look("crimson_mage"), [area("pyre", "FIRE", "CIRCLE", 2, 1.0, 1.6, 9000, 1500, 6, linger=2000), shot("firebolt", "FIRE", 0.45, 0.9)], {"FIRE": 40, "ICE": -20}, tough=0.9, armored=0.5, distance=4),
    creature("mirror_stalker", "Mirror Stalker", 51, look("serpent", "#ffd86a", 55), [hit("fangs", "NATURE", 0.5, 1.05, 1700), shot("spit", "NATURE", 0.35, 0.7, 4000, 5)], {"NATURE": 40, "HOLY": 20}, step=250),
    creature("mirror_twin", "Mirror Twin", 52, look("violet_mage", "#ffd86a", 40), [area("shatter", "HOLY", "CIRCLE", 1, 1.0, 1.6, 7000, 1200, 6), shot("reflection", "HOLY", 0.45, 0.95)], {"HOLY": 40, "ARCANE": -20}, tough=0.85, armored=0.5, distance=5),
    creature("drowned_soul", "Drowned Soul", 52, look("ghost", "#5b8fe0", 55, 110), [area("cold_hands", "ICE", "NOVA", 2, 1.0, 1.6, 9000, 1500), hit("touch", "ICE", 0.5, 1.0)], {"ICE": 55, "FIRE": -20, "PHYSICAL": 15}),
    creature("tide_caller", "Tide Caller", 53, look("sage", "#7fc8ff", 50), [mend(0.15, 0.25, 11000), area("wave", "ICE", "LINE", 7, 1.0, 1.6, 8500, 1400, 6), shot("shard", "ICE", 0.45, 0.9)], {"ICE": 45}, tough=0.95, armored=0.6, distance=5),
    creature("crater_brute", "Crater Brute", 54, look("troll", "#a35a4a", 55, 130), [area("quake", "PHYSICAL", "NOVA", 2, 1.1, 1.8, 9500, 1500), hit("fist", "PHYSICAL", 0.55, 1.1, 2200)], {"PHYSICAL": 15, "ARCANE": -20}, tough=1.45, armored=1.4, step=390),
    creature("crater_hound", "Crater Hound", 53, look("boar", "#e0452c", 60, 120), [hit("gore", "PHYSICAL", 0.45, 0.95, 1500)], {"FIRE": 20}, tough=0.85, step=220),
    creature("rotting_husk", "Rotting Husk", 55, look("skeleton", "#86d94f", 50, 115), [area("burst", "NATURE", "NOVA", 2, 1.0, 1.7, 9000, 1500, linger=2000), hit("claw", "PHYSICAL", 0.5, 1.0)], {"NATURE": 45, "FIRE": -30, "HOLY": -30}, tough=1.2),
    creature("waste_reaper", "Waste Reaper", 56, look("cultist", "#5f9e3a", 60, 115), [area("harvest", "ARCANE", "CONE", 4, 1.0, 1.7, 8500, 1400), shot("rot", "NATURE", 0.48, 0.95)], {"ARCANE": 30, "HOLY": -30}, armored=0.7, distance=4),
    creature("burning_cage", "Burning Cage", 48, look("beetle", "#ff7a3c", 70, 130), [area("heat", "FIRE", "NOVA", 2, 0.7, 1.1, 7000, 1500)], {"FIRE": 80, "ICE": -40}, tough=0.8, helper=True, step=900),
    creature("greed_maw", "Greed Maw", 50, look("larva", "#ffd86a", 65, 140), [hit("swallow", "PHYSICAL", 0.6, 1.2, 2400)], {"PHYSICAL": 10}, tough=1.2, helper=True, step=300),
    creature("drowned_choir", "Drowned Choir", 50, look("ghost", "#7fc8ff", 60, 90), [shot("song", "ICE", 0.35, 0.7, 2600, 6)], {"ICE": 60}, tough=0.5, helper=True, distance=4),
    creature("soulbane", "Soulbane", 60, look("bone_dragon", "#b07cff", 60, 90, "#6f6af0"), [area("dread", "ARCANE", "CONE", 5, 1.3, 2.0, 7500, 1400), hit("bite", "PHYSICAL", 0.7, 1.3)], {"ARCANE": 40, "HOLY": -30}, tough=2.6, step=260, worth=1.3),
    # The Rotten Deep
    creature("root_walker", "Root Walker", 64, look("treant", "#a35a4a", 55), [area("roots", "NATURE", "LINE", 7, 1.1, 1.7, 8000, 1300, 6), hit("branch", "PHYSICAL", 0.55, 1.1, 2200)], {"NATURE": 45, "FIRE": -30}, tough=1.4, armored=1.3, step=390),
    creature("root_seer", "Root Seer", 65, look("druid", "#e0452c", 50), [mend(0.15, 0.25, 11000), shot("thorn", "NATURE", 0.5, 1.0)], {"NATURE": 40}, tough=0.95, armored=0.6, distance=5),
    creature("render_hulk", "Render Hulk", 67, look("dread_beast", "#d063d8", 50, 85), [area("splash", "NATURE", "NOVA", 3, 1.1, 1.8, 9000, 1500, linger=2000), hit("hook", "PHYSICAL", 0.6, 1.15, 2100)], {"NATURE": 35, "ICE": -25}, tough=1.5, armored=1.2, step=380),
    creature("rendered_thing", "Rendered Thing", 64, look("larva", "#e0452c", 60, 115), [hit("bite", "NATURE", 0.45, 0.95, 1700)], {"NATURE": 40, "FIRE": -20}, tough=0.8, step=260),
    creature("gloom_lurker", "Gloom Lurker", 68, look("lizard", "#6f6af0", 60, 120), [area("shade", "ARCANE", "CIRCLE", 2, 1.1, 1.7, 8000, 1400, 6), hit("tail", "PHYSICAL", 0.55, 1.15, 1900)], {"ARCANE": 45, "HOLY": -30}, tough=1.15, step=270),
    creature("gloom_chanter", "Gloom Chanter", 69, look("cultist", "#6f6af0", 60, 110), [area("silence", "ARCANE", "CROSS", 6, 1.1, 1.7, 9500, 1600), shot("whisper", "ARCANE", 0.5, 1.0)], {"ARCANE": 40, "HOLY": -30}, tough=0.95, armored=0.6, distance=5),
    creature("pale_wisp", "Pale Wisp", 68, look("ghost", "#fff0b0", 60, 90), [shot("spark", "HOLY", 0.45, 0.95, 2200, 6)], {"HOLY": 60, "ARCANE": -30}, tough=0.75, armored=0.5, distance=5, step=260),
    creature("pale_warden", "Pale Warden", 70, look("valkyrie", "#f0b8d0", 50, 110), [area("glare", "HOLY", "CONE", 4, 1.1, 1.8, 8500, 1400), hit("spear", "HOLY", 0.55, 1.15)], {"HOLY": 50, "ARCANE": -30}, tough=1.3, armored=1.3),
    creature("bloodjaw", "Bloodjaw", 74, look("wasp", "#e0452c", 70, 160, "#e0452c"), [area("frenzy", "PHYSICAL", "NOVA", 2, 1.3, 2.0, 6500, 1300), hit("jaws", "PHYSICAL", 0.7, 1.35, 1700)], {"NATURE": 30, "ICE": -25}, tough=2.6, step=230, worth=1.3),
]  # fmt: skip

LAST = [
    boss("malvareth", "Malvareth Ascendant", 45, look("wizard", "#ffb03c", 45, 190, "#ffd86a"), [
        area("rain_of_stars", "ARCANE", "EACH", 2, 1.4, 2.1, 10000, 1600, linger=3000), area("lines_of_power", "ARCANE", "CROSS", 8, 1.6, 2.4, 9000, 1700), area("ascension", "HOLY", "RING", 7, 1.6, 2.4, 13000, 2000, phase=2),
        area("unmaking", "FIRE", "NOVA", 5, 1.9, 2.7, 16000, 2200, phase=3), shot("spark", "ARCANE", 0.5, 0.95, 3000, 8), hit("staff", "PHYSICAL", 0.6, 1.15),
    ], [
        phase(99, 100, 100, "I left death behind, in eight pieces. Try to find it.", "stolen_soul", 8, True), phase(65, 115, 110, "Those were mine! I EARNED them!", "vault_zealot", 4),
        phase(35, 130, 115, "Again, then. There are always more souls.", "stolen_soul", 8, True), phase(12, 160, 130, "I WILL NOT BE MORTAL!"),
    ], {"ARCANE": 50, "FIRE": 30, "HOLY": 30, "PHYSICAL": 5}, gear_of("ascendant"), last=True, enrage=1500),
    boss("veshnar", "Veshnar, the Undivided", 60, look("bone_dragon", "#b07cff", 55, 195, "#6f6af0"), [
        area("malice", "FIRE", "NOVA", 4, 1.6, 2.4, 11000, 1800, linger=3000), area("spite", "ICE", "RING", 7, 1.6, 2.3, 13000, 2000, phase=1), area("cruelty", "PHYSICAL", "CROSS", 8, 1.7, 2.5, 10000, 1700, phase=2),
        area("avarice", "HOLY", "EACH", 2, 1.5, 2.1, 9000, 1400, phase=3), area("hatred", "NATURE", "CONE", 6, 1.7, 2.5, 8000, 1500, linger=3000, phase=4), shot("soul_shard", "ARCANE", 0.5, 0.95, 3500, 8), hit("bite", "PHYSICAL", 0.75, 1.4),
    ], [
        phase(90, 105, 100, "You killed five of me. Here is the rest.", "burning_cage", 4, True), phase(70, 115, 105, "Spite!", "drowned_choir", 5), phase(50, 125, 110, "Cruelty!", "greed_maw", 4, True),
        phase(30, 140, 120, "Avarice!", "rotting_husk", 5), phase(12, 165, 130, "HATRED! ALL OF IT!"),
    ], {"ARCANE": 50, "ICE": 25, "FIRE": 25, "HOLY": -15}, gear_of("riven"), last=True, enrage=1500),
    boss("orrakhar", "Orrakhar, the Rotten Heart", 78, look("dread_beast", "#e0452c", 75, 200, "#ff3a1c"), [
        area("heartbeat", "PHYSICAL", "RING", 7, 1.7, 2.5, 9000, 1800), area("clots", "NATURE", "EACH", 2, 1.5, 2.2, 8500, 1500, linger=5000), area("arteries", "PHYSICAL", "CROSS", 8, 1.8, 2.6, 11000, 1600, phase=1),
        area("pale_glare", "HOLY", "CONE", 6, 1.8, 2.6, 8000, 1500, phase=2), area("last_beat", "PHYSICAL", "NOVA", 6, 2.1, 3.0, 15000, 2300, phase=3), hit("crush", "PHYSICAL", 0.8, 1.5),
    ], [
        phase(85, 110, 105, "It beats. You hear it. You have always heard it.", "pale_wisp", 6, True), phase(60, 125, 110, "Feed me!", "rendered_thing", 8), phase(35, 140, 120, "FEED ME!", "bloodjaw", 3, True),
        phase(12, 170, 135, "*The beat becomes a roar*"),
    ], {"NATURE": 40, "PHYSICAL": 15, "HOLY": -15}, gear_of("bloodroot"), last=True, enrage=1500),
]  # fmt: skip

MONSTERS += bosses_of(SEALS, gear_of("ascendant"), (36, 37, 38, 39, 40, 41, 42)) + bosses_of(SOULS, gear_of("riven"), (52, 53, 54, 55, 56))
MONSTERS += bosses_of(BLOOD, gear_of("bloodroot"), (67, 68, 70, 71)) + LAST

ITEMS = [
    *equipment("ascendant", "Ascendant", 40, "ARCANE", {
        "blade": "It was meant for a god. You will have to do.", "axe": "Seven chains were cut with it. One held.", "bow": "The string hums a note that nobody else can hear.", "crossbow": "It aims a little before you do.",
        "staff": "It remembers every spell he forgot.", "rod": "He planted it once, to see what a god would grow.", "fists": "Malvareth never used his hands. Somebody had to.", "plate": "Light on the shoulders, heavy on the soul.",
        "helm": "The wings are only for show. Mostly.", "ring": "Seven stones, and room for one more.",
    }),
    *equipment("riven", "Riven", 55, "ICE", {
        "blade": "Split down the middle, and sharper for it.", "axe": "It wants to be two axes.", "bow": "Every arrow leaves something of itself behind.", "crossbow": "Two strings, and only one of them is there.",
        "staff": "Five voices argue in it.", "rod": "The sixth voice, which only hums.", "fists": "The left one is kinder.", "plate": "Broken once, and never again.", "helm": "You think more clearly in it. And more often.",
        "ring": "A soul fits through it, just.",
    }),
    *equipment("bloodroot", "Bloodroot", 70, "NATURE", {
        "blade": "It grows back.", "axe": "Water it, but not with water.", "bow": "Still alive, and rather fond of you.", "crossbow": "It winds itself, if you feed it.", "staff": "Its roots tighten when you are afraid.", "rod": "Leave it in the ground overnight and it will be longer.",
        "fists": "They have a pulse.", "plate": "It closes its own wounds, and sometimes yours.", "helm": "Best not to ask what it drinks.", "ring": "It beats, very slowly.",
    }),
]  # fmt: skip

taint = lambda name, text, effect, percent: {"name": name, "text": text, "effect": effect, "percent": percent}  # noqa: E731
DAY = 1200  # minutes before a boss can be fought again: 20 hours

ORDEALS = [
    {
        "key": "ascension", "name": "The Ascendant", "level": 34, "days": 0, "keeps": True, "loot": 0, "final": "malvareth", "stalker": "", "taints": [],
        "text": "The mage Malvareth hid his death in seven vaults and is about to become a god. Break the seven seals. They stay broken, and his door stays open.",
        "opened": "The seventh seal is broken. The door to Malvareth's spire stands open.",
        "field": ("seven_vaults", "The Seven Vaults"), "throne": ("ascendant_spire", "The Ascendant's Spire", MARBLE), "rows": SEALS, "seed": 101,
        "middle": {"floor": "slabs", "wall": "slate_wall", "things": ("bones", "small_stones", "broken_tablet")},
        "areas": [
            ("vault_of_fire", "obsidian", None, ("bones", "small_stones", "dark_rock"), (("vault_flayer", 8),)), ("vault_of_brood", "mud", None, ("toadstools", "purple_mushroom", "bones"), (("vault_flayer", 5), ("vault_zealot", 3))),
            ("vault_of_chains", "cobble", None, ("bones", "broken_tablet", "crate"), (("vault_jailer", 7),)), ("vault_of_eyes", "marble", None, ("tablet", "small_stones", "bust"), (("vault_gazer", 7),)),
            ("vault_of_winter", "gravel", "shallows", ("ice_rock", "small_stones", "ice_rock"), (("vault_jailer", 5), ("vault_gazer", 3))), ("vault_of_lies", "red_carpet", None, ("tomb", "small_stones", "broken_tablet"), (("vault_zealot", 7),)),
            ("vault_of_stars", "cracked", None, ("crystal_rock", "small_stones", "crystal_rock"), (("vault_gazer", 4), ("vault_flayer", 4))),
        ],
        "hub": (15, "sorrel", "Sorrel", {"sprite": "wizard"}, "I was his pupil once. I would rather be his mistake.", [
            {"ask": "Who is Malvareth?", "say": "The best of us. He cut his death into seven pieces and locked each one away with something that would never let go. Then he began to climb."},
            {"ask": "How is he beaten?", "say": "Break the seven seals first, in any order. Then his souls: as long as one of them is near him, nothing you do will count."},
        ]),
        "quests": {
            "call": ("Seven Locked Doors", "There are seven vaults under us, and he knows when a stranger walks there. Let him know. Look into all of the first few, and thin out what guards them.", "Good. He has seen you now. The doors to his wardens will open for you.",
                     "Look into the vaults of fire, chains and eyes.", ["vault_of_fire", "vault_of_chains", "vault_of_eyes"], "Defeat what guards the vaults.", [("vault_flayer", 15), ("vault_jailer", 10), ("vault_gazer", 10)]),
            "main": ("The Ascendant", "Seven seals, seven wardens. Take friends. When the last one breaks, his door in the middle of the vaults will open.", "He is dead. I keep saying it, and it keeps being true. Take this, he made it for the day he would be a god.",
                     "Break the seven seals: defeat the warden of every vault.", "The spire is open. Defeat Malvareth."),
            "weekly": ("Weekly: Once More, With Feeling", "He left a piece somewhere that we have not found, so he comes back. Once a week will do.", "Quiet again. Thank you."),
        },
        "gold": (3000, 20000, 6000), "ring": "ascendant_ring", "gifts": [("star_core", 3), ("kings_locket", 2), ("dragon_heart", 1)],
    },
    {
        "key": "soulwar", "name": "The War of Souls", "level": 48, "days": 14, "keeps": False, "loot": 12, "final": "veshnar", "stalker": "soulbane",
        "text": "Veshnar tore his soul into five pieces, and each of them went to war. Each one you beat leaves a taint on you. Beat all five within 14 days to face him whole.",
        "opened": "Five pieces want to be one again. The way to Veshnar is open.",
        "field": ("soulfields", "The Soulfields"), "throne": ("undivided_hall", "The Undivided Hall", BLACK), "rows": SOULS, "seed": 202,
        "middle": {"floor": "cracked", "wall": "crag_wall", "things": ("bones", "small_stones", "flat_stones")},
        "taints": [
            taint("Taint of Malice", "A creature you hit from afar may suddenly stand next to you.", "BLINK", 10), taint("Taint of Avarice", "When you kill something, a Soulbane may come for you.", "AMBUSH", 2),
            taint("Taint of Spite", "Everything there hurts you 15% more.", "FRAIL", 15), taint("Taint of Cruelty", "A creature may refuse to die, and heal completely.", "UNDYING", 10),
            taint("Taint of Hatred", "Every ten seconds of a fight take a tenth of your health and mana.", "DRAIN", 10),
        ],
        "areas": [
            ("burning_cells", "obsidian", None, ("dark_rock", "bones", "rust_rock"), (("cell_burner", 6), ("cell_warden", 4))), ("mirror_dunes", "sand", None, ("crystal_rock", "bones", "flat_stones"), (("mirror_stalker", 6), ("mirror_twin", 4))),
            ("drowned_hall", "slabs", "water", ("tomb", "small_stones", "broken_tablet"), (("drowned_soul", 6), ("tide_caller", 3))), ("broken_crater", "gravel", None, ("rock", "boulder", "small_stones"), (("crater_brute", 5), ("crater_hound", 5))),
            ("rotting_waste", "mud", None, ("dead_tree", "bones", "toadstools"), (("rotting_husk", 6), ("waste_reaper", 4))),
        ],
        "hub": (22, "ysolde", "Ysolde", {"sprite": "crimson_mage"}, "Speak softly. Parts of him can hear us.", [
            {"ask": "What are the taints?", "say": "Every piece of him that you kill clings to you. The first makes his creatures jump at you, the last eats you alive. But they also draw treasure to you, and killing him whole washes them all off."},
            {"ask": "Which one should I start with?", "say": "Malice, some say: kill the cages first. Others leave Hatred for last. The taints come in the same order whomever you kill, so choose what you fear least."},
        ]),
        "quests": {
            "call": ("Five Battlefields", "You will not reach him by asking politely. Walk his battlefields and make some noise there.", "They have stopped fighting each other. They are looking at you. That is what we wanted, I think.",
                     "Walk through the burning cells, the drowned hall and the rotting waste.", ["burning_cells", "drowned_hall", "rotting_waste"], "Defeat the armies of the Soulfields.", [("cell_burner", 15), ("drowned_soul", 15), ("crater_brute", 10), ("rotting_husk", 15)]),
            "main": ("The War of Souls", "Malice, Avarice, Spite, Cruelty, Hatred. Beat all five before two weeks are over, or you will have to begin again. Then he will be whole, and he can die.", "It is so quiet. I had forgotten what that is like. This belonged to him, before.",
                     "Defeat the five pieces of Veshnar's soul.", "Veshnar is whole again. Defeat him."),
            "weekly": ("Weekly: The Pieces Return", "A soul does not stay dead like the rest of us. Do it again.", "Rest, while it is quiet."),
        },
        "gold": (8000, 60000, 18000), "ring": "riven_ring", "gifts": [("star_core", 6), ("kings_locket", 4), ("dragon_heart", 3), ("awakening_relic", 1)],
    },
    {
        "key": "rottenblood", "name": "Blood of the Deep", "level": 63, "days": 14, "keeps": False, "loot": 20, "final": "orrakhar", "stalker": "bloodjaw",
        "text": "Something under the world has a heartbeat, and it is rotten. Four things feed it. Each one you beat taints your blood, and tainted blood finds better treasure. Beat all four within 14 days to reach the heart.",
        "opened": "Nothing feeds it any more. The way to the Rotten Heart is open.",
        "field": ("rotten_deep", "The Rotten Deep"), "throne": ("rotten_heart", "The Rotten Heart", ROOTS), "rows": BLOOD, "seed": 303,
        "middle": {"floor": "dark_dirt", "wall": "cave_wall", "things": ("bones", "small_stones", "toadstools")},
        "taints": [
            taint("Tainted Blood", "A creature you hit from afar may suddenly stand next to you.", "BLINK", 15), taint("Scent of Blood", "When you kill something, a Bloodjaw may come for you.", "AMBUSH", 3),
            taint("Heavy Blood", "A hit may root you, so that you walk at half speed for three seconds. A haste spell frees you.", "SNARE", 15), taint("Thin Blood", "Everything there hurts you 25% more.", "FRAIL", 25),
        ],
        "areas": [
            ("withered_roots", "mud", None, ("dead_tree", "bare_tree", "toadstools"), (("root_walker", 5), ("root_seer", 4))), ("rendering_works", "stone_brick", "shallows", ("barrel", "crate", "bones"), (("render_hulk", 5), ("rendered_thing", 5))),
            ("gloom_pillars", "slabs", None, ("dark_pillar", "bones", "broken_tablet"), (("gloom_lurker", 5), ("gloom_chanter", 4))), ("pale_core", "marble", None, ("crystal_rock", "small_stones", "crystal_rock"), (("pale_warden", 5), ("pale_wisp", 5))),
        ],
        "hub": (29, "harrow", "Harrow", {"sprite": "druid"}, "Put your ear to the floor. No? Wise.", [
            {"ask": "What is down there?", "say": "A heart. I do not know whose, and I would rather nobody told me. It rots, and everything the roots touch rots with it."},
            {"ask": "Is it worth the danger?", "say": "Every taint in your blood draws treasure to you, a fifth more each. That is the trouble with it: the worse it gets, the less people want to stop."},
        ]),
        "quests": {
            "call": ("Something Beats Below", "Go down to the roots and the works, and find out what feeds the thing. Do not stay for the answer.", "Four of them, then. And one heart. I was afraid it would be a small number.",
                     "Look at the withered roots, the rendering works, the gloom pillars and the pale core.", ["withered_roots", "rendering_works", "gloom_pillars", "pale_core"], "Defeat the creatures that feed on it.", [("root_walker", 15), ("render_hulk", 15), ("gloom_lurker", 15), ("pale_warden", 15)]),
            "main": ("Blood of the Deep", "Murgoth, Ichora, Chargoth, Vhemia. Starve the heart of all four, and then stop it.", "I cannot hear it any more. I keep listening anyway. Wear this, and wash it now and then.",
                     "Defeat the four that feed the Rotten Heart.", "The heart starves. Defeat Orrakhar."),
            "weekly": ("Weekly: It Still Beats", "It started again. It always starts again.", "For now. Thank you."),
        },
        "gold": (20000, 150000, 45000), "ring": "bloodroot_ring", "gifts": [("star_core", 8), ("kings_locket", 8), ("dragon_heart", 6), ("awakening_relic", 2)],
    },
]  # fmt: skip


def build():
    maps, quests, links, npcs, ordeals = [], [], [], [], []
    for seed, o in enumerate(ORDEALS):
        key, (field_key, field_name), (throne, throne_name, throne_theme) = o["key"], o["field"], o["throne"]
        hub_x, person, person_name, person_look, greeting, topics = o["hub"]
        names = {row[0]: (f"lair_{row[0]}", row[2], row[4]) for row in o["rows"]}
        by_key = {monster["key"]: monster for monster in MONSTERS}
        areas = [
            {"key": place, "floor": floor, "pool": pool, "things": things, "monsters": monsters, "lair": names[row[0]][0]}
            for (place, floor, pool, things, monsters), row in zip(o["areas"], o["rows"], strict=True)
        ]
        call, main, weekly = f"{key}_call", key, f"{key}_weekly"
        land, back = field(field_key, field_name, areas, o["seed"], {"quest": call, "throne": throne, "x": hub_x, "y": 14}, o["middle"])
        maps.append(land)
        for n, row in enumerate(o["rows"]):
            lair_key, lair_name, theme = names[row[0]]
            room = lair(lair_key, lair_name, back[lair_key], o["level"], theme, o["seed"] + n + 1, 30, DAY)
            room["spawns"].append({"monster": row[0], "x": 19, "y": 13, "radius": 0, "amount": 1, "respawn_seconds": 3600})
            maps.append(room)
        room = lair(throne, throne_name, back[throne], o["level"], throne_theme, o["seed"] + 50, 45, DAY)
        room["spawns"].append({"monster": o["final"], "x": 19, "y": 13, "radius": 0, "amount": 1, "respawn_seconds": 3600})
        maps.append(room)

        middle = 108 // 2
        links.append({"kind": "PORTAL", "x": hub_x, "y": 11, "to_map": field_key, "to_x": middle, "to_y": middle + 3, "level": o["level"]})
        npcs.append({
            "key": person, "name": person_name, "look": person_look, "x": hub_x + 2, "y": 14, "direction": 4, "greeting": greeting, "bank": False, "buys": False, "sells": [], "topics": topics,
        })  # fmt: skip

        level, step = o["level"], rules.xp_for_level(o["level"] + 1) - rules.xp_for_level(o["level"])
        first, rest, places, war, foes = o["quests"]["call"][:3], *o["quests"]["call"][3:]
        goal = lambda kind, target, amount=1: {"kind": kind, "target": target, "amount": amount}  # noqa: E731
        quests.append({
            "key": call, "name": first[0], "level": level, "giver": person, "offer": first[1], "done": first[2],
            "stages": [{"journal": rest, "objectives": [goal("EXPLORE", place) for place in places]}, {"journal": war, "objectives": [goal("KILL", *foe) for foe in foes]}],
            "xp": nice(step * 0.5), "gold": o["gold"][0], "items": [{"item": "large_health_potion", "quantity": 20}],
        })  # fmt: skip
        name, offer, done, seals, end = o["quests"]["main"]
        quests.append({
            "key": main, "name": name, "level": level, "giver": person, "offer": offer, "done": done, "requires": call,
            "stages": [{"journal": seals, "objectives": [goal("KILL", row[0]) for row in o["rows"]]}, {"journal": end, "objectives": [goal("KILL", o["final"])]}],
            "xp": nice(step * 1.5), "gold": o["gold"][1], "items": [{"item": o["ring"], "quantity": 1}, *({"item": item, "quantity": n} for item, n in o["gifts"])],
        })  # fmt: skip
        name, offer, done = o["quests"]["weekly"]
        quests.append({
            "key": weekly, "name": name, "level": level, "giver": person, "offer": offer, "done": done, "requires": main, "repeat": "WEEKLY",
            "stages": [{"journal": f"Defeat {by_key[o['final']]['name']}.", "objectives": [goal("KILL", o["final"])]}],
            "xp": nice(step * 0.4), "gold": o["gold"][2], "items": [{"item": "star_core", "quantity": 1}, {"item": "kings_locket", "quantity": 1}],
        })  # fmt: skip
        ordeals.append({
            **{field_: o[field_] for field_ in ("key", "name", "text", "opened", "level", "days", "keeps", "loot", "final", "stalker", "taints")},
            "maps": [field_key, *(names[row[0]][0] for row in o["rows"]), throne], "throne": throne, "bosses": [row[0] for row in o["rows"]],
        })  # fmt: skip
    return [threshold(links, npcs), *maps], quests, ordeals


def threshold(links, npcs):
    """Where the three ways begin: a quiet hall with everything you need before you leave."""
    cave = Cave(44, 38, 7)
    cave.room(10, 10, 34, 28, "slabs")
    cave.room(20, 11, 24, 28, "red_carpet")
    cave.wall("castle_wall", "slabs")
    for link in links:
        cave.put("portal", (link["x"], link["y"]))
        cave.put("brazier", (link["x"] - 2, link["y"]), (link["x"] + 2, link["y"]))
    cave.put("stairs_up", (22, 27))
    cave.put("depot", (11, 24), (11, 26))
    cave.put("tall_pillar", (13, 18), (31, 18), (18, 18), (26, 18))
    cave.put("bookshelf", (33, 11), (33, 12))
    cave.put("reaper_statue", (18, 24), (26, 24))
    there = reachable(cave, (22, 25))
    npcs = [*npcs, {
        "key": "corvin", "name": "Corvin", "look": {"sprite": "noble"}, "x": 31, "y": 24, "direction": 6, "greeting": "Buying, selling, burying. I do two of those.",
        "bank": True, "buys": True,
        "sells": [
            {"item": "health_potion", "price": 54}, {"item": "large_health_potion", "price": 135}, {"item": "mana_potion", "price": 54}, {"item": "steel_arrow", "price": 15},
            {"item": "fire_arrow", "price": 9}, {"item": "bolt", "price": 9}, {"item": "fire_bolt", "price": 12}, {"item": "steel_bolt", "price": 21}, {"item": "arcane_rune", "price": 105},
        ],
        "topics": [{"ask": "Why do you trade here, of all places?", "say": "Because nobody haggles on the way down, and nobody counts on the way up."}],
    }]  # fmt: skip
    assert all((npc["x"], npc["y"]) in there for npc in npcs) and all((link["x"], link["y"]) in there for link in links)
    cave.save("threshold")
    way_up = {"kind": "STAIRS", "x": 22, "y": 27, "to_map": "starter", "to_x": GATE[0], "to_y": GATE[1] + 1}
    return {
        "key": "threshold", "name": "The Threshold", "kind": "CAVE", "file": "maps/threshold.json", "towns": [],
        "zones": [{"key": "threshold_hall", "kind": "SAFE", "x1": 9, "y1": 9, "x2": 35, "y2": 29}],
        "links": [*links, way_up], "chests": [], "spawns": [], "npcs": npcs,
    }  # fmt: skip


GATE = 50, 36  # the way in, next to the chapel of Rivermeet


def main():
    maps, quests, ordeals = build()
    world = read("world.json")
    world["maps"] = merged(world["maps"], maps)
    open_gate(world, "threshold", GATE, to=(22, 25), level=30)
    write("world.json", world)
    for name, made in (("monsters.json", MONSTERS), ("items.json", ITEMS), ("quests.json", quests)):
        write(name, merged(read(name), made))
    write("ordeals.json", ordeals)
    print(f"{len(maps)} maps, {len(MONSTERS)} monsters, {len(ITEMS)} items, {len(quests)} quests")


main()
