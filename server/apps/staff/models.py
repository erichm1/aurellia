from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .roles import ROLES

ACCOUNT = settings.AUTH_USER_MODEL


class AccountRole(models.Model):
    """A role somebody holds. What it allows is in roles.py."""

    account = models.ForeignKey(ACCOUNT, on_delete=models.CASCADE, related_name="roles")
    role = models.CharField(max_length=10, choices=[(key, role.name) for key, role in ROLES.items()])
    granted_by = models.ForeignKey(ACCOUNT, on_delete=models.SET_NULL, null=True, related_name="+")
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "account_roles"
        constraints = [models.UniqueConstraint(fields=["account", "role"], name="role_once_per_account")]


class PunishmentQuerySet(models.QuerySet):
    def active(self):
        return self.filter(Q(expires_at=None) | Q(expires_at__gt=timezone.now()), lifted_at=None)


class Punishment(models.Model):
    """Always for the whole account, so another character is no way out."""

    class Kind(models.TextChoices):
        BAN = "BAN"
        MUTE = "MUTE"
        JAIL = "JAIL"

    kind = models.CharField(max_length=4, choices=Kind)
    account = models.ForeignKey(ACCOUNT, on_delete=models.CASCADE, related_name="punishments")
    reason = models.CharField(max_length=300)
    issued_by = models.ForeignKey(ACCOUNT, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True)  # null = permanent
    lifted_at = models.DateTimeField(null=True)
    lifted_by = models.ForeignKey(ACCOUNT, on_delete=models.SET_NULL, null=True, related_name="+")

    objects = PunishmentQuerySet.as_manager()

    class Meta:
        db_table = "punishments"
        indexes = [models.Index(fields=["account"], condition=Q(lifted_at=None), name="punishments_in_force")]


class AuditLog(models.Model):
    """Everything staff do. Rows can never be changed or deleted.

    Plain ids and names on purpose: the log outlives what it is about.
    """

    actor_id = models.BigIntegerField(null=True)  # an account; null is the server's own command line
    actor_name = models.CharField(max_length=20)
    action = models.CharField(max_length=30, db_index=True)
    target_type = models.CharField(max_length=10, blank=True)  # account, character or content
    target_id = models.BigIntegerField(null=True)
    target_name = models.CharField(max_length=60, blank=True)
    detail = models.JSONField(default=dict)  # changes as {"field": [before, after]}
    reason = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "audit_logs"
        indexes = [
            models.Index(fields=["actor_id", "-id"], name="audit_by_actor"),
            models.Index(fields=["target_type", "target_id", "-id"], name="audit_by_target"),
        ]


class Report(models.Model):
    """A player asking for help with another player."""

    class Status(models.TextChoices):
        OPEN = "OPEN"
        ESCALATED = "ESCALATED"  # a tutor passed it on to a game master
        CLOSED = "CLOSED"

    reporter = models.ForeignKey("characters.Character", on_delete=models.CASCADE, related_name="+")
    target = models.ForeignKey("characters.Character", on_delete=models.CASCADE, related_name="reports")
    body = models.CharField(max_length=500)
    status = models.CharField(max_length=10, choices=Status, default=Status.OPEN)
    answer = models.CharField(max_length=300, blank=True)  # what staff did about it, only staff see it
    handled_by = models.ForeignKey(ACCOUNT, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    handled_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "player_reports"
        indexes = [models.Index(fields=["status", "-id"], name="reports_by_status")]
