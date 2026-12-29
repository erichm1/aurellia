import re
from datetime import timedelta

import pytest
from django.contrib.auth.hashers import identify_hasher
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Account, AccountToken, RefreshToken
from tests.conftest import PASSWORD


@pytest.fixture
def api(content):
    return APIClient()


def register(api, **changes):
    data = {"username": "Hero", "email": "hero@example.com", "password": PASSWORD} | changes
    return api.post("/api/auth/register", data, format="json")


def login(api, name="hero", password=PASSWORD):
    return api.post("/api/auth/login", {"login": name, "password": password}, format="json")


def test_register_verify_login(api, mailoutbox):
    assert register(api).status_code == 201
    assert identify_hasher(Account.objects.get().password).algorithm == "argon2"
    assert login(api).json()["code"] == "email_unverified"

    token = re.search(r"\?verify=([\w-]+)", mailoutbox[0].body)[1]
    assert bytes(AccountToken.objects.get().token_hash) != token.encode()
    assert api.post("/api/auth/verify-email", {"token": token}, format="json").status_code == 200
    assert api.post("/api/auth/verify-email", {"token": token}, format="json").status_code == 400

    assert login(api, "hero@EXAMPLE.com").status_code == 200
    response = login(api, "HERO")
    cookie = response.cookies["refresh_token"]
    assert cookie["httponly"] and cookie["samesite"] == "Strict"
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
    assert api.get("/api/characters").status_code == 200


def test_expired_verification_link(api, mailoutbox):
    register(api)
    AccountToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    token = re.search(r"\?verify=([\w-]+)", mailoutbox[0].body)[1]
    assert api.post("/api/auth/verify-email", {"token": token}, format="json").status_code == 400


def test_names_and_emails_ignore_case(api, mailoutbox):
    register(api)
    assert "username" in register(api, username="HERO", email="other@example.com").json()
    # A taken email looks the same to a stranger; only the owner is told.
    assert register(api, username="Someone", email="HERO@example.com").status_code == 201
    assert Account.objects.count() == 1
    assert "already have an account" in mailoutbox[-1].subject


@pytest.mark.parametrize("password", ["short", "password123", "1234567890"])
def test_weak_passwords(api, password):
    assert "password" in register(api, password=password).json()


def test_login_lockout(api, make_account):
    make_account()
    for _ in range(5):
        assert login(api, password="wrong").status_code == 401
    assert login(api).status_code == 429


def test_forwarded_header_cannot_dodge_the_lockout(api, make_account):
    make_account()
    for i in range(6):
        response = api.post(
            "/api/auth/login", {"login": "hero", "password": "x"}, format="json", HTTP_X_FORWARDED_FOR=f"9.9.9.{i}"
        )
    assert response.status_code == 429


def test_refresh_rotates_and_detects_theft(api, make_account):
    make_account()
    stolen = login(api).cookies["refresh_token"].value
    response = api.post("/api/auth/refresh")
    assert response.status_code == 200
    current = response.cookies["refresh_token"].value
    assert current != stolen

    def refresh(token):
        client = APIClient()
        client.cookies["refresh_token"] = token
        return client.post("/api/auth/refresh").status_code

    assert refresh(stolen) == 200  # two tabs racing: allowed for a few seconds
    RefreshToken.objects.exclude(used_at=None).update(used_at=timezone.now() - timedelta(minutes=1))
    assert refresh(stolen) == 401
    assert refresh(current) == 401  # the whole family is revoked


def test_logout_ends_the_session(api, make_account):
    make_account()
    token = login(api).cookies["refresh_token"].value
    api.post("/api/auth/logout")
    api.cookies["refresh_token"] = token
    assert api.post("/api/auth/refresh").status_code == 401


def test_bad_or_disabled_access(api, make_account, api_for):
    account = make_account()
    assert api.get("/api/characters").status_code == 401
    client = api_for(account)
    Account.objects.update(is_active=False)
    assert client.get("/api/characters").status_code == 401
