"""Checks the places with a tide: two maps that take turns. A part of sync.py."""

FILES = ("tides.json",)
FIELDS = {"low", "high", "seconds", "warn", "rises", "falls"}
SECONDS = (30, 3600)  # from one turn of the tide to the next
MOST_TEXT = 200


def check(sync, data, maps: dict[str, tuple]) -> list[dict]:
    """`maps` has the row, the tiles and the entry of each."""
    if not isinstance(data, list):
        raise sync.ContentError("The tides must be a list.")
    taken: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict) or set(entry) != FIELDS:
            raise sync.ContentError(f"A tide needs exactly these: {', '.join(sorted(FIELDS))}.")
        both = entry["low"], entry["high"]
        for key in both:
            if key not in maps:
                raise sync.ContentError(f"Tides: there is no map {key}.")
            if key in taken:
                raise sync.ContentError(f"Tides: the map {key} can only have one tide, and one side of it.")
            taken.add(key)
        (low, low_tiles, _), (high, high_tiles, _) = (maps[key] for key in both)
        where = f"The tide of {low.name}"
        for row, _, given in (maps[key] for key in both):
            if row.dungeon or given.get("towns"):
                raise sync.ContentError(f"{where}: {row.name} cannot be a dungeon with copies, and cannot have a town.")
        if (low.width, low.height) != (high.width, high.height):
            raise sync.ContentError(f"{where}: both maps must have the same size.")
        sync._whole(entry["seconds"], *SECONDS, f"{where}: seconds")
        sync._whole(entry["warn"], 0, entry["seconds"] // 2, f"{where}: the warning")
        for field in ("rises", "falls"):
            if not isinstance(entry[field], str) or not 0 < len(entry[field]) <= MOST_TEXT:
                raise sync.ContentError(f"{where}: say what happens when the water {field}, in at most {MOST_TEXT} characters.")
        ways = [link for row, _, given in maps.values() for link in given.get("links", []) if row.key not in both and link["to_map"] in both]
        if any(link["to_map"] == high.key for link in ways):
            raise sync.ContentError(f"{where}: ways from elsewhere lead to {low.name}. The water decides the rest.")
        if not ways:
            raise sync.ContentError(f"{where}: there is no way into {low.name}.")
        for link in ways:
            if not (low_tiles.walkable(link["to_x"], link["to_y"]) and high_tiles.walkable(link["to_x"], link["to_y"])):
                raise sync.ContentError(f"{where}: nobody can stand at {link['to_x']},{link['to_y']}, where they arrive, at both low and high water.")
    return data
