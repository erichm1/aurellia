"""The market: offers to sell or buy that stay when their owner leaves.

What is offered is taken from its owner at once and waits here. What a deal
brings to somebody who is not standing at the counter waits here too, as a
parcel, until they collect it. So no deal ever has to find a character that
is not in the game, and nothing can be sold twice.

Offers and parcels live in memory and are stored through the journal, in the
same step as the items and gold they were made of.
"""

import time
from dataclasses import dataclass

from . import items, packs
from . import protocol as p
from .content import ItemDef
from .creatures import Player
from .gear import BAG, DEPOT, Item
from .words import coins

MOST_OFFERS = 30  # for one character
DAYS = 14
FEE_PERCENT = 2  # of what an offer is worth, paid when it is made and never given back
MOST_FEE = 100_000
MOST_QUANTITY = 10_000
MOST_PRICE = 10**9
SWEEP_SECONDS = 30
SHOWN = 30  # offers of each side
AWAY = "Stand next to a depot chest to use the market."
FULL = "Make some room in your backpack or depot first."


@dataclass(slots=True, eq=False)
class Offer:
    id: int
    owner: int  # a character
    buying: bool
    key: str
    tier: int
    quantity: int  # what is left of it
    price: int  # for one
    until: float  # by the clock on the wall

    @property
    def thing(self) -> tuple[str, int]:
        return self.key, self.tier


@dataclass(slots=True, eq=False)
class Parcel:
    """Something to collect. Gold has no key. There is one of each kind for everybody, which grows."""

    id: int
    owner: int
    key: str
    tier: int
    quantity: int


