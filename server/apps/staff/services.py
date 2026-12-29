"""Roles, punishments and the audit log, used by the API, the game server and the command line."""

from django.db import transaction
from django.utils import timezone

from .models import AccountRole, AuditLog, Punishment
from .roles import Staff, combine


def staff_of(account_id: int) -> Staff:
    return combine(AccountRole.objects.filter(account=account_id).values_list("role", flat=True))


def record(
    actor, action: str, target_type: str = "", target_id: int | None = None, target_name: str = "", *, detail=None, reason="", ip=None
) -> None:  # fmt: skip
    """`actor` is an account, or None for the server itself. Call it in the transaction that makes the change."""
    AuditLog.objects.create(
        actor_id=actor.pk if actor else None, actor_name=actor.username if actor else "server", action=action,
        target_type=target_type, target_id=target_id, target_name=target_name[:60], detail=detail or {},
        reason=reason[:300], ip=ip,
    )  # fmt: skip


def ban_message(account_id: int) -> str | None:
    """What to tell somebody who is banned, or None."""
    ban = Punishment.objects.active().filter(account=account_id, kind="BAN").order_by("-expires_at").first()
    if ban is None:
        return None
    until = f"until {ban.expires_at:%Y-%m-%d %H:%M} UTC" if ban.expires_at else "for good"
    return f"This account is banned {until}. Reason: {ban.reason}"


def set_roles(actor, account, roles: set[str], reason: str = "", ip=None) -> None:
    """Leaves an account with exactly these roles."""
    with transaction.atomic():
        before = set(account.roles.values_list("role", flat=True))
        if before == roles:
            return
        account.roles.exclude(role__in=roles).delete()
        AccountRole.objects.bulk_create(AccountRole(account=account, role=role, granted_by=actor) for role in roles - before)
        record(
            actor, "roles.manage", "account", account.pk, account.username,
            detail={"roles": [sorted(before), sorted(roles)]}, reason=reason, ip=ip,
        )  # fmt: skip


def lift(actor, punishment: Punishment, reason: str, ip=None) -> None:
    with transaction.atomic():
        punishment.lifted_at, punishment.lifted_by = timezone.now(), actor
        punishment.save(update_fields=["lifted_at", "lifted_by"])
        record(
            actor, "players.punish", "account", punishment.account_id, punishment.account.username,
            detail={"lifted": punishment.kind}, reason=reason, ip=ip,
        )  # fmt: skip
