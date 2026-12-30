"""Every spell has a picture of its own."""

import json
import struct
from collections import Counter

from django.conf import settings


def test_no_two_spells_look_alike():
    read = lambda name: json.loads((settings.CONTENT_DIR / name).read_text("utf-8"))  # noqa: E731
    icons = [spell["icon"] for spell in read("spells.json")]

    def collect(value):
        if isinstance(value, dict):
            icons.extend([value["icon"]] if "icon" in value else [])
        for part in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
            collect(part)

    collect(read("wheel.json"))
    assert len(icons) > 60 and [icon for icon, times in Counter(icons).items() if times > 1] == []

    data = (settings.CONTENT_DIR / "sprites" / "icons.png").read_bytes()
    width, height = struct.unpack(">II", data[16:24])
    assert height == 32 and max(icons) < width // 32
