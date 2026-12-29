"""Backpacks and bags: how many slots somebody has, and which of them belong to what.

One of them is worn; the others are carried next to it, each with slots and
contents of its own. The numbers of slots say where something is: those of the
one that is worn begin at 0, those of the first one carried at SPREAD, and so
on. So nothing ever moves because another one came or went. Without anything
worn there are still a few pockets.
"""

from . import items
from .content import SLOTS, ItemDef
from .creatures import Player
from .gear import AMMO, BACKPACK, BAG, DEPOT, PACK_ROOM, PACKS, WORN, Item

POCKETS = 8
BAG_ROOM = 8  # what has more slots than this is a backpack
SPREAD = PACK_ROOM  # how far apart the numbers of their slots are
MOST_PACKS = 20  # backpacks one player can own, and as many bags
FILLED = "Empty it first."
SORTS = ("GEAR", "SUPPLIES", "GEMS", "OTHER")  # what one of them can be for, see arrange.py


def is_pack(kind: ItemDef) -> bool:
    return kind.slot == SLOTS[BACKPACK]


def name_of(kind: ItemDef) -> str:
    return "bags" if kind.room <= BAG_ROOM else "backpacks"


def sort_of(kind: ItemDef) -> str:
    """One of SORTS."""
    if kind.gem:
        return "GEMS"
    if kind.use or kind.ammo and kind.slot == SLOTS[AMMO]:
        return "SUPPLIES"
    return "GEAR" if kind.slot else "OTHER"


def worn(player: Player) -> Item | None:
    return player.places[WORN].get(BACKPACK)


def order(player: Player) -> list[int]:
    """The numbers of all they carry, as they have arranged them: the one they wear, and after each one those inside it."""
    carried = player.places[PACKS]
    if not player.arrangement:
        return [0, *sorted(carried)]
    mine = worn(player)
    numbers = {pack.id: number for number, pack in carried.items()} | ({mine.id: 0} if mine else {})
    within: dict[int, list[int]] = {}
    for entry in player.arrangement:
        if numbers.get(entry.id):  # not 0: that one comes first
            within.setdefault(entry.inside if entry.inside in numbers else 0, []).append(entry.id)
    found = [0]

    def add(around: int) -> None:
        for id in within.pop(around, ()):
            found.append(numbers[id])
            add(id)

    if mine:
        add(mine.id)
    add(0)
    return found + sorted(set(carried) - set(found))


def purposes(player: Player) -> dict[int, str]:
    """What each one is for, by number: one of SORTS, or empty for anything."""
    mine, holds = worn(player), {entry.id: entry.holds for entry in player.arrangement}
    return {0: holds.get(mine.id, "") if mine else ""} | {n: holds.get(pack.id, "") for n, pack in player.places[PACKS].items()}


