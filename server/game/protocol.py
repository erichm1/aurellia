"""Wire format: MessagePack arrays, `[op, ...fields]`.

client/src/net/protocol.ts mirrors the numbers below; tests/test_protocol.py
fails if the two drift apart.
"""

from dataclasses import dataclass

import msgpack

from .rules import ATTRIBUTES

PROTOCOL_VERSION = 16

# Client to server
C_HELLO = 1  # [op, version, ticket]
C_MOVE = 2  # [op, seq, direction]
C_CHAT = 3  # [op, channel, text]
C_PING = 4  # [op, client_time]
C_TARGET = 5  # [op, creature_id], 0 to clear
C_CAST = 6  # [op, spell_id, null or [x, y]]
C_TURN = 7  # [op, direction]
C_SPEND = 8  # [op, attribute_index, points]
C_ITEM = 9  # [op, item_id, place, slot or -1, quantity or 0 for all]
C_USE = 10  # [op, item_key, null or [x, y]]
C_DROP = 11  # [op, item_id, quantity or 0]
C_LOOK = 12  # [op, x, y], see what lies on a tile
C_TAKE = 13  # [op, x, y, stack_id or 0 for all]
C_GATHER = 14  # [op], take everything nearby
C_TALK = 15  # [op, npc_id]
C_BUY = 16  # [op, npc_id, item_key, quantity]
C_SELL = 17  # [op, npc_id, item_id, quantity or 0]
C_BANK = 18  # [op, npc_id, amount], negative to take gold out
C_TRADE = 19  # [op, player_id] to ask or agree, 0 to stop
C_OFFER = 20  # [op, gold, [[item_id, quantity or 0]...]]
C_ACCEPT = 21  # [op, version]
C_ANSWER = 22  # [op, npc_id, choice_id], say something to somebody you talk to
C_ABANDON = 23  # [op, quest_key]
C_TOUCH = 24  # [op, x, y], climb a ladder, throw a rope, open a chest
C_PARTY = 25  # [op, player_id] to invite somebody or join them, 0 to leave
C_FUSE = 26  # [op, npc_id, item_id, item_id, better odds, less to lose]
C_TRANSFER = 27  # [op, npc_id, from item_id, to item_id]
C_ENCHANT = 28  # [op, npc_id, item_id, enchantment, level or 0 to take it off]
C_MARKET = 29  # [op, item key, tier]: open the market, or look at one thing in it. [op] closes it
C_MARKET_OFFER = 30  # [op, buying, item key, tier, quantity, price for one]
C_MARKET_TAKE = 31  # [op, offer_id, quantity]
C_MARKET_CANCEL = 32  # [op, offer_id]
C_MARKET_COLLECT = 33  # [op]
C_STORE = 34  # [op, product key, price]
C_WHISPER = 35  # [op, name, text]
C_PARTY_LEAD = 36  # [op, "share", "lead" or "kick", player_id or 0]: for the leader of a group
C_GUILD = 37  # [op, action, two values that depend on it]: see guild.py
C_WORKSHOP = 38  # [op, npc_id, action, two values that depend on it]: see anvil.py
C_PET = 39  # [op, "call" or "evolve", pet_key]
C_TREE = 40  # [op, "learn", [[node, attribute or null]...]], [op, "forget", node], [op, "reset"] or [op, "gem", node, key or ""]
C_BOSSES = 41  # [op], what bosses and raids there are
C_BOOK = 43  # [op] to read the bestiary, [op, "track", "buy", "mark" or "favor", key, value]: see bestiary.py
C_AUTOSELL = 42  # [op, mode, all common equipment, item key or "", on the list or off it, whether all goes when there is no room]: see autosell.py
C_SEE = 52  # [op, creature id] or [op, x, y]: what you see there, as text: see look.py
C_SECURE = 53  # [op, on or off]: whether you only hit players who have attacked you, see pvp.py
C_HONORS = 51  # [op], how far you are with your achievements
C_HUNT = 44  # [op, "mine" or "group"], start the sums of the hunt analyser again: see hunt.py
# [op, "place", item_id, inside item_id or 0, before item_id or 0], [op, "name", item_id, text], [op, "holds", item_id, sort or ""],
# [op, "sort", number] or [op, "organise"]: backpacks, see arrange.py
C_PACKS = 45
C_WHEEL = 47  # [op, attribute_index, points] to fill a slice of the wheel of destiny, or [op] to empty it
C_SELL_MANY = 48  # [op, npc_id, [item_id...], whether also what a quest asks for], all of each
C_TRIPS = 50  # [op, whether a cavebot takes things to town itself when there is no room, [[item key, how many it needs]...]]: see autosell.make_room
C_LOCK = 49  # [op, [item_id...], on or off]: what is locked is not sold, dropped or traded
C_OUTFIT = 46  # [op, "on", "off", "best", "show" or "hide"]: whether better things go on by themselves, or do it now with everything, or whether others see what you wear: see outfit.py

