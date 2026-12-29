"""How somebody arranges their backpacks and bags: in which order they are, which
of them lie inside another, what they are called and what they are for.

That is all it says. One inside another still has all its slots, takes none
there, and counts towards how many somebody can own like any other. Something
new goes into the first one meant for things of its sort that has room, then
into the first that is for anything, from top to bottom.

`organise` puts everything where it belongs, and `sort` tidies a single one.
"""

from collections import defaultdict

from . import items, packs
from .creatures import Arranged, Player
from .content import SLOTS
from .gear import BAG, PACKS, Item

NAME_LENGTH = 20
SORTS = packs.SORTS
NOT_THERE = "You do not carry that backpack any more."


def load(stored: list) -> list[Arranged]:
    return [Arranged(*entry) for entry in stored]


def describe(player: Player) -> list[tuple]:
    return [(entry.id, entry.inside, entry.name, entry.holds) for entry in player.arrangement]


def _written_down(player: Player) -> dict[int, Arranged]:
    """Makes sure that everything they carry is in the list, in the order it has now, and nothing that is gone."""
    known = {entry.id: entry for entry in player.arrangement}
    worn = packs.worn(player)
    carried = [pack for number in packs.order(player) if (pack := player.places[PACKS].get(number) if number else worn)]
    here = {pack.id for pack in carried}
    stored = [entry for entry in player.arrangement if entry.id not in here and items.find(player, entry.id)]  # in the depot
    listed = [known.get(pack.id) or Arranged(pack.id) for pack in carried]
    for entry in listed:
        if entry.inside not in here or worn and entry.id == worn.id:
            entry.inside = 0
    player.arrangement = listed + stored
    return {entry.id: entry for entry in listed}


def _changed(world, player: Player) -> None:
    player.arrangement_changed = True
    world.journal.arranged(player)


def place(world, player: Player, id: int, inside: int, before: int) -> str | None:
    """Puts one inside another, or next to the others if that is 0: in front of the one given, or last."""
    entries, worn = _written_down(player), packs.worn(player)
    entry = entries.get(id)
    if entry is None or inside and inside not in entries:
        return NOT_THERE
    if worn and id == worn.id:
        return "The one you wear always comes first."
    around = inside
    while around:
        if around == id:
            return "It cannot go inside itself."
        around = entries[around].inside
    entry.inside = inside
    player.arrangement.remove(entry)
    next_one = entries.get(before)
    if next_one and next_one is not entry and next_one.inside == inside and not (worn and next_one.id == worn.id):
        player.arrangement.insert(player.arrangement.index(next_one), entry)
    else:
        player.arrangement.append(entry)
    _changed(world, player)
    return None


def rename(world, player: Player, id: int, name: str) -> str | None:
    """An empty name gives it back the usual one."""
    entry = _written_down(player).get(id)
    if entry is None:
        return NOT_THERE
    name = " ".join(name.split())
    if len(name) > NAME_LENGTH or not name.isprintable():
        return f"A name has at most {NAME_LENGTH} characters."
    entry.name = name
    _changed(world, player)
    return None


def dedicate(world, player: Player, id: int, holds: str) -> str | None:
    """Says what one is for. Empty: anything."""
    entry = _written_down(player).get(id)
    if entry is None:
        return NOT_THERE
    if holds and holds not in SORTS:
        return "There is no such sort of things."
    entry.holds = holds
    _changed(world, player)
    return None


# ----------------------------------------------------------------- tidying up


def _rank(item: Item) -> tuple:
    """What belongs together stands together, the best first."""
    kind = item.kind
    slot = SLOTS.index(kind.slot) if kind.slot else -1
    return SORTS.index(packs.sort_of(kind)), slot, kind.kind, kind.name, item.test, tuple(-n for n in item.quality), -item.quantity, item.id


class _Shelf:
    """What one of them is going to hold, and how many slots that takes once its stacks are complete."""

    def __init__(self, room: int):
        self.room, self.things, self.taken = room, [], 0
        self.amounts: dict = defaultdict(int)

    def add(self, item: Item, must: bool = False) -> bool:
        most = item.kind.stack if not item.improved else 1
        key = (item.kind.key, item.test) if most > 1 else item.id
        before = self.amounts[key]
        more = -(-(before + item.quantity) // most) - -(-before // most) if most > 1 else 1
        if self.taken + more > self.room and not must:
            return False
        self.amounts[key] += item.quantity
        self.taken += more
        self.things.append(item)
        return True


def _lay_out(world, player: Player, shelves: dict[int, _Shelf]) -> None:
    """Completes the stacks, and puts everything into the slots it should have. Only what changes is touched."""
    target: list[tuple[Item, int]] = []
    for number, shelf in shelves.items():
        row: list[Item] = []
        for item in sorted(shelf.things, key=_rank):
            last = row[-1] if row else None
            if last and item.kind.stack > 1 and last.stacks_with(item) and last.quantity < item.kind.stack:
                amount = min(item.quantity, item.kind.stack - last.quantity)
                items.pass_lock(world, player, item, last)
                last.quantity += amount
                items.changed(world, player, last)
                gone = amount == item.quantity
                items.reduce(world, player, item, amount)
                if gone:
                    continue
            row.append(item)
        target += [(item, number * packs.SPREAD + i) for i, item in enumerate(row)]
    moving = [(item, slot) for item, slot in target if item.slot != slot]
    for item, _ in moving:
        items.lift(player, item)
    for item, slot in moving:
        items.put(world, player, item, BAG, slot)


def _shelves(player: Player) -> dict[int, _Shelf]:
    rooms = packs.rooms(player)
    return {number: _Shelf(rooms[number]) for number in packs.order(player)}


def sort(world, player: Player, number: int) -> str | None:
    """Tidies a single one, by its number."""
    shelf = _shelves(player).get(number)
    if shelf is None:
        return NOT_THERE
    things = [item for item in packs.inside(player, number) if packs.has_slot(player, item.slot)]
    for item in things:
        shelf.add(item, must=True)
    _lay_out(world, player, {number: shelf})
    return None


def organise(world, player: Player) -> str | None:
    """Puts everything into the ones that are for it, as far as there is room, and tidies them all.

    What is not in a wrong place stays in the one it is in.
    """
    shelves, purpose = _shelves(player), packs.purposes(player)
    meant: dict[str, list[int]] = defaultdict(list)
    for number, holds in purpose.items():
        meant[holds].append(number)
    strays = []
    for slot, item in sorted(player.places[BAG].items()):
        number, sort = slot // packs.SPREAD, packs.sort_of(item.kind)
        if not packs.has_slot(player, slot):
            continue  # see packs.tidy
        if purpose[number] == sort or not purpose[number] and not meant[sort]:
            shelves[number].add(item, must=True)
        else:
            strays.append((item, number))
    left = [(item, number) for item, number in strays if not any(shelves[n].add(item) for n in meant[packs.sort_of(item.kind)])]
    for item, number in left:
        first = [number] if not purpose[number] else []
        # Nothing was added, so in the end there is always room somewhere.
        next(n for n in (*first, *meant[""], number, *shelves) if shelves[n].add(item))
    _lay_out(world, player, shelves)
    return None


def change(world, player: Player, action: str, id: int, value: int | str, before: int) -> str | None:
    match action:
        case "place":
            return place(world, player, id, value, before)
        case "name":
            return rename(world, player, id, value)
        case "holds":
            return dedicate(world, player, id, value)
        case "sort":
            return sort(world, player, id)
    return organise(world, player)
