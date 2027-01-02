"""What the game does by itself: planned restarts, backups, and throwing away what is old."""

import os
import socket
import sqlite3
import subprocess
import sys
import time
import zipfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.accounts.models import AccountToken, LoginEvent, RefreshToken
from apps.liveops import backups, cleanup
from apps.liveops.models import ServerCommand, ServerStatus, Upkeep
from apps.staff import services
from apps.staff.models import AuditLog
from game.desk import SETTLING, Desk
from game.persistence import Persistence, Plan

PLAN = {"restarts": True, "restart_days": [], "restart_times": ["05:00"], "restart_message": "Good morning.", "backup_hours": 12, "cpu_players": True, "auto_sell_percent": 50, "monster_density": 150, "pvp": "OPEN", "pvp_level": 50}

# ---------------------------------------------------------------- restarts


def plan_at(at: float, **extra) -> Plan:
    """Every day at the time of day of that moment."""
    then = datetime.fromtimestamp(at)
    return Plan(times=((then.hour, then.minute),), **extra)


@pytest.fixture
def desk(monkeypatch):
    said, now = [], [datetime(2027, 3, 10, 4, 0).timestamp()]
    monkeypatch.setattr("game.desk.time.time", lambda: now[0])
    desk = Desk(SimpleNamespace(announce=said.append, restarting=False))
    return desk, said, now


def test_a_planned_restart(desk):
    desk, said, now = desk
    five = datetime(2027, 3, 10, 5, 0).timestamp()
    plan = plan_at(five, message="Good morning.")
    desk._follow(plan)
    assert desk.restart_at is None and desk.next_restart() == five
    while now[0] < five + 1:
        now[0] += 0.7
        desk._follow(plan)
        desk._count_down()
    assert desk.server.restarting
    assert said == [f"The server restarts in {left}. Good morning." for left in (
        "10 minutes", "5 minutes", "2 minutes", "1 minute", "30 seconds", "10 seconds", "5 seconds",
    )]  # fmt: skip


def test_a_new_game_does_not_restart_at_once(desk, monkeypatch):
    desk, said, now = desk
    desk._follow(plan_at(now[0] + 60))
    assert desk.restart_at is None
    assert desk.next_restart() == pytest.approx(now[0] + 60 + 86_400)


def test_calling_off_one_restart_leaves_the_next(desk):
    desk, said, now = desk
    now[0] += SETTLING
    at = now[0] + 300
    desk._follow(plan_at(at))
    assert desk.restart_at == at and said == ["The server restarts in 5 minutes."]
    desk._call_off()
    desk._follow(plan_at(at))
    assert desk.restart_at is None and desk.next_restart() == at + 86_400
    assert said[1:] == ["The restart was called off."]


def test_changing_the_plan_during_the_warnings(desk):
    desk, said, now = desk
    now[0] += SETTLING
    at = now[0] + 300
    desk._follow(plan_at(at))
    desk._follow(plan_at(at, message="Different words"))
    assert desk.restart_at == at
    desk._follow(Plan())
    assert desk.restart_at is None and said[-1] == "The restart was called off."


def test_a_restart_that_staff_asked_for_does_not_care_about_the_plan(desk):
    desk, said, now = desk
    now[0] += SETTLING
    desk.restart_at = now[0] + 100
    desk._follow(plan_at(now[0] + 300))
    desk._follow(Plan())
    assert desk.restart_at == now[0] + 100 and not said


