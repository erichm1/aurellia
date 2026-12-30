import uuid

from django.contrib.auth.models import AbstractBaseUser
from django.db import models
from django.db.models.functions import Lower


class Account(AbstractBaseUser):
    username = models.CharField(max_length=20, unique=True)
    email = models.EmailField()
    email_verified_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    max_characters = models.PositiveSmallIntegerField(default=8)
    crowns = models.PositiveBigIntegerField(default=0)  # for the store; only the game server changes them
    vip_points = models.PositiveBigIntegerField(default=0)  # from achievements and the store, likewise; see game/achievements.py
    cpu = models.CharField(max_length=30, blank=True)  # the class that the computer plays with it; empty for people
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "accounts"
        constraints = [
            models.UniqueConstraint(Lower("username"), name="account_username_ci_unique"),
            models.UniqueConstraint(Lower("email"), name="account_email_ci_unique"),
            models.UniqueConstraint(fields=["cpu"], condition=~models.Q(cpu=""), name="one_account_per_cpu_class"),
        ]


class AccountToken(models.Model):
    """Single-use link sent by email. Only a hash is stored."""

    class Purpose(models.TextChoices):
        VERIFY_EMAIL = "VERIFY_EMAIL"
        RESET_PASSWORD = "RESET_PASSWORD"

    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    purpose = models.CharField(max_length=20, choices=Purpose)
    token_hash = models.BinaryField(max_length=32, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "account_tokens"


class RefreshToken(models.Model):
    """Replaced on every use. Reusing a spent token revokes its whole family."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    family_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    token_hash = models.BinaryField(max_length=32, unique=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)
    ip = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "refresh_tokens"


class LoginEvent(models.Model):
    account = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    succeeded = models.BooleanField()
    ip = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "login_events"
        indexes = [
            models.Index(fields=["account", "-created_at"]),
            models.Index(fields=["ip", "-created_at"]),
        ]
