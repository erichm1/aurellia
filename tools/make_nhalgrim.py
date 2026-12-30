"""Builds the island of Nhalgrim: open country for level 400 to 540, a prison of eight floors
from level 450 to 2500, and a boss beneath the lair with 400 million health.

    server\\.venv\\Scripts\\python tools\\make_nhalgrim.py --overwrite

The way in is a portal in the Wayfarers' Crossing, so run this again after tools/make_wilds.py,
which builds that hall anew. The maps are drawn in tools/nhalgrim_maps.py.

Everything belongs to the studio and the map editor after this. Running it again replaces
what it has made before, including any changes to it, and leaves the rest of the content alone.
That is why it asks for --overwrite.
"""

import random
import sys

import nhalgrim_maps as maps
from beings import drop, look, phase, spoils
from cave import MAPS
from ways import merged, open_gate, read, twinned, write

from game.generator import armor, gold, nice

KEY, NAME = "nhalgrim", "Nhalgrim"
HUB, GATE = "crossing", (25, 25)
LEVEL = 390  # nobody weaker gets to the island
RESPAWN = 60
PARTS = ("blade", "axe", "bow", "crossbow", "staff", "rod", "fists", "plate", "helm", "ring")

# -------------------------------------------------------------------- attacks
# Strength is given in parts of what the hardest ordinary hit of a creature does.


def hit(key, element, low, high, cooldown=2000):
    return {"key": key, "kind": "MELEE", "element": element, "power_min": low, "power_max": high, "cooldown_ms": cooldown}


def shot(key, element, low, high, cooldown=2400, reach=6):
    return {"key": key, "kind": "RANGED", "element": element, "power_min": low, "power_max": high, "cooldown_ms": cooldown, "range_tiles": reach}


def area(key, element, shape, size, low, high, cooldown, warn=1500, reach=None, phase=0, linger=0):
    found = {
        "key": key, "kind": "AOE", "element": element, "power_min": low, "power_max": high, "cooldown_ms": cooldown, "shape": shape,
        "range_tiles": reach or (8 if shape in ("CIRCLE", "EACH", "LINE") else size), "radius": size, "telegraph_ms": warn,
    }  # fmt: skip
    return found | ({"from_phase": phase} if phase else {}) | ({"linger_ms": linger} if linger else {})


def attacks(power, given):
    return [entry | {end: max(1, round(entry[end] * power)) for end in ("power_min", "power_max")} for entry in given]


def goods(level, rng, boss=False):
    known, found = set(), []
    base = [
        drop("star_shard", 8, 1, 3), drop("large_health_potion", 6, 1, 3), drop("mana_potion", 6, 1, 4), drop("vivid_essence", 3), drop("star_core", 0.5), drop("dragon_heart", 0.15), drop("kings_locket", 0.15),
        *(drop(f"radiant_{gem}", 0.15) for gem in ("ruby", "sapphire", "emerald", "diamond", "bloodstone", "moonstone")),
    ]  # fmt: skip
    for row in base + spoils(level, boss, rng):
        if row["item"] not in known:
            known.add(row["item"])
            found.append(row)
    return found


def monster(key, name, level, its_look, hp, xp, power, abilities, resist, *, distance=1, step=300, armored=1.0, shards=0.0):
    rng = random.Random(f"{KEY}/{key}")
    loot = goods(level, rng)
    if shards:  # the best equipment there is, very rarely
        loot += [drop(f"dreamshard_{part}", shards) for part in rng.sample(PARTS[:9], 3)]
    return {
        "key": f"nhal_{key}", "name": name, "look": its_look, "level": level, "hp_max": hp, "xp_reward": xp, "step_ms": step,
        "armor": round(min(700, armor(level)) * armored), "resist": resist, "aggro_range": 8 if distance > 1 else 7, "leash_range": 20, "preferred_range": distance,
        "retarget_rule": "NEAREST" if distance > 1 else "HIGHEST_THREAT", "abilities": attacks(power, abilities),
        "gold_min": nice(gold(level) * 0.4), "gold_max": nice(gold(level) * 1.2), "loot": twinned(loot),
    }  # fmt: skip


