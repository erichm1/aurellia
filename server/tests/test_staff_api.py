"""Roles, punishments, logs and everything else in the admin panel that works without the game."""

import re
from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction
from django.db.models import F
from django.utils import timezone

from apps import append_only
from apps.accounts.models import Account, AccountToken, RefreshToken
from apps.characters.models import CharacterQuest, DungeonLockout
from apps.items.models import GoldLedger, GoldTotal, Item, ItemLedger, ItemTotal
from apps.world import sync
from apps.liveops.models import ChatMessage, RateEvent, RateStage, ServerCommand
from apps.staff.models import AccountRole, AuditLog, Punishment, Report
from apps.staff.roles import PERMISSIONS, ROLES, combine
from apps.world.models import GameMap, ItemDef, Quest, Zone
from tests.conftest import PASSWORD

WHY = {"reason": "because of a test"}


@pytest.fixture
def staff(make_account, api_for):
    """Logs in as somebody with these roles, or as a player."""

    def make(*roles, name=None):
        account = make_account(name or "_".join(roles).lower() or "player")
        AccountRole.objects.bulk_create(AccountRole(account=account, role=role) for role in roles)
        api = api_for(account)
        api.account = account
        return api

    return make


def send(api, method, path, data=None):
    return getattr(api, method)(f"/api/staff/{path}", data, format="json")


def test_roles_add_up():
    assert not combine([]).permissions and combine(["NONSENSE"]).rank == 0
    both = combine(["EDITOR", "TUTOR"])
    assert (both.rank, both.title, both.roles) == (20, "Tutor", ("TUTOR", "EDITOR"))
    assert both.may("content.edit") and both.may("reports.handle") and not both.may("players.edit")
    assert ROLES["GOD"].permissions == set(PERMISSIONS)
    for key in ("EDITOR", "TUTOR", "CM", "GM"):  # only GOD can hand out power, real goods or invulnerability
        assert not ROLES[key].permissions & {"roles.manage", "players.edit", "players.override_cap", "game.god", "server.manage"}


# Every address of the panel, and who gets past the door. EDITOR and players get nowhere.
DOORS = [
    ("get", "matrix", "TUTOR CM GM GOD"),
    ("get", "status", "CM GM GOD"),
    ("post", "announce", "CM GM GOD"),
    ("post", "server/save", "GOD"),
    ("post", "server/restart", "GOD"),
    ("post", "server/cancel-restart", "GOD"),
    ("get", "upkeep", "GOD"),
    ("put", "upkeep", "GOD"),
    ("post", "backups", "GOD"),
    ("get", "accounts", "TUTOR CM GM GOD"),
    ("get", "accounts/{account}", "TUTOR CM GM GOD"),
    ("put", "accounts/{account}/roles", "GOD"),
    ("post", "accounts/{account}/punishments", "GM GOD"),
    ("post", "punishments/{punishment}/lift", "GM GOD"),
    ("get", "characters/{character}", "TUTOR CM GM GOD"),
    ("patch", "characters/{character}", "GOD"),
    ("post", "characters/{character}/kick", "GM GOD"),
    ("post", "characters/{character}/move", "GM GOD"),
    ("post", "characters/{character}/rename", "GOD"),
    ("post", "characters/{character}/give", "GM GOD"),
    ("post", "characters/{character}/take", "GOD"),
    ("get", "rates", "CM GM GOD"),
    ("put", "rates", "CM GOD"),
    ("post", "events", "CM GOD"),
    ("delete", "events/{event}", "CM GOD"),
    ("get", "reports", "TUTOR CM GM GOD"),
    ("get", "reports/{report}", "TUTOR CM GM GOD"),
    ("patch", "reports/{report}", "TUTOR CM GM GOD"),
    ("get", "logs/staff", "GM GOD"),
    ("get", "logs/items", "GM GOD"),
    ("get", "logs/gold", "GM GOD"),
    ("get", "logs/chat", "GM GOD"),
    ("get", "economy", "GM GOD"),
    ("get", "ranking", "TUTOR CM GM GOD"),
    ("get", "wiki", "EDITOR TUTOR CM GM GOD"),
]


