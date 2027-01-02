import re
from pathlib import Path

import msgpack
import pytest

from game import gear, items, packs, rules, tilemap
from game import protocol as p
from game.content import SLOTS


def test_client_uses_the_same_numbers():
    source = (Path(__file__).parents[2] / "client/src/net/protocol.ts").read_text("utf-8")
    client = {name: int(value) for name, value in re.findall(r"export const ([A-Z_]+) = (\d+);", source)}
    assert len(client) >= 27
    elsewhere = {"ATTRIBUTE_CAP": rules, "POCKETS": packs, "PACK_ROOM": gear, "MOST_PACKS": packs, "PACKS": gear, "DEPOT_ROOM": items, "BAG": gear, "WORN": gear, "DEPOT": gear, "SPAN": tilemap}
    assert client == {name: getattr(elsewhere.get(name, p), name) for name in client}
    ours = {name for name in vars(p) if re.match(r"[CSE]_[A-Z_]+$", name)}
    assert ours == {name for name in client if re.match(r"[CSE]_", name)}  # and knows all of them
    slots = re.search(r"SLOTS = \[(.*?)\]", source)[1]
    assert re.findall(r'"([A-Z_]+)"', slots) == list(SLOTS)


def test_decode():
    assert p.decode(msgpack.packb([p.C_MOVE, 5, 7])) == p.Move(5, 7)
    assert p.decode(msgpack.packb([p.C_CHAT, 1, "hi"])) == p.Chat(1, "hi")
    assert p.decode(msgpack.packb([p.C_USE, "mace", [4, 5]])) == p.Use("mace", (4, 5))
    assert p.decode(msgpack.packb([p.C_OFFER, 5, [[1, 2]]])) == p.Offer(5, [(1, 2)])
    assert p.decode(msgpack.packb([p.C_TRADE, 0])) == p.AskTrade(0)
    assert p.decode(msgpack.packb([p.C_PACKS, "place", 5, 0, 7])) == p.Arrange("place", 5, 0, 7)
    assert p.decode(msgpack.packb([p.C_PACKS, "name", 5, ""])) == p.Arrange("name", 5, "")
    assert p.decode(msgpack.packb([p.C_PACKS, "sort", 0])) == p.Arrange("sort", 0)
    assert p.decode(msgpack.packb([p.C_WHEEL, 5, 600])) == p.Wheel(5, 600) and p.decode(msgpack.packb([p.C_WHEEL])) == p.Wheel()
    assert p.decode(msgpack.packb([p.C_OUTFIT, "best"])) == p.Outfit("best")
    assert p.decode(msgpack.packb([p.C_SECURE, False])) == p.Secure(False)
    assert p.decode(msgpack.packb([p.C_SEE, -7])) == p.See(-7, -1, -1) and p.decode(msgpack.packb([p.C_SEE, 7, 8])) == p.See(0, 7, 8)
    assert p.decode(msgpack.packb([p.C_LOCK, [7, 8], True])) == p.Lock((7, 8), True)
    assert p.decode(msgpack.packb([p.C_SELL_MANY, -3, [7, 8], False])) == p.SellMany(-3, (7, 8), False)
    assert p.decode(msgpack.packb([p.C_TRIPS, True, [["potion", 20]]])) == p.Trips(True, {"potion": 20})
    assert len(msgpack.packb([p.C_SELL_MANY, -(2**31), [2**32 + i for i in range(150)], False])) < p.MAX_MESSAGE_BYTES  # what the client sends