def test_the_plan_in_the_panel(make_account, api_for):
    account = make_account("root")
    services.set_roles(None, account, {"GOD"})
    api = api_for(account)
    first = api.get("/api/staff/upkeep").json()
    assert first["plan"] == {"restarts": False, "restart_days": [], "restart_times": ["05:00"], "restart_message": "", "backup_hours": 6, "cpu_players": True, "auto_sell_percent": 80, "monster_density": 200, "pvp": "HARDCORE", "pvp_level": 20}
    assert first["backups"] == [] and first["next_restart"] is None
    assert Persistence._load_plan() == Plan(backup_hours=6)

    for wrong in ({"restart_times": ["25:00"]}, {"restart_times": []}, {"restart_days": [7]}, {"backup_hours": -1}, {"monster_density": 10}, {"monster_density": 500}, {"pvp": "MAYBE"}, {"pvp_level": 0}):
        assert api.put("/api/staff/upkeep", PLAN | wrong, format="json").status_code == 400
    assert not Upkeep.objects.exists()

    saved = api.put("/api/staff/upkeep", PLAN | {"restart_days": [6, 0, 6], "restart_times": ["17:30", "05:00"]}, format="json").json()
    assert saved["plan"]["restart_days"] == [0, 6] and saved["plan"]["restart_times"] == ["05:00", "17:30"]
    assert Persistence._load_plan() == Plan((0, 6), ((5, 0), (17, 30)), "Good morning.", 12, auto_sell_percent=50, monster_density=150, pvp="OPEN", pvp_level=50)
    assert AuditLog.objects.latest("id").detail["backup_hours"] == [6, 12]
    entries = AuditLog.objects.count()
    api.put("/api/staff/upkeep", saved["plan"], format="json")
    assert AuditLog.objects.count() == entries and Upkeep.objects.count() == 1  # nothing changed


# ----------------------------------------------------------------- backups


@pytest.fixture
def world(own_content, tmp_path, monkeypatch):
    """A small database in a file of its own, still open in the running game."""
    path = tmp_path / "live" / "game.sqlite3"
    path.parent.mkdir()
    monkeypatch.setattr(backups, "database_path", lambda: path)
    with closing(sqlite3.connect(path)) as database:
        database.executescript(
            "PRAGMA journal_mode = WAL; CREATE TABLE accounts (name); CREATE TABLE characters (name);"
            "INSERT INTO accounts VALUES ('one'); INSERT INTO characters VALUES ('Aldric'), ('Brina');"
        )
        yield SimpleNamespace(path=path, database=database, content=own_content)


def names(path) -> list[str]:
    with closing(sqlite3.connect(path)) as database:
        return [name for (name,) in database.execute("SELECT name FROM characters ORDER BY rowid")]


def test_there_and_back_again(world):
    world.database.execute("BEGIN IMMEDIATE")  # the game is in the middle of saving somebody
    world.database.execute("INSERT INTO characters VALUES ('Half saved')")
    backup = backups.make("hand")
    world.database.commit()
    assert backups.known() == [backup] and backup.describe()["reason"] == "By hand"
    assert backups.look_into(backup.path) == {"accounts": 1, "characters": 2}
    assert list(backup.path.parent.iterdir()) == [backup.path]  # nothing left lying about

    quests = world.content / "quests.json"
    before = quests.read_bytes()
    quests.write_text("oops")
    (world.content / "maps" / "new.json").write_text("{}")
    backups.restore(backup.path)
    assert names(world.path) == ["Aldric", "Brina"]
    assert quests.read_bytes() == before and not (world.content / "maps" / "new.json").exists()
    assert (world.content / "maps" / "starter.json").exists()


def test_restoring_one_half(world):
    backup = backups.make("hand")
    world.database.execute("DELETE FROM characters")
    world.database.commit()
    (world.content / "quests.json").write_text("newer")
    backups.restore(backup.path, content=False)
    assert names(world.path) == ["Aldric", "Brina"] and (world.content / "quests.json").read_text() == "newer"


def test_a_damaged_database_is_noticed_and_set_aside(world):
    backup = backups.make("hand")
    world.database.close()
    world.path.write_bytes(b"not a database at all" * 500)
    with pytest.raises(backups.BackupFailed):
        backups.make("plan")
    assert backups.known() == [backup]
    backups.restore(backup.path)
    assert names(world.path) == ["Aldric", "Brina"]
    assert len(list(world.path.parent.glob("damaged-*"))) == 1


def test_what_is_not_a_backup(world, tmp_path, own_backups):
    with pytest.raises(backups.BackupFailed):
        backups.look_into(world.content / "quests.json")
    with zipfile.ZipFile(tmp_path / "holiday.zip", "w") as archive:
        archive.writestr("photo.png", b"")
    with pytest.raises(backups.BackupFailed):
        backups.look_into(tmp_path / "holiday.zip")
    world.database.close()
    world.path.unlink()
    with pytest.raises(backups.BackupFailed):
        backups.make("hand")
    assert not world.path.exists()  # asking for a backup does not make an empty one