def test_every_door_opens_only_for_the_right_roles(staff, make_account, make_character, api_for):
    now = timezone.now()
    target = make_account("target")
    character = make_character(target)
    ids = {
        "account": target.pk, "character": character.pk,
        "report": Report.objects.create(reporter=character, target=character, body="hello").pk,
        "event": RateEvent.objects.create(name="x", kind="XP", multiplier_bp=1, starts_at=now, ends_at=now + timedelta(hours=1)).pk,
        "punishment": Punishment.objects.create(kind="MUTE", account=target, reason="spam").pk,
    }  # fmt: skip
    people = {role: staff(role) for role in ROLES} | {"PLAYER": staff()}
    for method, path, roles in DOORS:
        address = path.format(**ids)
        assert send(api_for(), method, address).status_code == 401, address
        for role, api in people.items():
            if method == "delete" and role in roles.split():
                continue  # tried in test_events
            refused = send(api, method, address).status_code == 403  # an empty request that is let in gets some other answer
            assert refused == (role not in roles.split()), (method, address, role)


def test_the_wiki_is_written_from_the_content(staff):
    book = staff("EDITOR").get("/api/staff/wiki").json()
    assert {"monsters", "items", "spells", "quests", "maps", "classes", "tree", "raids", "tides"} <= set(book)
    larvae = next(spawn for spawn in book["maps"][0]["spawns"] if spawn["monster"] == "meadow_larva")
    assert larvae["amount"] == 5  # not more in a meadow
    rathmoor = next(game_map for game_map in book["maps"] if game_map["key"] == "rathmoor")
    asked = next(game_map for game_map in sync.read("world.json")["maps"] if game_map["key"] == "rathmoor")
    assert rathmoor["spawns"][0]["amount"] == round(asked["spawns"][0]["amount"] * book["density"] / 100)
    assert book["tree"]["size"] > len(book["tree"]["nodes"]) > 100 and "links" not in book["tree"]


def test_unknown_addresses(staff, make_character):
    god = staff("GOD")
    character = make_character(god.account)
    for method, path in [
        ("post", "server/permission"), ("post", f"characters/{character.pk}/delete"), ("post", f"characters/{character.pk}/ask"),
        ("get", "logs/passwords"), ("get", "logs/number"), ("get", "accounts/999"), ("post", "characters/999/kick"),
    ]:  # fmt: skip
        assert send(god, method, path, WHY).status_code == 404, path
    for text in ("²", "9" * 40, "-1", "x"):
        assert god.get("/api/staff/logs/gold", {"character": text, "before": text}).status_code == 200


def test_without_the_game_nothing_happens(staff, make_account, make_character):
    god = staff("GOD")
    character = make_character(make_account("target"))
    for path, data in [
        ("announce", {"text": "hi"}), ("server/save", {}), (f"characters/{character.pk}/give", WHY | {"item": "x", "quantity": 1, "test": False}),
    ]:  # fmt: skip
        response = send(god, "post", path, data)
        assert response.status_code == 503 and "not running" in response.json()["detail"]
    assert send(god, "patch", f"characters/{character.pk}", WHY | {"changes": {"level": 5}}).status_code == 503
    assert send(god, "get", "status").json() == {"running": False, "last_seen": None}
    assert not ServerCommand.objects.exists() and not AuditLog.objects.exists()


# --------------------------------------------------------------------- roles


def test_only_the_command_line_makes_a_god(staff, make_account, capsys):
    account = make_account("Boss")
    call_command("role", "boss", "god")
    assert "Boss is now: God." in capsys.readouterr().out
    assert [r.role for r in account.roles.all()] == ["GOD"]
    entry = AuditLog.objects.get()
    assert (entry.actor_id, entry.actor_name, entry.detail) == (None, "server", {"roles": [[], ["GOD"]]})
    call_command("role", "Boss", "GOD")  # again: no change, no entry
    assert AuditLog.objects.count() == 1
    call_command("role", "Boss", "GOD", "--remove")
    assert not account.roles.exists()
    with pytest.raises(CommandError, match="no account"):
        call_command("role", "nobody", "GOD")
    assert ServerCommand.objects.filter(kind="REFRESH_ACCOUNT", payload={"account": account.pk}).count() == 3


