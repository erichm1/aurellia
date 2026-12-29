"""Checks the endurance mode, room after room of monsters. A part of sync.py."""

FILES = ("endurance.json",)
NUMBERS = {  # the lowest and the highest
    "level": (1, 1000),  # of the monsters in the first room
    "step": (0, 50),  # levels more in each room after it
    "bonus": (0, 100),  # percent more experience for each room cleared before
    "monsters": (1, 20),  # in the first room
    "most": (1, 30),  # in any
    "champion_every": (1, 100),  # rooms
}
RADIUS = (2, 12)


def check(sync, data, maps: dict[str, tuple]) -> dict:
    """`maps` has the row, the tiles and the entry of each."""
    if not isinstance(data, dict) or set(data) != {"map", "rooms", *NUMBERS}:
        raise sync.ContentError("Endurance needs a map, its rooms and all of its numbers.")
    if data["map"] not in maps:
        raise sync.ContentError(f"Endurance: there is no map {data['map']}.")
    row, tiles, entry = maps[data["map"]]
    if not row.dungeon or row.dungeon["max_players"] != 1:
        raise sync.ContentError(f"Endurance: {row.name} must be a dungeon for one player.")
    found = {key: sync._whole(data[key], low, high, f"Endurance: {key}") for key, (low, high) in NUMBERS.items()}
    if found["most"] < found["monsters"]:
        raise sync.ContentError("Endurance: there cannot be more monsters in the first room than in any.")
    rooms = data["rooms"]
    if not isinstance(rooms, list) or not 2 <= len(rooms) <= 40 or not all(isinstance(room, list) and len(room) == 3 for room in rooms):
        raise sync.ContentError("Endurance needs 2 to 40 rooms, each with the tile in its middle and a radius.")
    for n, (x, y, radius) in enumerate(rooms, 1):
        sync._whole(radius, *RADIUS, f"Endurance: the radius of room {n}")
        if type(x) is not int or type(y) is not int or not tiles.walkable(x, y):
            raise sync.ContentError(f"Endurance: nobody can stand in the middle of room {n}.")
    nearest = lambda x, y: min(range(len(rooms)), key=lambda n: (rooms[n][0] - x) ** 2 + (rooms[n][1] - y) ** 2)  # noqa: E731
    ways = {(nearest(link["x"], link["y"]), nearest(link["to_x"], link["to_y"])) for link in entry.get("links", []) if link["to_map"] == data["map"]}
    if ways != {(n, (n + 1) % len(rooms)) for n in range(len(rooms))}:
        raise sync.ContentError("Endurance: one way has to lead from each room to the next, and from the last to the first.")
    return {"map": data["map"], "rooms": rooms, **found}
