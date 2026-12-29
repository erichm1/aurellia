"""How the rest of the server asks the running game to do something."""

import time
from datetime import timedelta

from django.utils import timezone

from .models import ServerCommand, ServerStatus

LIFETIME = timedelta(seconds=10)  # one that nobody picked up by then is never carried out
ANSWER_SECONDS = 6
STALE = timedelta(seconds=8)  # a game that has not reported for this long is not running
Status = ServerCommand.Status


class CommandFailed(Exception):
    """`str()` says why, in words for the person who asked."""


class GameOffline(CommandFailed):
    def __init__(self):
        super().__init__("The game server is not running, so nothing was changed.")


def live_status() -> ServerStatus | None:
    """What the running game last reported, or None if it is not running."""
    row = ServerStatus.objects.first()
    return row if row and row.data["running"] and timezone.now() - row.updated_at < STALE else None


def tell(kind: str, payload: dict, actor=None, reason: str = "", ip=None) -> ServerCommand:
    """Leaves a command for the game without waiting for it."""
    now = timezone.now()
    ServerCommand.objects.filter(created_at__lt=now - timedelta(days=1)).delete()
    return ServerCommand.objects.create(kind=kind, payload=payload, actor=actor, reason=reason, ip=ip)


def ask(kind: str, payload: dict, actor=None, reason: str = "", ip=None):
    """Has the game carry out a command and returns its answer."""
    if live_status() is None:
        raise GameOffline
    command = tell(kind, payload, actor, reason, ip)
    deadline = time.monotonic() + ANSWER_SECONDS
    while True:
        command.refresh_from_db()
        if command.status == Status.DONE:
            return command.result
        if command.status == Status.REFUSED:
            raise CommandFailed(command.result)
        if command.status == Status.EXPIRED:
            raise GameOffline
        if time.monotonic() > deadline:
            # Withdraw it, unless the game has begun with it in this very moment.
            if ServerCommand.objects.filter(pk=command.pk, status=Status.PENDING).update(status=Status.EXPIRED):
                raise GameOffline
            raise CommandFailed("The game server is still working on it. Look at the staff log in a moment to see if it worked.")
        time.sleep(0.05)