def test_which_backups_are_kept(own_backups):
    kept, now = [], datetime(2027, 1, 1, tzinfo=UTC)
    for _ in range(4 * 120):  # every six hours for four months
        now += timedelta(hours=6)
        kept.insert(0, backups.Backup(Path(f"{now:%m%d%H}"), now, "plan"))
        gone = backups.outdated(kept, now)
        kept = [backup for backup in kept if backup not in gone]
    ages = [(now - backup.made_at).days for backup in kept]
    assert ages[:8] == [0] * 4 + [1] * 4 and 26 <= len(ages) <= 32 and 60 <= max(ages) <= 70
    assert all(older - newer <= 1 for newer, older in zip(ages[:18], ages[1:18], strict=False))  # one for each day
    assert all(older - newer <= 8 for newer, older in zip(ages, ages[1:], strict=False))  # and for each week

    old = [backups.Backup(Path(str(day)), now - timedelta(days=400 + day), "hand") for day in range(5)]
    assert backups.outdated(old, now) == old[3:]  # the last ones stay, however old

    own_backups.mkdir()
    other = own_backups / "aurellia-my-own-notes.zip"
    other.write_text("")
    backups.prune()
    assert other.exists() and backups.known() == []


def test_when_a_backup_is_due(desk, monkeypatch, own_backups):
    desk, _, now = desk
    started = []
    monkeypatch.setattr("game.desk.asyncio.create_task", lambda work: (work.close(), started.append(now[0]))[0])
    own_backups.mkdir()
    desk._back_up_if_due()
    now[0] += SETTLING
    desk._back_up_if_due()
    assert not started  # no plan
    desk.plan = Plan(backup_hours=6)
    desk._back_up_if_due()
    assert len(started) == 1  # there was none at all
    made = datetime.fromtimestamp(now[0], UTC)
    (own_backups / f"aurellia-{made:%Y%m%d-%H%M%S}-hand.zip").write_text("")
    while len(started) < 2:
        now[0] += 60
        desk._back_up_if_due()
    assert started[1] - started[0] == pytest.approx(6 * 3600, abs=61)


def test_restore_refuses_while_the_game_runs(own_backups, settings):
    own_backups.mkdir()
    (own_backups / "aurellia-20270101-000000-hand.zip").write_text("")
    with pytest.raises(CommandError, match="no backup"):
        call_command("restore", "aurellia-1.zip", yes=True)
    with socket.socket() as game:
        game.bind(("127.0.0.1", 0))
        game.listen()
        settings.GAME_PORT = game.getsockname()[1]
        with pytest.raises(CommandError, match="still running"):
            call_command("restore", "aurellia-20270101-000000-hand.zip", yes=True)


def test_the_commands(own_content, own_backups, tmp_path):
    """The real programs on a real database: an update makes a backup, and restoring one brings the database up to date again."""
    path = tmp_path / "data" / "game.sqlite3"
    environment = os.environ | {
        "GAME_DB_PATH": str(path), "CONTENT_DIR": str(own_content), "BACKUP_DIR": str(own_backups), "GAME_PORT": "1", "API_PORT": "1",
        "DJANGO_SETTINGS_MODULE": "config.settings.dev",
    }  # fmt: skip

    def manage(*arguments, code=0) -> str:
        done = subprocess.run([sys.executable, "manage.py", *arguments], env=environment, capture_output=True, text=True, cwd=Path(__file__).parents[1])
        assert done.returncode == code, done.stderr
        return done.stdout + done.stderr

    (path.parent).mkdir()
    manage("migrate", "liveops", "0005", "--verbosity", "0")
    with closing(sqlite3.connect(path)) as database:
        assert not database.execute("SELECT 1 FROM sqlite_master WHERE name = 'upkeep'").fetchone()
    assert "will be updated" in manage("prepare")
    assert manage("prepare") == ""
    [backup] = backups.known()
    assert backup.reason == "update"
    said = manage("restore", backup.path.name, "--yes")
    assert "0 accounts, 0 characters" in said and "Done." in said
    with closing(sqlite3.connect(path)) as database:
        assert database.execute("SELECT 1 FROM sqlite_master WHERE name = 'upkeep'").fetchone()  # brought up to date again
        assert database.execute("SELECT count(*) FROM maps").fetchone()[0]
        database.execute("INSERT INTO django_migrations (app, name, applied) VALUES ('liveops', '0099_future', '2030-01-01')")
        database.commit()
    assert {b.reason for b in backups.known()} == {"update", "restore"}
    assert "By hand" not in manage("restore")
    newer = Path(manage("backup").split(" (")[0])
    assert "newer version" in manage("restore", str(newer), "--yes", code=1)


