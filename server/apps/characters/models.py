from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.world.models import Chest, GameMap, ItemDef, Quest, Town
from game import rules


class Vocation(models.Model):
    """One row per class per tier."""

    key = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=30)
    description = models.CharField(max_length=200, blank=True)
    tier = models.PositiveSmallIntegerField()
    promotes_from = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    required_level = models.PositiveIntegerField(default=1)
    promotion_gold = models.PositiveIntegerField(default=0)
    promotion_quest = models.CharField(max_length=50, blank=True)  # its key
    scaling = models.JSONField(default=dict, blank=True)  # percent by attribute: what a point is worth; 100 if left out
    hp_per_level = models.PositiveSmallIntegerField()
    mp_per_level = models.PositiveSmallIntegerField()
    hp_regen_per_10s = models.PositiveSmallIntegerField()
    mp_regen_per_10s = models.PositiveSmallIntegerField()
    death_loss_bp = models.PositiveIntegerField()
    skill_factors = models.JSONField(default=dict)
    base_attributes = models.JSONField(default=dict)
    starting_items = models.JSONField(default=list, blank=True)  # [{"item": key, "quantity": number}]
    look = models.JSONField(default=dict)  # worn by characters that have not chosen an outfit

    class Meta:
        db_table = "vocations"
        constraints = [
            models.CheckConstraint(
                condition=Q(tier=1, promotes_from=None) | Q(tier__in=(2, 3), promotes_from__isnull=False),
                name="vocation_promotion_chain",
            )
        ]


class Character(models.Model):
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="characters")
    name = models.CharField(max_length=20)
    vocation = models.ForeignKey(Vocation, on_delete=models.PROTECT)
    level = models.PositiveIntegerField(default=1)
    peak_level = models.PositiveIntegerField(default=1)  # attribute points are granted once per level
    xp = models.PositiveBigIntegerField(default=0)
    attribute_points = models.PositiveIntegerField(default=0)
    hp = models.PositiveIntegerField()
    mp = models.PositiveIntegerField()
    gold = models.PositiveBigIntegerField(default=0)
    bank_gold = models.PositiveBigIntegerField(default=0)
    ascension = models.PositiveSmallIntegerField(default=0)  # how often they started again from a lower level
    passives = models.JSONField(default=dict, blank=True)  # {"nodes": [[id, attribute or null]], "gems": [[id, item key]]}, see game/passives.py
    boosts = models.JSONField(default=dict, blank=True)  # bought in the store, by rate: [percent more, until when]
    autosell = models.JSONField(default=dict, blank=True)  # what it sells by itself, see game/autosell.py
    packs = models.JSONField(default=list, blank=True)  # how its backpacks are arranged, see game/arrange.py
    wheel = models.JSONField(default=dict, blank=True)  # its points on the wheel of destiny, by attribute, see game/wheel.py
    book = models.JSONField(default=dict, blank=True)  # what it has killed, see game/bestiary.py
    trials = models.JSONField(default=dict, blank=True)  # how far it is in the ordeals, see game/ordeals.py
    endurance = models.PositiveIntegerField(default=0)  # the furthest room it has cleared, see game/endurance.py
    learned = models.JSONField(default=list, blank=True)  # keys of the spells that have been put on the action bar, so that each is only once
    has_kit = models.BooleanField(default=False)  # the starting items are handed out on the first visit
    town = models.ForeignKey(Town, on_delete=models.PROTECT)
    map = models.ForeignKey(GameMap, on_delete=models.PROTECT)
    x = models.IntegerField()
    y = models.IntegerField()
    z = models.SmallIntegerField()
    outfit = models.JSONField(null=True)  # {"sprite", "colors"}, chosen by the player
    # Set while a game process owns this character. Nothing else may write the
    # row's live fields during that time.
    lease_token = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "characters"
        constraints = [
            models.UniqueConstraint(Lower("name"), name="character_name_ci_unique"),
            models.UniqueConstraint(
                fields=["account"], condition=Q(lease_token__isnull=False), name="one_online_character_per_account"
            ),
            models.CheckConstraint(condition=Q(level__gte=1), name="character_level_positive"),
        ]