# Server to client
S_WELCOME = 101  # [op, info]
S_STATE = 102  # [op, changes]; the keys are listed in client/src/net/protocol.ts
S_CHAT = 103  # [op, channel, sender_id, sender_name, text, staff title or "", for whom if private or ""]
S_PONG = 104  # [op, client_time]
S_NOTICE = 106  # [op, text], a system line in the chat
S_HINT = 107  # [op, text], a brief message about something you just tried
S_MAP = 108  # [op, maps], a map was edited: load it again
S_ITEMS = 109  # [op], the items were edited: load them again
S_NPC = 110  # [op, npc], somebody you talked to and what they offer
S_TRADE = 111  # [op, null or trade]
S_ANNOUNCE = 112  # [op, text], something everybody should read
S_MARKET = 114  # [op, what the market window shows]
S_BOSSES = 115  # [op, what the window about bosses shows]
S_AUTOSELL = 116  # [op, mode, all common equipment, keys, percent paid when it is sold at once, whether better things go on by themselves, ids of what is locked, whether all goes when there is no room]
S_BOOK = 117  # [op, the whole bestiary as somebody knows it]
S_TRACK = 118  # [op, creatures they follow, the echo raid around them or null]: see bestiary.tracker
S_HUNT = 119  # [op, what your hunt brought, what that of your group did or null]: see hunt.describe
S_PACKS = 120  # [op, [[item_id, inside item_id or 0, name, sort or ""]...]], how somebody's backpacks are arranged
S_HONORS = 121  # [op, VIP points, VIP level, when you earned which, likewise the account, how far you are with the rest]: see achievements.describe
S_CLASS = 113  # [op, class_key], you were promoted: load your spells again

# Things that happen, inside S_STATE
E_HIT = 1  # x, y, amount, element, critical
E_HEAL = 2  # x, y, amount
E_PROJECTILE = 3  # from x, y, to x, y, element, [what the client draws: "ARROW", "BOLT", "BONE", or "" for the element itself]
E_AREA = 4  # element, [[x, y]...]
E_WARNING = 5  # [[x, y]...], ms until it lands
E_TEXT = 6  # x, y, text
E_DEATH = 7  # x, y
E_COOLDOWN = 8  # spell_id, ms, group, group ms
E_XP = 9  # amount
E_DIED = 10  # killer, experience lost, level now
E_HINT = 11  # text, a brief message
E_NOTE = 12  # text, a line in the chat only you see
E_ASKED = 13  # player_id, name: they want to trade
E_INVITED = 14  # player_id, name: they want you in their group
E_FORGED = 15  # worked, text: how it went at the forge
E_CAST = 16  # creature_id, name, ms: a boss is about to do something
E_FIGHT = 17  # creature_id, phase, protected by helpers, seconds until it is enraged (0 is now, null is never)
E_FIELD = 18  # element, [[x, y]...], ms: ground that hurts
E_RESULT = 19  # what everybody did against a boss, and what you got
E_LEECH = 20  # health, mana: what your attacks have given back to you since the last time
E_CORPSE = 21  # x, y, ms: something dead lies there for this much longer; 0 is no longer
E_SPARK = 22  # x, y: something strikes there without hurting
E_SEEN = 23  # text: what you have looked at

CHAT_LOCAL = 0
CHAT_WORLD = 1
CHAT_HELP = 2  # questions, answered by tutors and anyone else who knows
CHAT_TRADE = 3
CHAT_PARTY = 4
CHAT_GUILD = 5
CHAT_PRIVATE = 6  # between two players, sent with C_WHISPER
PUBLIC = (CHAT_LOCAL, CHAT_WORLD, CHAT_HELP, CHAT_TRADE, CHAT_PARTY, CHAT_GUILD)

