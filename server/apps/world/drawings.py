"""Checks the sprites drawn in the studio, content/drawn.json. A part of sync.py.

They are kept apart from those that tools/make_sprites.py cuts, so running it
again never loses any. The client adds them to its sheets
(client/src/game/art.ts), and looks.py to what a look or an item may name.
"""

import base64
import binascii
import re
import struct
import zlib

FILE = "drawn.json"
START = "own_"  # of every key, so that none is ever the same as one of the game's own sprites
KINDS = {"outfit": (768, 64), "creature": (768, 64), "item": (32, 32)}  # and how large the picture is: twelve frames, or one
MOST = {"outfit": 100, "creature": 100, "item": 400}
FIELDS = {"key", "name", "kind", "picture"}
OF_LOOKS = {"height", "center", "mask", "flies"}
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _size(data: bytes, most: int) -> tuple[int, int]:
    """The width and height of a picture. ValueError if it is not a whole one of the plain sort that a canvas makes."""
    if data[:8] != SIGNATURE:
        raise ValueError
    at, header, packed, ended = 8, None, b"", False
    while at < len(data) and not ended:
        length, name = struct.unpack(">I4s", data[at : at + 8])
        body = data[at + 8 : at + 8 + length]
        if len(body) != length or struct.unpack(">I", data[at + 8 + length : at + 12 + length])[0] != zlib.crc32(name + body):
            raise ValueError
        if header is None:
            if name != b"IHDR":
                raise ValueError
            header = struct.unpack(">IIBBBBB", body)
        elif name == b"IDAT":
            packed += body
        ended = name == b"IEND"
        at += 12 + length
    if not ended or at != len(data):
        raise ValueError
    width, height, depth, colors, *rest = header
    if depth != 8 or colors not in (2, 6) or any(rest) or width * height > most:
        raise ValueError
    size = height * (1 + width * (4 if colors == 6 else 3))
    unpack = zlib.decompressobj()
    if len(unpack.decompress(packed, size + 1)) != size:
        raise ValueError
    return width, height


def _picture(sync, value, kind: str, what: str) -> None:
    width, height = KINDS[kind]
    try:
        if not isinstance(value, str) or len(value) > width * height * 6:
            raise ValueError
        fits = _size(base64.b64decode(value, validate=True), width * height) == KINDS[kind]
    except (ValueError, struct.error, zlib.error, binascii.Error):
        fits = False
    if not fits:
        raise sync.ContentError(f"{what} must be a PNG of {width} by {height} pixels.")


def check(sync, data, groups: set[str]) -> None:
    """`groups` are those that pictures of items come in."""
    if not isinstance(data, list):
        raise sync.ContentError("The sprites must be a list.")
    taken: set[str] = set()
    count = dict.fromkeys(KINDS, 0)
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("kind"), str) or entry["kind"] not in KINDS:
            raise sync.ContentError("A sprite is an outfit, a creature or an item.")
        name, kind = sync._text(entry.get("name"), 40, "A sprite's name"), entry["kind"]
        needs = FIELDS | ({"group"} if kind == "item" else {"height", "center"})
        if needs - set(entry) or set(entry) - needs - (set() if kind == "item" else OF_LOOKS):
            raise sync.ContentError(f"{name}: something is missing or not known.")
        key = entry["key"]
        if not isinstance(key, str) or not re.fullmatch(START + r"[a-z0-9_]{1,26}", key) or key in taken:
            raise sync.ContentError(f"{name}: the key must begin with {START}, be short, and no other sprite may have it.")
        taken.add(key)
        _picture(sync, entry["picture"], kind, f"{name}: the picture")
        if kind == "item":
            if entry["group"] not in groups:
                raise sync.ContentError(f"{name}: choose what kind of item it shows.")
        else:
            sync._whole(entry["height"], 1, 64, f"{name}: the height")
            sync._whole(entry["center"], 0, 64, f"{name}: the middle")
            if "mask" in entry:
                _picture(sync, entry["mask"], kind, f"{name}: the colour areas")
            if type(entry.get("flies", False)) is not bool:
                raise sync.ContentError(f"{name}: say whether it flies.")
        count[kind] += 1
        if count[kind] > MOST[kind]:
            raise sync.ContentError(f"There can be {MOST[kind]} sprites of one kind. Delete one that you do not use.")
