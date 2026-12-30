"""Checks the achievements and the VIP levels. A part of sync.py."""

import re

from game.achievements import MEASURES, MOST_POINTS, OF_ACCOUNTS

FILES = ("achievements.json", "vip.json")
FIELDS = {"key", "name", "description", "account", "points", "measure", "amount", "level"}
LEVELS = 16  # VIP 0 to 15
PERKS = {"xp": 500, "skill": 500, "loot": 500, "death": 100}  # percent, and the most of each


def check_achievements(sync, data) -> list[dict]:
    if not isinstance(data, list):
        raise sync.ContentError("The achievements must be a list.")
    taken: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict) or set(entry) != FIELDS:
            raise sync.ContentError(f"An achievement needs exactly these: {', '.join(sorted(FIELDS))}.")
        name = sync._text(entry["name"], 40, "An achievement's name")
        sync._text(entry["description"], 200, f"{name}: the description")
        if not isinstance(entry["key"], str) or not re.fullmatch(r"[a-z0-9_]{1,40}", entry["key"]) or entry["key"] in taken:
            raise sync.ContentError(f"{name}: the key must be a short word that no other achievement has.")
        taken.add(entry["key"])
        if type(entry["account"]) is not bool:
            raise sync.ContentError(f"{name}: say whether it is for the account.")
        if entry["measure"] not in MEASURES and not (entry["account"] and entry["measure"] in OF_ACCOUNTS):
            raise sync.ContentError(f"{name}: nobody counts {entry['measure']} for {'an account' if entry['account'] else 'a character'}.")
        sync._whole(entry["amount"], 1, 10**15, f"{name}: the amount")
        sync._whole(entry["points"], 0, 10_000, f"{name}: the points")
        sync._whole(entry["level"], 0, 1_000_000, f"{name}: the level")
    return data


def check_vip(sync, data) -> list[dict]:
    if not isinstance(data, list) or len(data) != LEVELS:
        raise sync.ContentError(f"There must be {LEVELS} VIP levels, from 0 to {LEVELS - 1}.")
    before = None
    for n, entry in enumerate(data):
        if not isinstance(entry, dict) or set(entry) != {"points", *PERKS}:
            raise sync.ContentError(f"VIP {n} needs exactly these: points, {', '.join(PERKS)}.")
        sync._whole(entry["points"], 0, MOST_POINTS, f"VIP {n}: the points")
        for perk, most in PERKS.items():
            sync._whole(entry[perk], 0, most, f"VIP {n}: {perk}")
        if n == 0 and any(entry.values()):
            raise sync.ContentError("VIP 0 is where everybody starts: it needs no points and gives nothing.")
        if before and (entry["points"] <= before["points"] or any(entry[perk] < before[perk] for perk in PERKS)):
            raise sync.ContentError(f"VIP {n} must need more points than the one before, and give no less.")
        before = entry
    return data
