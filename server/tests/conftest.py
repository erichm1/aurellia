import shutil

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from apps import append_only
from apps.accounts.models import Account
from apps.accounts.tokens import issue_access_token
from apps.characters.models import Character, Vocation
from apps.world.models import ContentRevision, Town

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Tests with real transactions clean up by deleting rows, which the ledgers do not allow. test_ledger puts them back."""
    with django_db_blocker.unblock():
        append_only.remove(connection, append_only.LEDGERS + append_only.CROWNS + append_only.AUDIT)
        call_command("sync_content", verbosity=0)  # publishing takes a while, so tests share this


@pytest.fixture
def content(db):
    cache.clear()  # throttle counters
    if not ContentRevision.current():  # a test with real transactions has emptied the database
        call_command("sync_content", verbosity=0)


@pytest.fixture(autouse=True)
def own_backups(settings, tmp_path):
    settings.BACKUP_DIR = tmp_path / "full-backups"
    return settings.BACKUP_DIR


@pytest.fixture
def own_content(settings, tmp_path):
    """A copy of the content folder that a test may change."""
    shutil.copytree(settings.CONTENT_DIR, tmp_path / "content", ignore=shutil.ignore_patterns("*.png"))
    settings.CONTENT_DIR = tmp_path / "content"
    settings.CONTENT_BACKUP_DIR = tmp_path / "backups"
    return settings.CONTENT_DIR


@pytest.fixture
def make_account(content):
    def make(username="hero", verified=True):
        account = Account(username=username, email=f"{username}@example.com")
        account.set_password(PASSWORD)
        account.email_verified_at = timezone.now() if verified else None
        account.save()
        return account

    return make


@pytest.fixture
def make_character():
    def make(account, name="Aldric", **position):
        town = Town.objects.get()
        return Character.objects.create(
            account=account, name=name, vocation=Vocation.objects.get(key="vanguard"), hp=1, mp=1,
            town=town, **{"map": town.map, "x": town.x, "y": town.y, "z": town.z} | position,
        )  # fmt: skip

    return make


@pytest.fixture
def api_for():
    def make(account=None):
        client = APIClient()
        if account:
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_access_token(account)}")
        return client

    return make
