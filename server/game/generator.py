"""Invents monsters and bosses. The same seed and choices always give the same result.

A theme decides the sprites, elements and names. A role decides how the strength
its level allows is shared between health, speed and attacks. Everything comes
out in the shape used by content/monsters.json, ready to edit.
"""

import random
import re
from dataclasses import dataclass

from . import rules

MAX_LEVEL = 500


@dataclass(frozen=True)
class Theme:
    label: str
    sprites: dict[str, str]  # sprite: what such a creature is called
    big: tuple[str, ...]  # the ones that suit a boss
    elements: tuple[str, ...]
    resist: dict[str, int]
    adjectives: tuple[str, ...]


THEMES = {
    "beasts": Theme(
        "Beasts", {"boar": "Boar", "bear": "Bear", "brown_bear": "Grizzly", "pig": "Hog", "cat": "Wildcat", "bird": "Raven"},
        ("boar", "bear", "brown_bear"), ("PHYSICAL", "NATURE"), {"PHYSICAL": 10}, ("Wild", "Scarred", "Hungry", "Old", "Feral", "Bristling"),
    ),
    "vermin": Theme(
        "Vermin", {"beetle": "Beetle", "larva": "Larva", "wasp": "Wasp", "centipede": "Centipede"},
        ("wasp", "centipede"), ("NATURE", "PHYSICAL"), {"NATURE": 40, "FIRE": -25}, ("Swollen", "Crawling", "Barbed", "Gnawing", "Hollow"),
    ),
    "undead": Theme(
        "Undead", {"skeleton": "Skeleton", "ghost": "Wraith", "cultist": "Gravecaller", "bone_dragon": "Bonewyrm"},
        ("bone_dragon", "skeleton", "cultist"), ("PHYSICAL", "ICE", "ARCANE"), {"ICE": 30, "HOLY": -50, "FIRE": -15},
        ("Restless", "Forsaken", "Withered", "Pale", "Buried", "Rattling"),
    ),
    "demons": Theme(
        "Demons", {"imp": "Imp", "watcher": "Watcher", "dread_beast": "Dreadmaw", "crimson_mage": "Warlock"},
        ("dread_beast", "watcher"), ("FIRE", "ARCANE"), {"FIRE": 50, "HOLY": -40, "ICE": -20}, ("Cruel", "Howling", "Branded", "Abyssal", "Vile"),
    ),
    "goblinoids": Theme(
        "Goblins and trolls", {"goblin": "Goblin", "troll": "Troll"}, ("troll",), ("PHYSICAL", "FIRE", "NATURE"), {},
        ("Sneaky", "Toothless", "Greedy", "Filthy", "Quarrelsome", "One-eyed"),
    ),
    "reptiles": Theme(
        "Reptiles and dragons", {"lizard": "Lizardman", "serpent": "Serpent", "dragon": "Dragon"}, ("dragon", "serpent"),
        ("NATURE", "FIRE", "ICE"), {"PHYSICAL": 15, "ICE": -20}, ("Scaled", "Sunbaked", "Venomous", "Coiled", "Ancient"),
    ),
    "arcane": Theme(
        "Rogue mages", {"mage": "Stargazer", "violet_mage": "Hexer", "wizard": "Wizard", "sage": "Sage"}, ("violet_mage", "wizard"),
        ("ARCANE", "ICE", "FIRE"), {"ARCANE": 40}, ("Mad", "Exiled", "Hooded", "Forbidden", "Whispering"),
    ),
    "celestials": Theme(
        "Celestials", {"seraph": "Seraph", "valkyrie": "Valkyrie"}, ("seraph", "valkyrie"), ("HOLY", "PHYSICAL"),
        {"HOLY": 60, "ARCANE": -30}, ("Fallen", "Radiant", "Merciless", "Silent", "Gilded"),
    ),
    "wildwood": Theme(
        "Wildwood", {"treant": "Treant", "druid": "Woodwitch", "beetle": "Barkbeetle"}, ("treant",), ("NATURE", "PHYSICAL"),
        {"NATURE": 50, "FIRE": -50}, ("Gnarled", "Mossy", "Thorned", "Rotten", "Moonlit"),
    ),
}  # fmt: skip


