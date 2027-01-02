from django.conf import settings
from django.db import models, transaction

from apps.characters.models import Character


class WsTicket(models.Model):
    """Single-use pass that swaps a REST login for a game socket."""

    token_hash = models.BinaryField(max_length=32, primary_key=True)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    character = models.ForeignKey(Character, on_delete=models.CASCADE)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "ws_tickets"


class RateKind(models.TextChoices):
    XP = "XP"
    SKILL = "SKILL"
    MAGIC = "MAGIC"
    LOOT = "LOOT"


class EventKind(models.TextChoices):
    """What an event can multiply: every rate, and how fast monsters come back."""

    XP = "XP"
    SKILL = "SKILL"
    MAGIC = "MAGIC"
    LOOT = "LOOT"
    RESPAWN = "RESPAWN"


class RateStage(models.Model):
    """The normal multiplier for a level bracket. The game picks up changes within seconds."""

    kind = models.CharField(max_length=5, choices=RateKind)
    level_min = models.PositiveIntegerField()
    level_max = models.PositiveIntegerField(null=True)  # null = no upper limit
    multiplier_bp = models.PositiveIntegerField()  # 10000 = 1x

    class Meta:
        db_table = "rate_stages"
        ordering = ["kind", "level_min"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(level_min__gte=1)
                & (models.Q(level_max=None) | models.Q(level_max__gte=models.F("level_min"))),
                name="rate_bracket_ordered",
            )
        ]

    @classmethod
    def replace(cls, kind: str, brackets: list[tuple[int, int | None, int]]) -> None:
        """Set every bracket of one rate at once. Raises ValueError if any overlap."""
        brackets = sorted(brackets, key=lambda b: b[0])
        for (_, high, _), (low, _, _) in zip(brackets, brackets[1:], strict=False):
            if high is None or high >= low:
                raise ValueError(f"Level brackets overlap at level {low}.")
        with transaction.atomic():
            cls.objects.filter(kind=kind).delete()
            cls.objects.bulk_create(
                cls(kind=kind, level_min=low, level_max=high, multiplier_bp=bp) for low, high, bp in brackets
            )


class RateEvent(models.Model):
    """A temporary extra multiplier, such as a double XP weekend or a rapid respawn. Players see it in their calendar."""

    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=EventKind)
    multiplier_bp = models.PositiveIntegerField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "rate_events"
        constraints = [
            models.CheckConstraint(condition=models.Q(starts_at__lt=models.F("ends_at")), name="rate_event_ordered")
        ]


class ServerCommand(models.Model):
    """Something staff want the running game to do. The game applies it and answers."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        RUNNING = "RUNNING"
        DONE = "DONE"
        REFUSED = "REFUSED"
        EXPIRED = "EXPIRED"  # the game did not pick it up in time

    kind = models.CharField(max_length=20)
    payload = models.JSONField(default=dict)
    # Who asked, for the audit log. Empty when the game only has to look again at something already logged.
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    reason = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    result = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "server_commands"
        indexes = [models.Index(fields=["id"], condition=models.Q(status="PENDING"), name="commands_waiting")]


class ServerStatus(models.Model):
    """One row that the running game keeps up to date, for the admin panel."""

    updated_at = models.DateTimeField()
    data = models.JSONField()

    class Meta:
        db_table = "server_status"


def usual_times() -> list[str]:
    return ["05:00"]


class Upkeep(models.Model):
    """What the running game does by itself: restarts, backups and computer players. One row, or none as long as nobody has changed anything."""

    restarts = models.BooleanField(default=False)
    restart_days = models.JSONField(default=list)  # 0 is Monday; empty for every day
    restart_times = models.JSONField(default=usual_times)  # "05:00", in the server's local time
    restart_message = models.CharField(max_length=200, blank=True)
    backup_hours = models.PositiveSmallIntegerField(default=6)  # 0 for never
    cpu_players = models.BooleanField(default=True)  # one of each class that the computer plays
    auto_sell_percent = models.PositiveSmallIntegerField(default=80)  # of a merchant's price for what is sold where it was found; 0 for never
    monster_density = models.PositiveSmallIntegerField(default=200)  # percent of the monsters that the maps ask for, see rules.crowd
    pvp = models.CharField(max_length=10, default="HARDCORE")  # whether players can attack each other: OFF, OPEN or HARDCORE, see pvp.py
    pvp_level = models.PositiveIntegerField(default=20)  # below it nobody attacks or is attacked

    class Meta:
        db_table = "upkeep"

    @classmethod
    def current(cls) -> "Upkeep":
        return cls.objects.first() or cls(pk=1)


class ChatMessage(models.Model):
    """What players said, kept for a while so that staff can judge reports."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="+")
    channel = models.PositiveSmallIntegerField()  # as in game/protocol.py
    text = models.CharField(max_length=255)
    to_name = models.CharField(max_length=20, blank=True)  # for private messages
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "chat_messages"
        indexes = [models.Index(fields=["character", "-created_at"], name="chat_by_character")]


class Timer(models.Model):
    """What a restart of the game must not forget: when a boss comes back, and whether a raid was under way."""

    key = models.CharField(max_length=200, primary_key=True)  # see bosses.spot_key and raids.py
    data = models.JSONField()

    class Meta:
        db_table = "timers"


class BossKill(models.Model):
    """One victory over a boss. It keeps the names, because the boss may be edited or deleted later."""

    boss = models.CharField(max_length=50)  # key of the monster
    name = models.CharField(max_length=50)
    level = models.PositiveIntegerField()
    raid = models.CharField(max_length=50, blank=True)  # key, if it came with one
    map = models.CharField(max_length=50)
    x = models.IntegerField()
    y = models.IntegerField()
    appeared_at = models.DateTimeField()
    killed_at = models.DateTimeField(db_index=True)
    seconds = models.PositiveIntegerField()  # how long the fight took

    class Meta:
        db_table = "boss_kills"


class BossContribution(models.Model):
    kill = models.ForeignKey(BossKill, on_delete=models.CASCADE, related_name="contributions")
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="boss_fights")
    damage = models.PositiveBigIntegerField()
    healing = models.PositiveBigIntegerField()
    taken = models.PositiveBigIntegerField()  # from blows that could not be stepped out of
    share_bp = models.PositiveIntegerField()
    rank = models.CharField(max_length=30, blank=True)  # "" for too little

    class Meta:
        db_table = "boss_contributions"
        ordering = ["-share_bp", "id"]
        constraints = [models.UniqueConstraint(fields=["kill", "character"], name="one_contribution_each")]