class CharacterAttribute(models.Model):
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="attributes")
    key = models.CharField(max_length=12, choices=[(a, a) for a in rules.ATTRIBUTES])
    base_value = models.PositiveIntegerField()
    cap_override = models.BooleanField(default=False)  # staff only, always audited

    class Meta:
        db_table = "character_attributes"
        constraints = [
            models.UniqueConstraint(fields=["character", "key"], name="attribute_once_per_character"),
            models.CheckConstraint(
                condition=Q(base_value__lte=rules.ATTRIBUTE_CAP) | Q(cap_override=True), name="attribute_hard_cap"
            ),
        ]


class CharacterSkill(models.Model):
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="skills")
    skill = models.CharField(max_length=10, choices=[(s, s) for s in rules.SKILLS])
    level = models.PositiveIntegerField()
    progress = models.PositiveBigIntegerField(default=0)  # hundredths of a try, or of a mana point for MAGIC

    class Meta:
        db_table = "character_skills"
        constraints = [models.UniqueConstraint(fields=["character", "skill"], name="skill_once_per_character")]


class CharacterQuest(models.Model):
    class State(models.TextChoices):
        ACTIVE = "ACTIVE"
        READY = "READY"  # to be handed in
        DONE = "DONE"

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="quests")
    quest = models.ForeignKey(Quest, on_delete=models.CASCADE)
    state = models.CharField(max_length=10, choices=State)
    stage = models.PositiveSmallIntegerField(default=0)
    counts = models.JSONField(default=list)  # for each objective of the stage
    times_completed = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(null=True)  # when it can be done again

    class Meta:
        db_table = "character_quests"
        constraints = [models.UniqueConstraint(fields=["character", "quest"], name="quest_once_per_character")]


class CharacterChest(models.Model):
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="chests")
    chest = models.ForeignKey(Chest, on_delete=models.CASCADE)
    opened_at = models.DateTimeField()

    class Meta:
        db_table = "character_chests"
        constraints = [models.UniqueConstraint(fields=["character", "chest"], name="chest_once_per_character")]


class CharacterPet(models.Model):
    """One of each kind at most. Only the game server writes them."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="pets")
    key = models.CharField(max_length=50)  # in pets.json
    stage = models.PositiveSmallIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=1)
    xp = models.PositiveBigIntegerField(default=0)  # towards the next level
    active = models.BooleanField(default=False)

    class Meta:
        db_table = "character_pets"
        constraints = [models.UniqueConstraint(fields=["character", "key"], name="pet_once_per_character")]


class DailyProgress(models.Model):
    """What a character achieved on one day, by the server's clock. Only the game server writes it, see Journal.progress."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="days")
    day = models.DateField(db_index=True)
    xp = models.PositiveBigIntegerField(default=0)  # earned; what deaths cost is not taken off
    levels = models.PositiveIntegerField(default=0)  # level-ups, also to a level that a death had taken
    lost_xp = models.PositiveBigIntegerField(default=0)  # by dying
    lost_levels = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "daily_progress"
        constraints = [models.UniqueConstraint(fields=["character", "day"], name="progress_once_per_day")]


class DungeonLockout(models.Model):
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="lockouts")
    map = models.ForeignKey(GameMap, on_delete=models.CASCADE)
    locked_until = models.DateTimeField()

    class Meta:
        db_table = "dungeon_lockouts"
        constraints = [models.UniqueConstraint(fields=["character", "map"], name="lockout_once_per_character")]