@dataclass(frozen=True)
class Role:
    label: str
    hp: float
    damage: float
    step_ms: int
    armor: float
    distance: int = 1


ROLES = {
    "brute": Role("Brute", 1.35, 1.15, 400, 1.1),
    "skirmisher": Role("Skirmisher", 0.8, 1.0, 240, 0.7),
    "guardian": Role("Guardian", 1.25, 0.8, 360, 1.8),
    "shooter": Role("Shooter", 0.75, 0.95, 300, 0.5, 5),
    "caster": Role("Caster", 0.8, 1.05, 320, 0.5, 4),
    "healer": Role("Healer", 0.95, 0.85, 320, 0.7, 4),
}
CASTERS = {"cultist", "crimson_mage", "watcher", "mage", "violet_mage", "wizard", "sage", "druid", "seraph", "ghost"}
ANIMALS = {"boar", "bear", "brown_bear", "pig", "cat", "bird", "beetle", "larva", "wasp", "centipede", "serpent"}

ELEMENTS = {  # tints, adjectives, attack names
    "PHYSICAL": (("#b08d6a", "#8f959c", "#a35a4a", "#c9b38a"), ("Iron", "Stone", "Blood", "Dust"), ("crush", "gore", "slam")),
    "FIRE": (("#ff7a3c", "#e0452c", "#ffb03c"), ("Ember", "Cinder", "Ashen", "Molten"), ("fireburst", "flame", "scorch")),
    "ICE": (("#7fc8ff", "#a9e4f5", "#5b8fe0"), ("Frost", "Rime", "Glacial", "Winter"), ("frostbite", "ice_shard", "chill")),
    "NATURE": (("#86d94f", "#5f9e3a", "#b6cf3e"), ("Moss", "Venom", "Bramble", "Blight"), ("poison", "spores", "thorns")),
    "ARCANE": (("#b07cff", "#d063d8", "#6f6af0"), ("Void", "Hex", "Astral", "Gloom"), ("arcane_bolt", "void_rift", "hex")),
    "HOLY": (("#ffd86a", "#fff0b0", "#f0b8d0"), ("Dawn", "Halo", "Sun", "Oath"), ("smite", "judgement", "radiance")),
}
SYLLABLES = (
    ("Vor", "Mal", "Gor", "Zar", "Ul", "Thra", "Kel", "Mor", "Az", "Xan", "Bel", "Dra", "Skar", "Ny", "Oth"),
    ("a", "o", "u", "i", "ga", "ra", "the", "lo", "ze", ""),
    ("gath", "nak", "mir", "dros", "thul", "rok", "zar", "vex", "goth", "lith", "mordh", "kas"),
)
EPITHETS = {
    "PHYSICAL": ("the Unbroken", "Bonebreaker", "the Butcher", "the Colossus"),
    "FIRE": ("the Ashen", "Cinderheart", "the Pyre", "Flamecaller"),
    "ICE": ("the Frozen", "Winterborn", "the Pale", "Frostmourner"),
    "NATURE": ("the Rotting", "Thornfather", "the Plaguebearer", "Venomheart"),
    "ARCANE": ("the Unseen", "Voidspeaker", "the Hollow", "Star Eater"),
    "HOLY": ("the Fallen", "Oathkeeper", "the Blinding", "Last Light"),
}
SHOUTS = (
    "You will regret this!", "Enough!", "Come to me, my children!", "I will wear your bones!", "The ground will drink you!",
    "Is that all?", "Now you will see my true strength!", "None of you will leave!",
)  # fmt: skip
ROARS = ("ROOOAR!", "GRRRAAAH!", "HISSSSS!", "*It lets out a terrible howl*")


# --------------------------------------------------------------- strength


def health(level: int) -> float:
    return 18 + 14.5 * level + 0.12 * level**2


def hardest_hit(level: int) -> float:
    """The most an ordinary monster of this level does with one weapon blow every two seconds."""
    return 5 + 2.4 * level


def armor(level: int) -> float:
    return 2 * level if level <= 20 else 40 + 0.8 * (level - 20)