def test_giving_roles(staff):
    god, gm, player = staff("GOD"), staff("GM"), staff()
    path = f"accounts/{player.account.pk}/roles"
    assert send(god, "put", path, WHY | {"roles": ["GOD"]}).status_code == 403
    assert send(god, "put", path, WHY | {"roles": ["KING"]}).status_code == 400
    assert send(god, "put", path, {"roles": ["CM"]}).status_code == 400  # no reason
    assert send(god, "put", path, WHY | {"roles": ["CM", "EDITOR"]}).json() == {"roles": ["CM", "EDITOR"]}
    assert set(player.account.roles.values_list("granted_by", flat=True)) == {god.account.pk}
    assert player.get("/api/staff/rates").status_code == 200  # at once, without a new login
    assert send(god, "put", path, WHY | {"roles": []}).json() == {"roles": []}
    assert player.get("/api/staff/rates").status_code == 403
    assert send(god, "put", f"accounts/{god.account.pk}/roles", WHY | {"roles": []}).status_code == 403
    other = staff("GOD", name="other_god")
    assert send(god, "put", f"accounts/{other.account.pk}/roles", WHY | {"roles": []}).status_code == 403
    assert send(god, "put", f"accounts/{gm.account.pk}/roles", WHY | {"roles": []}).status_code == 200


def test_the_session_says_what_you_may_do(staff, api_for):
    staff("TUTOR")
    staff()
    for name, expected in (("tutor", sorted(ROLES["TUTOR"].permissions)), ("player", [])):
        session = api_for().post("/api/auth/login", {"login": name, "password": PASSWORD}, format="json").json()
        assert session["permissions"] == expected


# --------------------------------------------------------------- punishments


def test_a_ban_shuts_every_door(staff, api_for):
    gm, player = staff("GM"), staff()
    browser = api_for()
    credentials = {"login": "player", "password": PASSWORD}
    assert browser.post("/api/auth/login", credentials, format="json").status_code == 200
    path = f"accounts/{player.account.pk}/punishments"
    assert send(gm, "post", path, {"kind": "BAN", "minutes": 60}).status_code == 400  # no reason
    assert send(gm, "post", path, {"kind": "BAN", "reason": "botting"}).status_code == 400  # for how long?
    assert send(gm, "post", path, {"kind": "BAN", "minutes": 60, "reason": "botting"}).status_code == 201
    assert "already in force" in send(gm, "post", path, {"kind": "BAN", "minutes": None, "reason": "botting"}).json()["detail"]

    assert player.get("/api/characters").status_code == 401
    assert browser.post("/api/auth/refresh").status_code == 401
    assert not RefreshToken.objects.filter(account=player.account, revoked_at=None).exists()
    refused = api_for().post("/api/auth/login", credentials, format="json")
    assert refused.status_code == 403 and refused.json()["code"] == "banned" and refused.json()["detail"].endswith("Reason: botting")
    wrong = api_for().post("/api/auth/login", credentials | {"password": "guess"}, format="json")
    assert wrong.status_code == 401 and "banned" not in str(wrong.json())  # strangers learn nothing

    punishment = Punishment.objects.get()
    assert send(gm, "post", f"punishments/{punishment.pk}/lift", WHY).status_code == 204
    assert send(gm, "post", f"punishments/{punishment.pk}/lift", WHY).status_code == 404
    assert api_for().post("/api/auth/login", credentials, format="json").status_code == 200
    assert [e.detail for e in AuditLog.objects.order_by("id")] == [{"kind": "BAN", "minutes": 60}, {"lifted": "BAN"}]
    [shown] = send(gm, "get", f"accounts/{player.account.pk}").json()["punishments"]
    assert not shown["active"] and shown["by"] == shown["lifted_by"] == "gm"


def test_a_ban_runs_out(staff):
    player = staff()
    Punishment.objects.create(kind="BAN", account=player.account, reason="x", expires_at=timezone.now() + timedelta(minutes=1))
    assert player.get("/api/characters").status_code == 401
    Punishment.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert player.get("/api/characters").status_code == 200


def test_staff_cannot_touch_their_own_rank(staff, make_character):
    gm, other, god = staff("GM"), staff("GM", name="gm2"), staff("GOD")
    for target in (gm, other, god):
        path = f"accounts/{target.account.pk}/punishments"
        assert send(gm, "post", path, {"kind": "MUTE", "minutes": 5, "reason": "spam"}).status_code == 403
    theirs, own = make_character(god.account, "Zeus"), make_character(gm.account, "Mine")
    assert send(gm, "post", f"characters/{theirs.pk}/move", {"to": None}).status_code == 403
    assert send(gm, "post", f"characters/{own.pk}/move", {"to": None}).status_code == 503  # allowed; only the game is missing
    mute = Punishment.objects.create(kind="MUTE", account=other.account, reason="by god")
    assert send(gm, "post", f"punishments/{mute.pk}/lift", WHY).status_code == 403