class Spell(models.Model):
    class Group(models.TextChoices):
        ATTACK = "ATTACK"
        HEALING = "HEALING"
        SUPPORT = "SUPPORT"

    class Effect(models.TextChoices):
        DAMAGE = "DAMAGE"
        HEAL = "HEAL"
        HASTE = "HASTE"
        RAISE = "RAISE"
        BURST = "BURST"

    class Target(models.TextChoices):
        SELF = "SELF"
        SINGLE = "SINGLE"
        FRIEND = "FRIEND"
        AROUND = "AROUND"
        SPOT = "SPOT"
        CONE = "CONE"

    class Raises(models.TextChoices):
        BONES = "BONES"
        MAGE = "MAGE"
        REVIVED = "REVIVED"
        CORPSE = "CORPSE"

    class Scaling(models.TextChoices):
        MAGIC = "MAGIC"
        WEAPON = "WEAPON"

    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=50)
    description = models.CharField(max_length=200)
    words = models.CharField(max_length=50, blank=True)  # saying them casts it
    icon = models.PositiveSmallIntegerField(default=0)
    vocations = models.ManyToManyField(Vocation, related_name="spells", db_table="spell_vocations")
    level_required = models.PositiveIntegerField(default=1)
    magic_required = models.PositiveIntegerField(default=0)
    mastery = models.CharField(max_length=20, blank=True)  # the attribute that has to be mastered, for ultimate spells
    mana_cost = models.PositiveIntegerField()
    cooldown_ms = models.PositiveIntegerField()
    group = models.CharField(max_length=10, choices=Group)
    range_tiles = models.PositiveSmallIntegerField(default=0)
    effect = models.CharField(max_length=10, choices=Effect)
    target = models.CharField(max_length=10, choices=Target)
    size = models.PositiveSmallIntegerField(default=0)  # radius, or length of a cone
    scaling = models.CharField(max_length=10, choices=Scaling, default=Scaling.MAGIC)
    power = models.FloatField()
    element = models.CharField(max_length=10)
    duration_ms = models.PositiveIntegerField(default=0)
    raises = models.CharField(max_length=10, choices=Raises, blank=True)  # what corpses become, see game/legion.py

    class Meta:
        db_table = "spells"
        constraints = [models.CheckConstraint(condition=Q(power__gt=0), name="spell_power_positive")]


HOTKEY_KEYS = [f"F{i}" for i in range(1, 13)] + list("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")


ACTION_BUTTONS = 36  # on the action bar


class CharacterHotkey(models.Model):
    """A button of the action bar, the key it is on, or both. A character without any rows uses the class defaults."""

    class Action(models.TextChoices):
        SPELL = "SPELL"
        ITEM = "ITEM"  # use it, or put it on or take it off
        MACRO = "MACRO"

    class Aim(models.TextChoices):
        CURRENT_TARGET = "CURRENT_TARGET"
        SELF = "SELF"
        CROSSHAIR = "CROSSHAIR"

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="hotkeys")
    ctrl = models.BooleanField(default=False)
    shift = models.BooleanField(default=False)
    key = models.CharField(max_length=3, choices=[(k, k) for k in HOTKEY_KEYS], blank=True)  # "" is a button without a key
    place = models.PositiveSmallIntegerField(null=True)  # which button, from 0; null is a key without a button
    first = models.BooleanField(default=False)  # of several actions, only the first that is ready, not each that is
    action = models.CharField(max_length=10, choices=Action)
    spell = models.ForeignKey(Spell, on_delete=models.CASCADE, null=True)
    item_def = models.ForeignKey(ItemDef, on_delete=models.CASCADE, null=True)
    aim = models.CharField(max_length=20, choices=Aim, default=Aim.CURRENT_TARGET)
    macro = models.JSONField(null=True)  # [{"spell" or "item": key, "aim": ...}, ...]

    class Meta:
        db_table = "character_hotkeys"
        constraints = [
            models.UniqueConstraint(fields=["character", "ctrl", "shift", "key"], condition=~Q(key=""), name="hotkey_combo_once"),
            models.UniqueConstraint(fields=["character", "place"], name="hotkey_place_once"),
            models.CheckConstraint(condition=Q(place=None) | Q(place__lt=ACTION_BUTTONS), name="hotkey_place_known"),
            models.CheckConstraint(
                condition=Q(key__in=HOTKEY_KEYS) | Q(key="", ctrl=False, shift=False, place__isnull=False), name="hotkey_key_known"
            ),
            models.CheckConstraint(
                condition=Q(ctrl=True) | Q(shift=True) | ~Q(key__in=["W", "A", "S", "D"]), name="hotkey_not_movement"
            ),
            models.CheckConstraint(
                condition=Q(ctrl=False) | ~Q(key__in=["N", "T", "W"]), name="hotkey_not_taken_by_browser"
            ),
            models.CheckConstraint(
                condition=Q(action="SPELL", spell__isnull=False, item_def=None, macro__isnull=True)
                | Q(action="ITEM", spell=None, item_def__isnull=False, macro__isnull=True)
                | Q(action="MACRO", spell=None, item_def=None, macro__isnull=False),
                name="hotkey_has_one_action",
            ),
        ]


