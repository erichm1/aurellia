"""Makes monsters and bosses by hand: their attacks, their looks and what they leave."""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from game.generator import armor, experience, gold, hardest_hit, health, nice  # noqa: E402

# ------------------------------------------------------------- attacks


def hit(key, element, low, high, cooldown=2000):
    return {"key": key, "kind": "MELEE", "element": element, "low": low, "high": high, "cooldown_ms": cooldown}


def shot(key, element, low, high, cooldown=2400, reach=6):
    return {"key": key, "kind": "RANGED", "element": element, "low": low, "high": high, "cooldown_ms": cooldown, "range_tiles": reach}


def area(key, element, shape, size, low, high, cooldown, warn=1500, reach=None, phase=0, linger=0):
    """Shapes: CIRCLE at the target, EACH at everybody, and CONE, LINE, NOVA, RING and CROSS from itself."""
    reach = reach or (8 if shape in ("CIRCLE", "EACH", "LINE") else size)
    found = {
        "key": key, "kind": "AOE", "element": element, "low": low, "high": high, "cooldown_ms": cooldown, "shape": shape,
        "range_tiles": reach, "radius": size, "telegraph_ms": warn,
    }  # fmt: skip
    return found | ({"from_phase": phase} if phase else {}) | ({"linger_ms": linger} if linger else {})


def mend(low, high, cooldown=14000, phase=0):
    return {"key": "mend", "kind": "HEAL", "element": "NATURE", "heals": (low, high), "cooldown_ms": cooldown} | ({"from_phase": phase} if phase else {})


def phase(below, power, speed, say, summon="", amount=0, guard=False):
    return {"below": below, "power": power, "speed": speed, "say": say, "summon": summon, "amount": amount, "guard": guard}


def attacks(level, given):
    made = []
    for entry in given:
        entry = dict(entry)
        if "heals" in entry:
            low, high = (nice(health(level) * part) for part in entry.pop("heals"))
        else:
            low, high = (max(1, round(hardest_hit(level) * entry.pop(end))) for end in ("low", "high"))
        made.append({**{k: entry.pop(k) for k in ("key", "kind", "element")}, "power_min": low, "power_max": high, **entry})
    return made


# ------------------------------------------------------------- creatures


def look(sprite, tint="", strength=60, scale=100, aura=""):
    found = {"sprite": sprite}
    if tint:
        found |= {"tint": tint, "strength": strength}
    if scale != 100:
        found["scale"] = scale
    if aura:
        found["aura"] = aura
    return found


def drop(item, percent, least=1, most=1, rank=0):
    return {"item": item, "chance_ppm": round(percent * 10_000), "quantity_min": least, "quantity_max": most} | ({"rank": rank} if rank else {})


def creature(key, name, level, its_look, abilities, resist, *, tough=1.0, armored=1.0, step=320, distance=1, helper=False, worth=1.0):
    goods = [
        drop("star_shard", 6), drop("large_health_potion", 5, 1, 2), drop("mana_potion", 6, 1, 3), drop("vivid_essence", 2),
        drop("flawless_ruby", 0.4), drop("flawless_sapphire", 0.4), drop("flawless_emerald", 0.4), drop("flawless_bloodstone", 0.4), drop("flawless_moonstone", 0.4), drop("star_core", 0.25), drop("dragon_heart", 0.05),
    ]  # fmt: skip
    return {
        "key": key, "name": name, "look": its_look, "level": level, "hp_max": nice(health(level) * tough),
        "xp_reward": 0 if helper else nice(experience(level) * max(1.0, tough) * worth), "step_ms": step, "armor": round(armor(level) * armored), "resist": resist,
        "aggro_range": 8 if distance > 1 else 7, "leash_range": 20, "preferred_range": distance, "retarget_rule": "NEAREST" if distance > 1 else "HIGHEST_THREAT",
        "abilities": attacks(level, abilities), "gold_min": 0 if helper else nice(gold(level) * 0.5), "gold_max": 0 if helper else nice(gold(level) * 1.5),
        "loot": [] if helper else goods,
    }  # fmt: skip