def gold(level: int) -> float:
    return 2 + 1.6 * level + 0.05 * level**2


def experience(level: int) -> float:
    return 3 + 3 * level + 0.16 * level**2


def estimate(monster: dict) -> dict:
    """How a lone fighter of the same level fares, using only basic attacks. For judging, not for rules."""
    level = monster["level"]
    points = 5 * (level - 1)
    worn = 8 + 1.2 * level  # armor
    strength, vitality, defense = 15 + points * 0.6, 15 + points * 0.2, 12 + points * 0.2
    skill = 10 + round(2.2 * level**0.65)
    blow = rules.weapon_power(level, 15 + level // 2, skill, strength) * 0.75
    blow = rules.mitigate(blow, monster.get("armor", 0)) * (1 - monster.get("resist", {}).get("PHYSICAL", 0) / 100)
    seconds = monster["hp_max"] / max(0.1, blow / rules.ATTACK_INTERVAL)
    taken, last = 0.0, monster.get("phases", [])
    for ability in monster["abilities"]:
        if ability["kind"] == "HEAL":
            continue
        shield = rules.effective(defense) + (2 * skill + worn if ability["element"] == "PHYSICAL" else -rules.effective(defense) / 2)
        hit = rules.mitigate((ability["power_min"] + ability["power_max"]) / 2, shield)
        dodged = 0.5 if ability["kind"] == "AOE" else 1
        taken += hit * dodged * ability.get("chance_bp", 10_000) / 10_000 / (ability["cooldown_ms"] / 1000)
    taken *= last[-1]["power"] / 100 if last else 1
    hp = rules.max_hp(15, level, round(vitality))
    return {"kill_seconds": round(seconds), "damage_per_second": round(taken, 1), "survive_seconds": round(hp / max(0.1, taken))}


# -------------------------------------------------------------- generator


def nice(value: float) -> int:
    """Two or three digits that matter, like a person would type."""
    value = max(1, value)
    step = 10 ** max(0, len(str(int(value))) - 2)
    return max(1, round(value / step) * step)


def generate(seed: int, level: int, boss: bool = False, theme: str | None = None, role: str | None = None, helpers=(), goods=()) -> dict:
    """`helpers` are (key, level) of ordinary monsters a boss may call, `goods` (key, value, kind, level) of items it may leave."""
    rng = random.Random(f"{seed}/{level}/{boss}/{theme}/{role}")
    theme_key = theme or rng.choice(list(THEMES))
    kind = THEMES[theme_key]
    sprite = rng.choice(kind.big if boss else list(kind.sprites))
    if role is None:
        fitting = ("caster", "caster", "healer", "shooter") if sprite in CASTERS else ("brute", "skirmisher", "guardian")
        if boss:
            fitting = ("caster",) if sprite in CASTERS else ("brute", "guardian")
        elif sprite in ("goblin", "skeleton", "lizard", "bird"):
            fitting += ("shooter",)
        role = rng.choice(fitting)
    shape = ROLES[role]
    element = rng.choice(kind.elements)
    if role in ("caster", "healer") and element == "PHYSICAL":
        element = next(e for e in kind.elements if e != "PHYSICAL") if len(kind.elements) > 1 else "ARCANE"
    tints, adjectives, attacks = ELEMENTS[element]

    noun = kind.sprites[sprite]
    if boss:
        parts = [rng.choice(options) for options in SYLLABLES]
        name = f"{''.join(parts)} {rng.choice(EPITHETS[element])}"
    else:
        name = f"{rng.choice(adjectives if rng.random() < 0.6 else kind.adjectives)} {noun}"

    look = {"sprite": sprite}
    if rng.random() < (0.9 if boss else 0.75):
        look |= {"tint": rng.choice(tints), "strength": rng.randrange(40, 85, 5)}
    if boss:
        look |= {"aura": rng.choice(tints), "scale": rng.randrange(130, 185, 5)}
    elif role in ("brute", "guardian"):
        look["scale"] = rng.randrange(100, 130, 5)
    if look.get("scale") == 100:
        del look["scale"]

    resist = {e: v + rng.choice((-5, 0, 0, 5)) for e, v in kind.resist.items()}
    if element != "PHYSICAL":
        resist[element] = min(90, resist.get(element, 0) + 25)
    wobble = lambda: rng.uniform(0.9, 1.1)  # noqa: E731
    more = random.Random(f"tricks/{seed}/{level}")  # its own, so that known seeds keep their look, name and numbers
    phases = _phases(rng, more, level, sprite, helpers) if boss else []
    result = {
        "key": slug(name),
        "name": name,
        "look": look,
        "level": level,
        "hp_max": nice(health(level) * shape.hp * (9 if boss else 1) * wobble()),
        "xp_reward": nice(experience(level) * (shape.hp * shape.damage) ** 0.5 * (14 if boss else 1) * wobble()),
        "step_ms": round(shape.step_ms * wobble() * (0.95 if boss else 1) / 10) * 10,
        "armor": round(armor(level) * shape.armor * wobble()),
        "resist": resist,
        "aggro_range": 9 if boss else 8 if shape.distance > 1 else rng.randint(5, 7),
        "leash_range": 24 if boss else 18,
        "preferred_range": 1 if boss else shape.distance,
        "flee_hp_bp": 1500 if not boss and role in ("skirmisher", "shooter") and rng.random() < 0.5 else 0,
        "retarget_ms": 4000,
        "retarget_rule": "HIGHEST_THREAT" if boss else rng.choice(("HIGHEST_THREAT", "NEAREST", "RANDOM", "LOWEST_HP")),
        "is_boss": boss,
        "phases": phases,
        "abilities": _abilities(rng, level, shape, role, element, attacks, boss, len(phases)),
    }
    if boss:
        result["enrage_seconds"] = more.choice((480, 600, 720, 900))
        _tricks(more, result["abilities"])
    result |= _loot(random.Random(f"loot/{seed}/{level}/{boss}"), level, boss, goods)
    return result


def _tricks(rng, abilities: list[dict]) -> None:
    """Some of a boss's area attacks take a shape that only bosses have, and some leave the ground burning."""
    for ability in abilities:
        if ability["kind"] != "AOE":
            continue
        shape, trick = ability["shape"], rng.random()
        if shape == "CIRCLE" and trick < 0.5:
            ability["shape"] = "EACH"
        elif shape == "NOVA" and trick < 0.6:
            ability["shape"] = "CROSS" if trick < 0.3 else "RING"
            ability["radius"] = ability["range_tiles"] = ability["radius"] + 3
            ability["telegraph_ms"] += 400
        if rng.random() < 0.35:
            ability["linger_ms"] = rng.randrange(2000, 5001, 500)


def _loot(rng, level: int, boss: bool, goods) -> dict:
    """Gold, and a few items whose average worth is about as much again."""
    purse = gold(level) * (30 if boss else 1)
    loot = []
    for kinds, count in ((("GOODS",), 2), (("POTION", "RUNE"), 1), (("EQUIPMENT",), 4 if boss else 2)):
        # Nothing far above or below what such a monster is worth.
        fitting = [(key, value) for key, value, kind, needed in goods if kind in kinds and 0 < value <= purse * 25 and level * 0.4 - 4 <= needed <= level + 4]
        for key, value in rng.sample(fitting, min(count, len(fitting))):
            chance = min(0.8, purse * rng.uniform(0.15, 0.3) / value)
            row = {"item": key, "chance_ppm": max(100, nice(chance * 1_000_000)), "quantity_min": 1, "quantity_max": 1}
            loot.append(row | ({"rank": 1} if boss and chance < 0.1 else {}))  # the best things are for those who did the most
    return {"gold_min": nice(purse * 0.5), "gold_max": nice(purse * 1.5), "loot": loot}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:50]


