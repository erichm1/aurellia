"""Selling many things at once, and by itself what players have put on their list.

Either whenever they talk to a merchant, for the full price, or at once when
they pick up what monsters leave, for part of it: whoever fetches it wants to
live as well. How much that is, staff decide. It never touches what is worn,
improved, rare or locked, or what a quest under way asks for. And nothing here
ever sells what is better than what they wear, see outfit.finds.

Full backpacks are another matter, see make_room: then everything that is not
locked and not better than what they wear goes, for the same part of the price.
"""

from . import items, outfit, packs, quests
from . import protocol as p
from .content import ItemDef
from .creatures import AutoSell, Npc, Player
from .gear import AMMO, BACKPACK, BAG, SLOTS, Item
from .words import coins

OFF, MERCHANT, AT_ONCE = range(3)  # the modes
MOST_KEYS = 200


def load(stored: dict) -> AutoSell:
    return AutoSell(stored.get("mode", OFF), stored.get("common", False), set(stored.get("keys", ())), stored.get("wear", True), set(stored.get("locked", ())), stored.get("full", True), stored.get("show", True))


def change(world, player: Player, mode: int, common: bool, key: str, on: bool, full: bool | None = None) -> str | None:
    """Sets how it works, and puts one kind of item on the list or takes it off. An empty key leaves the list as it is."""
    mine = player.autosell
    if key and on:
        kind = world.content.items.get(key)
        if kind is None or not kind.value:
            return "No merchant buys that."
        if len(mine.keys) >= MOST_KEYS:
            return f"There is room for {MOST_KEYS} things on the list."
        mine.keys.add(key)
    elif key:
        mine.keys.discard(key)
    mine.mode, mine.common, mine.full = mode, common, mine.full if full is None else full
    player.autosell_changed = True
    world.journal.autosell(player)
    return None


def _wants(player: Player, kind: ItemDef) -> bool:
    if kind.key in player.autosell.keys:
        return True
    return player.autosell.common and bool(kind.slot) and SLOTS.index(kind.slot) not in (AMMO, BACKPACK)


def _sells(world, player: Player, item: Item) -> bool:
    if items.is_locked(player, item):
        return False
    if not _wants(player, item.kind) or not item.kind.value or item.test or item.improved and item.kind.key not in player.autosell.keys:
        return False
    if item.tier or item.enchants or item.plus or item.stage or item.gems or item.rarity > 1:
        return False
    return not quests.needs(world, player, item.kind.key)


def on_the_way(world, player: Player, item: Item, quantity: int, source: str, operation: str) -> int:
    """Sells what they are about to pick up. Returns the gold, or 0 if it goes into the backpack instead."""
    if player.autosell.mode != AT_ONCE or not world.auto_sell_percent or not _sells(world, player, item):
        return 0
    if outfit.is_find(player, item):
        return 0
    gold = max(1, item.kind.value * quantity * world.auto_sell_percent // 100)
    if player.gold + gold > items.MAX_GOLD:
        return 0
    world.journal.log_item(operation, "LOOT", item.id, item.kind, quantity, taker=player.id, source=source)
    world.journal.log_item(operation, "NPC_SELL", item.id, item.kind, -quantity, giver=player.id, npc="")
    items.change_gold(world, player, gold, "NPC_SELL", operation)
    return gold


def make_room(world, player: Player) -> bool:
    """If their backpacks are full, sells everything in them on the spot, whatever it is, except what is locked,
    what is better than what they wear, exercise weapons, and what their cavebot needs to go on. What nobody can sell stays too: test items, and what has no price. Returns whether anything went."""
    if not player.autosell.full or not world.auto_sell_percent or player.cpu or player.hauls or player.trade or items.free_slots(player):
        return False
    if player.autosell.wear:  # what they have just found may be better than what they wear
        outfit.look(world, player, [item for item in player.carried() if item.id in player.unseen])
    operation, before, sold = world.journal.operation(), player.gold, 0
    keeps, finds = dict(player.keeps), {item.id for item in outfit.finds(player)}
    for item in list(player.places[BAG].values()):
        kept = min(item.quantity, keeps.get(item.kind.key, 0))
        amount = item.quantity - kept
        if not amount:
            keeps[item.kind.key] -= kept
            continue
        gold = max(1, item.kind.value * amount * world.auto_sell_percent // 100)
        if not item.kind.value or item.kind.exercise or item.test or item.id in finds or items.is_locked(player, item) or player.gold + gold > items.MAX_GOLD:
            continue
        if kept:
            keeps[item.kind.key] -= kept
        sold += amount
        world.journal.log_item(operation, "NPC_SELL", item.id, item.kind, -amount, giver=player.id, npc="")
        items.reduce(world, player, item, amount)
        items.change_gold(world, player, gold, "NPC_SELL", operation)
    if sold:
        player.events.append((p.E_NOTE, f"Your backpacks were full: sold {sold:,} {'thing' if sold == 1 else 'things'} for {coins(player.gold - before)}."))
    return bool(sold)


def batch(world, player: Player, npc_id: int, ids: tuple[int, ...], everything: bool = False) -> str | None:
    """Sells all of these to a merchant, except what is locked or better than what they wear and, unless they want it all gone, what a quest under way asks for."""
    npc = items.npc_nearby(world, player, npc_id)
    if isinstance(npc, str):
        return npc
    if not npc.kind.buys:
        return f"{npc.name} does not buy anything."
    before, sold, kept, locked, better, charged, problem = player.gold, 0, 0, 0, 0, 0, None
    finds = {item.id for item in outfit.finds(player)}
    for item_id in dict.fromkeys(ids):
        item = items.find(player, item_id)
        if item is None:
            continue  # gone since they looked
        quantity = item.quantity
        if items.is_locked(player, item):
            locked += 1
        elif item_id in finds:
            better += 1
        elif item.kind.exercise:  # bought with crowns: they are only ever sold one by one
            charged += 1
        elif not everything and quests.needs(world, player, item.kind.key):
            kept += 1
        elif trouble := items.sell(world, player, npc_id, item_id, 0):
            problem = trouble
        else:
            sold += quantity
    if sold:
        player.events.append((p.E_NOTE, f"Sold {sold} {'thing' if sold == 1 else 'things'} for {coins(player.gold - before)}."))
    if kept:
        player.events.append((p.E_NOTE, "You kept what a quest still asks for."))
    if locked:
        player.events.append((p.E_NOTE, "You kept what you have locked."))
    if charged:
        player.events.append((p.E_NOTE, "You kept your exercise weapons."))
    if better:
        player.events.append((p.E_NOTE, "You kept what is better than what you wear."))
    return problem


def visit(world, player: Player, npc: Npc) -> None:
    """They talk to somebody. If it is a merchant, everything on the list goes."""
    if player.autosell.mode == OFF or not npc.kind.buys or player.trade:
        return
    before, sold, finds = player.gold, 0, {item.id for item in outfit.finds(player)}
    for item in packs.carried(player):
        quantity = item.quantity
        if item.id not in finds and _sells(world, player, item) and items.sell(world, player, npc.id, item.id, 0) is None:
            sold += quantity
    if sold:
        player.events.append((p.E_NOTE, f"Auto sell: {sold} {'thing' if sold == 1 else 'things'} for {coins(player.gold - before)}."))
