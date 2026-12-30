"""Sprites that were drawn in the studio."""

import base64
import json
import struct
import zlib

import pytest

from apps.characters.models import Character
from apps.world import looks
from apps.world.models import ContentRevision
from tests.test_studio import item, monster, save, save_item, studio  # noqa: F401


def png(width, height, *, colors=6, rows=None, extra=b""):
    chunk = lambda name, body: struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))  # noqa: E731
    size = (rows or height) * (1 + width * (4 if colors == 6 else 3))
    parts = chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colors, 0, 0, 0)), chunk(b"sRGB", b"\0"), chunk(b"IDAT", zlib.compress(bytes(size))), chunk(b"IEND", b"")
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"".join(parts) + extra).decode()


OWL = {"key": "own_owl", "name": "Owl", "kind": "creature", "picture": png(768, 64), "height": 40, "center": 45, "flies": True}
ROBE = OWL | {"key": "own_robe", "name": "Robe", "kind": "outfit", "mask": png(768, 64)}
BLADE = {"key": "own_blade", "name": "Blade", "kind": "item", "group": "Swords", "picture": png(32, 32)}


def draw(studio, entry, version=None, key=None):  # noqa: F811
    return studio.put(f"/api/studio/drawn/{key or entry['key']}", {"value": entry, "version": version}, format="json")


def test_drawing_and_using_them(studio, own_content):  # noqa: F811
    for entry in (OWL, ROBE, BLADE):
        reply = draw(studio, entry)
        assert reply.status_code == 200, reply.json()
    assert [entry["key"] for entry in json.loads((own_content / "drawn.json").read_text("utf-8"))][-3:] == ["own_owl", "own_robe", "own_blade"]
    assert looks.clean_look({"sprite": "own_owl"}) == {"sprite": "own_owl"}
    colors = ["#112233"] * 4
    assert looks.clean_outfit({"sprite": "own_robe", "colors": colors}) == {"sprite": "own_robe", "colors": colors}
    with pytest.raises(looks.LookError):
        looks.clean_outfit({"sprite": "own_owl"})  # not for players

    goblin, mace = monster(studio, "goblin"), item(studio, "mace")
    assert save(studio, goblin["value"] | {"look": {"sprite": "own_owl"}}, goblin["version"]).status_code == 200
    assert save_item(studio, mace["value"] | {"sprite": "own_blade"}, mace["version"]).status_code == 200
    found = next(it for it in studio.get("/api/studio").json()["drawn"] if it["value"]["key"] == "own_owl")
    assert draw(studio, OWL | {"kind": "outfit"}, found["version"]).status_code == 409
    before = ContentRevision.current()
    assert draw(studio, OWL | {"name": "Barn owl"}, found["version"]).status_code == 200
    assert ContentRevision.current() != before  # so that the game hears of it
    for key, reason in (("own_owl", "Goblin"), ("own_blade", "looks like this")):
        reply = studio.delete(f"/api/studio/drawn/{key}")
        assert reply.status_code == 409 and reason in reply.json()["detail"]
    found = next(it for it in studio.get("/api/studio").json()["drawn"] if it["value"]["key"] == "own_robe")
    assert draw(studio, ROBE | {"name": "Silk robe"}).status_code == 409  # there is one already
    assert draw(studio, ROBE | {"name": "Silk robe"}, found["version"]).status_code == 200
    assert looks.tileset()["looks"]["own_robe"]["label"] == "Silk robe"
    assert studio.delete("/api/studio/drawn/own_robe").status_code == 204
    assert "own_robe" not in looks.tileset()["looks"]


def test_what_somebody_wears_stays(studio, make_account, make_character):  # noqa: F811
    draw(studio, ROBE)
    character = make_character(make_account("wearer"))
    Character.objects.filter(pk=character.pk).update(outfit={"sprite": "own_robe"})
    reply = studio.delete("/api/studio/drawn/own_robe")
    assert reply.status_code == 409 and f"{character.name} wears it" in reply.json()["detail"]


@pytest.mark.parametrize("change", [
    {"picture": png(64, 64)}, {"picture": png(768, 64)[:-8]}, {"picture": png(768, 64, rows=63)}, {"picture": png(768, 64, rows=65)},
    {"picture": png(768, 64, extra=b"<script>")}, {"picture": "no picture"}, {"picture": base64.b64encode(b"GIF89a").decode()}, {"mask": png(32, 32)},
    {"key": "owl"}, {"kind": "tree"}, {"name": ""}, {"height": 65}, {"center": "4"}, {"flies": 1}, {"group": "Swords"}, {"more": 1},
    {"kind": "item"},
])  # fmt: skip
def test_what_is_not_a_sprite(studio, own_content, change):  # noqa: F811
    entry = OWL | change
    before = (own_content / "drawn.json").read_bytes()
    reply = draw(studio, entry)
    assert reply.status_code == 400 and reply.json()["detail"], change
    assert (own_content / "drawn.json").read_bytes() == before


def test_only_the_groups_there_are(studio):  # noqa: F811
    assert draw(studio, BLADE | {"group": "Spoons"}).status_code == 400
    assert draw(studio, BLADE | {"picture": png(32, 32, colors=2)}).status_code == 200  # a canvas leaves out the alpha if there is none