# Close codes the client shows to the player
CLOSE_BAD_REQUEST = 4000
CLOSE_REPLACED = 4001
CLOSE_BAD_TICKET = 4002
CLOSE_OUTDATED = 4003
CLOSE_TOO_FAST = 4004
CLOSE_RESTARTING = 4005
CLOSE_REMOVED = 4006  # by staff: back to the character list
CLOSE_FULL = 4007

MAX_MESSAGE_BYTES = 2048
MAX_CHAT_LENGTH = 255


class ProtocolError(Exception):
    pass


@dataclass(slots=True, frozen=True)
class Hello:
    version: int
    ticket: str


@dataclass(slots=True, frozen=True)
class Move:
    seq: int
    direction: int


@dataclass(slots=True, frozen=True)
class Chat:
    channel: int
    text: str


@dataclass(slots=True, frozen=True)
class Ping:
    client_time: float


@dataclass(slots=True, frozen=True)
class Target:
    creature_id: int


@dataclass(slots=True, frozen=True)
class Cast:
    spell_id: int
    spot: tuple[int, int] | None


@dataclass(slots=True, frozen=True)
class Turn:
    direction: int


@dataclass(slots=True, frozen=True)
class Spend:
    attribute: int
    points: int


@dataclass(slots=True, frozen=True)
class MoveItem:
    item_id: int
    place: int
    slot: int
    quantity: int


@dataclass(slots=True, frozen=True)
class Use:
    key: str
    spot: tuple[int, int] | None


@dataclass(slots=True, frozen=True)
class Drop:
    item_id: int
    quantity: int


@dataclass(slots=True, frozen=True)
class See:
    creature: int
    x: int
    y: int


@dataclass(slots=True, frozen=True)
class Secure:
    on: bool


@dataclass(slots=True, frozen=True)
class Look:
    x: int
    y: int


@dataclass(slots=True, frozen=True)
class Take:
    x: int
    y: int
    stack_id: int


@dataclass(slots=True, frozen=True)
class Gather:
    pass


@dataclass(slots=True, frozen=True)
class Book:
    action: str = ""
    key: str = ""
    value: str = ""


@dataclass(slots=True, frozen=True)
class AutoSell:
    mode: int
    common: bool
    key: str
    on: bool
    full: bool


@dataclass(slots=True, frozen=True)
class Arrange:
    action: str
    id: int = 0
    value: int | str = 0
    before: int = 0


@dataclass(slots=True, frozen=True)
class Outfit:
    action: str
    look: dict | None = None  # to "wear"; without one the clothes of the class


@dataclass(slots=True, frozen=True)
class Wheel:
    attribute: int = 0
    points: int = 0  # 0 empties all of it


@dataclass(slots=True, frozen=True)
class AskBosses:
    pass


@dataclass(slots=True, frozen=True)
class Talk:
    npc_id: int


@dataclass(slots=True, frozen=True)
class Buy:
    npc_id: int
    key: str
    quantity: int


@dataclass(slots=True, frozen=True)
class Sell:
    npc_id: int
    item_id: int
    quantity: int


@dataclass(slots=True, frozen=True)
class Lock:
    items: tuple[int, ...]
    on: bool


@dataclass(slots=True, frozen=True)
class SellMany:
    npc_id: int
    items: tuple[int, ...]
    everything: bool


@dataclass(slots=True, frozen=True)
class Trips:
    on: bool
    keeps: dict[str, int]


@dataclass(slots=True, frozen=True)
class Bank:
    npc_id: int
    amount: int


@dataclass(slots=True, frozen=True)
class AskTrade:
    player_id: int


@dataclass(slots=True, frozen=True)
class Offer:
    gold: int
    items: list[tuple[int, int]]


@dataclass(slots=True, frozen=True)
class Accept:
    version: int


@dataclass(slots=True, frozen=True)
class Answer:
    npc_id: int
    choice: str


@dataclass(slots=True, frozen=True)
class Abandon:
    quest: str


@dataclass(slots=True, frozen=True)
class Touch:
    x: int
    y: int


@dataclass(slots=True, frozen=True)
class AskParty:
    player_id: int


@dataclass(slots=True, frozen=True)
class Fuse:
    npc_id: int
    first: int
    second: int
    luck: bool
    safety: bool


@dataclass(slots=True, frozen=True)
class Transfer:
    npc_id: int
    source: int
    target: int


@dataclass(slots=True, frozen=True)
class Enchant:
    npc_id: int
    item_id: int
    key: str
    level: int