def test_jail_needs_a_jail(staff, content):
    gm, player = staff("GM"), staff()
    Zone.objects.filter(kind="JAIL").delete()
    data = {"kind": "JAIL", "minutes": 5, "reason": "spam"}
    refused = send(gm, "post", f"accounts/{player.account.pk}/punishments", data)
    assert refused.status_code == 400 and "no jail" in refused.json()["detail"]


# ------------------------------------------------------------------- players


def test_what_each_role_sees_of_a_player(staff, make_character, api_for):
    tutor, gm, player = staff("TUTOR"), staff("GM"), staff()
    make_character(player.account, "Aldric")
    alt = staff(name="alt")
    for name in ("player", "alt"):
        api_for().post("/api/auth/login", {"login": name, "password": PASSWORD}, format="json")
    path = f"accounts/{player.account.pk}"
    assert not {"email", "logins", "same_address"} & set(send(tutor, "get", path).json())
    seen = send(gm, "get", path).json()
    assert seen["email"] == "player@example.com" and seen["logins"][0]["succeeded"]
    assert seen["same_address"] == [{"id": alt.account.pk, "username": "alt"}]

    for other, seen in ((staff("GOD"), False), (gm, True)):  # not those of a higher rank, but their own
        assert ("email" in send(gm, "get", f"accounts/{other.account.pk}").json()) == seen

    def search(api, **query):
        return [row["username"] for row in api.get("/api/staff/accounts", query).json()]

    assert search(tutor, q="ALDR") == search(gm, q="player@") == ["player"] and search(tutor, q="player@") == []
    assert set(search(gm, only="staff")) == {"tutor", "gm", "god"}
    assert search(gm, only="online") == search(gm, only="punished") == []
    Punishment.objects.create(kind="MUTE", account=alt.account, reason="spam")
    assert search(gm, only="punished") == ["alt"]
    assert send(gm, "get", "accounts?only=punished").json()[0]["punished"] == ["MUTE"]


def test_looking_at_a_character(staff, make_character):
    tutor, player = staff("TUTOR"), staff()
    character = make_character(player.account)
    Item.objects.create(character=character, item_def=ItemDef.objects.first(), quantity=1, place=1, slot=0, is_test=True)
    data = send(tutor, "get", f"characters/{character.pk}").json()
    assert data["name"] == "Aldric" and data["class"] == "vanguard" and data["attributes"]["STRENGTH"] >= 1
    assert data["items"][0]["test"] is True


def test_quests_and_lockouts_of_a_character(staff, make_character):
    tutor, character = staff("TUTOR"), make_character(staff().account)
    now = timezone.now()
    first, second = Quest.objects.order_by("id")[:2]
    CharacterQuest.objects.create(character=character, quest=first, state="DONE", times_completed=2, available_at=now)
    CharacterQuest.objects.create(character=character, quest=second, state="ACTIVE", stage=1)
    crypt = GameMap.objects.get(key="crypt")
    DungeonLockout.objects.create(character=character, map=crypt, locked_until=now + timedelta(hours=1))
    data = send(tutor, "get", f"characters/{character.pk}").json()
    assert [(q["name"], q["state"], q["stage"], q["times"]) for q in data["quests"]] == [
        (first.name, "DONE", 1, 2), (second.name, "ACTIVE", 2, 0),
    ]  # fmt: skip
    assert [lock["name"] for lock in data["lockouts"]] == ["The Sunken Crypt"]


def test_changes_are_checked(staff, make_character):
    god, gm = staff("GOD"), staff("GM")
    character = make_character(staff().account)
    path = f"characters/{character.pk}"
    for changes in ({"level": 0}, {"gold": -1}, {"attributes": {"LUCKY": 5}}, {"attributes": {"LUCK": 0}}, {"skills": {"SWORD": 5000}}):
        assert send(god, "patch", path, WHY | {"changes": changes}).status_code == 400, changes
    make_character(god.account, "Taken")
    assert send(god, "post", f"{path}/rename", WHY | {"name": "taken"}).status_code == 400
    assert send(god, "post", f"{path}/rename", WHY | {"name": "aldric"}).status_code == 503  # own name in other letters is fine
    real = WHY | {"item": "gold_ring", "quantity": 1, "test": False}
    assert send(gm, "post", f"{path}/give", real).status_code == 403
    assert send(gm, "post", f"{path}/give", real | {"test": True}).status_code == 503


