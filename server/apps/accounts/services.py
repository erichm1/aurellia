import logging
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Account, AccountToken, LoginEvent
from .tokens import hash_token, new_token, revoke_everything


log = logging.getLogger("django.accounts")
_mailman = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mail")


class TooManyAttempts(Exception):
    pass


def _send(subject: str, text: str, to: list[str]) -> None:
    def deliver():
        try:
            send_mail(subject, text, None, to)
        except Exception:
            log.exception("could not send the email %r", subject)

    if settings.EMAIL_IN_BACKGROUND:
        _mailman.submit(deliver)
    else:
        send_mail(subject, text, None, to)


def _email_token(account: Account, purpose: AccountToken.Purpose, lifetime) -> str:
    raw, digest = new_token()
    AccountToken.objects.create(account=account, purpose=purpose, token_hash=digest, expires_at=timezone.now() + lifetime)
    return raw


def send_verification_email(account: Account) -> None:
    raw = _email_token(account, AccountToken.Purpose.VERIFY_EMAIL, settings.EMAIL_TOKEN_LIFETIME)
    _send(
        "Confirm your email",
        f"Hi {account.username},\n\nOpen this link to activate your account:\n\n"
        f"{settings.CLIENT_URL}/?verify={raw}\n\nIt works once and expires in 24 hours.\n",
        [account.email],
    )


def send_reset_email(account: Account) -> None:
    raw = _email_token(account, AccountToken.Purpose.RESET_PASSWORD, settings.RESET_TOKEN_LIFETIME)
    _send(
        "Choose a new password",
        f"Hi {account.username},\n\nOpen this link to choose a new password:\n\n"
        f"{settings.CLIENT_URL}/?reset={raw}\n\nIt works once and expires in an hour.\n"
        "If you did not ask for this, you can ignore this email.\n",
        [account.email],
    )


def reset_password(raw: str, password: str) -> bool:
    """Returns False if the link is no good. Raises Django's ValidationError if the password is."""
    now = timezone.now()
    with transaction.atomic():
        token = (
            AccountToken.objects.select_related("account")
            .filter(token_hash=hash_token(raw), purpose=AccountToken.Purpose.RESET_PASSWORD, used_at=None, expires_at__gt=now)
            .first()
        )
        if token is None:
            return False
        account = token.account
        validate_password(password, account)
        account.set_password(password)
        account.email_verified_at = account.email_verified_at or now  # the link proves that the address is theirs
        account.save(update_fields=["password", "email_verified_at"])
        AccountToken.objects.filter(account=account, purpose=token.purpose, used_at=None).update(used_at=now)
        revoke_everything(account)
    return True


def register(username: str, email: str, password: str) -> None:
    """Create an account. A taken email is reported only to its owner."""
    owner = Account.objects.filter(email__iexact=email).first()
    if owner:
        make_password(password)  # same cost as a real registration
        _send(
            "You already have an account",
            f"Someone tried to register with this address. Your username is {owner.username}.\n"
            "If that was not you, you can ignore this email.\n",
            [owner.email],
        )
        return
    account = Account(username=username, email=email)
    account.set_password(password)
    account.save()
    send_verification_email(account)


def verify_email(raw: str) -> bool:
    now = timezone.now()
    with transaction.atomic():
        token = AccountToken.objects.filter(
            token_hash=hash_token(raw), purpose=AccountToken.Purpose.VERIFY_EMAIL, used_at=None, expires_at__gt=now
        ).first()
        if token is None:
            return False
        token.used_at = now
        token.save(update_fields=["used_at"])
        Account.objects.filter(pk=token.account_id, email_verified_at=None).update(email_verified_at=now)
    return True


def check_login(identifier: str, password: str, ip: str | None) -> Account | None:
    """Return the account when the credentials are right. Every attempt is recorded."""
    account = Account.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
    failed = LoginEvent.objects.filter(succeeded=False, created_at__gt=timezone.now() - settings.LOGIN_FAILURE_WINDOW)
    here = failed.filter(ip=ip)
    if here.count() >= settings.LOGIN_FAILURES_PER_IP:
        raise TooManyAttempts
    if account:
        if here.filter(account=account).count() >= settings.LOGIN_FAILURES_PER_ACCOUNT_AND_IP:
            raise TooManyAttempts
        # Guessing from many addresses at once. The owner is not shut out where they have played before.
        guessed = failed.filter(account=account).count() >= settings.LOGIN_FAILURES_PER_ACCOUNT
        if guessed and not LoginEvent.objects.filter(account=account, succeeded=True, ip=ip).exists():
            raise TooManyAttempts

    if account:
        ok = check_password(password, account.password) and account.is_active
    else:
        make_password(password)  # keep timing equal so usernames cannot be probed
        ok = False
    LoginEvent.objects.create(account=account, succeeded=ok, ip=ip)
    if not ok:
        return None
    account.last_login = timezone.now()
    account.save(update_fields=["last_login"])
    return account