# -------------------------------------------------------------- everything else


def test_old_rows_go(make_account):
    account, now = make_account(), timezone.now()
    for number, days in enumerate((-1, 1)):
        until = now + timedelta(days=days)
        RefreshToken.objects.create(account=account, token_hash=bytes([number]), expires_at=until)
        AccountToken.objects.create(account=account, purpose="VERIFY_EMAIL", token_hash=bytes([number]), expires_at=until)
    for age in (0, 89, 91):
        LoginEvent.objects.filter(pk=LoginEvent.objects.create(account=account, succeeded=True).pk).update(created_at=now - timedelta(days=age))
    ServerCommand.objects.filter(pk=ServerCommand.objects.create(kind="SAVE").pk).update(created_at=now - timedelta(days=2))
    assert cleanup.tidy() == 4
    assert (RefreshToken.objects.count(), AccountToken.objects.count(), LoginEvent.objects.count()) == (1, 1, 2)
    assert cleanup.tidy() == 0


def test_the_login_page_knows_how_many_people_play(api_for, db):
    api = api_for()
    assert api.get("/api/online").json() == {"players": None}
    players = [{"name": "Aldric", "cpu": False}, {"name": "Bram", "cpu": True}, {"name": "Rowena", "cpu": False}]
    ServerStatus.objects.create(updated_at=timezone.now(), data={"running": True, "players": players})
    reply = api.get("/api/online")
    assert reply.status_code == 200 and reply.json() == {"players": 2}  # a number, and nothing about who it is
    ServerStatus.objects.update(updated_at=timezone.now() - timedelta(seconds=30))
    assert api.get("/api/online").json() == {"players": None}


def test_health(api_for, db):
    api = api_for()
    assert api.get("/api/health").status_code == 503
    ServerStatus.objects.create(updated_at=timezone.now(), data={"running": True})
    assert (api.get("/api/health").status_code, api.get("/api/health").json()) == (200, {"game": True})
    ServerStatus.objects.update(updated_at=timezone.now() - timedelta(seconds=30))
    assert api.get("/api/health").status_code == 503


def test_a_slow_or_broken_mail_server_gives_nothing_away(api_for, make_account, settings, monkeypatch):
    settings.EMAIL_IN_BACKGROUND = True
    sent = []

    def slowly(*arguments):
        time.sleep(0.5)
        sent.append(arguments)
        raise OSError("no such host")

    monkeypatch.setattr("apps.accounts.services.send_mail", slowly)
    make_account()
    began = time.monotonic()
    known = api_for().post("/api/auth/forgot-password", {"login": "hero"}, format="json")
    assert time.monotonic() - began < 0.4 and known.status_code == 200
    unknown = api_for().post("/api/auth/forgot-password", {"login": "nobody"}, format="json")
    assert known.json() == unknown.json()
    while not sent:
        time.sleep(0.02)


def test_guessing_from_many_addresses(api_for, make_account, settings):
    settings.LOGIN_FAILURES_PER_ACCOUNT = 6
    account = make_account()
    LoginEvent.objects.create(account=account, succeeded=True, ip="5.5.5.5")

    def login(address, password="correct horse battery"):
        return api_for().post("/api/auth/login", {"login": "hero", "password": password}, format="json", REMOTE_ADDR=address).status_code

    assert [login(f"6.6.6.{n}", "wrong guess") for n in range(7)] == [401] * 6 + [429]
    assert login("7.7.7.7") == 429
    assert login("5.5.5.5") == 200  # its owner has played from there before
