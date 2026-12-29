"""Copies of everything that cannot be made again: the database, and the content folder with what the studio has written.

One backup is one zip file. It holds email addresses and password hashes, so
keep it as safe as the server itself.
"""

import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from django.conf import settings

DATABASE = "game.sqlite3"  # its name inside a backup
FACTS = "backup.json"
NAME = re.compile(r"aurellia-(\d{8}-\d{6})-(\w+)\.zip")
REASONS = {"plan": "By plan", "hand": "By hand", "update": "Before an update", "restore": "Before a restore"}

# Everything from the last two days is kept, then the last one of each day, then of each week.
ALL_DAYS, DAILY_DAYS, WEEKLY_DAYS = 2, 14, 70
LEAST = 3  # and always this many


class BackupFailed(Exception):
    """`str()` says why."""


@dataclass(frozen=True, slots=True)
class Backup:
    path: Path
    made_at: datetime
    reason: str

    def describe(self) -> dict:
        return {
            "name": self.path.name, "made_at": self.made_at, "reason": REASONS.get(self.reason, self.reason),
            "size": self.path.stat().st_size,
        }  # fmt: skip


def database_path() -> Path:
    return Path(settings.DATABASES["default"]["NAME"])


def known() -> list[Backup]:
    """Newest first."""
    found = []
    for path in settings.BACKUP_DIR.glob("aurellia-*.zip"):
        if match := NAME.fullmatch(path.name):
            found.append(Backup(path, datetime.strptime(match[1], "%Y%m%d-%H%M%S").replace(tzinfo=UTC), match[2]))
    return sorted(found, key=lambda backup: backup.made_at, reverse=True)


def _open(path: Path) -> sqlite3.Connection:
    """Fails if there is no such file, instead of making an empty one."""
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True, timeout=30)


def _check(database: sqlite3.Connection) -> None:
    problem = database.execute("PRAGMA quick_check(1)").fetchone()[0]
    if problem != "ok":
        raise BackupFailed(f"The database is damaged: {problem}")


def make(reason: str) -> Backup:
    """Works while the game is running, and nobody has to wait for it."""
    folder = settings.BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    for left in folder.glob("unfinished-*"):  # by a program that was stopped in the middle
        if time.time() - left.stat().st_mtime > 86_400:
            shutil.rmtree(left, ignore_errors=True)
    try:
        with tempfile.TemporaryDirectory(dir=folder, prefix="unfinished-", ignore_cleanup_errors=True) as work:
            copy, archive = Path(work) / DATABASE, Path(work) / "backup.zip"
            with closing(_open(database_path())) as database:
                database.execute("VACUUM INTO ?", (str(copy),))  # all of it as it is at one moment
            with closing(_open(copy)) as database:
                _check(database)
                count = lambda table: database.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                facts = {"accounts": count("accounts"), "characters": count("characters")}
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as into:
                into.write(copy, DATABASE)
                for path in sorted(settings.CONTENT_DIR.rglob("*")):
                    if path.is_file():
                        into.write(path, f"content/{path.relative_to(settings.CONTENT_DIR).as_posix()}")
                into.writestr(FACTS, json.dumps(facts))
            with zipfile.ZipFile(archive) as written:
                if broken := written.testzip():
                    raise BackupFailed(f"{broken} could not be read back. Is the disk all right?")
            made_at = datetime.now(UTC).replace(microsecond=0)
            while (path := folder / f"aurellia-{made_at:%Y%m%d-%H%M%S}-{reason}.zip").exists():
                made_at += timedelta(seconds=1)
            os.replace(archive, path)
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        raise BackupFailed(f"The backup failed: {error}") from error
    prune()
    return Backup(path, made_at, reason)


def outdated(backups: list[Backup], now: datetime) -> list[Backup]:
    """Which of them, sorted newest first, can go."""
    seen, gone = set(), []
    for number, backup in enumerate(backups):
        age = now - backup.made_at
        if age < timedelta(days=ALL_DAYS):
            period = backup.path
        elif age < timedelta(days=DAILY_DAYS):
            period = backup.made_at.date()
        else:
            period = backup.made_at.isocalendar()[:2]
        if number >= LEAST and (period in seen or age > timedelta(days=WEEKLY_DAYS)):
            gone.append(backup)
        seen.add(period)
    return gone


def prune() -> None:
    for backup in outdated(known(), datetime.now(UTC)):
        backup.path.unlink(missing_ok=True)


# ------------------------------------------------------------------- restore


def look_into(path: Path) -> dict:
    """What a backup holds. Raises BackupFailed if it is not one."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if DATABASE not in names:
                raise BackupFailed(f"{path.name} is not a backup of the game.")
            return json.loads(archive.read(FACTS)) if FACTS in names else {}
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        raise BackupFailed(f"{path.name} cannot be read: {error}") from error


def set_content_aside() -> Path:
    """For when there is no database to make a real backup of."""
    return Path(shutil.copytree(settings.CONTENT_DIR, settings.BACKUP_DIR / f"content-before-restore-{int(time.time())}"))


def restore(path: Path, database: bool = True, content: bool = True) -> None:
    """Puts back what a backup holds. Nothing may be running, and the caller has made a backup of what is there now."""
    settings.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=settings.BACKUP_DIR, prefix="unfinished-", ignore_cleanup_errors=True) as work:
            with zipfile.ZipFile(path) as archive:
                archive.extractall(work)  # never leaves the folder, whatever the names in the file say
            if database:
                with closing(_open(Path(work) / DATABASE)) as source:
                    _check(source)
                    _put_back(source)
            if content:
                _put_back_content(Path(work) / "content")
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        raise BackupFailed(f"The backup could not be restored: {error}") from error


def _put_back(source: sqlite3.Connection) -> None:
    target = database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not _readable(target):
        for path in (target, target.with_name(f"{target.name}-wal"), target.with_name(f"{target.name}-shm")):
            if path.exists():
                path.rename(path.with_name(f"damaged-{int(time.time())}-{path.name}"))
    with closing(sqlite3.connect(target, timeout=5)) as into:
        source.backup(into)  # all or nothing, unlike copying files


def _readable(path: Path) -> bool:
    try:
        with closing(_open(path)) as database:
            _check(database)
            return True
    except (sqlite3.DatabaseError, BackupFailed):
        return False


def _put_back_content(source: Path) -> None:
    folder = settings.CONTENT_DIR
    wanted = {path.relative_to(source) for path in source.rglob("*") if path.is_file()}
    for name in wanted:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, folder / name)
    for path in list(folder.rglob("*")):  # maps that were made later, for example
        if path.is_file() and path.relative_to(folder) not in wanted:
            path.unlink()
