import re

from rest_framework import serializers

from apps.world import looks

from game.content import SLOTS
from game.creatures import VISIBLE

from .models import Character, Spell, Vocation

RESERVED = re.compile(r"\b(admin|god|gm|cm|gamemaster|moderator|tutor|system|server|support)\b", re.IGNORECASE)


class VocationSerializer(serializers.ModelSerializer):
    line = serializers.SerializerMethodField()  # its key and those of the classes it was promoted from

    def get_line(self, vocation) -> list[str]:
        return [vocation.key, *(self.get_line(vocation.promotes_from) if vocation.promotes_from else [])]

    class Meta:
        model = Vocation
        fields = ["id", "key", "name", "description", "hp_per_level", "mp_per_level", "look", "line"]


class SpellSerializer(serializers.ModelSerializer):
    class Meta:
        model = Spell
        fields = [
            "id", "key", "name", "description", "words", "icon", "level_required", "magic_required", "mana_cost", "cooldown_ms", "duration_ms",
            "group", "range_tiles", "effect", "target", "size", "mastery",
        ]  # fmt: skip


class CharacterSerializer(serializers.ModelSerializer):
    vocation = VocationSerializer(read_only=True)
    online = serializers.SerializerMethodField()
    worn = serializers.SerializerMethodField()

    class Meta:
        model = Character
        fields = ["id", "name", "level", "vocation", "outfit", "worn", "online", "last_seen_at"]

    def get_online(self, character) -> bool:
        return character.lease_token is not None

    def get_worn(self, character) -> dict[str, str]:
        """The pictures of what others see on them, by slot, as in Player.dressed."""
        if not character.autosell.get("show", True):
            return {}
        slots = {SLOTS.index(slot): slot for slot in VISIBLE}
        worn = character.items.filter(place=1, slot__in=slots).order_by("slot").values_list("slot", "item_def__sprite")
        return {slots[slot]: sprite for slot, sprite in worn}


class OutfitField(serializers.Field):
    def to_internal_value(self, data):
        try:
            return looks.clean_outfit(data)
        except looks.LookError as error:
            raise serializers.ValidationError(str(error)) from error

    def to_representation(self, value):
        return value


class CharacterNameField(serializers.RegexField):
    def __init__(self, except_for: int | None = None, **options):
        self.except_for = except_for  # a character that may keep its own name
        super().__init__(
            r"^[A-Za-z]+( [A-Za-z]+){0,2}$",
            min_length=3,
            max_length=20,
            error_messages={"invalid": "Use letters only, with single spaces (up to three words)."},
            **options,
        )

    def run_validation(self, data=serializers.empty):
        name = " ".join(word.capitalize() for word in super().run_validation(data).split())
        if RESERVED.search(name):
            raise serializers.ValidationError("That name is reserved.")
        if Character.objects.filter(name__iexact=name).exclude(pk=self.except_for).exists():
            raise serializers.ValidationError("That name is taken.")
        return name


class CreateCharacterSerializer(serializers.Serializer):
    name = CharacterNameField()
    vocation = serializers.PrimaryKeyRelatedField(queryset=Vocation.objects.filter(tier=1))
    outfit = OutfitField(allow_null=True, default=None)  # null: dressed like the class
