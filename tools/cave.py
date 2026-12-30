"""Digs maps out of the dark: chambers, rooms and tunnels, with walls around whatever was dug."""

import json
import random
from collections import deque
from pathlib import Path

CONTENT = Path(__file__).resolve().parents[1] / "content"
MAPS = CONTENT / "maps"


class Cave:
    def __init__(self, width, height, seed):
        self.width, self.height, self.rng = width, height, random.Random(seed)
        self.ground = [[""] * width for _ in range(height)]
        self.objects = [[""] * width for _ in range(height)]
        self.roofs = [[""] * width for _ in range(height)]

    @classmethod
    def load(cls, name, seed):
        """A map that is there already."""
        data = json.loads((MAPS / f"{name}.json").read_text("utf-8"))
        width, height, palette = data["width"], data["height"], data["palette"]
        cave = cls(width, height, seed)
        for grid in ("ground", "objects", "roofs"):
            if grid in data:
                setattr(cave, grid, [[palette[i] for i in data[grid][y * width : (y + 1) * width]] for y in range(height)])
        return cave

    def dig(self, x, y, floor):
        if 2 <= x < self.width - 2 and 2 <= y < self.height - 2:
            self.ground[y][x] = floor

    def chamber(self, cx, cy, rx, ry, floor="cave"):
        for y in range(cy - ry - 1, cy + ry + 2):
            for x in range(cx - rx - 1, cx + rx + 2):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1 + self.rng.uniform(-0.15, 0.15):
                    self.dig(x, y, floor)

    def room(self, x1, y1, x2, y2, floor):
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.dig(x, y, floor)

    def tunnel(self, start, end, floor="cave"):
        """Wanders, but always arrives. Three tiles wide."""
        (x, y), (tx, ty) = start, end
        while (x, y) != (tx, ty):
            dx, dy = (tx > x) - (tx < x), (ty > y) - (ty < y)
            if self.rng.random() < 0.25:
                dx, dy = self.rng.choice(((dx, 0), (0, dy), (self.rng.choice((-1, 1)), dy), (dx, self.rng.choice((-1, 1)))))
            x, y = max(3, min(self.width - 4, x + dx)), max(3, min(self.height - 4, y + dy))
            for ax in (-1, 0, 1):
                for ay in (-1, 0, 1):
                    if not self.ground[min(self.height - 3, max(2, y + ay))][min(self.width - 3, max(2, x + ax))]:
                        self.dig(x + ax, y + ay, floor)

    def patch(self, floor, share):
        """Some of the floor looks different."""
        for _ in range(round(self.width * self.height * share / 9)):
            cx, cy = self.rng.randrange(self.width), self.rng.randrange(self.height)
            for y in range(cy - 1, cy + 2):
                for x in range(cx - 1, cx + 2):
                    if 0 <= x < self.width and 0 <= y < self.height and self.ground[y][x]:
                        self.ground[y][x] = floor

    def wall(self, name, under):
        """Around everything that was dug out. What is behind stays black."""
        around = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
        found = [
            (x, y) for y in range(self.height) for x in range(self.width)
            if not self.ground[y][x] and any(
                0 <= x + a < self.width and 0 <= y + b < self.height and self.ground[y + b][x + a] for a, b in around
            )
        ]  # fmt: skip
        for x, y in found:
            self.ground[y][x], self.objects[y][x] = under, name

    def put(self, name, *spots):
        for x, y in spots:
            assert self.ground[y][x] and not self.objects[y][x], (name, x, y)
            self.objects[y][x] = name

    def scatter(self, names, share, keep=()):
        """Decoration that never blocks a way: only on tiles with open floor all around."""
        for y in range(3, self.height - 3):
            for x in range(3, self.width - 3):
                open_floor = all(self.ground[y + b][x + a] and not self.objects[y + b][x + a] for a in (-1, 0, 1) for b in (-1, 0, 1))
                clear = all(max(abs(x - a), abs(y - b)) > 2 for a, b in keep)
                if open_floor and clear and self.rng.random() < share:
                    self.objects[y][x] = self.rng.choice(names)

    def save(self, name):
        used = {tile for grid in (self.ground, self.objects, self.roofs) for row in grid for tile in row}
        palette = ["", *sorted(used - {""})]
        number = {tile: i for i, tile in enumerate(palette)}
        data = {
            "width": self.width, "height": self.height, "palette": palette,
            "ground": [number[t] for row in self.ground for t in row], "objects": [number[t] for row in self.objects for t in row],
        }  # fmt: skip
        if any(any(row) for row in self.roofs):
            data["roofs"] = [number[t] for row in self.roofs for t in row]
        (MAPS / f"{name}.json").write_text(json.dumps(data, separators=(",", ":")), "utf-8")
        print(f"{name}: {self.width} x {self.height}, {sum(1 for row in self.ground for t in row if t)} tiles")


def reachable(cave: Cave, start: tuple[int, int]) -> set[tuple[int, int]]:
    """Every tile that somebody can walk to, without going around corners diagonally."""
    objects = json.loads((CONTENT / "tileset.json").read_text("utf-8"))["objects"]
    solid = {name for name, kind in objects.items() if kind.get("blocked")}
    is_open = lambda x, y: cave.ground[y][x] not in ("", "water") and cave.objects[y][x] not in solid  # noqa: E731
    assert is_open(*start), start
    seen, todo = {start}, deque([start])
    while todo:
        x, y = todo.popleft()
        for step in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if step not in seen and is_open(*step):
                seen.add(step)
                todo.append(step)
    return seen