def tyrant(key, name, level, its_look, hp, xp, power, abilities, phases, resist, shards, *, enrage=1200, step=320, more=()):
    rng = random.Random(f"{KEY}/{key}")
    loot = [row for row in goods(level, rng, True) if not row["item"].startswith(("radiant_", "ascendant_", "riven_", "bloodroot_", "star_", "dragon", "kings", "vivid"))]
    loot += [
        drop("star_shard", 100, 60, 150), drop("vivid_essence", 100, 10, 25), drop("star_core", 100, 1, 4), drop("dragon_heart", 80, 1, 3), drop("kings_locket", 80, 1, 3), drop("awakening_relic", 15, rank=1),
        *(drop(f"radiant_{gem}", 40, 1, 2) for gem in ("ruby", "sapphire", "emerald", "diamond", "bloodstone", "moonstone")),
        *(drop(f"bloodroot_{part}", 12) for part in ("blade", "axe", "bow", "crossbow", "staff", "rod", "fists", "plate", "helm")),
        *(drop(f"dreamshard_{part}", shards, rank=1) for part in PARTS),
    ]  # fmt: skip
    given = {row["item"]: row for row in more}
    loot = [given.pop(row["item"], row) for row in loot] + list(given.values())
    return {
        "key": f"nhal_{key}", "name": name, "look": its_look, "level": level, "hp_max": hp, "xp_reward": xp, "step_ms": step, "armor": round(min(700, armor(level)) * 1.05),
        "resist": resist, "aggro_range": 10, "leash_range": 26, "is_boss": True, "phases": phases, "abilities": attacks(power, abilities),
        "gold_min": nice(gold(level) * 12), "gold_max": nice(gold(level) * 25), "loot": loot, "enrage_seconds": enrage,
    }  # fmt: skip


# ------------------------------------------------------------ the open country

ABROAD = [
    monster("shore_husher", "Shore Husher", 400, look("husher"), 32_000, 32_000, 1500, [area("shriek", "ARCANE", "CONE", 3, 0.9, 1.4, 8000, 1300), hit("claws", "PHYSICAL", 0.5, 1.0, 1500)], {"ARCANE": 20, "HOLY": -25}, step=230),
    monster("drifter", "Driftbone Raider", 410, look("skeleton", "#8fb0a8", 50, 115), 38_000, 35_000, 1600, [area("sweep", "PHYSICAL", "NOVA", 2, 0.9, 1.4, 9000, 1500), hit("hook", "PHYSICAL", 0.5, 1.0)], {"PHYSICAL": 15, "HOLY": -35}),
    monster("abyssal_maw", "Abyssal Maw", 430, look("abyssal_maw", scale=110), 48_000, 45_000, 1900, [area("swallow", "ARCANE", "CONE", 3, 1.0, 1.6, 8000, 1400), hit("bite", "PHYSICAL", 0.55, 1.1, 1900)], {"ARCANE": 35, "ICE": 25, "FIRE": -25}, armored=1.1),
    monster("valley_eye", "Eye over the Valley", 440, look("watcher", "#7fd0ff", 60, 120), 42_000, 46_000, 1800, [area("gaze", "ICE", "LINE", 7, 1.0, 1.5, 8000, 1300, 7), shot("glare", "ARCANE", 0.45, 0.9)], {"ICE": 40, "FIRE": -20}, distance=5, armored=0.6),
    monster("bone_colossus", "Bonefield Colossus", 460, look("bone_dragon", "#d8c890", 45, 115), 75_000, 62_000, 2100, [area("tail", "PHYSICAL", "NOVA", 3, 1.1, 1.7, 9000, 1600), hit("jaws", "PHYSICAL", 0.6, 1.1, 2200)], {"PHYSICAL": 20, "HOLY": -30}, step=380, armored=1.3),
    monster("infernal_maw", "Infernal Maw", 480, look("infernal_maw", scale=120), 70_000, 66_000, 2300, [area("belch", "FIRE", "CONE", 4, 1.0, 1.7, 7500, 1400, linger=2500), hit("bite", "PHYSICAL", 0.6, 1.15, 1900)], {"FIRE": 60, "ICE": -30}, armored=1.1),
    monster("robotron", "Robotron", 500, look("robotron", scale=115), 85_000, 74_000, 2400, [area("piston", "PHYSICAL", "LINE", 5, 1.1, 1.7, 8500, 1500, 5), shot("sparks", "FIRE", 0.4, 0.8, 3200, 6), hit("hammer", "PHYSICAL", 0.6, 1.2, 2200)], {"PHYSICAL": 25, "NATURE": 45, "ICE": -25}, step=360, armored=1.4),
    monster("citizen", "Hollow Citizen", 490, look("ghost", "#c8b0ff", 45, 110), 60_000, 66_000, 2200, [area("lament", "ARCANE", "CIRCLE", 2, 1.0, 1.6, 8500, 1400, 6), shot("whisper", "ARCANE", 0.45, 0.9)], {"PHYSICAL": 25, "ARCANE": 30, "HOLY": -35}, distance=5, armored=0.5),
    monster("sleepwalker", "Sleepwalker", 510, look("cultist", "#6fd0a0", 50, 115), 78_000, 78_000, 2400, [area("dream", "ARCANE", "CROSS", 4, 1.0, 1.6, 9000, 1500), hit("touch", "ARCANE", 0.55, 1.1)], {"ARCANE": 35, "FIRE": -20}),
    monster("cistern_lurker", "Cistern Lurker", 515, look("serpent", "#3fb8c8", 55, 125), 82_000, 80_000, 2400, [area("spit", "NATURE", "CIRCLE", 2, 1.0, 1.6, 8000, 1400, 6, linger=3000), hit("coil", "NATURE", 0.55, 1.1)], {"NATURE": 45, "FIRE": -25}),
    monster("magma_hulk", "Magma Hulk", 530, look("troll", "#ff6a2c", 65, 130), 95_000, 88_000, 2600, [area("eruption", "FIRE", "NOVA", 3, 1.1, 1.8, 9000, 1600, linger=2500), hit("fists", "FIRE", 0.6, 1.2, 2200)], {"FIRE": 65, "ICE": -35}, step=370, armored=1.2),
    monster("deep_digger", "Deep Digger", 520, look("dread_beast", "#b08850", 45, 100), 88_000, 82_000, 2500, [area("cave_in", "PHYSICAL", "CIRCLE", 2, 1.0, 1.7, 8500, 1500, 6), hit("pick", "PHYSICAL", 0.6, 1.15)], {"PHYSICAL": 20, "ARCANE": -25}),
]  # fmt: skip

