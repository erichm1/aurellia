"""Things lying on the ground: what monsters leave behind and what players drop.

What a monster leaves goes straight to whoever has earned it. Only what does not fit
into their backpack stays on the ground.

They only exist while the server runs. Whatever is on the ground when it stops
is gone, the same as if nobody had picked it up in time.
"""

from collections import defaultdict
from dataclasses import dataclass

from . import anvil, autosell, bestiary, hunt, items, ordeals, packs
from . import protocol as p
from .content import ItemDef, RankDef
from .creatures import VIEW_X, VIEW_Y, Monster, Player
from .gear import BAG, PACKS, Item
from .movement import distance
from .words import coins

RESERVED_SECONDS = 30  # the winner of a fight goes first
LOOT_SECONDS = 180
DROPPED_SECONDS = 300
BOSS_SECONDS = 600
MOST_STACKS = 60  # on one tile
CHUNK = 16
MOST_PIECES = 10  # of one kind of equipment from one monster


@dataclass(slots=True, eq=False)
class Stack:
    id: int
    item: Item | None  # None is gold
    quantity: int
    expires: float
    owner: int = 0
    owner_name: str = ""
    reserved_until: float = 0.0
    private: bool = False  # nobody but the owner ever sees it
    source: str = ""

    def visible_to(self, player: Player) -> bool:
        return not self.private or self.owner == player.id

    @property
    def key(self) -> str:
        return self.item.kind.key if self.item else "gold"


def listing(quantity: int, kind: ItemDef | Item | None) -> str:
    if kind is None:
        return coins(quantity)
    return kind.name if quantity == 1 else f"{quantity:,}x {kind.name}"


