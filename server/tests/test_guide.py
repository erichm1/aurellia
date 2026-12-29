"""What the client's map and bots know about the world."""

import pytest

pytestmark = pytest.mark.django_db


def test_guide_covers_the_world(content, api_for, make_account, settings):
    api = api_for(make_account("hero"))
    guide = api.get("/api/guide").json()
    assert guide["bots"] is True
    slots = {m["slot"] for m in guide["maps"]}
    for part in ("links", "people", "towns", "chests", "spawns", "places"):
        assert guide[part] and {row["slot"] for row in guide[part]} <= slots
    assert {link["to"]["slot"] for link in guide["links"]} <= slots
    assert {row["monster"] for row in guide["spawns"]} <= set(guide["monsters"])
    people, places = {row["key"] for row in guide["people"]}, {row["key"] for row in guide["places"]}
    kinds = {"KILL": guide["monsters"], "EXPLORE": places}
    for quest in guide["quests"]:
        assert quest["name"]
        assert {quest["giver"], quest["receiver"]} <= people
        for goal in (goal for stage in quest["stages"] for goal in stage):
            assert goal["npc"] in people | {""}
            assert goal["target"] in kinds.get(goal["kind"], [goal["target"]])
    settings.BOTS_ALLOWED = False
    assert api.get("/api/guide").json()["bots"] is False


def test_guide_follows_the_content(content, api_for, make_account):
    from apps.world.models import ContentRevision, Npc

    api = api_for(make_account("hero"))
    assert api.get("/api/guide").json()["people"]
    Npc.objects.all().delete()
    ContentRevision.objects.update(checksum="something else")
    assert api.get("/api/guide").json()["people"] == []
