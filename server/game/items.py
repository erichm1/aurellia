"""What players own: moving, wearing, using, buying and selling items, and gold.

Every function that a player triggers returns why it could not be done, or None.
Each one first checks everything and only then changes anything.
"""

from collections import Counter

from . import combat, exercise, hunt, packs, pets
from .content import SLOTS, ItemDef
from .creatures import Npc, Player
from .gear import AMMO, BACKPACK, BAG, DEPOT, MAIN_HAND, OFF_HAND, PACKS, WORN, Item, improved, refits, unusable
from .movement import distance
from .words import coins

DEPOT_ROOM = 120
MAX_GOLD = 10**15  # still exact in the client's numbers
TALK_RANGE = 3
MOST_AT_ONCE = 1000  # items bought in one go
GONE = "You no longer have that."
FULL = "Your backpack is full."
LOCKED = "It is locked. Unlock it first."
MOST_LOCKED = 1000


# ------------------------------------------------------------- bookkeeping


def find(player: Player, item_id: int) -> Item | None:
    return next((place[slot] for place in player.places for slot in place if place[slot].id == item_id), None)


def changed(world, player: Player, item: Item) -> None:
    player.items_changed[item.id] = item
    world.journal.item(item)


def put(world, player: Player, item: Item, place: int, slot: int) -> None:
    item.owner, item.place, item.slot = player.id, place, slot
    player.places[place][slot] = item
    player.gear_changed |= place == WORN
    changed(world, player, item)


def lift(player: Player, item: Item) -> None:
    """Takes an item out of its slot. The caller puts it somewhere else or destroys it."""
    del player.places[item.place][item.slot]
    player.gear_changed |= item.place == WORN


def destroy(world, player: Player, item: Item) -> None:
    lift(player, item)
    player.items_changed[item.id] = None
    world.journal.gone(item)
    if is_locked(player, item):
        _set_lock(world, player, item, False)


def reduce(world, player: Player, item: Item, amount: int) -> None:
    if amount >= item.quantity:
        destroy(world, player, item)
    else:
        item.quantity -= amount
        changed(world, player, item)


# ------------------------------------------------------------------- locking


def is_locked(player: Player, item: Item) -> bool:
    """Locked things stay with their owner: they are not sold, dropped, traded, spent or melted until they are unlocked."""
    return item.id in player.autosell.locked


def _set_lock(world, player: Player, item: Item, on: bool) -> None:
    (player.autosell.locked.add if on else player.autosell.locked.discard)(item.id)
    player.autosell_changed = True
    world.journal.autosell(player)


def pass_lock(world, player: Player, item: Item, there: Item) -> None:
    """Call before a stack goes into another: if it was locked, that one is from now on."""
    if is_locked(player, item) and not is_locked(player, there):
        _set_lock(world, player, there, True)


def lock(world, player: Player, ids: tuple[int, ...], on: bool) -> str | None:
    """Locks or unlocks things, wherever they are: worn, carried or in the depot."""
    if player.trade:
        return "Finish your trade first."
    for item_id in ids:
        if item := find(player, item_id):
            if on and len(player.autosell.locked) >= MOST_LOCKED:
                return f"You can lock {MOST_LOCKED} things at most."
            _set_lock(world, player, item, on)
    return None


def room(player: Player, place: int = BAG) -> int:
    if place == DEPOT:
        return DEPOT_ROOM
    return sum(packs.rooms(player).values())


def free_slots(player: Player, place: int = BAG) -> list[int]:
    taken = player.places[place]
    return [slot for slot in (range(DEPOT_ROOM) if place == DEPOT else packs.slots(player)) if slot not in taken]


