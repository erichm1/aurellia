import hashlib
import secrets
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Account, RefreshToken

# Two tabs waking up together can present the same refresh token. Within this
# window that is treated as a race, not as a stolen token.
REUSE_GRACE = timedelta(seconds=10)


def new_token() -> tuple[str, bytes]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> bytes:
    return hashlib.sha256(raw.encode()).digest()


def issue_access_token(account: Account) -> str:
    now = timezone.now()
    return jwt.encode(
        {"sub": str(account.pk), "iat": now, "exp": now + settings.ACCESS_TOKEN_LIFETIME, "typ": "access"},
        settings.SECRET_KEY,
        algorithm="HS256",
    )


def read_access_token(raw: str) -> int | None:
    try:
        claims = jwt.decode(raw, settings.SECRET_KEY, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        return None
    return int(claims["sub"]) if claims.get("typ") == "access" else None


def issue_refresh_token(account: Account, ip: str | None, user_agent: str, family_id=None) -> str:
    raw, digest = new_token()
    extra = {"family_id": family_id} if family_id else {}
    RefreshToken.objects.create(
        account=account,
        token_hash=digest,
        expires_at=timezone.now() + settings.REFRESH_TOKEN_LIFETIME,
        ip=ip,
        user_agent=user_agent[:300],
        **extra,
    )
    return raw


def rotate_refresh_token(raw: str, ip: str | None, user_agent: str) -> tuple[Account, str] | None:
    """Swap a refresh token for a new one, or return None if it is not usable."""
    now = timezone.now()
    with transaction.atomic():
        token = (
            RefreshToken.objects.select_for_update().select_related("account").filter(token_hash=hash_token(raw)).first()
        )
        if token is None or token.revoked_at or token.expires_at <= now or not token.account.is_active:
            return None
        if token.used_at is None:
            token.used_at = now
            token.save(update_fields=["used_at"])
        elif now - token.used_at > REUSE_GRACE:
            revoke_family(token.family_id)
            return None
        return token.account, issue_refresh_token(token.account, ip, user_agent, token.family_id)


def revoke_everything(account: Account) -> None:
    """Logs an account out everywhere, once its access tokens run out a few minutes later."""
    RefreshToken.objects.filter(account=account, revoked_at=None).update(revoked_at=timezone.now())


def revoke_family(family_id) -> None:
    RefreshToken.objects.filter(family_id=family_id, revoked_at=None).update(revoked_at=timezone.now())