def fee(value: int) -> int:
    return min(MOST_FEE, -(-value * FEE_PERCENT // 100))


class Market:
    def __init__(self, world):
        self.world = world
        self.offers: dict[int, Offer] = {}
        self.parcels: dict[tuple[int, str, int], Parcel] = {}
        self.sold: dict[tuple[str, int], list[int]] = {}  # how many lately, for how much altogether, and the last price
        self._next_id = 1
        self._sweep_at = 0.0

    def load(self, offers: list[Offer], parcels: list[Parcel], sold: dict[tuple[str, int], list[int]]) -> None:
        self.offers = {offer.id: offer for offer in offers}
        self.parcels = {(parcel.owner, parcel.key, parcel.tier): parcel for parcel in parcels}
        self.sold = sold
        self._next_id = 1 + max([0, *self.offers, *(parcel.id for parcel in parcels)])

    # ------------------------------------------------------------- bookkeeping

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id - 1

    def _changed(self, offer: Offer) -> None:
        if offer.quantity <= 0:
            del self.offers[offer.id]
        self.world.journal.offer(offer)
        for player in self.world.players.values():
            if player.market is not None and (player.id == offer.owner or player.market == offer.thing):
                player.market_changed = True

    def _send(self, owner: int, key: str, tier: int, quantity: int) -> None:
        """Puts something aside for somebody."""
        parcel = self.parcels.get((owner, key, tier))
        if parcel is None:
            parcel = self.parcels[owner, key, tier] = Parcel(self._new_id(), owner, key, tier, 0)
        parcel.quantity += quantity
        self.world.journal.parcel(parcel)
        if player := self.world.players.get(owner):
            player.market_changed = player.market is not None

    def _tell(self, owner: int, text: str) -> None:
        if player := self.world.players.get(owner):
            player.events.append((p.E_NOTE, text))

    def _name(self, key: str, tier: int, quantity: int) -> str:
        name = self.world.content.items[key].name + (f" (tier {tier})" if tier else "")
        return f"{quantity:,}x {name}" if quantity > 1 else name

    def _pay(self, player: Player, amount: int, reason: str, operation: str) -> None:
        """From the purse first, then from the bank. Check `_funds` before."""
        carried = min(amount, player.gold)
        items.change_gold(self.world, player, -carried, reason, operation)
        items.change_gold(self.world, player, carried - amount, reason, operation, "BANK")

    @staticmethod
    def _funds(player: Player, cost: int) -> str | None:
        have = player.gold + player.bank
        return f"That costs {coins(cost)}, and you have {coins(have)} with the bank." if cost > have else None

    @staticmethod
    def _sellable(player: Player, kind: ItemDef, tier: int) -> list[Item]:
        found = [
            item for item in (*packs.carried(player), *player.places[DEPOT].values())
            if item.kind is kind and item.tier == tier and not item.test and not item.unique and not items.is_locked(player, item)
        ]  # fmt: skip
        return sorted(found, key=lambda item: item.quantity)

    def _take_items(self, player: Player, kind: ItemDef, tier: int, quantity: int, operation: str, **detail) -> None:
        for item in self._sellable(player, kind, tier):
            part = min(quantity, item.quantity)
            if part <= 0:
                return
            quantity -= part
            self.world.journal.log_item(operation, "MARKET", item.id, kind, -part, giver=player.id, tier=tier, **detail)
            items.reduce(self.world, player, item, part)

    def _hand_over(self, player: Player, kind: ItemDef, tier: int, quantity: int, operation: str, **detail) -> int:
        """Into the backpack, then the depot. Returns how much found no room."""
        left = Item(0, kind, quantity, tier=tier)
        for place in (BAG, DEPOT):
            for item_id, amount in items.receive(self.world, player, left, place) if left.quantity else ():
                self.world.journal.log_item(operation, "MARKET", item_id, kind, amount, taker=player.id, tier=tier, **detail)
        return left.quantity

    @staticmethod
    def _room(player: Player, kind: ItemDef, tier: int) -> int:
        probe, room = Item(0, kind, 1, tier=tier), 0
        for place in (BAG, DEPOT):
            room += len(items.free_slots(player, place)) * max(1, kind.stack)
            room += sum(kind.stack - there.quantity for there in player.places[place].values() if there.stacks_with(probe) and kind.stack > 1)
        return min(room, max(0, packs.left(player, kind))) if packs.is_pack(kind) else room

    def _deal(self, offer: Offer, quantity: int, taker: int, operation: str) -> None:
        """Part of an offer is taken up: its owner gets what they wanted. The other side is up to the caller."""
        value = offer.price * quantity
        seller, buyer = (taker, offer.owner) if offer.buying else (offer.owner, taker)
        self.world.journal.log_item(
            operation, "MARKETSALE", 0, self.world.content.items[offer.key], quantity,
            seller=seller, buyer=buyer, price=offer.price, tier=offer.tier, offer=offer.id,
        )  # fmt: skip
        what = self._name(offer.key, offer.tier, quantity)
        if offer.buying:
            self._send(offer.owner, offer.key, offer.tier, quantity)
            self._tell(offer.owner, f"The market got you {what}. Collect it at any depot.")
        else:
            self._send(offer.owner, "", 0, value)
            self._tell(offer.owner, f"{what} sold on the market for {coins(value)}. Collect it at any depot.")
        count, total, _ = self.sold.get(offer.thing, (0, 0, 0))
        self.sold[offer.thing] = [count + quantity, total + value, offer.price]
        offer.quantity -= quantity
        self._changed(offer)

    # ----------------------------------------------------------- what players do

    def _problem(self, player: Player) -> str | None:
        if not items.near_depot(self.world, player):
            return AWAY
        return "Finish your trade first." if player.trade else None

    def look(self, player: Player, key: str, tier: int) -> str | None:
        if problem := self._problem(player):
            return problem
        player.market, player.market_changed = (key, tier), True
        return None

    def offer(self, player: Player, buying: bool, key: str, tier: int, quantity: int, price: int) -> str | None:
        """Takes up what others offer at this price or better, and leaves an offer for the rest."""
        kind = self.world.content.items.get(key)
        if problem := self._problem(player):
            return problem
        if kind is None or not 0 <= tier <= 15 or (tier and not kind.tier_class):
            return "There is no such item."
        if not 1 <= quantity <= MOST_QUANTITY or not 1 <= price <= MOST_PRICE or price * quantity > items.MAX_GOLD:
            return f"Offer 1 to {MOST_QUANTITY:,} things, for 1 gold to {coins(MOST_PRICE)} each."
        rivals = sorted(
            (o for o in self.offers.values()
             if o.thing == (key, tier) and o.buying is not buying and o.owner != player.id
             and (o.price <= price if buying else o.price >= price)),
            key=lambda o: (o.price if buying else -o.price, o.id),
        )  # fmt: skip
        rest = max(0, quantity - sum(o.quantity for o in rivals))
        if rest and sum(o.owner == player.id for o in self.offers.values()) >= MOST_OFFERS:
            return f"You can have {MOST_OFFERS} offers at a time."
        charge = fee(rest * price)
        if buying:
            if problem := self._funds(player, price * quantity + charge):
                return problem
            if quantity - rest > self._room(player, kind, tier):
                return items.no_room(player, kind, quantity) if packs.is_pack(kind) else FULL
        else:
            if sum(item.quantity for item in self._sellable(player, kind, tier)) < quantity:
                return f"You do not have {self._name(key, tier, quantity)} to sell. What is enchanted or worn does not count."
            if problem := self._funds(player, charge):
                return problem

        for rival in rivals:
            if quantity <= 0:
                break
            part = min(quantity, rival.quantity)
            self._take_up(player, rival, part)
            quantity -= part
        if quantity <= 0:
            return None
        operation = self.world.journal.operation()
        mine = Offer(self._new_id(), player.id, buying, key, tier, quantity, price, time.time() + DAYS * 86_400)
        self._pay(player, charge, "MARKET_FEE", operation)
        if buying:
            self._pay(player, price * quantity, "MARKET", operation)
        else:
            self._take_items(player, kind, tier, quantity, operation, offer=mine.id, price=price)
        self.offers[mine.id] = mine
        self._changed(mine)
        return None

    def take(self, player: Player, offer_id: int, quantity: int) -> str | None:
        """Buys from an offer to sell, or sells to an offer to buy."""
        offer = self.offers.get(offer_id)
        if problem := self._problem(player):
            return problem
        if offer is None:
            return "That offer is gone."
        if offer.owner == player.id:
            return "That is your own offer."
        if not 1 <= quantity <= offer.quantity:
            return f"There are only {offer.quantity:,} left in that offer."
        kind = self.world.content.items[offer.key]
        if offer.buying:
            if sum(item.quantity for item in self._sellable(player, kind, offer.tier)) < quantity:
                return f"You do not have {self._name(offer.key, offer.tier, quantity)} to sell. What is enchanted or worn does not count."
            if player.bank + offer.price * quantity > items.MAX_GOLD:
                return "Your bank cannot hold that much gold."
        else:
            if problem := self._funds(player, offer.price * quantity):
                return problem
            if quantity > self._room(player, kind, offer.tier):
                return items.no_room(player, kind, quantity) if packs.is_pack(kind) else FULL
        self._take_up(player, offer, quantity)
        return None

    def _take_up(self, player: Player, offer: Offer, quantity: int) -> None:
        """Everything has been checked."""
        kind, operation, value = self.world.content.items[offer.key], self.world.journal.operation(), offer.price * quantity
        what = self._name(offer.key, offer.tier, quantity)
        if offer.buying:
            self._take_items(player, kind, offer.tier, quantity, operation, offer=offer.id, price=offer.price)
            items.change_gold(self.world, player, value, "MARKET", operation, "BANK")
            player.events.append((p.E_NOTE, f"You sold {what} for {coins(value)}. It is in the bank."))
        else:
            self._pay(player, value, "MARKET", operation)
            self._hand_over(player, kind, offer.tier, quantity, operation, offer=offer.id, price=offer.price)
            player.events.append((p.E_NOTE, f"You bought {what} for {coins(value)}."))
        self._deal(offer, quantity, player.id, operation)

    def cancel(self, player: Player, offer_id: int) -> str | None:
        offer = self.offers.get(offer_id)
        if problem := self._problem(player):
            return problem
        if offer is None or offer.owner != player.id:
            return "That offer is gone."
        self.withdraw(offer)
        return self.collect(player)

    def withdraw(self, offer: Offer) -> None:
        """What is left of it goes back to its owner, as a parcel."""
        if offer.buying:
            self._send(offer.owner, "", 0, offer.price * offer.quantity)
        else:
            self._send(offer.owner, offer.key, offer.tier, offer.quantity)
        offer.quantity = 0
        self._changed(offer)

    def collect(self, player: Player) -> str | None:
        """Everything that waits for them, as far as it fits. Gold goes to the bank."""
        if problem := self._problem(player):
            return problem
        full = False
        operation = self.world.journal.operation()
        for parcel in [parcel for parcel in self.parcels.values() if parcel.owner == player.id]:
            if parcel.key:
                left = self._hand_over(player, self.world.content.items[parcel.key], parcel.tier, parcel.quantity, operation)
            else:
                left = max(0, parcel.quantity - (items.MAX_GOLD - player.bank))
                items.change_gold(self.world, player, parcel.quantity - left, "MARKET", operation, "BANK")
            full |= left > 0
            parcel.quantity = left
            if not left:
                del self.parcels[parcel.owner, parcel.key, parcel.tier]
            self.world.journal.parcel(parcel)
        player.market_changed = True
        return FULL if full else None

    # ------------------------------------------------------------------- output

    def greet(self, player: Player) -> None:
        if any(parcel.owner == player.id for parcel in self.parcels.values()):
            player.events.append((p.E_NOTE, "Something waits for you at the market. Collect it at any depot."))

    def describe(self, player: Player) -> dict:
        """What the market window shows: an overview, one thing in detail, and what is theirs."""
        goods: dict[tuple[str, int], list[int]] = {}  # best price and how many to buy, best price and how many are wanted
        for offer in self.offers.values():
            row = goods.setdefault(offer.thing, [0, 0, 0, 0])
            if offer.buying:
                row[2], row[3] = max(row[2], offer.price), row[3] + offer.quantity
            else:
                row[0], row[1] = min(row[0] or offer.price, offer.price), row[1] + offer.quantity
        shown = [o for o in self.offers.values() if o.thing == player.market]

        def side(buying: bool) -> list[tuple]:
            found = sorted((o for o in shown if o.buying is buying), key=lambda o: (-o.price if buying else o.price, o.id))
            return [(o.id, o.price, o.quantity, o.owner == player.id) for o in found[:SHOWN]]

        return {
            "goods": [(*thing, *row) for thing, row in goods.items()],
            "thing": player.market, "sells": side(False), "buys": side(True), "sold": self.sold.get(player.market),
            "mine": [(o.id, o.buying, o.key, o.tier, o.quantity, o.price, round(o.until)) for o in self.offers.values() if o.owner == player.id],
            "parcels": [(x.key, x.tier, x.quantity) for x in self.parcels.values() if x.owner == player.id],
            "fee": (FEE_PERCENT, MOST_FEE), "most": MOST_OFFERS,
        }  # fmt: skip

    def tick(self) -> None:
        if self.world.now < self._sweep_at:
            return
        self._sweep_at = self.world.now + SWEEP_SECONDS
        now = time.time()
        for offer in [offer for offer in self.offers.values() if offer.until <= now]:
            self._tell(offer.owner, f"Your market offer for {self._name(offer.key, offer.tier, offer.quantity)} has run out.")
            self.withdraw(offer)
