"""Every number that shapes progression and combat. Pure functions, no state."""

ATTRIBUTES = ("STRENGTH", "DEXTERITY", "INTELLIGENCE", "VITALITY", "DEFENSE", "LUCK")
ATTRIBUTE_CAP = 3000  # of points in all attributes together, and of what a single one counts for with everything that adds to it
POINTS_PER_LEVEL = 5

SKILLS = ("MELEE", "SWORD", "AXE", "CLUB", "DISTANCE", "SHIELDING", "MAGIC")
SKILL_START = {skill: 0 if skill == "MAGIC" else 10 for skill in SKILLS}
# Tries (or mana, for MAGIC) needed for the first advance. Each further one
# costs `factor` times more; the factor depends on the class.
SKILL_BASE = {"MELEE": 50, "SWORD": 50, "AXE": 50, "CLUB": 50, "DISTANCE": 30, "SHIELDING": 100, "MAGIC": 1600}
# Progress is stored in hundredths of a try, so a 0.5x rate still counts.
PROGRESS_UNIT = 100
MAX_PROGRESS = 2**62  # must fit a 64-bit column

BASE_HP, BASE_MP = 100, 50
ATTACK_INTERVAL = 2.0
NO_DEATH_LOSS_BELOW = 8
CRIT_MULTIPLIER = 1.5
BASE_STEP_MS = 200

def total_attribute(base: int, bonus: int = 0, cap_override: bool = False) -> int:
    """Points plus gear and buffs, held to the cap. Only an audited staff override may exceed it.

    Higher classes get more out of each point (`scale` below), never more points.
    """
    return base + bonus if cap_override else min(base + bonus, ATTRIBUTE_CAP)


def room(attributes: dict[str, int], overrides=frozenset()) -> int:
    """How many more points all attributes together can take. What staff allowed past the cap does not count."""
    return max(0, ATTRIBUTE_CAP - sum(value for key, value in attributes.items() if key not in overrides))


def effective(value: int) -> float:
    """Diminishing returns: the first 1000 points count in full, the next 1000 half, the rest a quarter."""
    return min(value, 1000) + 0.5 * min(max(value - 1000, 0), 1000) + 0.25 * max(value - 2000, 0)


def xp_for_level(level: int) -> int:
    """Total experience at which a level begins."""
    return 50 * (level**3 - 6 * level**2 + 17 * level - 12) // 3


def level_for_xp(xp: int) -> int:
    low, high = 1, 2
    while xp_for_level(high) <= xp:
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if xp_for_level(middle) <= xp else (low, middle)
    return low


def pet_xp(level: int) -> int:
    """Experience a pet needs to go from this level to the next."""
    return 150 * level * level


def progress_needed(skill: str, level: int, factor: float) -> int:
    """Progress units to go from this skill level to the next."""
    try:
        return min(MAX_PROGRESS, round(SKILL_BASE[skill] * PROGRESS_UNIT * factor ** (level - SKILL_START[skill])))
    except OverflowError:
        return MAX_PROGRESS


def max_hp(hp_per_level: int, level: int, vitality: int, scale: float = 1.0) -> int:
    return round(BASE_HP + hp_per_level * level + 2 * effective(vitality) * scale)


def max_mp(mp_per_level: int, level: int, intelligence: int, scale: float = 1.0) -> int:
    return round(BASE_MP + mp_per_level * level + 2 * effective(intelligence) * scale)


def crit_chance(luck: int) -> float:
    return min(0.6, 0.02 + effective(luck) * 0.0003)


def weapon_power(level: int, attack: int, skill: int, attribute: int, scale: float = 1.0) -> float:
    """The hardest a basic attack can hit before armor."""
    return (level / 5 + attack * (0.6 + 0.04 * skill)) * (1 + effective(attribute) * scale / 100)


def spell_power(base: float, level: int, magic: int, intelligence: int, scale: float = 1.0) -> float:
    return base * (1 + level * 0.03 + magic * 0.08) * (1 + effective(intelligence) * scale / 100)


def mitigate(damage: float, armor: float) -> float:
    return damage * 100 / (100 + max(0, armor))


def xp_lost_on_death(xp: int, level: int, loss_bp: int) -> int:
    return xp * loss_bp // 10_000 if level >= NO_DEATH_LOSS_BELOW else 0


def xp_for_kill(level: int, victim_level: int, victim_xp: int) -> float:
    """For killing a player on a hardcore world, as in Tibia: a twentieth of all their experience, less the closer you are
    above them. From 11% above their level it is nothing."""
    return max(0.0, 1 - 0.9 * level / max(1, victim_level)) * 0.05 * victim_xp


CROWDED_FROM = 20  # the level of monsters from which on there can be more of them than on the map


def crowd(amount: int, density: int, level: int, boss: bool, map_kind: str) -> int:
    """How many monsters there are to be, at a density in percent. Staff decide how full the floors of caves are, but not those for beginners."""
    if boss or level < CROWDED_FROM or map_kind != "CAVE":
        return amount
    return max(1, round(amount * density / 100))
