"""The wheel of destiny: four slices for every class, filled with points of their own.

Every level gives some of these points, until there are enough for the whole
wheel. They have nothing to do with attribute points or the passive tree. A slice
is named after an attribute; every quarter of it gives a quarter of a bonus, and a
full one teaches one of the four ultimate spells of the class. Players choose which
slice to fill first, and can start over at any time.
"""

from .content import SliceDef, WheelDef

QUARTERS = 4
# What a slice can add, in percent, and the most of it.
EFFECTS = {
    "POWER": 50, "HEALTH": 50, "MANA": 50, "GUARD": 40, "HEALING": 50, "CRIT": 25, "DODGE": 25, "CLARITY": 40, "DEADLY": 25,
    "LIFE_LEECH": 20, "MANA_LEECH": 20, "SPEED": 30,
}  # fmt: skip


def slices(wheel: WheelDef, line: frozenset[str]) -> tuple[SliceDef, ...]:
    """The wheel of a class, which it shares with the higher classes it leads to."""
    return next((slices for key, slices in wheel.classes.items() if key in line), ())


def filled(wheel: WheelDef, line: frozenset[str], spent: dict[str, int]) -> dict[str, int]:
    """The points in each slice. What is left over after the wheel or the class has changed is free again."""
    return {part.attribute: min(wheel.full, spent.get(part.attribute, 0)) for part in slices(wheel, line)}


def points(wheel: WheelDef, player) -> int:
    """All they ever got, spent or not. There are never more than the wheel has room for."""
    return min(wheel.full * len(slices(wheel, player.vocation.line)), (player.peak_level - 1) * wheel.per_level)


def left(wheel: WheelDef, player) -> int:
    return max(0, points(wheel, player) - sum(filled(wheel, player.vocation.line, player.destiny).values()))


def quarters(wheel: WheelDef, points: int) -> int:
    return min(QUARTERS, points * QUARTERS // wheel.full)


def bonuses(wheel: WheelDef, line: frozenset[str], spent: dict[str, int]) -> dict[str, float]:
    """Percent, by effect."""
    found: dict[str, float] = {}
    for attribute, points in filled(wheel, line, spent).items():
        if (done := quarters(wheel, points)) and (bonus := wheel.bonuses.get(attribute)):
            effect, percent = bonus
            found[effect] = found.get(effect, 0) + percent * done / QUARTERS
    return found


def missing(wheel: WheelDef, attribute: str, spent: dict[str, int]) -> str | None:
    """Why an ultimate spell cannot be cast yet, or None."""
    if (points := spent.get(attribute, 0)) >= wheel.full:
        return None
    return f"Fill {attribute.title()} on the wheel of destiny first: {points:,} of {wheel.full:,} points."
