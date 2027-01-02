import heapq
from collections.abc import Callable

from .rules import BASE_STEP_MS as STEP_MS
from .tilemap import DIRECTIONS, TileMap

DIAGONAL_FACTOR = 1.4142  # diagonals cover more ground, so they take longer
_TOWARDS = {delta: i for i, delta in enumerate(DIRECTIONS)}


def step_duration_ms(direction: int, step_ms: int = STEP_MS) -> int:
    return round(step_ms * DIAGONAL_FACTOR) if direction % 2 else step_ms


def try_step(tiles: TileMap, x: int, y: int, direction: int) -> tuple[int, int] | None:
    """The tile reached by one step, or None if it is blocked."""
    dx, dy = DIRECTIONS[direction]
    if not tiles.walkable(x + dx, y + dy):
        return None
    # A diagonal may not squeeze past a corner.
    if dx and dy and not (tiles.walkable(x + dx, y) and tiles.walkable(x, y + dy)):
        return None
    return x + dx, y + dy


def distance(ax: int, ay: int, bx: int, by: int) -> int:
    return max(abs(ax - bx), abs(ay - by))


def direction_to(x: int, y: int, tx: int, ty: int) -> int | None:
    """The compass direction that points closest to another tile."""
    dx, dy = tx - x, ty - y
    if dx == dy == 0:
        return None
    if abs(dx) > 2 * abs(dy):
        dy = 0
    elif abs(dy) > 2 * abs(dx):
        dx = 0
    return _TOWARDS[(dx > 0) - (dx < 0), (dy > 0) - (dy < 0)]


def find_path(
    tiles: TileMap,
    start: tuple[int, int],
    goal: tuple[int, int],
    reach: int,
    cost: Callable[[int, int], float | None],
    limit: int = 400,
    diagonal: float = DIAGONAL_FACTOR,
) -> list[int] | None:
    """Directions that bring you within `reach` tiles of the goal, or None if there is no way.

    `cost` gives the extra price of entering a tile, or None if it is forbidden.
    `diagonal` is the price of a diagonal step. From 2 on, two straight steps are never worse.
    """

    def remaining(x, y):
        dx, dy = max(0, abs(x - goal[0]) - reach), max(0, abs(y - goal[1]) - reach)
        return dx + dy if diagonal >= 2 else max(dx, dy)

    if remaining(*start) == 0:
        return []
    if (part := tiles.part(*start)) is None:
        return None
    around, left, top = part  # no step leads from one map to another
    came: dict[tuple[int, int], tuple[tuple[int, int], int]] = {}
    best = {start: 0.0}
    queue = [(remaining(*start), 0, start)]
    done = set()
    order = 0
    while queue and len(done) < limit:
        _, _, here = heapq.heappop(queue)
        if here in done:
            continue
        done.add(here)
        if remaining(*here) == 0:
            path = []
            while here != start:
                here, direction = came[here]
                path.append(direction)
            return path[::-1]
        x, y = here
        so_far = best[here]
        for direction, dx, dy in around.steps(x - left, y - top):
            there = x + dx, y + dy
            if there in done:
                continue
            extra = cost(*there)
            if extra is None:
                continue
            price = so_far + (diagonal if direction % 2 else 1) + extra
            if price < best.get(there, float("inf")):
                best[there] = price
                came[there] = here, direction
                order += 1
                heapq.heappush(queue, (price + remaining(*there), order, there))
    return None
