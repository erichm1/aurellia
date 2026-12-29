"""Throws away what nobody needs any more, so that the database does not grow forever."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.accounts.models import AccountToken, LoginEvent, RefreshToken

from .models import ServerCommand, WsTicket


def tidy() -> int:
    """The running game does this once an hour. Returns how many rows went."""
    now = timezone.now()
    old = (
        LoginEvent.objects.filter(created_at__lt=now - timedelta(days=settings.LOGIN_LOG_DAYS)),
        RefreshToken.objects.filter(expires_at__lt=now),
        AccountToken.objects.filter(expires_at__lt=now),
        WsTicket.objects.filter(expires_at__lt=now),
        ServerCommand.objects.filter(created_at__lt=now - timedelta(days=1)),
    )
    return sum(rows.delete()[0] for rows in old)
