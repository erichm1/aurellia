"""Puts the necromancers into the content: the class with its two promotions, its spells, and its part of the wheel of destiny.

    server\\.venv\\Scripts\\python tools\\make_necromancer.py

Their scythes come from make_weapons.py, their icons from make_icons.py and their place in the
passive tree from make_tree.py. It can run again, but then it replaces what the studio changed
about these spells and classes; everything else stays as it is.
"""

from ways import merged, read, write

SKILLS = {"MELEE": 1.5, "SWORD": 2.0, "AXE": 2.0, "CLUB": 2.0, "DISTANCE": 2.0, "SHIELDING": 1.5, "MAGIC": 1.1}
CLASSES = [
    {
        "key": "necromancer", "name": "Necromancer",
        "description": "Wakes what has died: corpses rise as skeletons, mages and beasts that fight for their master, or burst.", "tier": 1,
        "hp_per_level": 6, "mp_per_level": 29, "hp_regen_per_10s": 7, "mp_regen_per_10s": 20, "death_loss_bp": 1000, "skill_factors": SKILLS,
        "base_attributes": {"STRENGTH": 5, "DEXTERITY": 7, "INTELLIGENCE": 19, "VITALITY": 12, "DEFENSE": 9, "LUCK": 8},
        "look": {"sprite": "crimson_mage", "tint": "#6fae7c", "strength": 70},
        "starting_items": [
            {"item": key, "quantity": amount}
            for key, amount in (
                ("bone_sickle", 1), ("spellbook", 1), ("leather_armor", 1), ("leather_leggings", 1), ("leather_boots", 1), ("backpack", 1),
                ("small_health_potion", 10), ("small_mana_potion", 10),
            )
        ],
    },
    {
        "key": "gravelord", "name": "Gravelord", "description": "The graves know their name, and open.", "tier": 2, "promotes_from": "necromancer",
        "required_level": 20, "promotion_gold": 2500, "promotion_quest": "trial_of_ascension", "hp_per_level": 7, "mp_per_level": 35,
        "hp_regen_per_10s": 10, "mp_regen_per_10s": 30, "death_loss_bp": 700, "scaling": {"INTELLIGENCE": 120}, "skill_factors": SKILLS,
        "look": {"sprite": "crimson_mage", "tint": "#8f78c8", "strength": 75},
    },
    {
        "key": "lich_lord", "name": "Lich Lord", "description": "Died once, did not care for it, and came back with an army.", "tier": 3,
        "promotes_from": "gravelord", "required_level": 60, "promotion_gold": 100000, "promotion_quest": "trial_of_the_deep", "hp_per_level": 8,
        "mp_per_level": 43, "hp_regen_per_10s": 15, "mp_regen_per_10s": 44, "death_loss_bp": 400, "scaling": {"INTELLIGENCE": 145},
        "skill_factors": SKILLS, "look": {"sprite": "crimson_mage", "tint": "#d8d0b4", "strength": 80, "aura": "#7dffb0"},
    },
]  # fmt: skip


def spell(key, name, words, icon, level, mana, seconds, group, effect, target, power, element, description, vocation="necromancer", **more):
    return {
        "key": key, "name": name, "description": description, "words": words, "icon": icon, "vocations": [vocation], "level_required": level,
        "mana_cost": mana, "cooldown_ms": round(seconds * 1000), "group": group, "effect": effect, "target": target, "power": power, "element": element,
    } | more  # fmt: skip