# --------------------------------------------------------------------- rates


def test_rates(staff):
    cm = staff("CM")
    brackets = [{"level_min": 1, "level_max": 99, "multiplier": 3}, {"level_min": 100, "level_max": None, "multiplier": 1.5}]
    shown = send(cm, "put", "rates", {"kind": "XP", "brackets": brackets}).json()
    assert shown["stages"]["XP"] == brackets
    assert list(RateStage.objects.filter(kind="XP").order_by("level_min").values_list("multiplier_bp", flat=True)) == [30_000, 15_000]
    assert AuditLog.objects.get().detail["XP"][1] == brackets
    overlap = [brackets[0], brackets[1] | {"level_min": 99}]
    for wrong in (overlap, [], [brackets[0] | {"level_max": 0}], [brackets[0] | {"multiplier": -1}]):
        assert send(cm, "put", "rates", {"kind": "XP", "brackets": wrong}).status_code == 400
    assert send(cm, "get", "rates").json()["stages"]["XP"] == brackets and AuditLog.objects.count() == 1


def test_events(staff):
    cm = staff("CM")
    data = {"name": "Double weekend", "kinds": ["XP", "LOOT"], "multiplier": 2, "starts_at": None, "hours": 48}
    assert send(cm, "post", "events", data).status_code == 201
    events = send(cm, "get", "rates").json()["events"]
    assert {e["kind"] for e in events} == {"XP", "LOOT"} and all(e["multiplier"] == 2 for e in events)
    assert send(cm, "delete", f"events/{events[0]['id']}").status_code == 204
    assert RateEvent.objects.count() == 1 and AuditLog.objects.filter(action="rates.edit").count() == 2
    for wrong in ({"kinds": []}, {"hours": 0}, {"multiplier": -2}, {"kinds": ["RESPAWN"], "multiplier": 0.5}):
        assert send(cm, "post", "events", data | wrong).status_code == 400


def test_players_see_events_in_their_calendar(staff, client):
    cm, player = staff("CM"), staff()
    later = (timezone.now() + timedelta(days=3)).isoformat()
    rush = {"name": "Rush", "kinds": ["XP", "RESPAWN"], "multiplier": 2, "starts_at": later, "hours": 48}
    assert send(cm, "post", "events", rush).status_code == 201
    now = timezone.now()
    for name, days in (("Last week", 7), ("Long ago", 90)):
        RateEvent.objects.create(name=name, kind="LOOT", multiplier_bp=20_000, starts_at=now - timedelta(days=days + 1), ends_at=now - timedelta(days=days))
    shown = player.get("/api/calendar").json()
    assert [event["name"] for event in shown] == ["Last week", "Rush"]
    assert shown[1]["effects"] == [{"kind": "RESPAWN", "multiplier": 2}, {"kind": "XP", "multiplier": 2}]
    assert set(shown[1]) == {"name", "starts_at", "ends_at", "effects"}
    assert client.get("/api/calendar").status_code == 401


# ------------------------------------------------------------ reports, logs


def test_reports(staff, make_character):
    tutor, reporter, bad = staff("TUTOR"), staff(name="nice"), staff(name="bad")
    mine, theirs = make_character(reporter.account, "Nice One"), make_character(bad.account, "Bad One")
    ChatMessage.objects.create(character=theirs, channel=0, text="insult", created_at=timezone.now())
    ChatMessage.objects.create(character=theirs, channel=0, text="long ago", created_at=timezone.now() - timedelta(hours=2))

    def report(**changes):
        data = {"character": mine.pk, "name": "bad one", "body": "Insults me."} | changes
        return reporter.post("/api/reports", data, format="json").status_code

    assert report() == 201
    assert report(name="Nice One") == report(name="Nobody") == report(body="") == 400
    assert report(character=theirs.pk) == 404  # not their own character

    page = send(tutor, "get", "reports").json()
    [shown] = page["reports"]
    assert page["open"] == 1 and shown["target"]["name"] == "Bad One" and shown["reporter"]["name"] == "Nice One"
    assert [line["text"] for line in send(tutor, "get", f"reports/{shown['id']}").json()] == ["insult"]
    assert send(tutor, "patch", f"reports/{shown['id']}", {"status": "CLOSED", "answer": "Warned."}).status_code == 204
    assert send(tutor, "get", "reports").json() == {"open": 0, "reports": []}
    assert tutor.get("/api/staff/reports", {"closed": 1}).json()["reports"][0]["answer"] == "Warned."
    assert AuditLog.objects.get().detail == {"report": shown["id"], "status": ["OPEN", "CLOSED"]}