def boss(key, name, level, its_look, abilities, phases, resist, gear, *, last=False, enrage=900, step=360):
    """The last one of an ordeal is for a whole group, the others for a good part of one."""
    loot = [
        drop("star_shard", 100, *((40, 80) if last else (12, 25))), drop("vivid_essence", 100, *((8, 16) if last else (3, 6))),
        drop("large_health_potion", 100, 4, 10), drop("star_core", 80 if last else 30), drop("kings_locket", 60 if last else 15), drop("dragon_heart", 70 if last else 15),
        drop("radiant_ruby", 20 if last else 4), drop("radiant_sapphire", 20 if last else 4), drop("radiant_bloodstone", 20 if last else 4), drop("radiant_moonstone", 20 if last else 4), drop("radiant_diamond", 6 if last else 1, rank=1),
        drop("awakening_relic", 10 if last else 1.5, rank=1),
    ]  # fmt: skip
    loot += [drop(item, 13 if last else 2.5) for item in gear]
    return {
        "key": key, "name": name, "look": its_look, "level": level, "hp_max": nice(health(level) * (32 if last else 14)),
        "xp_reward": nice(experience(level) * (50 if last else 24)), "step_ms": step, "armor": round(armor(level) * 1.05), "resist": resist,
        "aggro_range": 9, "leash_range": 26, "is_boss": True, "phases": phases, "abilities": attacks(level, abilities),
        "gold_min": nice(gold(level) * (35 if last else 14)), "gold_max": nice(gold(level) * (70 if last else 28)), "loot": loot, "enrage_seconds": enrage,
    }  # fmt: skip


# --------------------------------------------------------------- spoils

DEEP = 116  # from this level on, ordinary monsters may leave equipment of the ordeals too
DEEP_CHANCE = 0.004

# Equipment of the ordeals that the strongest bosses may leave as well: from which level, and the chance in millionths.
RARE_GEAR = ((45, "ascendant", 15_000), (60, "riven", 12_000), (75, "bloodroot", 10_000))
PARTS = ("blade", "axe", "bow", "staff", "fists", "plate", "helm")


def spoils(level: int, boss: bool, rng: random.Random) -> list[dict]:
    """What the generator cannot know: materials worth about what such a monster should leave, whatever its level."""
    purse = gold(level) * (30 if boss else 1)
    row = lambda item, chance, most=1: {"item": item, "chance_ppm": max(100, min(1_000_000, round(chance * 1_000_000))), "quantity_min": 1, "quantity_max": most}  # noqa: E731
    potion = "small_health_potion" if level < 12 else "health_potion" if level < 26 else "large_health_potion"
    grade = "chipped" if level < 20 else "flawless" if level < 60 else "radiant"
    price = {"chipped": 45, "flawless": 500, "radiant": 1500}[grade]
    gems = rng.sample(("ruby", "sapphire", "emerald", "amber"), 3 if boss else 1)
    found = [row(potion, 1 if boss else 0.06, 6 if boss else 1), row("star_shard", 1 if boss else 0.05, 4 + level // 4 if boss else 1)]
    found += [row(f"{grade}_{gem}", min(0.8, purse * 0.1 / price)) for gem in gems]
    # Those with leech come on top: both from bosses, one kind from all others.
    leeches = ("bloodstone", "moonstone") if boss else (("bloodstone", "moonstone")[level % 2],)
    found += [row(f"{grade}_{gem}", min(0.4, purse * 0.06 / price)) for gem in leeches]
    if level >= 20:
        found += [row("vivid_essence", 1 if boss else 0.015, 1 + level // 20 if boss else 1), row("star_core", min(0.6, purse * 0.08 / 900))]
    if boss and level >= 25:
        found += [row("dragon_heart", min(0.3, purse * 0.04 / 1500)), row("kings_locket", min(0.3, purse * 0.04 / 1500))]
    if level >= DEEP and not boss:
        found += [row(f"{prefix}_{rng.choice(PARTS)}", DEEP_CHANCE) for _, prefix, _ in RARE_GEAR[-2:]]
    if boss:
        possible = [(prefix, chance) for least, prefix, chance in RARE_GEAR if level >= least]
        found += [row(f"{prefix}_{rng.choice(PARTS)}", chance / 1_000_000) | {"rank": 1} for prefix, chance in possible]
    return found