class Ground:
    def __init__(self, world):
        self.world = world
        self.piles: dict[tuple[int, int], list[Stack]] = {}
        self._by_chunk: defaultdict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
        self._last_id = 0
        self._next_sweep = 0.0

    def add(self, x: int, y: int, item: Item | None, quantity: int, seconds: float, **extra) -> None:
        self._last_id += 1
        self.piles.setdefault((x, y), []).append(Stack(self._last_id, item, quantity, self.world.now + seconds, **extra))
        self._changed((x, y))

    def _changed(self, tile: tuple[int, int]) -> None:
        chunk = self._by_chunk[tile[0] // CHUNK, tile[1] // CHUNK]
        if self.piles.get(tile):
            chunk.add(tile)
        else:
            self.piles.pop(tile, None)
            chunk.discard(tile)
        for player in self.world.players_near(*tile):
            player.piles_changed.add(tile)
            player.looking_changed |= player.looking == tile

    def sweep(self) -> None:
        """Clears away what has been lying around for too long."""
        now = self.world.now
        if now < self._next_sweep:
            return
        self._next_sweep = now + 1
        for tile, stacks in list(self.piles.items()):
            left = [stack for stack in stacks if stack.expires > now]
            if len(left) != len(stacks):
                self.piles[tile] = left
                self._changed(tile)

    def clear(self, gone) -> None:
        """Removes every pile on tiles for which `gone(x, y)` is true."""
        for tile in [tile for tile in self.piles if gone(*tile)]:
            self.piles[tile] = []
            self._changed(tile)

    def carry(self, gone, where) -> None:
        """Moves every pile on tiles for which `gone(x, y)` is true to the tile `where(x, y)`."""
        for tile in [tile for tile in self.piles if gone(*tile)]:
            stacks, self.piles[tile] = self.piles[tile], []
            self._changed(tile)
            there = where(*tile)
            self.piles.setdefault(there, []).extend(stacks)
            self._changed(there)

    def update_kinds(self, kinds: dict[str, ItemDef]) -> None:
        """The items were edited."""
        for tile, stacks in list(self.piles.items()):
            for stack in stacks:
                if stack.item:
                    stack.item.kind = kinds.get(stack.item.kind.key, stack.item.kind)
            self._changed(tile)

    # ------------------------------------------------------------------ view

    def look_around(self, player: Player) -> None:
        """Call when a player has moved: looks again at piles that may have come into view or left it."""
        if player.looking and distance(player.x, player.y, *player.looking) > 1:
            player.looking, player.looking_changed = None, True
        player.piles_changed.update(player.pile_icons)
        if self.piles:
            for cx in range((player.x - VIEW_X) // CHUNK, (player.x + VIEW_X) // CHUNK + 1):
                for cy in range((player.y - VIEW_Y) // CHUNK, (player.y + VIEW_Y) // CHUNK + 1):
                    player.piles_changed |= self._by_chunk.get((cx, cy), set())

    def take_changes(self, player: Player) -> list[tuple[int, int, str | None]]:
        """Piles that look different to this player than what the client was last told."""
        changes = []
        for tile in player.piles_changed:
            icon = self._icon(player, tile)
            if icon != player.pile_icons.get(tile):
                changes.append((*tile, icon))
                if icon:
                    player.pile_icons[tile] = icon
                else:
                    del player.pile_icons[tile]
        player.piles_changed = set()
        return changes

    def _icon(self, player: Player, tile: tuple[int, int]) -> str | None:
        """What a pile looks like to somebody: one item, or a bag for several."""
        if abs(tile[0] - player.x) > VIEW_X or abs(tile[1] - player.y) > VIEW_Y:
            return None
        stacks = [s for s in self.piles.get(tile, ()) if s.visible_to(player)]
        if not stacks:
            return None
        return stacks[0].key if len(stacks) == 1 else "bag"

    def contents(self, player: Player, tile: tuple[int, int]) -> list[tuple]:
        return [(s.id, s.key, s.quantity, s.item.tier if s.item else 0, s.item.craft if s.item else None) for s in self.piles.get(tile, ()) if s.visible_to(player)]

    def look(self, player: Player, x: int, y: int) -> str | None:
        if distance(player.x, player.y, x, y) > 1:
            return "Too far away."
        player.looking, player.looking_changed = (x, y), True
        return None

    # ----------------------------------------------------------- pick up, drop

    def take(self, player: Player, x: int, y: int, stack_id: int = 0) -> str | None:
        """One stack, or with 0 everything that can be taken."""
        if distance(player.x, player.y, x, y) > 1:
            return "Too far away."
        return self._take(player, [(x, y)], [stack_id] if stack_id else [])

    def gather(self, player: Player) -> str | None:
        """Everything within one step."""
        tiles = [(player.x + dx, player.y + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        return self._take(player, [tile for tile in tiles if tile in self.piles], [])

    def auto_loot(self, player: Player, x: int, y: int) -> None:
        """Gives somebody their part of what a monster has just left, wherever they are. They have been told already what it is.
        The computer's players choose for themselves what is worth carrying."""
        if player.cpu:
            return
        mine = [stack.id for stack in self.piles.get((x, y), ()) if stack.source and stack.owner == player.id]
        if mine and (problem := self._take(player, [(x, y)], mine, quiet=True)):
            player.events.append((p.E_HINT, problem))

    def _take(self, player: Player, tiles, wanted: list[int], quiet: bool = False) -> str | None:
        """`wanted` are the numbers of stacks, or nothing for all of them. `quiet` leaves out what they got."""
        world, now = self.world, self.world.now
        operation, got, sold, problem = world.journal.operation(), [], [], None
        for tile in tiles:
            for stack in list(self.piles.get(tile, ())):
                if wanted and stack.id not in wanted or not stack.visible_to(player):
                    continue
                if stack.owner not in (0, player.id) and stack.reserved_until > now:
                    problem = f"This belongs to {stack.owner_name} for {round(stack.reserved_until - now) or 1} more seconds."
                    continue
                before = stack.quantity
                if stack.item is None:
                    stack.quantity -= min(before, items.MAX_GOLD - player.gold)
                    items.change_gold(world, player, before - stack.quantity, "LOOT" if stack.source else "PICKUP", operation)
                else:
                    if stack.source and (paid := autosell.on_the_way(world, player, stack.item, before, stack.source, operation)):
                        sold.append((before, stack.item, paid))
                        hunt.note(world, player, "loot", paid, "found", stack.item.kind.key, before)
                        self.piles[tile].remove(stack)
                        self._changed(tile)
                        continue
                    kind, stack.item.quantity = stack.item.kind, before
                    known = stack.item.id
                    reason = "LOOT" if stack.source else "PICKUP"
                    went = items.receive(world, player, stack.item)
                    if stack.item.owner != player.id and stack.item.quantity > 0 and autosell.make_room(world, player):
                        went += items.receive(world, player, stack.item)
                    for item_id, amount in went:
                        world.journal.log_item(operation, reason, item_id, kind, amount, taker=player.id, source=stack.source or known)
                    stack.quantity = max(0, stack.item.quantity) if stack.item.owner != player.id else 0
                    if stack.quantity:
                        problem = items.no_room(player, kind)
                if stack.quantity < before:
                    taken = before - stack.quantity
                    got.append(listing(taken, stack.item))
                    if stack.source:
                        hunt.note(world, player, "loot", taken * (kind.value if stack.item else 1), "found", kind.key if stack.item else "gold", taken)
                    if not stack.quantity:
                        self.piles[tile].remove(stack)
                    self._changed(tile)
        if sold:
            what = ", ".join(listing(quantity, item) for quantity, item, _ in sold)
            player.events.append((p.E_NOTE, f"Auto sell: {what} for {coins(sum(paid for _, _, paid in sold))}."))
        if got:
            autosell.make_room(world, player)
        if got and not quiet:
            player.events.append((p.E_NOTE, f"You took {', '.join(got)}."))
        elif problem is None and not sold and not got:
            return "There is nothing to take here." if not wanted else "It is gone."
        return problem

    def drop(self, player: Player, item_id: int, quantity: int) -> str | None:
        """Puts something at the player's feet, for anyone to take."""
        world, item = self.world, items.find(player, item_id)
        if item is None or item.place not in (BAG, PACKS):
            return items.GONE
        if not packs.loose(player, item):
            return packs.FILLED
        if items.is_locked(player, item):
            return items.LOCKED
        tile = player.x, player.y
        if len(self.piles.get(tile, ())) >= MOST_STACKS:
            return "There is no more room on the ground here."
        amount = quantity if 0 < quantity < item.quantity else item.quantity
        world.journal.log_item(world.journal.operation(), "DROP", item.id, item.kind, -amount, giver=player.id)
        if item.test:
            items.reduce(world, player, item, amount)
            return "Test items vanish when you drop them."
        if amount == item.quantity:
            items.destroy(world, player, item)
            item.owner = 0
        else:
            items.reduce(world, player, item, amount)
            item = item.part(0, amount)
        self.add(*tile, item, amount, DROPPED_SECONDS)
        return None

    # ------------------------------------------------------------------ loot

    def leave_loot(self, monster: Monster, winners: list[tuple[Player, RankDef | None, int]]) -> dict[int, list[tuple]]:
        """An ordinary monster leaves one pile, which its main opponent may take first, whatever their rank.

        A boss leaves everybody their own, depending on the rank they earned.
        Returns how many of what each one got, by player id.
        """
        world = self.world
        kind = world.content.monsters.get(monster.kind.key, monster.kind)  # the loot may have been edited since it appeared
        strain = monster.strain
        source = monster.level + (strain.item_levels if strain else world.content.workshop.rarity.boss_levels if monster.boss else 0)
        everything = {}
        for player, rank, number in winners:
            rate = world.rate_for(player, "LOOT") * (strain.loot if strain else rank.loot if rank else 1)
            rate *= bestiary.bonus(world, player, kind, "LOOT") * ordeals.better(world, player)
            purse = world.rate_for(player, "LOOT") * (strain.gold if strain else rank.gold if rank else 1)
            extra = {
                "owner": player.id, "owner_name": player.name, "private": monster.boss, "source": kind.key,
                "reserved_until": world.now + (BOSS_SECONDS if monster.boss else RESERVED_SECONDS),
            }  # fmt: skip
            seconds = BOSS_SECONDS if monster.boss else LOOT_SECONDS
            found = everything[player.id] = []
            gold = round(world.rng.randint(*kind.gold) * purse)
            if gold:
                self.add(monster.x, monster.y, None, gold, seconds, **extra)
                found.append((gold, None))
            for loot in kind.loot:
                if monster.boss and loot.rank > number:
                    continue
                # A rate can lift a chance above certainty; the rest is a chance of one more.
                chance = loot.chance * rate
                times = int(chance) + (world.rng.random() < chance % 1)
                quantity = sum(world.rng.randint(*loot.quantity) for _ in range(min(times, 100)))
                if anvil.can_be_rare(loot.item):  # each one turns out differently
                    for _ in range(min(quantity, MOST_PIECES)):
                        rolls = world.content.workshop.rarity.boss_rolls + (rank.rolls if rank else 0) if monster.boss else strain.rolls if strain else 1
                        thing = Item(0, loot.item, 1, craft=anvil.roll(world, loot.item, rolls, source))
                        self.add(monster.x, monster.y, thing, 1, seconds, **extra)
                        found.append((1, thing))
                elif quantity:
                    self.add(monster.x, monster.y, Item(0, loot.item, quantity), quantity, seconds, **extra)
                    found.append((quantity, loot.item))
            words = ", ".join(listing(*row) for row in found)
            player.events.append((p.E_NOTE, f"{monster.name}: {words or 'nothing'}."))
        return everything