def test_logs(staff, make_character):
    gm = staff("GM")
    a, b = make_character(gm.account, "One"), make_character(staff().account, "Two")
    kind = ItemDef.objects.first()
    ItemLedger.objects.create(operation="t1", kind="TRADE", item_id=5, item_def_id=kind.pk, quantity_delta=1, from_character_id=a.pk, to_character_id=b.pk)
    for n in range(60):
        GoldLedger.objects.create(operation=f"g{n}", character_id=b.pk, purse="GOLD", delta=1, balance=n + 1, reason="LOOT")
    ChatMessage.objects.create(character=b, channel=1, text="Hello World", created_at=timezone.now())

    def rows(kind, **query):
        return gm.get(f"/api/staff/logs/{kind}", query).json()

    for who in (a, b):
        [trade] = rows("items", character=who.pk)["rows"]
        assert (trade["from_name"], trade["to_name"], trade["name"]) == ("One", "Two", kind.name)
    assert rows("items", item=6)["rows"] == [] and len(rows("items", operation="t1")["rows"]) == 1
    first = rows("gold", character=b.pk)
    assert len(first["rows"]) == 50 and first["more"]
    rest = rows("gold", character=b.pk, before=first["rows"][-1]["id"])
    assert [r["balance"] for r in rest["rows"]] == list(range(10, 0, -1)) and not rest["more"]
    assert [line["name"] for line in rows("chat", q="hello")["rows"]] == ["Two"]

    ItemLedger.objects.create(operation="l", kind="LOOT", item_id=90, item_def_id=kind.pk, quantity_delta=3, to_character_id=a.pk, detail={"ids": [70, 80, 90]})
    assert [len(rows("items", item=item)["rows"]) for item in (70, 75, 80, 90, 91)] == [1, 0, 1, 1, 0]
    ItemTotal.objects.create(day="2026-12-20", kind="LOOT", item_def_id=kind.pk, from_character_id=0, to_character_id=a.pk, quantity=12, times=4)
    GoldTotal.objects.create(day="2026-12-20", character_id=a.pk, purse="GOLD", reason="NPC_SELL", gained=50, paid=0, times=4)
    [day] = rows("itemdays", character=a.pk)["rows"]
    assert (day["day"], day["name"], day["quantity"], day["character_name"]) == ("2026-12-20", kind.name, 12, "One")
    assert rows("golddays")["rows"][0]["gained"] == 50 and rows("golddays", character=b.pk)["rows"] == rows("itemdays", character=b.pk)["rows"] == []


def test_addresses_of_staff_are_only_for_gods(staff):
    gm, god = staff("GM"), staff("GOD")
    AuditLog.objects.create(actor_name="x", action="announce", ip="10.0.0.1")
    assert "ip" not in send(gm, "get", "logs/staff").json()["rows"][0]
    assert send(god, "get", "logs/staff").json()["rows"][0]["ip"] == "10.0.0.1"


def test_the_economy_check_finds_what_does_not_add_up(staff, make_character):
    gm = staff("GM")
    character = make_character(gm.account)
    assert send(gm, "get", "economy").json()["problems"] == []
    type(character).objects.filter(pk=character.pk).update(gold=500)  # out of nowhere
    data = send(gm, "get", "economy").json()
    assert data["gold"] == 500 and data["problems"] and data["richest"][0]["name"] == "Aldric"
    GoldLedger.objects.create(operation="x", character_id=character.pk, purse="GOLD", delta=500, balance=500, reason="LOOT")
    data = send(gm, "get", "economy").json()
    assert data["problems"] == [] and data["flows"] == {"LOOT": [500, 0]} and data["earners"][0]["gained"] == 500


