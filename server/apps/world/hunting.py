"""Checks the rules of the bestiary and of echo raids. A part of sync.py."""

from game import bestiary

FILES = ("bestiary.json", "echoes.json")


def _known(sync, given, fields: set[str], where: str) -> dict:
    if not isinstance(given, dict) or set(given) != fields:
        odd = set(given) ^ fields if isinstance(given, dict) else {"everything"}
        raise sync.ContentError(f"{where}: check the field {sorted(odd)[0]}.")
    return given


def _rows(sync, value, low: int, high: int, what: str) -> list:
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise sync.ContentError(f"{what}: there must be {low} to {high} of them.")
    return value


def _ladder(sync, rows, what: str) -> list[dict]:
    """How many kills it takes, for creatures from some level on."""
    found = []
    for row in _rows(sync, rows, 1, 10, what):
        _known(sync, row, {"name", "from_level", "kills", "points"}, what)
        name = sync._text(row["name"], 30, f"{what}: the name of a group")
        kills, points = (_rows(sync, row[key], bestiary.STEPS, bestiary.STEPS, f"{name}: {key}") for key in ("kills", "points"))
        kills = [sync._whole(n, 1, 10**6, f"{name}: kills") for n in kills]
        if kills != sorted(set(kills)):
            raise sync.ContentError(f"{name}: every step needs more kills than the one before.")
        level = sync._whole(row["from_level"], 1, 1000, f"{name}: level")
        found.append({"name": name, "from_level": level, "kills": kills, "points": [sync._whole(n, 0, 1000, f"{name}: points") for n in points]})
    levels = [row["from_level"] for row in found]
    if levels != sorted(set(levels)) or levels[0] != 1:
        raise sync.ContentError(f"{what}: the first group begins at level 1, and each one higher than the one before.")
    return found


def book(sync, data) -> dict:
    whole = sync._whole
    _known(sync, data, {"creatures", "bosses", "marks", "move_gold", "loot", "loot_per", "loot_most", "second"}, "The bestiary")
    marks = []
    for row in _rows(sync, data["marks"], 0, 30, "Marks"):
        _known(sync, row, {"key", "name", "effect", "percent", "price"}, "A mark")
        name = sync._text(row["name"], 30, "The name of a mark")
        if row["effect"] not in bestiary.EFFECTS:
            raise sync.ContentError(f"{name}: choose what it does.")
        marks.append(
            {
                "key": sync._text(row["key"], 50, f"{name}: key"), "name": name, "effect": row["effect"],
                "percent": whole(row["percent"], 1, 75, f"{name}: percent"), "price": whole(row["price"], 1, 10**5, f"{name}: price"),
            }
        )  # fmt: skip
    if len({mark["key"] for mark in marks}) != len(marks):
        raise sync.ContentError("Two marks have the same key.")
    least = whole(data["loot"], 0, 500, "More loot from a favorite")
    return {
        "creatures": _ladder(sync, data["creatures"], "Creatures"), "bosses": _ladder(sync, data["bosses"], "Bosses"), "marks": marks,
        "move_gold": whole(data["move_gold"], 0, 10**6, "Gold to change a mark"), "loot": least,
        "loot_per": whole(data["loot_per"], 1, 10**5, "Points for one percent more"), "loot_most": whole(data["loot_most"], least, 1000, "The most a favorite leaves"),
        "second": whole(data["second"], 0, 10**6, "Points for a second favorite"),
    }  # fmt: skip


def echoes(sync, data, strains: set[str]) -> dict:
    whole = sync._whole
    simple = {
        "chance_bp": (0, 10_000), "from_level": (1, 1000), "seconds": (10, 3600), "minutes": (1, 120), "radius": (2, 10), "counts": (1, 20), "reward": (0, 1000),
    }  # fmt: skip
    _known(sync, data, {*simple, "groups", "warden"}, "Echo raids")
    found = {key: whole(data[key], *limits, f"Echo raids: {key}") for key, limits in simple.items()}
    found["groups"] = []
    for row in _rows(sync, data["groups"], 1, 8, "Groups of echo raids"):
        _known(sync, row, {"name", "weight", "strain", "waves"}, "A group of an echo raid")
        name = sync._text(row["name"], 30, "The name of a group")
        if row["strain"] and row["strain"] not in strains:
            raise sync.ContentError(f"{name}: that kind of stronger monsters does not exist.")
        waves = []
        for wave in _rows(sync, row["waves"], 1, 10, f"{name}, waves"):
            _known(sync, wave, {"after", "amount"}, f"{name}, waves")
            waves.append({"after": whole(wave["after"], 0, found["minutes"] * 60 - 1, f"{name}: when a wave comes"), "amount": whole(wave["amount"], 1, 12, f"{name}: how many come")})
        weight = whole(row["weight"], 1, 10**6, f"{name}: how likely")
        found["groups"].append({"name": name, "weight": weight, "strain": row["strain"], "waves": sorted(waves, key=lambda wave: wave["after"])})
    limits = {
        "chance": (0, 100), "chance_known": (0, 100), "damage": (100, 10_000), "health": (100, 10_000), "xp": (100, 10_000), "gold": (100, 10_000),
        "loot": (100, 10_000), "rolls": (1, 20), "scale": (100, 200), "item_levels": (0, 100), "stronger": (0, 1000), "reach": (1, 14), "points": (0, 1000),
    }  # fmt: skip
    warden = _known(sync, data["warden"], {"name", "aura", *limits}, "The warden")
    found["warden"] = {
        "name": sync._text(warden["name"], 20, "The name of the warden"), "aura": sync._look({"sprite": "larva", "aura": warden["aura"]}, "The warden")["aura"],
        **{key: whole(warden[key], *between, f"The warden: {key}") for key, between in limits.items()},
    }  # fmt: skip
    return found


def publish(sync, strains: set[str]) -> None:
    sync._rules("bestiary", book(sync, sync.read("bestiary.json")))
    sync._rules("echoes", echoes(sync, sync.read("echoes.json"), strains))