@dataclass(slots=True, frozen=True)
class OpenMarket:
    key: str
    tier: int


@dataclass(slots=True, frozen=True)
class CloseMarket:
    pass


@dataclass(slots=True, frozen=True)
class MakeOffer:
    buying: bool
    key: str
    tier: int
    quantity: int
    price: int


@dataclass(slots=True, frozen=True)
class TakeOffer:
    offer_id: int
    quantity: int


@dataclass(slots=True, frozen=True)
class CancelOffer:
    offer_id: int


@dataclass(slots=True, frozen=True)
class Collect:
    pass


@dataclass(slots=True, frozen=True)
class BuyProduct:
    key: str
    price: int


@dataclass(slots=True, frozen=True)
class Whisper:
    name: str
    text: str


@dataclass(slots=True, frozen=True)
class AskHonors:
    pass


@dataclass(slots=True, frozen=True)
class ClearHunt:
    whose: str  # "mine" or "group"


@dataclass(slots=True, frozen=True)
class LeadParty:
    action: str
    player_id: int


@dataclass(slots=True, frozen=True)
class GuildAct:
    action: str
    a: int | str
    b: int | str


@dataclass(slots=True, frozen=True)
class Workshop:
    npc_id: int
    action: str
    a: int | str
    b: int | str


@dataclass(slots=True, frozen=True)
class Passive:
    action: str
    value: int | list[tuple[int, int | None]]
    key: str


@dataclass(slots=True, frozen=True)
class PetAct:
    action: str
    key: str


Message = (
    Hello | Move | Chat | Ping | Target | Cast | Turn | Spend
    | MoveItem | Use | Drop | Look | See | Take | Gather | AskBosses | AutoSell | Arrange | Outfit | Wheel | Book | Talk | Buy | Sell | SellMany | Trips | Lock | Bank | AskTrade | Offer | Accept
    | Answer | Abandon | Touch | AskParty | Fuse | Transfer | Enchant
    | OpenMarket | CloseMarket | MakeOffer | TakeOffer | CancelOffer | Collect | BuyProduct
    | AskHonors | ClearHunt | Whisper | LeadParty | GuildAct | Workshop | PetAct | Passive
)  # fmt: skip
MAX_KEY = 50
MAX_BATCH = 200
MAX_CHOICE = 80
MOST_KEPT = 60  # kinds of things that a cavebot needs
MOST_NODES = 250  # learned at once
MAX_AMOUNT = 10**15  # of gold


def _ints(*values) -> bool:
    """`type(...) is int` on purpose: bool is a subclass of int."""
    return all(type(value) is int and -(2**31) <= value < 2**32 for value in values)


def _count(*values) -> bool:
    return _ints(*values) and min(values) >= 0


def _tile(x, y) -> bool:
    return _count(x, y) and x < 2**16 and y < 2**16


def _amount(value) -> bool:
    return type(value) is int and abs(value) <= MAX_AMOUNT


