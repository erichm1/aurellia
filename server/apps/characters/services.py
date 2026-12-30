"""Creating characters: those of players, and the ones that the computer plays."""

import secrets
import string

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Account
from apps.world.models import Town
from game import rules

from .models import Character, CharacterAttribute, CharacterSkill, Vocation
from .serializers import CharacterNameField

COMPUTER_NAMES = {"vanguard": "Bram", "ranger": "Sylva", "arcanist": "Merric", "warden": "Orla", "monk": "Dorin", "necromancer": "Morwen"}
MORE_NAMES = ("Corwin", "Tamsin", "Osric", "Hedda", "Fenn", "Isolde", "Joren", "Maelis", "Radek", "Ylva")


@transaction.atomic
def create(account: Account, name: str, vocation: Vocation, outfit: dict | None = None) -> Character:
    """Raises IntegrityError if somebody has taken the name in the meantime."""
    town = Town.objects.order_by("id").first()
    attributes = {key: vocation.base_attributes[key] for key in rules.ATTRIBUTES}
    character = Character.objects.create(
        account=account, name=name, vocation=vocation, outfit=outfit,
        hp=rules.max_hp(vocation.hp_per_level, 1, attributes["VITALITY"]),
        mp=rules.max_mp(vocation.mp_per_level, 1, attributes["INTELLIGENCE"]),
        town=town, map=town.map, x=town.x, y=town.y, z=town.z,
    )  # fmt: skip
    CharacterAttribute.objects.bulk_create(CharacterAttribute(character=character, key=key, base_value=value) for key, value in attributes.items())
    CharacterSkill.objects.bulk_create(CharacterSkill(character=character, skill=skill, level=level) for skill, level in rules.SKILL_START.items())
    return character


@transaction.atomic
def computer_players() -> list[tuple[int, int]]:
    """Account and character of one computer player for each class one can begin with. Creates those that are missing."""
    found = []
    for vocation in Vocation.objects.filter(tier=1).order_by("id"):
        account = Account.objects.filter(cpu=vocation.key).first()
        if account is None:
            account = Account(username=_free_username(vocation.key), cpu=vocation.key, email_verified_at=timezone.now())
            account.email = f"{account.username}@cpu.invalid"  # there is no such address, and nothing is ever sent to it
            account.set_unusable_password()  # nobody can log in with it
            account.save()
        character = account.characters.filter(deleted_at=None).order_by("id").first()
        found.append((account.pk, (character or create(account, _free_name(vocation.key), vocation)).pk))
    return found


def _free_username(key: str) -> str:
    name = f"cpu_{key}"[:20]
    while Account.objects.filter(username__iexact=name).exists():
        name = f"cpu_{secrets.token_hex(8)}"
    return name


def _free_name(key: str) -> str:
    field = CharacterNameField()
    wanted = [COMPUTER_NAMES[key]] if key in COMPUTER_NAMES else []
    for name in (*wanted, *MORE_NAMES):
        try:
            return field.run_validation(name)
        except ValidationError:
            continue
    while True:  # every one of them is taken
        name = secrets.choice(MORE_NAMES) + " " + "".join(secrets.choice(string.ascii_lowercase) for _ in range(6))
        try:
            return field.run_validation(name)
        except ValidationError:
            continue