@pytest.mark.parametrize(
    "message",
    [
        None, 5, [], {}, [99], [p.C_MOVE], [p.C_MOVE, 1, 8], [p.C_MOVE, 1, -1], [p.C_MOVE, -1, 1], [p.C_MOVE, 1, True],
        [p.C_MOVE, 1, 1.5], [p.C_MOVE, 1, 1, 1], [p.C_CHAT, 6, "x"], [p.C_CHAT, 9, "x"], [p.C_WHISPER, 5, "x"], [p.C_WHISPER, "x" * 51, "x"], [p.C_PARTY_LEAD, "x", 1],
        [p.C_GUILD, "found", "a", None], [p.C_GUILD, "kick", -1, 0], [p.C_GUILD, "found", "x" * 511, ""], [p.C_WORKSHOP, 1, "melt", -1, 0], [p.C_WORKSHOP, 1, "melt", 1, True], [p.C_WORKSHOP, 1, "make", "x" * 51, 1], [p.C_PET, "eat", "cat"], [p.C_PET, "call", 5],
        [p.C_MARKET, "x", -1], [p.C_MARKET, 5, 0], [p.C_TREE], [p.C_TREE, "learn", []], [p.C_TREE, "learn", [5]], [p.C_TREE, "learn", [[5, 6]]], [p.C_TREE, "learn", [[-5, 0]]],
        [p.C_TREE, "learn", [[1, None]] * 2000], [p.C_TREE, "forget", None], [p.C_TREE, "gem", 5, None], [p.C_TREE, "gem", 5, "x" * 51], [p.C_TREE, "reset", 1],
        [p.C_MARKET_OFFER, 1, "x", 0, 1, 1], [p.C_MARKET_OFFER, True, "x", 0, 1, 1.5], [p.C_MARKET_TAKE, 1, -1], [p.C_STORE, 5, 1], [p.C_CHAT, 0, b"x"], [p.C_CHAT, 0, None],
        [p.C_HELLO, 1, "x" * 101], [p.C_PING, "x"], [p.C_PING, None], [p.C_TARGET, "1"], [p.C_TARGET, 2**40], [p.C_CAST, 1], [p.C_CAST, 1, [1]],
        [p.C_CAST, 1, [1, -1]], [p.C_CAST, 1, "ab"], [p.C_TURN, 8], [p.C_SPEND, 6, 1], [p.C_SPEND, 0, 0], [p.C_SPEND, 0, -5],
        [p.C_SPEND, 0, 1.5], [p.C_ITEM, 1, 4, 0, 0], [p.C_AUTOSELL, 3, False, "", False, True], [p.C_AUTOSELL, 1, 1, "", False, True], [p.C_AUTOSELL, 1, False, "x" * 51, True, True], [p.C_AUTOSELL, 1, False, "", False, 1], [p.C_AUTOSELL, 1, False, "", False], [p.C_ITEM, 1, 0, -2, 0], [p.C_ITEM, 1, 0, 0, -1], [p.C_ITEM, -1, 0, 0, 0],
        [p.C_USE, "x" * 51, None], [p.C_USE, "x", [1]], [p.C_USE, 5, None], [p.C_DROP, 1, -5], [p.C_DROP, 1.5, 1], [p.C_LOOK, -1, 0], [p.C_SECURE], [p.C_SECURE, 1], [p.C_SEE], [p.C_SEE, 0], [p.C_SEE, "x"], [p.C_SEE, -1, 0], [p.C_SEE, 1, 2, 3],
        [p.C_TAKE, 1, 1, -1], [p.C_GATHER, 1], [p.C_BUY, -1, "x", -5], [p.C_BUY, -1, b"x", 5], [p.C_SELL, -1, 5, -5], [p.C_BANK, -1, 1.5],
        [p.C_BANK, -1, 10**16], [p.C_TRADE, -1], [p.C_OFFER, -5, []], [p.C_OFFER, 5, [[1]]], [p.C_OFFER, 5, [[1, -1]]], [p.C_OFFER, 5, {}],
        [p.C_PACKS], [p.C_PACKS, "place", 1, 2], [p.C_PACKS, "place", 1, -2, 0], [p.C_PACKS, "name", 1, 5], [p.C_PACKS, "name", 1, "x" * 51], [p.C_PACKS, "sort", True], [p.C_PACKS, "eat"],
        [p.C_SELL_MANY, -1, [], True], [p.C_SELL_MANY, -1, [1, "x"], True], [p.C_SELL_MANY, -1, [-1], True], [p.C_SELL_MANY, -1, [1] * 201, True], [p.C_SELL_MANY, -1, [1]], [p.C_SELL_MANY, -1, [1], 1], [p.C_TRIPS], [p.C_TRIPS, True], [p.C_TRIPS, 1, []], [p.C_TRIPS, True, [["x", -1]]], [p.C_TRIPS, True, [["x" * 51, 1]]], [p.C_TRIPS, True, ["x"]], [p.C_TRIPS, True, [["x", 1]] * 61], [p.C_WHEEL, 6, 1], [p.C_WHEEL, 0, 0], [p.C_WHEEL, 0, -5], [p.C_WHEEL, 0, 1.5], [p.C_WHEEL, 1], [p.C_OUTFIT], [p.C_LOCK, [], True], [p.C_LOCK, [1], 1], [p.C_LOCK, [-1], True], [p.C_LOCK, [1] * 201, True], [p.C_OUTFIT, "x"], [p.C_OUTFIT, "wear"], [p.C_OUTFIT, "wear", "x"], [p.C_OUTFIT, "wear", {}], [p.C_OUTFIT, "wear", {"sprite": 5}], [p.C_OUTFIT, True],
        [p.C_OFFER, 5, [[1, 1]] * 101], [p.C_OFFER, 10**18, []], [p.C_ACCEPT, None],
    ],
)  # fmt: skip
def test_malformed_messages(message):
    with pytest.raises(p.ProtocolError):
        p.decode(msgpack.packb(message))


@pytest.mark.parametrize("raw", ["text", b"", b"\xc1", b"\x91", b"\xdd\xff\xff\xff\xff"])
def test_garbage(raw):
    with pytest.raises(p.ProtocolError):
        p.decode(raw)
