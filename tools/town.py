"""Builds houses, town walls and gates on a map: walls, floors, rooms, furniture and a roof over it all."""

import json

from cave import CONTENT, Cave

TILES = json.loads((CONTENT / "tileset.json").read_text("utf-8"))


class Town(Cave):
    """`load` a map, or start with an empty one."""

    def fill(self, floor, x1, y1, x2, y2):
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.ground[y][x] = floor

    def clear(self, floor, x1, y1, x2, y2, keep=()):
        """Back to bare ground, except for what other places need."""
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.roofs[y][x] = ""
                if (x, y) not in keep:
                    self.ground[y][x], self.objects[y][x] = floor, ""

    def cover(self, roof, x1, y1, x2, y2, chimney=None):
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.roofs[y][x] = f"{roof}_roof"
        if chimney:
            self.roofs[chimney[1]][chimney[0]] = f"{roof}_chimney"

    def shell(self, x1, y1, x2, y2, walls, doors=(), windows=True):
        """Four walls, with a window in every third piece."""
        glass = windows and f"{walls}_window" in TILES["objects"]
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                if x not in (x1, x2) and y not in (y1, y2):
                    continue
                along = x - x1 if y in (y1, y2) else y - y1
                last = x2 - x1 if y in (y1, y2) else y2 - y1
                window = glass and along % 3 == 2 and 0 < along < last and all(abs(x - a) + abs(y - b) > 1 for a, b in doors)
                self.objects[y][x] = f"{walls}_window" if window else f"{walls}_wall"
        for x, y in doors:
            self.objects[y][x] = f"{walls}_door"

    def house(self, box, doors, walls, floor, roof, furniture=(), *, inner=(), rooms=(), chimney=None, windows=True):
        """
        `box` with its walls. `inner` are walls inside: (x1, y1, x2, y2, door). `rooms` have another
        floor: (floor, x1, y1, x2, y2). Furniture is counted from the corner of the house: (name, dx, dy).
        """
        x1, y1, x2, y2 = box
        # Walls lean to the upper left: beside those in the south and the east the street is still seen.
        outside = {(x, y): self.ground[y][x] for y in range(y1, y2 + 1) for x in range(x1, x2 + 1) if x == x2 or y == y2}
        self.clear(floor, *box)
        for (x, y), ground in outside.items():
            if (x, y) not in doors:
                self.ground[y][x] = ground
        self.shell(*box, walls, doors, windows)
        for other, *area in rooms:
            self.fill(other, *area)
        for a, b, c, d, door in inner:
            for y in range(b, d + 1):
                for x in range(a, c + 1):
                    self.objects[y][x] = f"{walls}_wall"
            if door:
                self.objects[door[1]][door[0]] = f"{walls}_door"
        for name, dx, dy in furniture:
            assert not self.objects[y1 + dy][x1 + dx], (name, x1 + dx, y1 + dy, self.objects[y1 + dy][x1 + dx])
            self.objects[y1 + dy][x1 + dx] = name
        if roof:
            self.cover(roof, *box, chimney)

    def town_wall(self, x1, y1, x2, y2, walls="castle"):
        """All around, one tile thick. Gates and towers go on top of it."""
        for x in range(x1, x2 + 1):
            for y in (y1, y2):
                self.put_wall(x, y, walls)
        for y in range(y1, y2 + 1):
            for x in (x1, x2):
                self.put_wall(x, y, walls)

    def put_wall(self, x, y, walls):
        self.objects[y][x] = f"{walls}_wall"
        self.roofs[y][x] = ""

    def tower(self, x1, y1, x2, y2, door, walls="castle", floor="stone_brick", roof="tower", furniture=()):
        self.house((x1, y1, x2, y2), [door] if door else [], walls, floor, roof, furniture)

    def gate(self, x1, y1, x2, y2, floor, *, upright, walls="castle", roof="tower"):
        """
        A gatehouse over a road: solid sides, open ends. The road runs from north to south if it is
        upright, and otherwise from west to east. The box includes its side walls.
        """
        self.clear(floor, x1, y1, x2, y2)
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                if x in (x1, x2) if upright else y in (y1, y2):
                    self.objects[y][x] = f"{walls}_wall"
        self.cover(roof, x1, y1, x2, y2)

    def path(self, floor, *spots, wide=1):
        """A street from one spot to the next, along the axes."""
        for (ax, ay), (bx, by) in zip(spots, spots[1:], strict=False):
            for y in range(min(ay, by), max(ay, by) + wide):
                for x in range(min(ax, bx), max(ax, bx) + wide):
                    if not self.objects[y][x] or not TILES["objects"][self.objects[y][x]].get("set"):
                        self.ground[y][x] = floor
