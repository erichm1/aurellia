"""Checks the ordeals, long quests against many bosses. A part of sync.py."""

from game.ordeals import EFFECTS

FILES = ("ordeals.json",)
FIELDS = {"key", "name", "text", "opened", "level", "days", "keeps", "loot", "maps", "throne", "bosses", "final", "stalker", "taints"}


def check(sync, data, monsters: dict[str, bool], maps: dict[str, tuple]) -> list[dict]:
    """`monsters` says of each whether it is a boss."""
    if not isinstance(data, list) or len(data) > 20:
        raise sync.ContentError("There can be at most 20 ordeals.")
    found, taken = [], set()
    for row in data:
        name = sync._text(row["name"], 60, "The name of an ordeal")
        if set(row) != FIELDS:
            raise sync.ContentError(f"{name}: check the field {sorted(set(row) ^ FIELDS)[0]}.")
        bosses = row["bosses"]
        if not isinstance(bosses, list) or not 1 <= len(bosses) <= 12 or len(set(bosses)) != len(bosses) or row["final"] in bosses:
            raise sync.ContentError(f"{name} needs 1 to 12 different bosses, and another one for the end.")
        for key in (*bosses, row["final"]):
            if not monsters.get(key):
                raise sync.ContentError(f"{name} names a boss that does not exist: {key}")
        if row["stalker"] and monsters.get(row["stalker"], True):
            raise sync.ContentError(f"{name}: what hunts the tainted has to be an ordinary monster.")
        for key in (*row["maps"], row["throne"]):
            if key not in maps:
                raise sync.ContentError(f"{name} names a map that does not exist: {key}")
        if row["throne"] not in row["maps"] or taken & set(row["maps"]) or not maps[row["throne"]][0].dungeon:
            raise sync.ContentError(f"{name}: its maps belong to no other ordeal, and the last boss waits in one of them that is a dungeon.")
        taken |= set(row["maps"])
        if type(row["keeps"]) is not bool:
            raise sync.ContentError(f"{name}: keeps must be true or false.")
        taints = []
        if not isinstance(row["taints"], list) or len(row["taints"]) > len(bosses):
            raise sync.ContentError(f"{name} can have at most one taint for each boss before the last.")
        for taint in row["taints"]:
            title = sync._text(taint["name"], 40, f"{name}: the name of a taint")
            if set(taint) != {"name", "text", "effect", "percent"} or taint["effect"] not in EFFECTS:
                raise sync.ContentError(f"{title}: choose what it does.")
            if taint["effect"] == "AMBUSH" and not row["stalker"]:
                raise sync.ContentError(f"{title}: choose which monster comes for them.")
            percent = sync._whole(taint["percent"], 1, EFFECTS[taint["effect"]], f"{title}: percent")
            taints.append({"name": title, "text": sync._text(taint["text"], 200, f"{title}: the description"), "effect": taint["effect"], "percent": percent})
        found.append(
            {
                "key": sync._text(row["key"], 50, f"{name}: key"), "name": name, "text": sync._text(row["text"], 400, f"{name}: the description"),
                "opened": sync._text(row["opened"], 200, f"{name}: what is said when the last door opens"),
                "level": sync._whole(row["level"], 1, 1000, f"{name}: level"), "days": sync._whole(row["days"], 0, 365, f"{name}: days"),
                "keeps": row["keeps"], "loot": sync._whole(row["loot"], 0, 200, f"{name}: loot"), "maps": list(row["maps"]), "throne": row["throne"],
                "bosses": list(bosses), "final": row["final"], "stalker": row["stalker"], "taints": taints,
            }
        )  # fmt: skip
    if len({row["key"] for row in found}) != len(found):
        raise sync.ContentError("Two ordeals have the same key.")
    return found
