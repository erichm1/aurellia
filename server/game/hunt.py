"""What a hunt brings and what it takes: the numbers behind the analyser.

Everybody has a tally of their own and one in their group. It begins with the
first thing that happens after it was cleared, so that waiting in town does not
spoil it. The clients turn the sums into so much an hour. Nothing here is saved.
"""

from typing import TYPE_CHECKING

from . import protocol as p

if TYPE_CHECKING:
    from .creatures import Player

SEND_EVERY = 2  # seconds
MOST_ROWS = 60  # different kinds of creatures or things that are listed, the most first
MOST_GONE = 10  # people who left a group and are still in its sums

SUMS = ("xp", "loot", "supplies", "damage", "healing", "taken")
LISTS = ("kills", "found", "used", "elements")


class Tally:
    __slots__ = ("name", "since", *SUMS, *LISTS)

    def __init__(self, name: str = ""):
        self.name = name
        self.since = 0.0  # 0 until something happens
        for key in SUMS:
            setattr(self, key, 0)
        for key in LISTS:
            setattr(self, key, {})

    def sums(self) -> list[int]:
        return [getattr(self, key) for key in SUMS]


def _tallies(world, player: "Player"):
    """Those that something counts for: their own, and the one in their group."""
    if player.cpu:
        return
    yield player.hunt
    if group := player.party:
        group.since = group.since or world.now
        yield group.hunts.setdefault(player.id, Tally(player.name))


def note(world, player: "Player", what: str, amount: int, row: str = "", key: str = "", many: int = 0) -> None:
    """Adds to one of SUMS, and `many` (or the same amount) to an entry in one of LISTS."""
    for tally in _tallies(world, player):
        tally.since = tally.since or world.now
        if what:
            setattr(tally, what, getattr(tally, what) + amount)
        if row:
            entries = getattr(tally, row)
            entries[key] = entries.get(key, 0) + (many or amount)
        player.hunt_changed = True
    if player.party:
        for member in player.party.members:
            member.hunt_changed = True


def spent(world, player: "Player", kind) -> None:
    """One potion, rune or arrow is gone. It counts for what merchants ask for a new one."""
    note(world, player, "supplies", _prices(world).get(kind.key, kind.value), "used", kind.key, 1)


def _prices(world) -> dict[str, int]:
    """What things cost where they are cheapest."""
    known, prices = world.hunt_prices
    if known is not world.content:
        prices = {}
        for npc in world.content.npcs:
            for kind, price in npc.sells:
                prices[kind.key] = min(price, prices.get(kind.key, price))
        world.hunt_prices = world.content, prices
    return prices


def clear(world, player: "Player", whose: str) -> str | None:
    if whose == "mine":
        player.hunt = Tally()
        player.hunt_changed = True
        return None
    group = player.party
    if group is None:
        return "You are not in a group."
    if group.members[0] is not player:
        return "Only the leader can do that."
    group.hunts, group.since = {}, 0.0
    for member in group.members:
        member.hunt_changed = True
    return None


def _seconds(world, since: float) -> int:
    return round(world.now - since) if since else 0


def describe(world, player: "Player") -> tuple[dict, dict | None]:
    mine = player.hunt
    own = {"seconds": _seconds(world, mine.since), "sums": mine.sums()}
    for key in LISTS:
        own[key] = sorted(getattr(mine, key).items(), key=lambda entry: -entry[1])[:MOST_ROWS]
    group = player.party
    if group is None:
        return own, None
    here = {member.id: member.name for member in group.members}
    gone = [(id, tally.name) for id, tally in group.hunts.items() if id not in here][-MOST_GONE:]
    rows = [(id, name, id in here, group.hunts.get(id, _NOTHING).sums()) for id, name in (*here.items(), *gone)]
    return own, {"seconds": _seconds(world, group.since), "members": rows}


def news(world, player: "Player") -> tuple | None:
    """What to send, now and then and only if something changed."""
    if not player.hunt_changed or world.now < player.next_hunt_at:
        return None
    player.hunt_changed, player.next_hunt_at = False, world.now + SEND_EVERY
    return (p.S_HUNT, *describe(world, player))


_NOTHING = Tally()
