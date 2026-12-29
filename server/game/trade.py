"""Safe trading between two players.

Both sides see both offers and accept exactly what is on the table: accepting
names the version of the offers it saw, and any change takes back both
acceptances. Items stay with their owner until the moment they change hands,
and that moment checks everything once more.
"""

from . import items, packs
from . import protocol as p
from .creatures import Player, no_answer
from .ground import listing
from .movement import distance

RANGE = 5
ASK_SECONDS = 30
MOST_OFFERED = 20  # stacks
CALM_SECONDS = 1.5  # after a change, before anyone can accept


class Offer:
    def __init__(self):
        self.gold = 0
        self.items: dict[int, int] = {}  # item id: quantity
        self.accepted = False


class Trade:
    def __init__(self, world, a: Player, b: Player):
        self.world = world
        self.offers = {a: Offer(), b: Offer()}
        self.version = 1
        self.changed_at = float("-inf")
        for player in self.offers:
            player.trade, player.trade_changed = self, True

    def partner(self, player: Player) -> Player:
        return next(other for other in self.offers if other is not player)

    def _touched(self) -> None:
        self.version += 1
        self.changed_at = self.world.now
        for player, offer in self.offers.items():
            offer.accepted = False
            player.trade_changed = True

    def offer(self, player: Player, gold: int, wanted: list[tuple[int, int]]) -> str | None:
        """Replaces everything a player had put on the table."""
        if not 0 <= gold <= player.gold:
            return "You do not carry that much gold."
        if len(wanted) > MOST_OFFERED:
            return f"You can offer {MOST_OFFERED} things at a time."
        offered: dict[int, int] = {}
        for item_id, quantity in wanted:
            item = items.find(player, item_id)
            if item is None or not packs.loose(player, item) or item_id in offered:
                return "You can only offer what is in your backpack."
            if item.test:
                return "Test items cannot be traded."
            if items.is_locked(player, item):
                return items.LOCKED
            offered[item_id] = max(1, min(quantity, item.quantity)) if quantity else item.quantity
        mine = self.offers[player]
        mine.gold, mine.items = gold, offered
        self._touched()
        return None

    def check(self) -> None:
        """Every tick: ends the trade if they part, and takes back anything that is no longer there."""
        a, b = self.offers
        if distance(a.x, a.y, b.x, b.y) > RANGE or b not in a.known:
            self.end("The trade with {} ended because you are too far apart.")
            return
        for player, offer in self.offers.items():
            kept = {}
            for item_id, quantity in offer.items.items():
                item = items.find(player, item_id)
                if item and packs.loose(player, item):
                    kept[item_id] = min(quantity, item.quantity)
            gold = min(offer.gold, player.gold)
            if (kept, gold) != (offer.items, offer.gold):
                offer.items, offer.gold = kept, gold
                self._touched()

    def accept(self, player: Player, version: int) -> str | None:
        self.check()  # something may have been used up since the last tick
        if player.trade is not self:
            return None
        if version != self.version or self.world.now - self.changed_at < CALM_SECONDS:
            return "The offer has just changed. Look again before you accept."
        self.offers[player].accepted = True
        for other in self.offers:
            other.trade_changed = True
        if all(offer.accepted for offer in self.offers.values()):
            return self._complete()
        return None

    def _complete(self) -> str | None:
        gives = {
            player: [(items.find(player, item_id), quantity) for item_id, quantity in offer.items.items()]
            for player, offer in self.offers.items()
        }
        for player, offer in self.offers.items():
            partner = self.partner(player)
            incoming = [(item.kind, quantity) for item, quantity in gives[partner]]
            if not items.fits(player, incoming, offer.items) or player.gold - offer.gold + self.offers[partner].gold > items.MAX_GOLD:
                self._touched()
                partner.events.append((p.E_HINT, f"{player.name} has no room for that."))
                player.events.append((p.E_HINT, "You have no room for that."))
                return None

        world, journal = self.world, self.world.journal
        operation = journal.operation()
        # First take everything away from both, then hand it over, so that each has the room the other's things left.
        parcels = {player: [] for player in self.offers}
        for player, given in gives.items():
            for item, quantity in given:
                if quantity == item.quantity:
                    items.lift(player, item)
                    player.items_changed[item.id] = None
                    parcels[player].append((item, item.id, quantity))
                else:
                    items.reduce(world, player, item, quantity)
                    parcels[player].append((item.part(0, quantity), item.id, quantity))
        for player, parcel in parcels.items():
            partner, names = self.partner(player), []
            gold = self.offers[player].gold
            items.change_gold(world, player, -gold, "TRADE", operation)
            items.change_gold(world, partner, gold, "TRADE", operation)
            if gold:
                names.append(listing(gold, None))
            for item, came_from, quantity in parcel:
                kind = item.kind
                names.append(listing(quantity, item))
                for item_id, amount in items.receive(world, partner, item):
                    journal.log_item(operation, "TRADE", item_id, kind, amount, giver=player.id, taker=partner.id, source=came_from)
            partner.events.append((p.E_NOTE, f"{player.name} gave you {', '.join(names) or 'nothing'}."))
        self.end("You traded with {}.")
        return None

    def end(self, reason: str) -> None:
        """`reason` is told to both, with the other's name in place of the braces."""
        for player in self.offers:
            player.trade, player.trade_changed = None, True
            player.events.append((p.E_NOTE, reason.format(self.partner(player).name)))
        self.world.trades.discard(self)

    def describe(self, player: Player) -> dict:
        def side(who):
            offer = self.offers[who]
            shown = []
            for item_id, quantity in offer.items.items():
                item = items.find(who, item_id)
                if item:
                    shown.append((item_id, item.kind.key, quantity, item.tier, item.enchants, item.craft))
            return {"gold": offer.gold, "items": shown, "accepted": offer.accepted}

        partner = self.partner(player)
        return {"with": partner.name, "version": self.version, "mine": side(player), "theirs": side(partner)}


def ask(world, player: Player, other_id: int) -> str | None:
    """Ask somebody to trade. If they have asked you, this is the answer and the trade opens."""
    other = world.players.get(other_id)
    if other is None or other not in player.known or other.invisible:
        return "They are gone."
    if other.cpu:
        return no_answer(other)
    if distance(player.x, player.y, other.x, other.y) > RANGE:
        return f"Come closer to {other.name}."
    if player.trade:
        return "Finish the trade you are in first."
    if other.trade:
        return f"{other.name} is trading with somebody else."
    if player.asked.pop(other.id, 0) > world.now:
        other.asked.pop(player.id, None)
        world.trades.add(Trade(world, player, other))
        return None
    if other.asked.get(player.id, 0) > world.now:
        return f"You have already asked {other.name}."
    other.asked[player.id] = world.now + ASK_SECONDS
    other.events.append((p.E_ASKED, player.id, player.name))
    player.events.append((p.E_NOTE, f"You asked {other.name} to trade."))
    return None