def _phases(rng, more, level, sprite, helpers) -> list[dict]:
    count = 1 if level < 10 else 2 if level < 40 else 3
    marks = {1: (50,), 2: (65, 30), 3: (75, 50, 25)}[count]
    near = [key for key, its_level in helpers if level * 0.25 <= its_level <= level * 0.9]
    summons_at = rng.randrange(count) if near else -1
    voices = rng.sample(ROARS if sprite in ANIMALS or sprite in ("dragon", "bone_dragon", "treant", "dread_beast") else SHOUTS, count)
    return [
        {
            "below": mark,
            "power": 100 + rng.randrange(10, 20, 5) * (i + 1),
            "speed": 100 + rng.randrange(5, 15, 5) * (i + 1),
            "say": voices[i],
            "summon": rng.choice(near) if i == summons_at else "",
            "amount": rng.randint(2, 4) if i == summons_at else 0,
            "guard": i == summons_at and more.random() < 0.5,
        }
        for i, mark in enumerate(marks)
    ]


def _abilities(rng, level, shape, role, element, attacks, boss, phases) -> list[dict]:
    # Average damage per second this level allows, then split between attacks.
    budget = 0.35 * hardest_hit(level) * shape.damage * (1.5 if boss else 1)
    result = []
    names = iter(rng.sample(attacks, len(attacks)))

    def attack(key, kind, its_element, share, cooldown, chance=10_000, hit_rate=1.0, **extra):
        average = budget * share * cooldown / 1000 / (chance / 10_000) / hit_rate
        if kind == "AOE":  # never enough to kill a healthy fragile character in one go
            average = min(average, hardest_hit(level) * (2 if boss else 1.3))
        spread = rng.uniform(0.25, 0.5)
        low, high = max(1, round(average * (1 - spread))), max(2, round(average * (1 + spread)))
        result.append(
            {"key": key, "kind": kind, "element": its_element, "power_min": low, "power_max": high, "cooldown_ms": cooldown}
            | ({"chance_bp": chance} if chance < 10_000 else {}) | extra
        )  # fmt: skip

    def area(share, **extra):
        form = rng.choice(("CIRCLE", "NOVA", "CONE", "LINE") if boss else ("CIRCLE", "CIRCLE", "CONE"))
        size = {"CIRCLE": (1, 2), "NOVA": (2, 3), "CONE": (3, 4), "LINE": (6, 8)}[form][rng.random() < (0.6 if boss else 0.2)]
        reach = {"CIRCLE": 7, "NOVA": size, "CONE": size, "LINE": min(7, size)}[form]
        # Marked ground can be stepped out of, so it may hit harder.
        attack(
            next(names), "AOE", element, share, rng.randrange(7000, 11000, 500), 8000, 0.5, shape=form, radius=size,
            range_tiles=reach, telegraph_ms=rng.randrange(1200, 1900, 100), **extra,
        )  # fmt: skip

    if boss:
        area(0.3)
        if phases:
            area(0.35, from_phase=1)
        attack(next(names), "RANGED", element, 0.2, rng.randrange(4000, 6500, 500), range_tiles=7)
        attack("strike", "MELEE", "PHYSICAL", 0.6, 2000)
        if phases >= 2 and role == "caster":
            result.insert(0, _heal(rng, level, 5, phases))
    elif role == "caster":
        area(0.4)
        attack(next(names), "RANGED", element, 0.6, rng.randrange(2000, 2800, 200), range_tiles=6)
    elif role == "healer":
        result.append(_heal(rng, level, 1, 0))
        attack(next(names), "RANGED", element, 1.0, 2400, range_tiles=6)
    elif role == "shooter":
        attack("shot", "RANGED", element, 1.0, rng.randrange(1800, 2600, 200), range_tiles=6)
    else:
        extra = rng.random() < min(0.8, 0.2 + level / 40)
        if extra and rng.random() < 0.5:
            area(0.35)
        elif extra:
            attack(next(names), "RANGED", element, 0.35, 6000, 7000, range_tiles=4)
        fast = 1600 if role == "skirmisher" else 2000
        attack("bite" if role == "skirmisher" else "strike", "MELEE", "PHYSICAL", 0.65 if extra else 1.0, fast)
    return result


def _heal(rng, level, times, phase) -> dict:
    amount = health(level) * 0.14 * times
    return {
        "key": "mend", "kind": "HEAL", "element": "NATURE", "power_min": nice(amount * 0.8), "power_max": nice(amount * 1.2),
        "cooldown_ms": rng.randrange(9000, 13000, 1000), "from_phase": phase,
    }  # fmt: skip