# ------------------------------------------------------------------ the prison
# Floor: name, level of the floor, health, experience, power, the theme of its map, how the plan is turned.

STONES = ("bones", "small_stones", "bone_heap")
FLOORS = [
    ("The Intake", 450, 60_000, 60_000, 2_500, ("mossy_cobble", "mud", "stone_wall", STONES), 0),
    ("The Cell Block", 600, 200_000, 130_000, 5_500, ("flagstone", "cobble", "prison_wall", (*STONES, "straw_bed")), 5),
    ("The Workshops", 800, 600_000, 280_000, 14_000, ("grey_tiles", "brick_floor", "brick_wall", ("crate", "barrel", "small_stones", "log_stack")), 2),
    ("The Infirmary", 1050, 1_600_000, 550_000, 38_000, ("blue_tiles", "slabs", "palace_wall", ("straw_bed", "bones", "barrel", "cabinet")), 7),
    ("The Drowned Cells", 1350, 4_000_000, 1_000_000, 95_000, ("river_stones", "shallows", "slate_wall", ("bones", "ice_rock", "skull_heap")), 1),
    ("The Ember Cells", 1700, 9_000_000, 1_800_000, 230_000, ("red_clay", "scorched", "sandstone_wall", ("bone_heap", "dark_rock", "rust_rock")), 4),
    ("The Quiet", 2100, 18_000_000, 3_000_000, 560_000, ("dark_tiles", "obsidian", "castle_wall", ("tomb", "skull_heap", "bones")), 3),
    ("The Waking Cells", 2500, 35_000_000, 5_000_000, 1_300_000, ("scorched", "obsidian", "slate_wall", ("skull_heap", "great_ribs", "bone_heap", "dark_pillar")), 6),
]  # fmt: skip
GATES = (440, 580, 780, 1000, 1300, 1650, 2050, 2400)  # the level that each floor asks for
WHO = [  # three for each floor: close by, from afar, and the strongest
    (("thrall", "Shackled Thrall", look("skeleton", "#a8906a", 45, 112), "PHYSICAL", "HOLY"), ("intake_husher", "Intake Husher", look("husher", "#c0a890", 40, 105), "ARCANE", "FIRE"), ("turnkey", "Rusted Turnkey", look("robotron", "#b0683c", 55, 110), "PHYSICAL", "NATURE")),
    (("whelp", "Abyssal Whelp", look("abyssal_maw", "#58b8a0", 45), "ARCANE", "FIRE"), ("cell_haunt", "Cell Haunt", look("ghost", "#8fd0ff", 55, 112), "ICE", "FIRE"), ("block_warden", "Block Warden", look("chain_warden", scale=115), "PHYSICAL", "HOLY")),
    (("drudge", "Furnace Drudge", look("troll", "#c06a40", 55, 125), "FIRE", "ICE"), ("welder", "Arc Welder", look("robotron", "#58a8ff", 50, 112), "ARCANE", "ICE"), ("overseer", "Robotron Overseer", look("robotron", "#ffd060", 45, 130), "PHYSICAL", "NATURE")),
    (("stitched", "Stitched Maw", look("abyssal_maw", "#90c060", 60, 118), "NATURE", "FIRE"), ("fever_eye", "Fever Eye", look("watcher", "#c0e050", 60, 130), "NATURE", "ICE"), ("fleshwright", "Fleshwright", look("chain_warden", "#d0607a", 50, 122), "PHYSICAL", "HOLY")),
    (("drowned", "Drowned Convict", look("skeleton", "#4aa0c0", 60, 130), "ICE", "FIRE"), ("choir", "Voice of the Choir", look("seraph", "#6a8ad8", 60, 115), "HOLY", "ARCANE"), ("tide_maw", "Maw of the Cistern", look("abyssal_maw", scale=138), "ICE", "FIRE")),
    (("devourer", "Infernal Devourer", look("infernal_maw", scale=130), "FIRE", "ICE"), ("cinder_warden", "Cinder Warden", look("chain_warden", "#ff7a30", 60, 125), "FIRE", "ICE"), ("ashen_wyrm", "Ashen Wyrm", look("dragon", "#58504c", 60, 125), "FIRE", "ICE")),
    (("silence", "The Silence", look("husher", "#40384c", 70, 130), "ARCANE", "HOLY"), ("dread_keeper", "Dread Keeper", look("chain_warden", "#5a48a0", 60, 135), "ARCANE", "HOLY"), ("void_maw", "Void Maw", look("abyssal_maw", "#6a3aa8", 65, 142), "ARCANE", "HOLY")),
    (("scion", "Nightmare Scion", look("nightmare_lord", scale=105), "ARCANE", "HOLY"), ("annihilator", "Robotron Annihilator", look("robotron", "#ff4a3a", 50, 145), "FIRE", "NATURE"), ("maw_tyrant", "Infernal Maw Tyrant", look("infernal_maw", "#c83a20", 35, 155), "FIRE", "ICE")),
]  # fmt: skip


