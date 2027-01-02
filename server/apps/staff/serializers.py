from rest_framework import serializers

from apps.liveops.models import EventKind, RateKind
from game import pvp, rules
from game.items import MAX_GOLD

from .models import Punishment, Report
from .roles import ROLES

MOST_YEARS = 10


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=300)


class PunishSerializer(ReasonSerializer):
    kind = serializers.ChoiceField(choices=Punishment.Kind.choices)
    minutes = serializers.IntegerField(min_value=1, max_value=MOST_YEARS * 365 * 24 * 60, allow_null=True)  # null = permanent


class RolesSerializer(ReasonSerializer):
    roles = serializers.MultipleChoiceField(choices=list(ROLES))


class ChangesSerializer(serializers.Serializer):
    """Only what is given is changed."""

    level = serializers.IntegerField(min_value=1, max_value=5000, required=False)
    points = serializers.IntegerField(min_value=0, max_value=1_000_000, required=False)
    ascension = serializers.IntegerField(min_value=0, max_value=10, required=False)
    gold = serializers.IntegerField(min_value=0, max_value=MAX_GOLD, required=False)
    bank = serializers.IntegerField(min_value=0, max_value=MAX_GOLD, required=False)
    attributes = serializers.DictField(child=serializers.IntegerField(min_value=1, max_value=100_000), required=False)
    skills = serializers.DictField(child=serializers.IntegerField(min_value=0, max_value=1000), required=False)
    # "class" is a word of Python's own, so it cannot be written like the others.
    vars()["class"] = serializers.CharField(max_length=30, required=False)

    def validate_attributes(self, value):
        return self._known(value, rules.ATTRIBUTES)

    def validate_skills(self, value):
        return self._known(value, rules.SKILLS)

    @staticmethod
    def _known(value, keys):
        if unknown := set(value) - set(keys):
            raise serializers.ValidationError(f"Unknown: {', '.join(sorted(unknown))}.")
        return value


class EditSerializer(ReasonSerializer):
    changes = ChangesSerializer()


class MoveSerializer(serializers.Serializer):
    to = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=65535), min_length=2, max_length=2, allow_null=True)
    map = serializers.CharField(max_length=50, allow_blank=True, default="")  # a key; empty is the map they are on
    reason = serializers.CharField(max_length=300, allow_blank=True, default="")


class GiveSerializer(ReasonSerializer):
    item = serializers.CharField(max_length=50)
    quantity = serializers.IntegerField(min_value=1, max_value=100_000)
    test = serializers.BooleanField()
    tier = serializers.IntegerField(min_value=0, max_value=15, default=0)


class CrownsSerializer(ReasonSerializer):
    amount = serializers.IntegerField(min_value=-1_000_000, max_value=1_000_000)

    def validate_amount(self, value):
        if not value:
            raise serializers.ValidationError("Choose how many.")
        return value


class EnchantmentSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=50)
    level = serializers.IntegerField(min_value=1, max_value=3)


class CraftSerializer(serializers.Serializer):
    plus = serializers.IntegerField(min_value=0, max_value=15)
    rarity = serializers.IntegerField(min_value=0, max_value=5)
    stage = serializers.IntegerField(min_value=0, max_value=3)
    level = serializers.IntegerField(min_value=0, max_value=1000, default=0)  # 0: as it is
    gems = serializers.ListField(child=serializers.CharField(max_length=50), max_length=4)


class ImproveSerializer(ReasonSerializer):
    item_id = serializers.IntegerField(min_value=1)
    tier = serializers.IntegerField(min_value=0, max_value=15)
    enchants = EnchantmentSerializer(many=True, max_length=3)
    craft = CraftSerializer(required=False)  # left out: stays as it is


class TakeSerializer(ReasonSerializer):
    item_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=0, max_value=1_000_000)


class AnnounceSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=200)


class RaidSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["start", "stop"])
    seconds = serializers.IntegerField(min_value=0, max_value=3600, default=0)


class SpotSerializer(serializers.Serializer):
    spot = serializers.CharField(max_length=200)


class RestartSerializer(serializers.Serializer):
    seconds = serializers.IntegerField(min_value=0, max_value=86400)
    reason = serializers.CharField(max_length=200, allow_blank=True, default="")


class UpkeepSerializer(serializers.Serializer):
    restarts = serializers.BooleanField()
    restart_days = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=6), max_length=7)
    restart_times = serializers.ListField(
        child=serializers.RegexField(r"^([01]\d|2[0-3]):[0-5]\d$", error_messages={"invalid": "Write times like 05:00."}),
        min_length=1, max_length=12,
    )  # fmt: skip
    restart_message = serializers.CharField(max_length=200, allow_blank=True)
    backup_hours = serializers.IntegerField(min_value=0, max_value=168)
    cpu_players = serializers.BooleanField()
    auto_sell_percent = serializers.IntegerField(min_value=0, max_value=100)
    monster_density = serializers.IntegerField(min_value=50, max_value=400)
    pvp = serializers.ChoiceField(pvp.KINDS)
    pvp_level = serializers.IntegerField(min_value=1, max_value=100_000)


class BracketSerializer(serializers.Serializer):
    level_min = serializers.IntegerField(min_value=1, max_value=1_000_000)
    level_max = serializers.IntegerField(min_value=1, max_value=1_000_000, allow_null=True)
    multiplier = serializers.FloatField(min_value=0, max_value=1000)

    def validate(self, data):
        if data["level_max"] is not None and data["level_max"] < data["level_min"]:
            raise serializers.ValidationError("A bracket ends before it begins.")
        return data


class StagesSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=RateKind.choices)
    brackets = BracketSerializer(many=True, allow_empty=False, max_length=50)


class EventSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    kinds = serializers.MultipleChoiceField(choices=EventKind.choices, allow_empty=False)
    multiplier = serializers.FloatField(min_value=0, max_value=1000)
    starts_at = serializers.DateTimeField(allow_null=True)  # null = now
    hours = serializers.FloatField(min_value=0.01, max_value=24 * 365)

    def validate(self, data):
        if EventKind.RESPAWN in data["kinds"] and data["multiplier"] < 1:
            raise serializers.ValidationError("Monsters can only come back faster: the multiplier must be 1 or more.")
        return data


class HandleReportSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Report.Status.choices)
    answer = serializers.CharField(max_length=300, allow_blank=True, default="")


class FileReportSerializer(serializers.Serializer):
    character = serializers.IntegerField()  # who reports
    name = serializers.CharField(max_length=20)  # whom
    body = serializers.CharField(min_length=5, max_length=500)