def test_the_economy_check_leaves_computer_players_out(staff, make_character):
    """What they own is never written into the ledgers, so it could never add up."""
    gm = staff("GM")
    character = make_character(gm.account)
    robot = Account.objects.create(username="robot", email="robot@example.com", cpu="vanguard")
    type(character).objects.filter(pk=character.pk).update(account=robot, gold=700)
    data = send(gm, "get", "economy").json()
    assert data["problems"] == [] and data["gold"] == 0 and data["cpu_gold"] == 700 and data["richest"][0]["cpu"]


def test_the_economy_check_adds_only_what_is_new(staff, make_character):
    gm = staff("GM")
    character = make_character(gm.account)

    def earn(delta, ago=0):
        row = GoldLedger.objects.create(operation="x", character_id=character.pk, purse="GOLD", delta=delta, balance=delta, reason="LOOT")
        GoldLedger.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=ago))
        type(character).objects.filter(pk=character.pk).update(gold=F("gold") + delta)

    for delta, ago in ((100, 3), (20, 2), (7, 0), (3, 0)):
        earn(delta, ago)
        assert send(gm, "get", "economy").json()["problems"] == []
    data = send(gm, "get", "economy").json()
    assert data["flows"] == {"LOOT": [10, 0]} and data["earners"][0]["times"] == 2  # only the last day
    GoldLedger.objects.all().delete()  # another database: nothing of the old one may stay in the sum
    problems = send(gm, "get", "economy").json()["problems"]
    assert [problem["extra"] for problem in problems] == [130]


def test_the_audit_log_cannot_be_changed(db):
    append_only.install(connection, append_only.AUDIT)  # the test database starts without it, see conftest
    try:
        AuditLog.objects.create(actor_name="x", action="y")
        for change in (lambda rows: rows.update(action="z"), lambda rows: rows.delete()):
            with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
                change(AuditLog.objects.all())
        assert AuditLog.objects.get().action == "y"
    finally:
        append_only.remove(connection, append_only.AUDIT)


# ------------------------------------------------------------ password reset


def test_choosing_a_new_password(staff, api_for, mailoutbox):
    staff()
    browser, new = api_for(), "a much better battery"
    browser.post("/api/auth/login", {"login": "player", "password": PASSWORD}, format="json")
    known, unknown = (browser.post("/api/auth/forgot-password", {"login": who}, format="json") for who in ("PLAYER@example.com", "nobody"))
    assert known.json() == unknown.json() and known.status_code == unknown.status_code == 200
    [mail] = mailoutbox
    token = re.search(r"\?reset=([\w-]+)", mail.body)[1]

    def reset(password, token=token):
        return browser.post("/api/auth/reset-password", {"token": token, "password": password}, format="json")

    assert reset("short").status_code == 400 and reset(new, "wrong").status_code == 400
    assert browser.post("/api/auth/verify-email", {"token": token}, format="json").status_code == 400  # good for one purpose only
    assert reset(new).status_code == 200 and reset(new).status_code == 400
    assert browser.post("/api/auth/refresh").status_code == 401  # logged out everywhere
    assert browser.post("/api/auth/login", {"login": "player", "password": PASSWORD}, format="json").status_code == 401
    assert browser.post("/api/auth/login", {"login": "player", "password": new}, format="json").status_code == 200


def test_a_reset_link_expires(staff, api_for, mailoutbox):
    staff()
    api_for().post("/api/auth/forgot-password", {"login": "player"}, format="json")
    AccountToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    token = re.search(r"\?reset=([\w-]+)", mailoutbox[0].body)[1]
    data = {"token": token, "password": "a much better battery"}
    assert api_for().post("/api/auth/reset-password", data, format="json").status_code == 400


@pytest.mark.django_db
def test_what_somebody_learned_in_the_passive_tree(api_for, make_account, make_character):
    call_command("role", make_account("boss").username, "GOD", verbosity=0)
    from apps.accounts.models import Account
    from apps.world.models import GameRules

    nodes = GameRules.of("tree")["nodes"]
    keystone = next(n for n in nodes if n["kind"] == "KEYSTONE")
    character = make_character(make_account("player"), passives={"nodes": [[keystone["id"], None], [nodes[5]["id"], 1], [999_999, None]], "gems": []})
    seen = api_for(Account.objects.get(username="boss")).get(f"/api/staff/characters/{character.pk}").json()
    assert seen["passives"] == {"learned": 2, "notable": [keystone["name"]], "gems": []}
