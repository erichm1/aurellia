"""The store: things for crowns, which belong to an account and not to a character."""

import time

from . import achievements, items, packs
from . import protocol as p
from .content import ProductDef
from .creatures import Player
from .gear import BAG, DEPOT, Item

MOST_CROWNS = 10**9
MOST_BOOST_SECONDS = 30 * 86_400


def _room(player: Player, product: ProductDef) -> bool:
    """Whether everything fits into the backpack, or into free slots of the depot."""
    needed = sum(-(-quantity // max(1, kind.stack)) for kind, quantity in product.items)
    if not packs.allowed(player, list(product.items)):
        return False
    return items.fits(player, list(product.items)) or needed <= len(items.free_slots(player, DEPOT))


def buy(world, player: Player, key: str, price: int) -> str | None:
    """`price` is what they were shown, so that nobody pays more than they agreed to."""
    product = world.content.store.get(key)
    if product is None:
        return "The store does not have that any more."
    if price != product.price:
        return "The price has changed. Look again."
    if player.trade:
        return "Finish your trade first."
    if player.crowns < price:
        return f"That costs {price:,} crowns, and you have {player.crowns:,}."
    if not _room(player, product):
        return "Make some room in your backpack or depot first."
    now = time.time()
    if product.boost:
        kind, percent, seconds = product.boost
        old, until = player.boosts.get(kind, (0, 0.0))
        if until > now and old != percent:
            return f"Another boost of {old}% is still running. Wait until it is over."
        until = max(now, until) + seconds
        if until - now > MOST_BOOST_SECONDS:
            return "You already have that for a month to come."
    operation = world.journal.operation()
    change_crowns(world, player, -price, "STORE", operation, product=key)
    achievements.add_points(world, player, price)
    if product.boost:
        player.boosts[kind] = (percent, until)
        world.journal.boosts(player)
        player.sheet_changed = True
    place = BAG if items.fits(player, list(product.items)) else DEPOT
    for item, quantity in product.items:
        for item_id, amount in items.receive(world, player, Item(0, item, quantity), place):
            world.journal.log_item(operation, "STORE", item_id, item, amount, taker=player.id, product=key)
    where = " It is in your depot." if place == DEPOT and product.items else ""
    player.events.append((p.E_NOTE, f"You bought {product.name} for {price:,} crowns.{where}"))
    return None


def change_crowns(world, player: Player, amount: int, reason: str, operation: str, **detail) -> None:
    player.crowns += amount
    player.purse_changed = True
    world.journal.crowns(player, operation, amount, reason, detail)