SPELLS = [
    spell("bone_dart", "Bone Dart", "mort", 67, 1, 11, 2, "ATTACK", "DAMAGE", "SINGLE", 21, "PHYSICAL", "A splinter of bone at one enemy.", range_tiles=7),
    spell(
        "raise_skeleton", "Raise Skeleton", "mort surge", 68, 1, 20, 2, "SUPPORT", "RAISE", "SELF", 5, "PHYSICAL",
        "A corpse near you stands up as a skeleton and fights for you for 90 seconds.", range_tiles=7, duration_ms=90_000, raises="BONES",
    ),
    spell("grave_mend", "Grave Mend", "sana mort", 69, 3, 20, 2, "HEALING", "HEAL", "SELF", 30, "NATURE", "Close your wounds with what the dead no longer need."),
    spell("shadow_walk", "Shadow Walk", "veli mort", 70, 6, 30, 10, "SUPPORT", "HASTE", "SELF", 1.3, "ARCANE", "Move 30% faster for 20 seconds.", duration_ms=20_000),
    spell(
        "corpse_explosion", "Corpse Explosion", "mort orbis", 71, 8, 40, 3, "ATTACK", "BURST", "SELF", 42, "NATURE",
        "The corpse with the most enemies around it bursts.", range_tiles=7, size=2,
    ),
    spell(
        "flay", "Flay", "mort vola", 72, 11, 32, 6, "ATTACK", "DAMAGE", "SINGLE", 28, "ARCANE",
        "Tears so much off one enemy that it leaves a corpse, even while it lives.", range_tiles=7, raises="CORPSE",
    ),
    spell(
        "raise_mage", "Raise Skeletal Mage", "mort surge astra", 73, 14, 45, 4, "SUPPORT", "RAISE", "SELF", 6, "ARCANE",
        "A corpse near you stands up as a mage that fights from afar for 90 seconds.", range_tiles=7, duration_ms=90_000, raises="MAGE",
    ),
    spell("soul_harvest", "Soul Harvest", "sana mort gran", 74, 16, 60, 2, "HEALING", "HEAL", "SELF", 75, "NATURE", "Close deep wounds with souls that nobody has asked for."),
    spell("ghost_stride", "Ghost Stride", "veli mort gran", 75, 18, 90, 14, "SUPPORT", "HASTE", "SELF", 1.6, "ARCANE", "Move 60% faster for 22 seconds.", duration_ms=22_000),
    spell(
        "legion", "Legion", "mort maxima", 77, 30, 300, 30, "ATTACK", "DAMAGE", "AROUND", 95, "ARCANE",
        "Your ultimate: a blow to all around you, and every corpse near rises at once, more of them than you can usually hold.", size=4, raises="BONES",
    ),
    spell(
        "revive", "Revive", "mort redi", 76, 20, 90, 6, "SUPPORT", "RAISE", "SELF", 9, "PHYSICAL",
        "The strongest corpse near you comes back as what it was, and fights for you for a minute.", "gravelord", range_tiles=7, duration_ms=60_000, raises="REVIVED",
    ),
    spell(
        "reapers_toll", "Reaper's Toll", "mort unda", 82, 60, 150, 10, "ATTACK", "DAMAGE", "CONE", 95, "ARCANE",
        "One long swing for everybody in front of you.", "lich_lord", size=5,
    ),
]  # fmt: skip


def mastery(attribute, key, name, words, icon, mana, seconds, effect, target, power, element, description, **more):
    whole = spell(key, name, words, icon, 1, mana, seconds, "HEALING" if effect == "HEAL" else "ATTACK", effect, target, power, element, description, **more)
    del whole["vocations"]
    return {"attribute": attribute, "spell": whole}


WHEEL = [
    mastery("INTELLIGENCE", "army_of_the_dead", "Army of the Dead", "mort legio", 78, 600, 40, "DAMAGE", "SPOT", 230, "ARCANE",
            "The ground opens around a tile, and every corpse near you rises.", range_tiles=8, size=4, raises="BONES"),
    mastery("LUCK", "bone_spear", "Bone Spear", "mort hasta", 79, 500, 30, "DAMAGE", "SINGLE", 470, "PHYSICAL", "Somebody's whole spine, thrown very hard.", range_tiles=9),
    mastery("VITALITY", "deaths_bargain", "Death's Bargain", "sana mort aeterna", 80, 500, 45, "HEAL", "SELF", 480, "NATURE", "You are not dying today. Somebody else will."),
    mastery("DEFENSE", "plague_wind", "Plague Wind", "flor mort", 81, 480, 25, "DAMAGE", "CONE", 245, "NATURE", "The breath of a hundred opened graves.", size=6),
]  # fmt: skip


def main():
    world = read("world.json")
    world["vocations"] = merged(world["vocations"], CLASSES)
    write("world.json", world)
    write("spells.json", merged(read("spells.json"), SPELLS))
    wheel = read("wheel.json")
    wheel["classes"]["necromancer"] = WHEEL
    write("wheel.json", wheel)
    print(f"{len(CLASSES)} classes, {len(SPELLS)} spells and {len(WHEEL)} for the wheel")


main()
