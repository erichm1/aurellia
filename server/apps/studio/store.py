"""Changes to the content files.

Every change happens inside `editing()`: it holds the database's write lock, so
two editors never overwrite each other, and publishes before letting go. If the
result is not valid the files go back to exactly what they were.
"""

import contextlib
import hashlib
import json
import time
from datetime import datetime

from django.conf import settings
from django.db import transaction

from apps.world import sync

KEEP_BACKUPS = 40  # per file


class Conflict(Exception):
    pass


def version(value) -> str:
    """Identifies one state of an entry, to notice when somebody else changed it."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def _replace(path, data: bytes) -> None:
    fresh = path.with_name(path.name + ".new")
    fresh.write_bytes(data)
    for attempt in range(20):
        try:
            fresh.replace(path)
            return
        except PermissionError:  # Windows refuses while another program is reading the file
            if attempt == 19:
                fresh.unlink()
                raise
            time.sleep(0.05)


def _back_up(name: str, data: bytes) -> None:
    folder = settings.CONTENT_BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stem, _, suffix = name.replace("/", "-").rpartition(".")
    (folder / f"{stem}.{datetime.now():%Y%m%d-%H%M%S-%f}.{suffix}").write_bytes(data)
    for old in sorted(folder.glob(f"{stem}.*.{suffix}"))[:-KEEP_BACKUPS]:
        old.unlink()


class Edit:
    def __init__(self):
        self.before: dict[str, bytes | None] = {}  # None: there was no such file

    def write(self, name: str, value, compact: bool = False) -> None:
        path = settings.CONTENT_DIR / name
        text = json.dumps(value, separators=(",", ":")) if compact else json.dumps(value, indent=2, ensure_ascii=False) + "\n"
        old, new = path.read_bytes() if path.exists() else None, text.encode()
        if old == new:
            return
        self.before.setdefault(name, old)
        path.parent.mkdir(exist_ok=True)
        _replace(path, new)

    def delete(self, name: str) -> None:
        path = settings.CONTENT_DIR / name
        self.before.setdefault(name, path.read_bytes())
        path.unlink()

    def undo(self) -> None:
        for name, data in self.before.items():
            path = settings.CONTENT_DIR / name
            if data is None:
                path.unlink(missing_ok=True)
            else:
                _replace(path, data)


@contextlib.contextmanager
def editing(publish=sync.publish):
    edit = Edit()
    try:
        with transaction.atomic():
            yield edit
            publish()
    except BaseException:
        edit.undo()
        raise
    for name, data in edit.before.items():
        if data is not None:
            _back_up(name, data)
