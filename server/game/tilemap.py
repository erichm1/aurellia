"""Collision and sight data for a map. The client reads the same files.

A map stores names, not sprite numbers: `palette` lists them and the `ground`
and `objects` grids, and `roofs` if there are any, point into it. What a name means is in content/tileset.json.
"""

import json
from pathlib import Path

MAX_SIDE = 512
SPAN = 1024  # how far apart maps lie on the plane; more than any map and anybody's view
MAX_SLOTS = 64  # maps, and copies of each: positions have to fit 16 bits


# Clockwise from north; odd indexes are diagonals.
DIRECTIONS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
# For each set of open directions, written as bits: the steps as (direction, dx, dy).
_STEPS = [tuple((way, *DIRECTIONS[way]) for way in range(8) if bits >> way & 1) for bits in range(256)]


class MapError(ValueError):
    pass


class TileMap:
    def __init__(self, width: int, height: int, blocked: bytearray, opaque: bytearray | None = None, depots=()):
        self.width = width
        self.height = height
        self._blocked = blocked
        self._opaque = opaque or bytearray(width * height)
        self._open = bytearray(width * height)  # the directions that are open from a tile, as bits, once somebody has asked
        self.depots: frozenset[tuple[int, int]] = frozenset(depots)  # chests that open a player's depot

    @classmethod
    def load(cls, path: Path, tileset: Path | None = None) -> "TileMap":
        tileset = tileset or path.parents[1] / "tileset.json"
        return cls.parse(json.loads(path.read_text("utf-8")), json.loads(tileset.read_text("utf-8")))

    @classmethod
    def parse(cls, data: dict, tileset: dict) -> "TileMap":
        """Checks everything, because maps also arrive from the editor."""
        try:
            width, height, palette = data["width"], data["height"], data["palette"]
            ground, objects = data["ground"], data["objects"]
        except (KeyError, TypeError) as error:
            raise MapError("The map file is incomplete.") from error
        if not all(type(side) is int and 16 <= side <= MAX_SIDE for side in (width, height)):
            raise MapError(f"A map must be between 16 and {MAX_SIDE} tiles on each side.")
        if not isinstance(palette, list) or not palette or palette[0] != "":
            raise MapError("The map's palette is damaged.")
        grids = [(ground, tileset["terrains"]), (objects, tileset["objects"])]
        if "roofs" in data:  # only for the eye: what lies over houses until somebody goes in
            grids.append((data["roofs"], tileset.get("roofs", {})))
        for grid, known in grids:
            if not isinstance(grid, list) or len(grid) != width * height:
                raise MapError("The map's size does not match its tiles.")
            if not all(type(i) is int and 0 <= i < len(palette) for i in grid):
                raise MapError("The map points at tiles that are not in its palette.")
            unknown = {palette[i] for i in set(grid)} - {""} - set(known)
            if unknown:
                raise MapError(f"Unknown tile: {sorted(map(str, unknown))[0]}")

        def having(known: dict, flag: str) -> set[int]:
            return {i for i, name in enumerate(palette) if known.get(name, {}).get(flag)}

        no_ground = having(tileset["terrains"], "blocked") | {0}  # 0 is empty space
        solid, opaque = having(tileset["objects"], "blocked"), having(tileset["objects"], "opaque")
        depots = having(tileset["objects"], "depot")
        return cls(
            width,
            height,
            bytearray(g in no_ground or o in solid for g, o in zip(ground, objects, strict=True)),
            bytearray(o in opaque for o in objects),
            [(i % width, i // width) for i, o in enumerate(objects) if o in depots],
        )

    def inside(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def walkable(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height and not self._blocked[y * self.width + x]

    def steps(self, x: int, y: int) -> tuple[tuple[int, int, int], ...]:
        """Every step that is possible from a tile of this map, as (direction, dx, dy). A diagonal may not squeeze past a corner."""
        i = y * self.width + x
        return _STEPS[self._open[i] or self._look_around(x, y, i)]

    def _look_around(self, x: int, y: int, i: int) -> int:
        free = [self.walkable(x + dx, y + dy) for dx, dy in DIRECTIONS]
        bits = sum(1 << way for way in range(8) if free[way] and (way % 2 == 0 or free[way - 1] and free[(way + 1) % 8]))
        self._open[i] = bits
        return bits

    def part(self, x: int, y: int) -> tuple["TileMap", int, int] | None:
        """The map around a place, and where its corner lies."""
        return (self, 0, 0) if self.inside(x, y) else None

    def in_sight(self, x1: int, y1: int, x2: int, y2: int) -> bool:
        """True when no wall stands between two tiles. Water and trees do not block sight."""
        dx, dy = abs(x2 - x1), -abs(y2 - y1)
        sx, sy = 1 if x1 < x2 else -1, 1 if y1 < y2 else -1
        error = dx + dy
        x, y = x1, y1
        while (x, y) != (x2, y2):
            if (x, y) != (x1, y1) and self._opaque[y * self.width + x]:
                return False
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x += sx
            if doubled <= dx:
                error += dx
                y += sy
        return True


# ---------------------------------------------------------------- the plane


def on_plane(slot: int, x: int, y: int, copy: int = 0) -> tuple[int, int]:
    return slot * SPAN + x, copy * SPAN + y


def off_plane(x: int, y: int) -> tuple[int, int, int, int]:
    """Slot, x and y on the map, and which copy of it."""
    return x // SPAN, x % SPAN, y % SPAN, y // SPAN


class Plane:
    """All maps next to each other, so that everywhere else a place is just (x, y).

    Each map has a slot, which decides how far right it lies. Copies of a dungeon
    lie below the original. The gaps are wider than anybody can see, walk or
    shoot, so maps and copies never notice each other.
    """

    def __init__(self, maps: dict[int, TileMap]):
        self.maps = maps
        self.depots = frozenset(on_plane(slot, *tile) for slot, tiles in maps.items() for tile in tiles.depots)

    def inside(self, x: int, y: int) -> bool:
        tiles = self.maps.get(x // SPAN)
        return tiles is not None and y >= 0 and tiles.inside(x % SPAN, y % SPAN)

    def walkable(self, x: int, y: int) -> bool:
        tiles = self.maps.get(x // SPAN)
        return tiles is not None and y >= 0 and tiles.walkable(x % SPAN, y % SPAN)

    def part(self, x: int, y: int) -> tuple[TileMap, int, int] | None:
        return (self.maps[x // SPAN], x // SPAN * SPAN, y // SPAN * SPAN) if self.inside(x, y) else None

    def in_sight(self, x1: int, y1: int, x2: int, y2: int) -> bool:
        if x1 // SPAN != x2 // SPAN or y1 // SPAN != y2 // SPAN:
            return False
        return self.maps[x1 // SPAN].in_sight(x1 % SPAN, y1 % SPAN, x2 % SPAN, y2 % SPAN)
