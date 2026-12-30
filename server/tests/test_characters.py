import uuid

import pytest

from apps.characters.models import Character, Vocation


def create(client, name="Aldric", vocation="ranger"):
    pk = Vocation.objects.get(key=vocation).pk
    return client.post("/api/characters", {"name": name, "vocation": pk}, format="json")


def test_create_and_list(make_account, api_for):
    client = api_for(make_account())
    assert [v["key"] for v in client.get("/api/vocations").json()] == ["vanguard", "ranger", "arcanist", "warden", "monk", "necromancer"]
    assert create(client, "aldric the bold").status_code == 201
    [character] = client.get("/api/characters").json()
    assert character["name"] == "Aldric The Bold"
    assert character["vocation"]["key"] == "ranger"
    assert (Character.objects.get().hp, Character.objects.get().mp) == (130, 81)
    assert Character.objects.get().attributes.get(key="DEXTERITY").base_value == 16
    assert Character.objects.get().skills.count() == 7


@pytest.mark.parametrize("name", ["Al", "Al3x", "Two  Spaces", "God Of War", "GM Bob", "A" * 21, "<b>Bob</b>"])
def test_bad_names(make_account, api_for, name):
    assert create(api_for(make_account()), name).status_code == 400


def test_name_is_unique_across_accounts(make_account, api_for):
    create(api_for(make_account("one")))
    assert create(api_for(make_account("two")), "ALDRIC").status_code == 400


def test_character_limit(make_account, api_for):
    account = make_account()
    account.max_characters = 1
    account.save()
    client = api_for(account)
    create(client)
    assert create(client, "Second").status_code == 400


def test_delete(make_account, make_character, api_for):
    owner, stranger = make_account("one"), make_account("two")
    character = make_character(owner)
    url = f"/api/characters/{character.pk}"
    assert api_for(stranger).delete(url).status_code == 409
    Character.objects.update(lease_token=uuid.uuid4())
    assert api_for(owner).delete(url).status_code == 409  # online
    Character.objects.update(lease_token=None)
    assert api_for(owner).delete(url).status_code == 204
    assert api_for(owner).get("/api/characters").json() == []


def test_outfits(make_account, make_character, api_for):
    owner, stranger = make_account("one"), make_account("two")
    url = f"/api/characters/{make_character(owner).pk}/outfit"
    wear = lambda client, outfit: client.put(url, {"outfit": outfit}, format="json")  # noqa: E731
    colors = ["#112233", "#AABBCC", "#000000", "#ffffff"]
    reply = wear(api_for(owner), {"sprite": "warrior", "colors": colors})
    assert reply.json()["outfit"] == {"sprite": "warrior", "colors": [c.lower() for c in colors]}
    assert wear(api_for(stranger), {"sprite": "warrior"}).status_code == 409
    for bad in (
        {"sprite": "dragon"}, {"sprite": "nope"}, {"sprite": ["warrior"]}, {}, "warrior", {"sprite": "warrior", "scale": 250},
        {"sprite": "warrior", "colors": colors[:3]}, {"sprite": "warrior", "colors": ["red"] * 4},
    ):  # fmt: skip
        assert wear(api_for(owner), bad).status_code == 400, bad
    assert wear(api_for(owner), None).json()["outfit"] is None
    Character.objects.update(lease_token=uuid.uuid4())
    assert wear(api_for(owner), {"sprite": "warrior"}).status_code == 409


def test_ticket_only_for_own_character(make_account, make_character, api_for):
    owner, stranger = make_account("one"), make_account("two")
    data = {"character": make_character(owner).pk}
    assert api_for(stranger).post("/api/game/ticket", data, format="json").status_code == 404
    assert api_for(owner).post("/api/game/ticket", data, format="json").json()["ticket"]