def fits(player: Player, incoming: list[tuple[ItemDef, int]], leaving: dict[int, int] | None = None) -> bool:
    """Whether the inventory has room, once `leaving` (item id: quantity) is gone."""
    leaving = leaving or {}
    if not packs.allowed(player, incoming, leaving):
        return False
    if not leaving and sum(-(-quantity // kind.stack) for kind, quantity in incoming) <= room(player) - len(player.places[BAG]):
        return True  # without looking through everything they carry
    size, taken = room(player) - sum(pack.kind.room for pack in player.places[PACKS].values() if pack.id in leaving), 0
    spare: Counter[str] = Counter()  # room left in stacks that stay, by kind
    for slot, item in player.places[BAG].items():
        left = item.quantity - leaving.get(item.id, 0)
        if left > 0:
            taken += 1
            if not item.test:
                spare[item.kind.key] += max(0, item.kind.stack - left)
    wanted: Counter[str] = Counter()
    kinds = {}
    for kind, quantity in incoming:
        if packs.is_pack(kind):
            continue  # they are carried next to the others
        wanted[kind.key] += quantity
        kinds[kind.key] = kind
    needed = sum(-(-max(0, quantity - spare[key]) // kinds[key].stack) for key, quantity in wanted.items())
    return needed <= max(0, size - taken)


def no_room(player: Player, kind: ItemDef, quantity: int = 1) -> str:
    """Why something does not fit."""
    if packs.is_pack(kind) and packs.left(player, kind) < quantity:
        return f"You can own {packs.MOST_PACKS} {packs.name_of(kind)} at most."
    return FULL


def receive(world, player: Player, item: Item, place: int = BAG) -> list[tuple[int, int]]:
    """Put an item nobody owns yet into the first places it fits: started stacks, then free slots.

    Returns (item id, quantity) for each place it went to. Whatever did not fit is left in `item.quantity`.
    """
    went = []
    for slot in sorted(player.places[place]):
        there = player.places[place][slot]
        amount = min(item.quantity, there.kind.stack - there.quantity)
        if there.stacks_with(item) and amount > 0:
            there.quantity += amount
            item.quantity -= amount
            changed(world, player, there)
            went.append((there.id, amount))
    free = free_slots(player, place)
    if place == BAG:
        free = packs.best_first(player, item.kind, free)
    if packs.is_pack(item.kind):
        place, free = (PACKS, packs.spots(player)) if place == BAG else (place, free)
        free = free[: max(0, packs.left(player, item.kind))]
    for slot in free:
        if item.quantity <= 0:
            break
        amount = min(item.quantity, max(1, item.kind.stack))
        whole = amount == item.quantity and item.id  # keep its identity if it can move in one piece
        part = item if whole else item.part(world.journal.new_id(), amount)
        put(world, player, part, place, slot)
        if place == BAG and item.kind.slot:
            player.unseen.add(part.id)
        went.append((part.id, amount))
        if whole:
            return went
        item.quantity -= amount
    if item.id and item.quantity <= 0:  # it was merged into other stacks
        world.journal.gone(item)
    return went


def spare(player: Player, kind: ItemDef) -> int:
    """How many somebody carries and could give away. Neither test items nor anything they have improved or locked count."""
    return sum(item.quantity for item in packs.carried(player) if _spare(player, item, kind))


def _spare(player: Player, item: Item, kind: ItemDef) -> bool:
    return item.kind is kind and not item.test and not item.improved and not is_locked(player, item)


def spend(world, player: Player, kind: ItemDef, amount: int, operation: str, reason: str, **detail) -> None:
    """Takes items out of the backpack for good, small stacks first. Check `spare` before."""
    for item in sorted((i for i in packs.carried(player) if _spare(player, i, kind)), key=lambda i: i.quantity):
        part = min(amount, item.quantity)
        if part <= 0:
            return
        amount -= part
        world.journal.log_item(operation, reason, item.id, kind, -part, giver=player.id, **detail)
        reduce(world, player, item, part)


def reward(world, player: Player, gold: int, things: tuple[tuple[ItemDef, int], ...], reason: str, **detail) -> str | None:
    """Gold and items out of nowhere: all of it, or nothing and the reason why."""
    if not fits(player, list(things)):
        return "Make some room in your backpack first."
    if player.gold + gold > MAX_GOLD:
        return "You cannot carry that much gold."
    operation = world.journal.operation()
    change_gold(world, player, gold, reason, operation)
    for kind, quantity in things:
        for item_id, amount in receive(world, player, Item(0, kind, quantity)):
            world.journal.log_item(operation, reason, item_id, kind, amount, taker=player.id, **detail)
    return None


def change_gold(world, player: Player, amount: int, reason: str, operation: str, purse: str = "GOLD") -> None:
    if not amount:
        return
    if purse == "GOLD":
        player.gold += amount
    else:
        player.bank += amount
    player.purse_changed = True
    world.journal.purse(player)
    world.journal.log_gold(operation, player, purse, amount, reason)


# ------------------------------------------------------------------ wearing


@refits
def equip(world, player: Player, item: Item, quantity: int = 0) -> str | None:
    kind = item.kind
    if not kind.slot:
        return "You cannot wear that."
    if problem := unusable(player.level, player.vocation, improved(item, player.workshop)):
        return problem
    if packs.is_pack(kind):
        return packs.wear(world, player, item)
    slot = SLOTS.index(kind.slot)
    worn = player.places[WORN]
    old = worn.get(slot)
    if old is item:
        return None
    whole = not 0 < quantity < item.quantity
    if old and old.stacks_with(item) and kind.stack > 1:  # more of the same arrows
        amount = min(item.quantity if whole else quantity, kind.stack - old.quantity)
        if amount <= 0:
            return "That stack is full."
        pass_lock(world, player, item, old)
        old.quantity += amount
        changed(world, player, old)
        reduce(world, player, item, amount)
        return None
    if old and not whole:
        return "Take off what you are wearing first."

    # A two-handed weapon and something in the other hand exclude each other.
    also = None
    main = worn.get(MAIN_HAND)
    if kind.two_handed:
        also = worn.get(OFF_HAND)
    elif slot == OFF_HAND and main and main.kind.two_handed:
        also = main
    from_bag = item.place == BAG and whole
    count = len(player.places[BAG]) - (from_bag and not old) + (also is not None)
    if also and count > room(player):
        return "Make some room in your backpack first."

    if whole:
        place, place_slot = item.place, item.slot
        lift(player, item)
        if old:
            lift(player, old)
            put(world, player, old, place, place_slot)
        put(world, player, item, WORN, slot)
    else:
        reduce(world, player, item, quantity)
        put(world, player, item.part(world.journal.new_id(), quantity), WORN, slot)
    if also:
        lift(player, also)
        put(world, player, also, BAG, free_slots(player)[0])
    return None


# ------------------------------------------------------------------- moving


def near_depot(world, player: Player) -> bool:
    return any((player.x + dx, player.y + dy) in world.tiles.depots for dx in (-1, 0, 1) for dy in (-1, 0, 1))


@refits
def move(world, player: Player, item_id: int, place: int, slot: int, quantity: int) -> str | None:
    """Move, merge, split or swap. Slot -1 picks one, quantity 0 means all of it."""
    item = find(player, item_id)
    if item is None:
        return GONE
    if DEPOT in (item.place, place) and not near_depot(world, player):
        return "Stand next to a depot chest first."
    if packs.is_pack(item.kind) and place != WORN:
        return packs.move(world, player, item, place, slot)
    if place == PACKS:  # into that one, wherever there is room
        inside = [free for free in free_slots(player) if free // packs.SPREAD == slot]
        if not inside:
            return "There is no more room in it."
        if item.place == BAG and item.slot // packs.SPREAD == slot:
            return None
        place, slot = BAG, inside[0]
    if place == WORN:
        return equip(world, player, item, quantity)
    amount = quantity if 0 < quantity < item.quantity else item.quantity
    whole = amount == item.quantity
    target = player.places[place]
    if slot < 0:
        if item.place == place:
            return None
        started = [s for s, there in sorted(target.items()) if there.stacks_with(item) and there.quantity + amount <= item.kind.stack]
        free = started or (packs.best_first(player, item.kind, free_slots(player)) if place == BAG else free_slots(player, place))
        if not free:
            return "Your depot is full." if place == DEPOT else FULL
        slot = free[0]
    there = target.get(slot)
    if there is item:
        return None
    if there is None and not (packs.has_slot(player, slot) if place == BAG else slot < DEPOT_ROOM):
        return "There is no such slot."

    if there and there.stacks_with(item) and item.kind.stack > 1:
        amount = min(amount, item.kind.stack - there.quantity)
        if amount <= 0:
            return "That stack is full."
        pass_lock(world, player, item, there)
        there.quantity += amount
        changed(world, player, there)
        reduce(world, player, item, amount)
        return None
    if there:
        if not whole:
            return "Choose an empty slot."
        if item.place == WORN:
            return equip(world, player, there) if SLOTS.index(there.kind.slot or "HEAD") == item.slot else "Choose an empty slot."
        source, source_slot = item.place, item.slot
        lift(player, item)
        lift(player, there)
        put(world, player, item, place, slot)
        put(world, player, there, source, source_slot)
        return None
    if whole:
        lift(player, item)
        put(world, player, item, place, slot)
    else:
        reduce(world, player, item, amount)
        part = item.part(world.journal.new_id(), amount)
        put(world, player, part, place, slot)
        if is_locked(player, item):
            _set_lock(world, player, part, True)
    return None


# -------------------------------------------------------------------- using


@refits
def use(world, player: Player, key: str, spot: tuple[int, int] | None) -> str | None:
    """Drink a potion, use a rune, or put a piece of equipment on or take it off."""
    kind = world.content.items.get(key)
    if kind is None:
        return "There is no such item."
    carried = sorted((i for i in (*player.places[BAG].values(), *player.places[PACKS].values()) if i.kind is kind), key=lambda i: (tuple(-n for n in i.quality), i.quantity, i.slot))
    if kind.slot:
        if carried:
            return equip(world, player, carried[0])
        worn = player.places[WORN].get(SLOTS.index(kind.slot))
        if worn and worn.kind is kind:
            return move(world, player, worn.id, BAG, -1, 0)
    if not carried:
        return f"You have no {kind.name}."
    if pet := next((pet for pet in world.content.workshop.pets.values() if pet.item is kind), None):
        return pets.adopt(world, player, pet)
    if kind.exercise:
        dummy = world.monster_at.get(spot) if spot else None
        if spot and not (dummy and dummy.kind.exercise):
            return "Use it on an exercise dummy."
        return exercise.begin(world, player, kind, dummy)
    if kind.use is None:
        return "You cannot use that."
    if problem := unusable(player.level, player.vocation, kind) or combat.perform(world, player, kind.use, spot):
        return problem
    world.journal.consumed(player, carried[0], 1)
    hunt.spent(world, player, kind)
    reduce(world, player, carried[0], 1)
    return None


@refits
def spend_ammo(world, player: Player) -> None:
    item = player.places[WORN][AMMO]
    world.journal.consumed(player, item, 1)
    hunt.spent(world, player, item.kind)
    last = item.quantity == 1
    reduce(world, player, item, 1)
    if last:
        reload(world, player, item.kind)


def reload(world, player: Player, before: ItemDef | None = None) -> bool:
    """Puts on ammunition from the backpack: more of what there was before, or else the best there is."""
    weapon = player.places[WORN].get(MAIN_HAND)
    if weapon is None or not weapon.kind.ammo or player.trade:
        return False
    fitting = [
        item for item in packs.carried(player)
        if item.kind.slot == SLOTS[AMMO] and item.kind.ammo == weapon.kind.ammo and not unusable(player.level, player.vocation, item.kind)
    ]  # fmt: skip
    if not fitting:
        return False
    return equip(world, player, max(fitting, key=lambda i: (i.kind is before, i.kind.attack, -i.quantity))) is None


# ------------------------------------------------------------- shop and bank


def npc_nearby(world, player: Player, npc_id: int) -> Npc | str:
    npc = next((c for c in player.known if c.id == npc_id), None)
    if not isinstance(npc, Npc):
        return "They are gone."
    if distance(player.x, player.y, npc.x, npc.y) > TALK_RANGE:
        return f"Come closer to {npc.name}."
    return npc


def describe_npc(npc: Npc) -> dict:
    kind = npc.kind
    return {
        "id": npc.id, "name": npc.name, "greeting": kind.greeting, "bank": kind.bank, "buys": kind.buys,
        "smith": kind.smith, "enchanter": kind.enchanter,
        "sells": [(item.key, price) for item, price in kind.sells],
    }  # fmt: skip


def buy(world, player: Player, npc_id: int, key: str, quantity: int) -> str | None:
    npc = npc_nearby(world, player, npc_id)
    if isinstance(npc, str):
        return npc
    kind, price = next(((kind, price) for kind, price in npc.kind.sells if kind.key == key), (None, 0))
    if kind is None:
        return f"{npc.name} does not sell that."
    quantity = max(1, min(quantity, MOST_AT_ONCE))
    if price * quantity > player.gold:
        return f"That costs {coins(price * quantity)}, and you carry {coins(player.gold)}."
    if not fits(player, [(kind, quantity)]):
        return no_room(player, kind, quantity)
    operation = world.journal.operation()
    change_gold(world, player, -price * quantity, "NPC_BUY", operation)
    for item_id, amount in receive(world, player, Item(0, kind, quantity)):
        world.journal.log_item(operation, "NPC_BUY", item_id, kind, amount, taker=player.id, npc=npc.kind.key)
    return None


def sell(world, player: Player, npc_id: int, item_id: int, quantity: int) -> str | None:
    """Merchants take everything, but pay for the plain thing, whatever it has become: nobody earns by improving things for them."""
    npc = npc_nearby(world, player, npc_id)
    if isinstance(npc, str):
        return npc
    item = find(player, item_id)
    if item is None or item.place not in (BAG, PACKS):
        return GONE
    if not packs.loose(player, item):
        return packs.FILLED
    if not npc.kind.buys or not item.kind.value:
        return f"{npc.name} does not want that."
    if is_locked(player, item):
        return LOCKED
    if item.test:
        return "Test items cannot be sold."
    amount = quantity if 0 < quantity < item.quantity else item.quantity
    if player.gold + item.kind.value * amount > MAX_GOLD:
        return "You cannot carry that much gold."
    operation = world.journal.operation()
    world.journal.log_item(operation, "NPC_SELL", item.id, item.kind, -amount, giver=player.id, npc=npc.kind.key)
    reduce(world, player, item, amount)
    change_gold(world, player, item.kind.value * amount, "NPC_SELL", operation)
    return None


def bank(world, player: Player, npc_id: int, amount: int) -> str | None:
    """Positive puts gold into the bank, negative takes it out."""
    npc = npc_nearby(world, player, npc_id)
    if isinstance(npc, str):
        return npc
    if not npc.kind.bank:
        return f"{npc.name} is not a banker."
    if amount > player.gold:
        return "You do not carry that much gold."
    if -amount > player.bank:
        return "You do not have that much in the bank."
    if max(player.bank + amount, player.gold - amount) > MAX_GOLD:
        return "That is more gold than anyone can hold."
    operation = world.journal.operation()
    change_gold(world, player, -amount, "BANK", operation)
    change_gold(world, player, amount, "BANK", operation, "BANK")
    return None


# -------------------------------------------------------------------- staff


@refits
def grant(world, player: Player, kind: ItemDef, quantity: int, test: bool, actor: str, tier: int = 0) -> int:
    """Staff hand something out: into the backpack, then the depot. Returns how much found room."""
    operation, left = world.journal.operation(), Item(0, kind, quantity, test=test, tier=tier)
    detail = {"by": actor} | ({"test": True} if test else {}) | ({"tier": tier} if tier else {})
    for place in (BAG, DEPOT):
        for item_id, amount in receive(world, player, left, place) if left.quantity else ():
            world.journal.log_item(operation, "STAFF", item_id, kind, amount, taker=player.id, **detail)
    return quantity - left.quantity


@refits
def confiscate(world, player: Player, item: Item, quantity: int, actor: str) -> int:
    """Staff take something away for good. Quantity 0 means all of it."""
    amount = quantity if 0 < quantity < item.quantity else item.quantity
    world.journal.log_item(world.journal.operation(), "STAFF", item.id, item.kind, -amount, giver=player.id, by=actor)
    reduce(world, player, item, amount)
    return amount


# -------------------------------------------------------------------- start


@refits
def give_kit(world, player: Player) -> None:
    """What a new character owns. Equipment goes straight on."""
    operation = world.journal.operation()
    for key, quantity in player.vocation.starting_items:
        kind = world.content.items.get(key)
        if kind is None:
            continue
        for item_id, amount in receive(world, player, Item(0, kind, quantity)):
            world.journal.log_item(operation, "START", item_id, kind, amount, taker=player.id)
            item = find(player, item_id)
            if kind.slot and SLOTS.index(kind.slot) not in player.places[WORN]:
                equip(world, player, item)
    world.journal.kit(player)
