"""Tides: places with two maps on top of each other, one for low water and one for high.

Only one of the two can be entered at any time. When the tide turns, everybody and
everything on the ground comes along to the same spot of the other map, or to the
closest one where somebody can stand. Monsters stay where they are and wait.

Which places have a tide is part of the content (tides.json). The clock on the wall
decides how high the water stands, so a player's client can tell when it will turn.
"""

import time
from collections import deque

from . import protocol as p
from .content import TideDef
from .creatures import Player
from .movement import DIRECTIONS
from .tilemap import SPAN


def is_high(tide: TideDef, wall: float) -> bool:
    return int(wall // tide.seconds) % 2 == 1


class Tides:
    def __init__(self, world):
        self.world = world
        self._next_check = 0.0
        self.reload()

    def reload(self) -> None:
        """The content was edited. Everybody ends up on the side that is open, see World.reload."""
        now = time.time()
        self.sides: dict[int, TideDef] = {slot: tide for tide in self.world.content.tides for slot in (tide.low, tide.high)}
        self.high = {tide.low: is_high(tide, now) for tide in self.world.content.tides}  # by the slot of the lower map
        self._warned: set[int] = set()
        self._land: dict[int, dict[tuple[int, int], tuple[int, int]]] = {}

    def open_side(self, slot: int) -> int:
        """The map that is entered instead of this one now."""
        tide = self.sides.get(slot)
        return slot if tide is None else tide.high if self.high[tide.low] else tide.low

    def _closest_land(self, slot: int) -> dict[tuple[int, int], tuple[int, int]]:
        """For every tile of a map the closest one where somebody can stand."""
        if (found := self._land.get(slot)) is None:
            tiles = self.world.tiles.maps[slot]
            land = [(x, y) for y in range(tiles.height) for x in range(tiles.width) if tiles.walkable(x, y)]
            found, queue = {tile: tile for tile in land}, deque(land)
            while queue:
                x, y = queue.popleft()
                for dx, dy in DIRECTIONS[::2]:  # straight ahead, not around a corner
                    there = x + dx, y + dy
                    if there not in found and tiles.inside(*there):
                        found[there] = found[x, y]
                        queue.append(there)
            self._land[slot] = found
        return found

    def settle(self, x: int, y: int) -> tuple[int, int]:
        """Where somebody ends up who would arrive here: the same place, or its counterpart if this side is closed."""
        slot = x // SPAN
        now = self.open_side(slot)
        if now == slot:
            return x, y
        here = x % SPAN, y % SPAN
        land = self._closest_land(now).get(here, here)
        return now * SPAN + land[0], land[1]

    def tick(self) -> None:
        world = self.world
        if not self.sides or world.now < self._next_check:
            return
        self._next_check = world.now + 0.5
        now = time.time()
        for tide in world.content.tides:
            if is_high(tide, now) != self.high[tide.low]:
                self._turn(tide)
                continue
            left = tide.seconds - now % tide.seconds
            if left <= tide.warn and tide.low not in self._warned:
                self._warned.add(tide.low)
                verb = "falls" if self.high[tide.low] else "rises"
                for player in self._inside(self.open_side(tide.low)):
                    player.events.append((p.E_HINT, f"The water {verb} in {round(left)} seconds."))

    def _inside(self, slot: int) -> list[Player]:
        return [player for player in self.world.players.values() if player.x // SPAN == slot]

    def _turn(self, tide: TideDef) -> None:
        world, before = self.world, self.open_side(tide.low)
        self.high[tide.low] = not self.high[tide.low]
        self._warned.discard(tide.low)
        text = tide.rises if self.high[tide.low] else tide.falls
        for player in self._inside(before):
            x, y = self.settle(player.x, player.y)
            world.teleport(player, *(world.open_tile(x, y, 3) or (x, y)))
            player.events += [(p.E_NOTE, text), (p.E_HINT, text)]
        world.ground.carry(lambda x, y: x // SPAN == before, self.settle)