def decode(raw: bytes | str) -> Message:
    if not isinstance(raw, bytes):
        raise ProtocolError("text frame")
    try:
        message = msgpack.unpackb(raw)
    except Exception as error:  # msgpack raises several unrelated types on bad input
        raise ProtocolError("not MessagePack") from error
    match message:
        case [op, version, str(ticket)] if op == C_HELLO and _ints(version) and len(ticket) <= 100:
            return Hello(version, ticket)
        case [op, seq, direction] if op == C_MOVE and _ints(seq, direction) and seq >= 0 and 0 <= direction < 8:
            return Move(seq, direction)
        case [op, channel, str(text)] if op == C_CHAT and _ints(channel) and channel in PUBLIC:
            return Chat(channel, text)
        case [op, int(sent) | float(sent)] if op == C_PING:
            return Ping(sent)
        case [op, creature_id] if op == C_TARGET and _ints(creature_id):
            return Target(creature_id)
        case [op, spell_id, None] if op == C_CAST and _ints(spell_id):
            return Cast(spell_id, None)
        case [op, spell_id, [x, y]] if op == C_CAST and _ints(spell_id) and _tile(x, y):
            return Cast(spell_id, (x, y))
        case [op, direction] if op == C_TURN and _ints(direction) and 0 <= direction < 8:
            return Turn(direction)
        case [op, attribute, points] if op == C_SPEND and _ints(attribute, points) and 0 <= attribute < 6 and points > 0:
            return Spend(attribute, points)
        case [op, item_id, place, slot, quantity] if (
            op == C_ITEM and _count(item_id, place, quantity) and place < 4 and _ints(slot) and -1 <= slot < 1000
        ):
            return MoveItem(item_id, place, slot, quantity)
        case [op, str(key), None] if op == C_USE and len(key) <= MAX_KEY:
            return Use(key, None)
        case [op, str(key), [x, y]] if op == C_USE and len(key) <= MAX_KEY and _tile(x, y):
            return Use(key, (x, y))
        case [op, item_id, quantity] if op == C_DROP and _count(item_id, quantity):
            return Drop(item_id, quantity)
        case [op, x, y] if op == C_LOOK and _tile(x, y):
            return Look(x, y)
        case [op, x, y, stack_id] if op == C_TAKE and _tile(x, y) and _count(stack_id):
            return Take(x, y, stack_id)
        case [op] if op == C_GATHER:
            return Gather()
        case [op] if op == C_BOOK:
            return Book()
        case [op, ("track" | "buy" | "mark" | "favor") as action, str(key), str(value)] if op == C_BOOK and max(len(key), len(value)) <= MAX_KEY:
            return Book(action, key, value)
        case [op, mode, bool(common), str(key), bool(on), bool(full)] if op == C_AUTOSELL and _count(mode) and mode < 3 and len(key) <= MAX_KEY:
            return AutoSell(mode, common, key, on, full)
        case [op, "place", id, inside, before] if op == C_PACKS and _count(id, inside, before):
            return Arrange("place", id, inside, before)
        case [op, "name" | "holds" as action, id, str(value)] if op == C_PACKS and _count(id) and len(value) <= MAX_KEY:
            return Arrange(action, id, value)
        case [op, "sort", number] if op == C_PACKS and _count(number):
            return Arrange("sort", number)
        case [op, "organise"] if op == C_PACKS:
            return Arrange("organise")
        case [op, "on" | "off" | "best" | "show" | "hide" as action] if op == C_OUTFIT:
            return Outfit(action)
        case [op, "wear", (None | {"sprite": str()}) as look] if op == C_OUTFIT:
            return Outfit("wear", look)
        case [op, attribute, points] if op == C_WHEEL and _ints(attribute, points) and 0 <= attribute < 6 and points > 0:
            return Wheel(attribute, points)
        case [op] if op == C_WHEEL:
            return Wheel()
        case [op] if op == C_BOSSES:
            return AskBosses()
        case [op, npc_id] if op == C_TALK and _ints(npc_id):
            return Talk(npc_id)
        case [op, npc_id, str(key), quantity] if op == C_BUY and _ints(npc_id) and _count(quantity) and len(key) <= MAX_KEY:
            return Buy(npc_id, key, quantity)
        case [op, npc_id, item_id, quantity] if op == C_SELL and _ints(npc_id) and _count(item_id, quantity):
            return Sell(npc_id, item_id, quantity)
        case [op, bool(on), [*keeps]] if op == C_TRIPS and len(keeps) <= MOST_KEPT:
            return Trips(on, dict(_kept(entry) for entry in keeps))
        case [op, npc_id, [_, *_] as ids, bool(everything)] if op == C_SELL_MANY and _ints(npc_id) and len(ids) <= MAX_BATCH and _count(*ids):
            return SellMany(npc_id, tuple(ids), everything)
        case [op, [_, *_] as ids, bool(on)] if op == C_LOCK and len(ids) <= MAX_BATCH and _count(*ids):
            return Lock(tuple(ids), on)
        case [op, npc_id, amount] if op == C_BANK and _ints(npc_id) and _amount(amount):
            return Bank(npc_id, amount)
        case [op, player_id] if op == C_TRADE and _count(player_id):
            return AskTrade(player_id)
        case [op, gold, [*offered]] if op == C_OFFER and _amount(gold) and gold >= 0 and len(offered) <= 100:
            if all(isinstance(pair, list) and len(pair) == 2 and _count(*pair) for pair in offered):
                return Offer(gold, [tuple(pair) for pair in offered])
        case [op, version] if op == C_ACCEPT and _count(version):
            return Accept(version)
        case [op, npc_id, str(choice)] if op == C_ANSWER and _ints(npc_id) and len(choice) <= MAX_CHOICE:
            return Answer(npc_id, choice)
        case [op, str(quest)] if op == C_ABANDON and len(quest) <= MAX_KEY:
            return Abandon(quest)
        case [op, x, y] if op == C_TOUCH and _tile(x, y):
            return Touch(x, y)
        case [op, player_id] if op == C_PARTY and _count(player_id):
            return AskParty(player_id)
        case [op, npc_id, first, second, bool(luck), bool(safety)] if op == C_FUSE and _ints(npc_id) and _count(first, second):
            return Fuse(npc_id, first, second, luck, safety)
        case [op, npc_id, source, target] if op == C_TRANSFER and _ints(npc_id) and _count(source, target):
            return Transfer(npc_id, source, target)
        case [op, npc_id, item_id, str(key), level] if (
            op == C_ENCHANT and _ints(npc_id) and _count(item_id, level) and level <= 3 and len(key) <= MAX_KEY
        ):
            return Enchant(npc_id, item_id, key, level)
        case [op] if op == C_MARKET:
            return CloseMarket()
        case [op, str(key), tier] if op == C_MARKET and _count(tier) and len(key) <= MAX_KEY:
            return OpenMarket(key, tier)
        case [op, bool(buying), str(key), tier, quantity, price] if (
            op == C_MARKET_OFFER and _count(tier, quantity, price) and len(key) <= MAX_KEY
        ):
            return MakeOffer(buying, key, tier, quantity, price)
        case [op, offer_id, quantity] if op == C_MARKET_TAKE and _count(offer_id, quantity):
            return TakeOffer(offer_id, quantity)
        case [op, offer_id] if op == C_MARKET_CANCEL and _count(offer_id):
            return CancelOffer(offer_id)
        case [op] if op == C_MARKET_COLLECT:
            return Collect()
        case [op, str(key), price] if op == C_STORE and _count(price) and len(key) <= MAX_KEY:
            return BuyProduct(key, price)
        case [op, str(name), str(text)] if op == C_WHISPER and len(name) <= MAX_KEY:
            return Whisper(name, text)
        case [op, "share" | "lead" | "kick" as action, player_id] if op == C_PARTY_LEAD and _count(player_id):
            return LeadParty(action, player_id)
        case [op, str(action), a, b] if op == C_GUILD and all(
            _count(value) or (isinstance(value, str) and len(value) <= MAX_CHAT_LENGTH * 2) for value in (a, b)
        ):
            return GuildAct(action, a, b)
        case [op, npc_id, str(action), a, b] if op == C_WORKSHOP and _ints(npc_id) and all(
            _count(value) or (isinstance(value, str) and len(value) <= MAX_KEY) for value in (a, b)
        ):
            return Workshop(npc_id, action, a, b)
        case [op, creature] if op == C_SEE and _ints(creature) and creature:
            return See(creature, -1, -1)
        case [op, x, y] if op == C_SEE and _tile(x, y):
            return See(0, x, y)
        case [op, bool(on)] if op == C_SECURE:
            return Secure(on)
        case [op] if op == C_HONORS:
            return AskHonors()
        case [op, "mine" | "group" as whose] if op == C_HUNT:
            return ClearHunt(whose)
        case [op, "call" | "evolve" as action, str(key)] if op == C_PET and len(key) <= MAX_KEY:
            return PetAct(action, key)
        case [op, "learn", [*wanted]] if op == C_TREE and 0 < len(wanted) <= MOST_NODES:
            return Passive("learn", [_node(entry) for entry in wanted], "")
        case [op, "forget", node] if op == C_TREE and _count(node):
            return Passive("forget", node, "")
        case [op, "reset"] if op == C_TREE:
            return Passive("reset", 0, "")
        case [op, "gem", node, str(key)] if op == C_TREE and _count(node) and len(key) <= MAX_KEY:
            return Passive("gem", node, key)
    raise ProtocolError("unknown or malformed message")


def _kept(entry) -> tuple[str, int]:
    """A kind of item and how many of it are needed."""
    match entry:
        case [str(key), amount] if len(key) <= MAX_KEY and _count(amount):
            return key, amount
    raise ProtocolError("not something to keep")


def _node(entry) -> tuple[int, int | None]:
    """A node of the passive tree, and which attribute it should add to if it offers a choice."""
    match entry:
        case [id, choice] if _count(id) and (choice is None or (_count(choice) and choice < len(ATTRIBUTES))):
            return id, choice
    raise ProtocolError("unknown or malformed message")


encode = msgpack.packb