class Guild(models.Model):
    """Only the game server writes guilds and their members."""

    name = models.CharField(max_length=30, unique=True)
    tag = models.CharField(max_length=4, unique=True)
    notice = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "guilds"


class GuildMember(models.Model):
    character = models.OneToOneField(Character, on_delete=models.CASCADE, primary_key=True, related_name="guild_member")
    guild = models.ForeignKey(Guild, on_delete=models.CASCADE, related_name="members")
    rank = models.PositiveSmallIntegerField(default=0)  # as in game/guild.py

    class Meta:
        db_table = "guild_members"


class CharacterDeath(models.Model):
    """Written by the game server. Those of computer players are not kept."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="deaths")
    killer = models.CharField(max_length=80)
    map = models.CharField(max_length=80)
    level = models.PositiveIntegerField()  # before it
    levels_lost = models.PositiveIntegerField(default=0)
    xp_lost = models.PositiveBigIntegerField(default=0)
    died_at = models.DateTimeField()

    class Meta:
        db_table = "character_deaths"

    @classmethod
    def told(cls, character, most: int) -> dict:
        """How often somebody died, and the latest times."""
        rows = cls.objects.filter(character=character)
        latest = rows.order_by("-id").values("killer", "map", "level", "levels_lost", "xp_lost", "died_at")
        return {"count": rows.count(), "latest": list(latest[:most])}


class CharacterKill(models.Model):
    """A player that somebody has killed. Written by the game server, except for computer players."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="kills")
    victim = models.CharField(max_length=80)
    level = models.PositiveIntegerField()  # of the victim
    map = models.CharField(max_length=80)
    unjust = models.BooleanField(default=False)  # on an open world, without having been attacked
    xp = models.PositiveBigIntegerField(default=0)  # what it was worth on a hardcore world
    killed_at = models.DateTimeField()

    class Meta:
        db_table = "character_kills"

    @classmethod
    def told(cls, character, most: int) -> dict:
        """How many players somebody has killed, and the latest of them."""
        rows = cls.objects.filter(character=character)
        latest = rows.order_by("-id").values("victim", "level", "map", "unjust", "xp", "killed_at")
        return {"count": rows.count(), "latest": list(latest[:most])}


class CharacterAchievement(models.Model):
    """Every character can earn it for itself. Only the game server writes these two; the keys are in content/achievements.json."""

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="achievements")
    key = models.CharField(max_length=40)
    earned_at = models.DateTimeField()

    class Meta:
        db_table = "character_achievements"
        constraints = [models.UniqueConstraint(fields=["character", "key"], name="achievement_once_per_character")]


class AccountAchievement(models.Model):
    """Earned once for the whole account, by the character that got there."""

    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="achievements")
    character = models.ForeignKey(Character, on_delete=models.SET_NULL, null=True, related_name="+")
    key = models.CharField(max_length=40)
    earned_at = models.DateTimeField()

    class Meta:
        db_table = "account_achievements"
        constraints = [models.UniqueConstraint(fields=["account", "key"], name="achievement_once_per_account")]