def inmates():
    """Monsters of all floors. Those from afar hit less hard, the strongest have more of everything."""
    found = []
    for number, ((_, level, hp, xp, power, *_), kinds) in enumerate(zip(FLOORS, WHO, strict=True), 1):
        (near, afar, strong) = kinds
        shards = {5: 0.004, 6: 0.008, 7: 0.015, 8: 0.03}.get(number, 0)
        key, name, its_look, element, weak = near
        found.append(monster(key, name, level, its_look, hp, xp, power, [area("rend", element, "CONE", 3, 1.0, 1.6, 8000, 1400), hit("strike", "PHYSICAL", 0.5, 1.0, 1800)], {element: 35, weak: -25}, step=270, shards=shards))
        key, name, its_look, element, weak = afar
        found.append(monster(key, name, level + level // 50, its_look, nice(hp * 0.8), xp, power, [area("curse", element, "CIRCLE", 2, 0.9, 1.5, 8000, 1400, 6, linger=2000), shot("bolt", element, 0.4, 0.85)], {element: 40, weak: -25}, distance=5, armored=0.6, shards=shards))
        key, name, its_look, element, weak = strong
        found.append(
            monster(key, name, level + level // 20, its_look, nice(hp * 1.5), nice(xp * 1.4), nice(power * 1.15), [area("crush", element, "NOVA", 3, 1.2, 1.9, 9000, 1600), area("lance", element, "LINE", 6, 1.0, 1.6, 11000, 1500, 6), hit("maul", "PHYSICAL", 0.6, 1.1, 2100)], {"PHYSICAL": 15, element: 40, weak: -20}, step=340, armored=1.2, shards=shards)
        )  # fmt: skip
    return found


WARDENS = {  # who holds a floor
    2: tyrant("hesk", "Hesk, the Head Gaoler", 660, look("chain_warden", "#ffd86a", 45, 170, "#ffd86a"), 4_000_000, 2_500_000, 11_000, [
        area("lockdown", "PHYSICAL", "RING", 6, 1.3, 2.0, 11000, 1800), area("chains", "PHYSICAL", "CROSS", 6, 1.3, 2.0, 8500, 1600), area("lantern", "HOLY", "NOVA", 5, 1.5, 2.3, 13000, 2000, phase=1), hit("flail", "PHYSICAL", 0.6, 1.2),
    ], [phase(70, 110, 105, "Count them again. One is missing.", "nhal_block_warden", 3, True), phase(30, 135, 120, "Nobody leaves. NOBODY.")], {"PHYSICAL": 20, "HOLY": -20}, 0.5),
    4: tyrant("number_nine", "Number Nine", 1160, look("robotron", "#9ad8ff", 40, 190, "#9ad8ff"), 30_000_000, 12_000_000, 75_000, [
        area("overload", "ARCANE", "NOVA", 6, 1.5, 2.3, 12000, 2000), area("saw", "PHYSICAL", "LINE", 8, 1.4, 2.1, 7500, 1400), area("grid", "ARCANE", "EACH", 2, 1.2, 1.8, 9500, 1500, phase=1, linger=3000), hit("press", "PHYSICAL", 0.65, 1.25, 2100),
    ], [phase(75, 110, 105, "PATIENT RESISTS. ASSISTANCE.", "nhal_fleshwright", 3, True), phase(35, 140, 125, "SAFETY LIMITS: REMOVED.")], {"PHYSICAL": 25, "NATURE": 40, "ICE": -20}, 2),
    6: tyrant("unchained", "The Unchained", 1870, look("infernal_maw", "#ffb040", 35, 195, "#ff7a2c"), 110_000_000, 35_000_000, 450_000, [
        area("devour", "FIRE", "CONE", 6, 1.6, 2.4, 7500, 1500), area("cinders", "FIRE", "EACH", 2, 1.3, 1.9, 9000, 1500, linger=4000), area("shockwave", "PHYSICAL", "RING", 7, 1.6, 2.4, 11000, 1800, phase=1), area("furnace", "FIRE", "NOVA", 6, 1.9, 2.7, 15000, 2300, phase=2), hit("jaws", "PHYSICAL", 0.8, 1.4),
    ], [phase(80, 110, 105, "*A chain snaps*", "nhal_devourer", 4, True), phase(50, 125, 115, "*Another chain snaps*", "nhal_cinder_warden", 3), phase(20, 150, 130, "*There are no more chains*")], {"FIRE": 60, "ICE": -20}, 5),
    8: tyrant("ysmere", "Ysmere, Warden of the Last Door", 2750, look("chain_warden", "#d070ff", 55, 200, "#c050f0"), 240_000_000, 60_000_000, 1_900_000, [
        area("turn_the_key", "ARCANE", "CROSS", 8, 1.6, 2.4, 9500, 1600), area("sentence", "ARCANE", "EACH", 2, 1.4, 2.1, 8500, 1500, linger=3000), area("door", "HOLY", "RING", 7, 1.7, 2.5, 12000, 1900, phase=1), area("last_word", "ARCANE", "NOVA", 7, 2.1, 3.0, 16000, 2500, phase=2), shot("chain", "PHYSICAL", 0.5, 1.0, 3000, 8), hit("key", "PHYSICAL", 0.8, 1.45),
    ], [phase(80, 110, 105, "You should not have come down here.", "nhal_scion", 3, True), phase(50, 130, 115, "Do you hear it breathe? It is almost awake.", "nhal_annihilator", 3, True), phase(20, 160, 130, "THE DOOR STAYS SHUT!")], {"ARCANE": 45, "HOLY": -15}, 9, enrage=1500),
}  # fmt: skip

LORD = tyrant("vhorazul", "Vhorazul, the Waking Nightmare", 3000, look("nightmare_lord", scale=200, aura="#c050f0"), 400_000_000, 120_000_000, 3_500_000, [
    area("claw_the_dark", "PHYSICAL", "CONE", 7, 3.4, 4.8, 7000, 1400), area("bad_dreams", "ARCANE", "EACH", 2, 3.0, 4.2, 8000, 1500, linger=4000), area("eclipse", "ARCANE", "RING", 8, 3.6, 5.0, 11000, 1800),
    area("rift", "ARCANE", "LINE", 8, 3.4, 4.8, 6500, 1300, phase=1), area("falling_sky", "FIRE", "CROSS", 8, 3.8, 5.2, 9000, 1500, phase=2), area("oblivion", "ARCANE", "NOVA", 8, 4.5, 5.8, 18000, 2800, phase=3), area("everything_burns", "FIRE", "EACH", 3, 3.4, 4.6, 7000, 1400, phase=4, linger=5000),
    shot("thought", "ARCANE", 0.35, 0.6, 2600, 9), hit("claws", "PHYSICAL", 0.8, 1.3, 1800),
    {"key": "feed", "kind": "HEAL", "element": "ARCANE", "power_min": 1.2, "power_max": 1.8, "cooldown_ms": 20000, "from_phase": 2},
], [
    phase(90, 108, 105, "WHO CALLS ME OUT OF THE DARK?", "nhal_void_maw", 4, True), phase(70, 118, 110, "I dreamed this island. I can dream it empty.", "nhal_silence", 6, True),
    phase(45, 130, 118, "You are already asleep.", "nhal_scion", 5, True), phase(25, 145, 126, "MAWS! FEED!", "nhal_maw_tyrant", 4, True), phase(10, 165, 140, "I. AM. AWAKE."),
], {"PHYSICAL": 15, "ARCANE": 50, "FIRE": 25, "HOLY": -20}, 30, enrage=1800, step=300, more=[  # what nothing else leaves so much of
    drop("star_shard", 100, 300, 600), drop("vivid_essence", 100, 40, 80), drop("star_core", 100, 8, 15), drop("dragon_heart", 100, 4, 8), drop("kings_locket", 100, 4, 8), drop("awakening_relic", 100, 1, 3),
    *(drop(f"radiant_{gem}", 100, 3, 6) for gem in ("ruby", "sapphire", "emerald", "diamond", "bloodstone", "moonstone")), drop("dreamshard_ring", 50, rank=1),
])  # fmt: skip


# ------------------------------------------------------------- the last set


def equipment():
    """Better than all there was before: the same shapes as the equipment of the ordeals, further along."""
    items = {item["key"]: item for item in read("items.json")}
    words = {
        "blade": ("Blade", "It cuts what it dreams of first, and the rest follows."), "axe": ("Axe", "Heavy as the sleep before morning."), "bow": ("Bow", "It aims at where they will wish they were not."),
        "crossbow": ("Crossbow", "The bolt is there before you have thought of it."), "staff": ("Wand", "A splinter of the crown. It still whispers."), "rod": ("Rod", "What it grows does not need the sun."),
        "fists": ("Fists", "Six fingers each. Do not count them."), "plate": ("Plate", "Nothing gets through that you do not believe in."), "helm": ("Helm", "It keeps the others out of your head."), "ring": ("Ring", "It is warm, and it breathes when you do."),
    }  # fmt: skip
    found = []
    for part, (name, text) in words.items():
        base = items[f"bloodroot_{part}"]
        better = {"key": f"dreamshard_{part}", "sprite": f"dreamshard_{part}", "name": f"Dreamshard {name}", "description": text, "value": 90_000, "level_required": 1000}
        for field in ("attack", "armor"):
            if base.get(field):
                better[field] = round(base[field] * 1.75)
        if base.get("element"):
            better["element"] = "ARCANE"
        better["bonuses"] = {key: round(value * (1.5 if "LEECH" in key else 1.9)) for key, value in base["bonuses"].items()}
        if base.get("resist"):
            better["resist"] = {("ARCANE" if key == "NATURE" else key): round(value * 1.6) for key, value in base["resist"].items()}
        found.append(base | better)
    return found


# --------------------------------------------------------------------- places


def living(there):
    """Where who lives on the island: thicker groups further from the camp."""
    a = maps.at
    spots = [
        # South of the river.
        ("shore_husher", *a(330, 1210), 6, 4), ("shore_husher", *a(420, 1230), 6, 4), ("drifter", *a(480, 1290), 6, 4), ("drifter", *a(400, 1340), 6, 4), ("shore_husher", *a(520, 1340), 4, 3), ("drifter", *a(260, 1215), 5, 3),
        # The valley in the west.
        ("abyssal_maw", *a(280, 1000), 6, 4), ("abyssal_maw", *a(370, 930), 6, 4), ("valley_eye", *a(340, 1070), 6, 3), ("abyssal_maw", *a(450, 960), 6, 5), ("valley_eye", *a(480, 1060), 6, 4), ("abyssal_maw", *a(560, 1040), 6, 5),
        ("shore_husher", *a(420, 1070), 6, 4), ("abyssal_maw", *a(640, 1050), 6, 5), ("valley_eye", *a(700, 1000), 6, 4), ("abyssal_maw", *a(650, 1210), 6, 4), ("valley_eye", *a(590, 1170), 5, 3),
        # The valley in the east, and the field of bones.
        ("infernal_maw", *a(740, 1130), 6, 5), ("infernal_maw", *a(830, 1050), 6, 5), ("infernal_maw", *a(800, 1290), 6, 4), ("bone_colossus", *a(920, 1080), 6, 4), ("bone_colossus", *a(990, 1130), 6, 4), ("infernal_maw", *a(900, 1200), 6, 5),
        ("bone_colossus", *a(1050, 1080), 6, 4), ("infernal_maw", *a(980, 1230), 6, 4), ("bone_colossus", *a(1060, 1150), 6, 4), ("infernal_maw", *a(880, 980), 5, 4), ("bone_colossus", *a(740, 1220), 5, 3),
        # The lair.
        ("infernal_maw", maps.LAIR[0] - 6, maps.LAIR[1] - 1, 4, 4), ("bone_colossus", maps.LAIR[0] + 1, maps.LAIR[1] - 3, 3, 2),
        # The city.
        ("robotron", *a(640, 480), 6, 4), ("citizen", *a(720, 500), 6, 4), ("sleepwalker", *a(800, 520), 6, 4), ("robotron", *a(860, 480), 6, 4), ("citizen", *a(620, 620), 6, 4), ("robotron", *a(720, 640), 6, 5), ("sleepwalker", *a(800, 700), 6, 5),
        ("citizen", *a(870, 740), 6, 4), ("robotron", *a(760, 800), 6, 5), ("sleepwalker", *a(720, 740), 6, 4), ("citizen", *a(840, 830), 6, 4), ("robotron", *a(900, 640), 6, 4), ("sleepwalker", *a(970, 640), 6, 4),
        # The north, the mines, the cistern and the volcano.
        ("citizen", *a(640, 330), 6, 4), ("sleepwalker", *a(700, 180), 6, 4), ("robotron", *a(620, 200), 6, 4), ("sleepwalker", *a(800, 250), 6, 4), ("robotron", *a(860, 350), 6, 4), ("citizen", *a(560, 440), 5, 3),
        ("deep_digger", *a(950, 460), 6, 4), ("deep_digger", *a(1030, 440), 6, 4), ("deep_digger", *a(1080, 500), 6, 4), ("deep_digger", *a(990, 510), 5, 4), ("deep_digger", *a(1120, 560), 6, 4),
        ("cistern_lurker", *a(1050, 215), 8, 6), ("cistern_lurker", *a(980, 250), 5, 4), ("cistern_lurker", *a(1140, 230), 6, 4), ("cistern_lurker", *a(1000, 150), 6, 4), ("cistern_lurker", *a(1190, 300), 6, 4), ("cistern_lurker", *a(1080, 330), 6, 4),
        ("magma_hulk", *a(980, 790), 6, 4), ("magma_hulk", *a(1100, 800), 6, 4), ("magma_hulk", *a(1120, 690), 6, 4), ("magma_hulk", *a(1010, 670), 5, 4), ("magma_hulk", *a(1030, 830), 5, 4), ("magma_hulk", *a(950, 720), 4, 3),
    ]  # fmt: skip
    found = []
    for who, x, y, radius, amount in spots:
        x, y = min(there, key=lambda spot: (abs(spot[0] - x) + abs(spot[1] - y), spot))
        found.append({"monster": f"nhal_{who}", "x": x, "y": y, "radius": radius, "amount": amount, "respawn_seconds": RESPAWN})
    return found


GOODS = [
    ("health_potion", 54), ("large_health_potion", 135), ("small_mana_potion", 15), ("mana_potion", 54), ("arrow", 3), ("fire_arrow", 9), ("steel_arrow", 15), ("bolt", 9), ("fire_bolt", 12), ("steel_bolt", 21), ("arcane_rune", 105),
]  # fmt: skip
SELLS = [{"item": item, "price": price} for item, price in GOODS]


def person(key, name, its_look, spot, greeting, topics, **more):
    return {
        "key": key, "name": name, "look": its_look, "x": spot[0], "y": spot[1], "direction": 4, "greeting": greeting, "bank": True, "buys": True, "sells": SELLS,
        "topics": [{"ask": ask, "say": say} for ask, say in topics], **more,
    }  # fmt: skip


def place(key, name, kind, links, spawns, zones, npcs=()):
    return {
        "key": key, "name": name, "kind": kind, "file": f"maps/{key}.json", "towns": [], "zones": [{"key": k, "kind": "SAFE", "x1": a, "y1": b, "x2": c, "y2": d} for k, (a, b, c, d) in zones.items()],
        "links": links, "chests": [], "spawns": spawns, "npcs": list(npcs),
    }  # fmt: skip


def way(kind, spot, to_map, to, level=1):
    return {"kind": kind, "x": spot[0], "y": spot[1], "to_map": to_map, "to_x": to[0], "to_y": to[1], "level": level}


def floor_key(number):
    return f"{KEY}_prison_{number}"


def build():
    land, there = maps.island()
    haven_portal = 43, 82
    land.objects[maps.WAY_BACK[1]][maps.WAY_BACK[0]] = land.objects[haven_portal[1]][haven_portal[0]] = land.objects[maps.LAIR_HOLE[1]][maps.LAIR_HOLE[0]] = "portal"
    for x, y in ((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)):
        spot = maps.LAIR_HOLE[0] + x, maps.LAIR_HOLE[1] + y
        if (x, y) != (0, 0):
            land.objects[spot[1]][spot[0]] = ""
    land.save(KEY)
    down = lambda number: maps.turned(FLOORS[number - 1][6], *maps.BESIDE_UP)  # noqa: E731
    ilva = person("ilva", "Quartermaster Ilva", {"sprite": "hunter"}, maps.TRADERS["camp"], "Welcome to Nhalgrim. The ship goes back when I say so, and I never say so.", [
        ("What is this place?", "An island that somebody dreamed. There was a city here, and a prison under it, and something under the prison. The city is empty now. The prison is not."),
        ("Where should I go first?", "Over the bridge in the north. West of the ridges you meet the Abyssal Maws, east of them the Infernal ones, and those are worse. A gate in the great wall leads up to the city."),
        ("Is there a safe place further on?", "Haven, a walled town in the north-west of the city, with a depot and a smith. The portal there leads back to the Crossing as well."),
        ("What is in the green hollow?", "A hole in the world. Vhorazul lies beneath it. Whoever is not level 2,800 is turned away, and most of those who are not turned away should have been. Bring everybody you know."),
    ])  # fmt: skip
    dorrick = person("dorrick", "Dorrick", {"sprite": "farmer", "colors": ["#4a3424", "#6a2a20", "#3a3634", "#2a2420"]}, maps.TRADERS["haven"], "Four walls and a gate. On this island that makes us a capital.", [
        ("Tell me about the prison.", f"South of here, the long black roof. Eight floors: {'; '.join(f'{name}, from level {gate}' for (name, *_), gate in zip(FLOORS, GATES, strict=True))}. The first is bad. The last is not for people."),
        ("Who runs it?", "Hesk holds the second floor, a machine called Number Nine the fourth, something without chains the sixth, and Ysmere the eighth. They come back. They always come back."),
        ("What is Dreamshard?", "Splinters of Vhorazul's crown, beaten into blades and plate. Nothing better has ever been carried. Ysmere has a few, the lower floors a crumb here and there, and he has the rest."),
    ], smith=True)  # fmt: skip
    links = [
        way("PORTAL", maps.WAY_BACK, HUB, (GATE[0], GATE[1] + 1)), way("PORTAL", haven_portal, HUB, (GATE[0], GATE[1] + 1)),
        way("STAIRS", maps.PRISON_STAIRS, floor_key(1), down(1), GATES[0]), way("PORTAL", maps.LAIR_HOLE, f"{KEY}_throne", maps.HALL_IN, 2800),
    ]  # fmt: skip
    made = [place(KEY, NAME, "OVERWORLD", links, living(there), {f"{KEY}_camp": maps.CAMP, f"{KEY}_haven": maps.HAVEN}, [ilva, dorrick])]

    for number, (name, _, _, _, _, theme, turn) in enumerate(FLOORS, 1):
        cave, box = maps.prison(number, turn, theme)
        cave.save(floor_key(number))
        turned = lambda spot, turn=turn: maps.turned(turn, *spot)  # noqa: E731
        above = (KEY, (maps.PRISON_STAIRS[0], maps.PRISON_STAIRS[1] + 1)) if number == 1 else (floor_key(number - 1), maps.turned(FLOORS[number - 2][6], *maps.BESIDE_DOWN))
        links = [way("STAIRS", turned(maps.UP), *above)]
        if number < len(FLOORS):
            links.append(way("STAIRS", turned(maps.DOWN), floor_key(number + 1), down(number + 1), GATES[number]))
        near, afar, strong = (f"nhal_{key}" for key, *_ in WHO[number - 1])
        spawns = []
        for i, (x, y, radius) in enumerate(maps.CELLS):
            spot = turned((x, y))
            who = (near, afar, strong, near, afar)[i % 5]
            spawns.append({"monster": who, "x": spot[0], "y": spot[1], "radius": radius, "amount": 2 if radius < 3 else 3, "respawn_seconds": RESPAWN})
        if number in WARDENS:
            spot = turned(maps.THRONE)
            spawns.append({"monster": WARDENS[number]["key"], "x": spot[0], "y": spot[1], "radius": 0, "amount": 1, "respawn_seconds": 7200})
        safe = {f"{floor_key(number)}_up": box(4, 85, 11, 89), f"{floor_key(number)}_down": box(99, 40, 106, 48)}
        made.append(place(floor_key(number), f"Nhalgrim Prison: {name}", "CAVE", links, spawns, safe))

    maps.hall().save(f"{KEY}_throne")
    lord = [{"monster": LORD["key"], "x": maps.HALL_LORD[0], "y": maps.HALL_LORD[1], "radius": 0, "amount": 1, "respawn_seconds": 14_400}]
    beside = maps.LAIR_HOLE[0] - 2, maps.LAIR_HOLE[1]
    made.append(place(f"{KEY}_throne", "The Waking Dark", "CAVE", [way("PORTAL", maps.HALL_OUT, KEY, beside)], lord, {f"{KEY}_threshold": (22, 58, 38, 67)}))
    return made


def main():
    if (MAPS / f"{KEY}.json").exists() and "--overwrite" not in sys.argv:
        sys.exit("The island exists. Add --overwrite to replace it, including any edits.")
    world = read("world.json")
    world["maps"] = merged(world["maps"], build())
    open_gate(world, KEY, GATE, to=maps.LANDING, level=LEVEL, hall=HUB)
    guide = next(npc for entry in world["maps"] if entry["key"] == HUB for npc in entry["npcs"] if npc["key"] == "odalys")
    ask = "What is behind the door in the middle?"
    guide["topics"] = [topic for topic in guide["topics"] if topic["ask"] != ask]
    guide["topics"].append({"ask": ask, "say": f"{NAME}, from level {LEVEL}. An island with a ruined city, a prison eight floors deep, and beneath it all somebody who is about to wake up. Start in the valley. Stay there for a while."})
    write("items.json", merged(read("items.json"), equipment()))
    write("world.json", world)
    everybody = [*ABROAD, *inmates(), *WARDENS.values(), LORD]
    write("monsters.json", merged(read("monsters.json"), everybody))
    print(f"{len(everybody)} monsters, {len(FLOORS)} floors, {sum(s['amount'] for m in world['maps'] if m['key'].startswith(KEY) for s in m['spawns'])} alive at once")


if __name__ == "__main__":
    main()