def best_first(player: Player, kind: ItemDef, free: list[int]) -> list[int]:
    """Free slots, beginning with those in what is meant for such things, and those in what is for something else last."""
    if not any(entry.holds for entry in player.arrangement):
        return free
    purpose, sort = purposes(player), sort_of(kind)
    return sorted(free, key=lambda slot: 0 if purpose[slot // SPREAD] == sort else 2 if purpose[slot // SPREAD] else 1)


def rooms(player: Player) -> dict[int, int]:
    """How many slots each one has that somebody carries. 0 is the one they wear."""
    mine = worn(player)
    return {0: min(mine.kind.room, SPREAD) if mine else POCKETS} | {
        n: min(pack.kind.room, SPREAD) for n, pack in sorted(player.places[PACKS].items())
    }


def slots(player: Player) -> list[int]:
    room = rooms(player)
    return [n * SPREAD + i for n in order(player) for i in range(room[n])]


def has_slot(player: Player, slot: int) -> bool:
    return slot >= 0 and slot % SPREAD < rooms(player).get(slot // SPREAD, 0)


def inside(player: Player, number: int) -> list[Item]:
    return [item for slot, item in sorted(player.places[BAG].items()) if slot // SPREAD == number]


def loose(player: Player, item: Item) -> bool:
    """Whether somebody could give it away as it is: it is not worn, and nothing is in it."""
    return item.place == BAG or item.place == PACKS and not inside(player, item.slot)


def carried(player: Player) -> list[Item]:
    """Everything loose that they have with them."""
    empty = [pack for _, pack in sorted(player.places[PACKS].items()) if loose(player, pack)]
    return [item for _, item in sorted(player.places[BAG].items())] + empty


def left(player: Player, kind: ItemDef, leaving: dict[int, int] | None = None) -> int:
    """How many more of its sort somebody can own, wherever they keep them."""
    mine = (item for place in player.places for item in place.values() if is_pack(item.kind) and name_of(item.kind) == name_of(kind))
    return MOST_PACKS - sum(item.id not in (leaving or {}) for item in mine)


def allowed(player: Player, incoming: list[tuple[ItemDef, int]], leaving: dict[int, int] | None = None) -> bool:
    for sort in ("bags", "backpacks"):
        new = [(kind, quantity) for kind, quantity in incoming if is_pack(kind) and name_of(kind) == sort]
        if new and sum(quantity for _, quantity in new) > left(player, new[0][0], leaving):
            return False
    return True


def spots(player: Player) -> list[int]:
    """Where more of them can go. There is room for as many as somebody can own."""
    return [n for n in range(1, 2 * MOST_PACKS + 1) if n not in player.places[PACKS]]


# --------------------------------------------------------------- moving them


def _repack(world, player: Player, things: list[Item], number: int) -> None:
    """Moves things into another one, in the same places if they are free there. The caller has made sure of the room."""
    bag, room = player.places[BAG], rooms(player)[number]
    for item in things:
        items.lift(player, item)
    for item in things:
        slot = number * SPREAD + item.slot % SPREAD
        if slot in bag or not has_slot(player, slot):
            slot = next(number * SPREAD + i for i in range(room) if number * SPREAD + i not in bag)
        items.put(world, player, item, BAG, slot)


def wear(world, player: Player, pack: Item) -> str | None:
    """Swaps it with the one they wear. Whatever is in either of them stays there."""
    old = player.places[WORN].get(BACKPACK)
    if old is pack:
        return None
    number = pack.slot if pack.place == PACKS else None
    mine, its = inside(player, 0), inside(player, number) if number else []
    if old is None and len(mine) + len(its) > min(pack.kind.room, SPREAD):
        return "Make some room in it first."  # for what is in the pockets
    items.lift(player, pack)
    if old:
        number = number or spots(player)[0]
        items.lift(player, old)
        items.put(world, player, old, PACKS, number)
    items.put(world, player, pack, WORN, BACKPACK)
    if old is None:
        _repack(world, player, mine + its, 0)
        return None
    for item in (*mine, *its):
        items.lift(player, item)
    for item in mine:
        items.put(world, player, item, BAG, number * SPREAD + item.slot)
    for item in its:
        items.put(world, player, item, BAG, item.slot % SPREAD)
    return None


def move(world, player: Player, pack: Item, place: int, slot: int) -> str | None:
    """Wears it, carries it next to the others, or stores it."""
    if place == WORN:
        return wear(world, player, pack)
    if place == DEPOT:
        if pack.place != DEPOT and inside(player, pack.slot if pack.place == PACKS else 0):
            return FILLED
        free = items.free_slots(player, DEPOT)
        if slot < 0 and (pack.place == DEPOT or not free):
            return None if pack.place == DEPOT else "Your depot is full."
        if slot >= 0 and slot not in free:
            return "Choose an empty slot."
        return _put(world, player, pack, DEPOT, free[0] if slot < 0 else slot)
    if pack.place == PACKS:
        return None
    number, its = spots(player)[0], inside(player, 0) if pack.place == WORN else []
    items.lift(player, pack)
    items.put(world, player, pack, PACKS, number)
    _repack(world, player, its, number)
    return None


def _put(world, player: Player, pack: Item, place: int, slot: int) -> None:
    items.lift(player, pack)
    items.put(world, player, pack, place, slot)


def tidy(world, player: Player) -> None:
    """After the content has changed: nothing should be in a slot that does not exist any more, as long as there are others."""
    for item in [item for _, item in sorted(player.places[BAG].items()) if is_pack(item.kind)]:
        _put(world, player, item, PACKS, spots(player)[0]) if spots(player) else None
    for item in [item for slot, item in sorted(player.places[BAG].items()) if not has_slot(player, slot)]:
        if free := items.free_slots(player):
            _put(world, player, item, BAG, free[0])
    for place in (BAG, DEPOT):
        _bundle(world, player, place)


def _bundle(world, player: Player, place: int) -> None:
    """Puts ammunition of a kind together into as few stacks as it takes."""
    started: list[Item] = []
    for item in [item for _, item in sorted(player.places[place].items()) if item.kind.slot == SLOTS[AMMO]]:
        for there in started:
            amount = min(item.quantity, there.kind.stack - there.quantity)
            if amount <= 0 or not there.stacks_with(item):
                continue
            whole = amount == item.quantity
            items.pass_lock(world, player, item, there)
            there.quantity += amount
            items.changed(world, player, there)
            items.reduce(world, player, item, amount)
            if whole:
                break
        else:
            started.append(item)
