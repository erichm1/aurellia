from django.db import models
from django.db.models import F, Q

from game import rules
from game.content import SLOTS


class ContentRevision(models.Model):
    """One row that changes whenever content is published, so the running game knows to reload."""

    checksum = models.CharField(max_length=64)
    published_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "content_revision"

    @classmethod
    def current(cls) -> str:
        return cls.objects.values_list("checksum", flat=True).filter(pk=1).first() or ""


class GameMap(models.Model):
    class Kind(models.TextChoices):
        OVERWORLD = "OVERWORLD"
        CAVE = "CAVE"
        DUNGEON = "DUNGEON"

    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=Kind)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    floor_min = models.SmallIntegerField(default=0)
    floor_max = models.SmallIntegerField(default=0)
    slot = models.PositiveSmallIntegerField(unique=True, default=0)  # its place next to the others, see game/tilemap.py
    dungeon = models.JSONField(null=True, blank=True)  # for a map that every group gets a copy of; see sync.DUNGEON
    veins = models.JSONField(default=list, blank=True)  # [{"x", "y", "item", "least", "most", "minutes", "level"}]: ore to dig up
    file_path = models.CharField(max_length=200)
    checksum = models.CharField(max_length=64)

    class Meta:
        db_table = "maps"


class Town(models.Model):
    name = models.CharField(max_length=50, unique=True)
    map = models.ForeignKey(GameMap, on_delete=models.PROTECT)
    x = models.IntegerField()
    y = models.IntegerField()
    z = models.SmallIntegerField()

    class Meta:
        db_table = "towns"


class Zone(models.Model):
    class Kind(models.TextChoices):
        SAFE = "SAFE"
        JAIL = "JAIL"  # where jailed players are kept; safe as well
        QUEST = "QUEST"  # somewhere quests can lead to

    map = models.ForeignKey(GameMap, on_delete=models.CASCADE)
    key = models.CharField(max_length=50, unique=True)
    kind = models.CharField(max_length=10, choices=Kind)
    x1 = models.IntegerField()
    y1 = models.IntegerField()
    x2 = models.IntegerField()
    y2 = models.IntegerField()
    z = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "zones"
        constraints = [models.CheckConstraint(condition=Q(x1__lte=F("x2"), y1__lte=F("y2")), name="zone_corners_ordered")]


class ItemDef(models.Model):
    """A kind of item. Never deleted, only retired, because players may own some."""

    class Kind(models.TextChoices):
        EQUIPMENT = "EQUIPMENT"
        POTION = "POTION"
        RUNE = "RUNE"
        GOODS = "GOODS"

    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=50)
    description = models.CharField(max_length=200, blank=True)
    sprite = models.CharField(max_length=30)
    kind = models.CharField(max_length=10, choices=Kind)
    retired = models.BooleanField(default=False)
    level_required = models.PositiveIntegerField(default=1)
    vocations = models.JSONField(default=list, blank=True)  # class keys; empty: anyone
    max_stack = models.PositiveIntegerField(default=1)
    value = models.PositiveBigIntegerField(default=0)  # what a merchant pays
    # Equipment
    slot = models.CharField(max_length=10, choices=[(s, s) for s in SLOTS], blank=True)
    two_handed = models.BooleanField(default=False)
    armor = models.PositiveIntegerField(default=0)
    bonuses = models.JSONField(default=dict, blank=True)  # by attribute
    resist = models.JSONField(default=dict, blank=True)  # percent by element
    room = models.PositiveSmallIntegerField(default=0)  # slots a backpack adds
    tier_class = models.PositiveSmallIntegerField(default=0)  # 1 to 4: how high its tier can get; 0 has none
    enchant_slots = models.PositiveSmallIntegerField(default=0)
    most_plus = models.PositiveSmallIntegerField(default=0)  # how far it can be refined
    sockets = models.PositiveSmallIntegerField(default=0)  # for gems
    most_stage = models.PositiveSmallIntegerField(default=0)  # how often it can evolve
    gem = models.JSONField(null=True, blank=True)  # what it does in a socket; see sync.py
    # Weapons and ammunition
    attack = models.PositiveIntegerField(default=0)
    attack_range = models.PositiveSmallIntegerField(default=1)
    weapon_skill = models.CharField(max_length=10, choices=[(s, s) for s in rules.SKILLS], blank=True)
    element = models.CharField(max_length=10, default="PHYSICAL")
    ammo = models.CharField(max_length=10, choices=[("ARROW", "ARROW"), ("BOLT", "BOLT")], blank=True)
    exercise = models.CharField(max_length=10, choices=[(s, s) for s in rules.SKILLS], blank=True)  # the skill it teaches on an exercise dummy
    # What a potion or rune does; see sync.USE
    use = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "item_defs"
        constraints = [
            models.CheckConstraint(condition=Q(max_stack__gte=1, level_required__gte=1), name="item_numbers_sane"),
            models.CheckConstraint(
                condition=Q(kind="EQUIPMENT") & ~Q(slot="") | ~Q(kind="EQUIPMENT") & Q(slot=""), name="equipment_has_a_slot"
            ),
            models.CheckConstraint(
                condition=~Q(kind="EQUIPMENT") | Q(slot="AMMO") | Q(max_stack=1), name="equipment_does_not_stack"
            ),
        ]


class GameRules(models.Model):
    """Content that is always used as a whole: tiers, enchantments, refining, recipes, pets, the store, the wheel. sync.py describes and checks the fields."""

    key = models.CharField(max_length=20, primary_key=True)
    data = models.JSONField()

    class Meta:
        db_table = "game_rules"

    @classmethod
    def of(cls, key: str):
        return cls.objects.values_list("data", flat=True).get(pk=key)


class Npc(models.Model):
    map = models.ForeignKey(GameMap, on_delete=models.CASCADE)
    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=50)
    look = models.JSONField(default=dict)
    x = models.IntegerField()
    y = models.IntegerField()
    z = models.SmallIntegerField(default=0)
    direction = models.PositiveSmallIntegerField(default=4)
    greeting = models.CharField(max_length=200, blank=True)
    bank = models.BooleanField(default=False)
    buys = models.BooleanField(default=False)  # any item, at its value
    topics = models.JSONField(default=list, blank=True)  # [{"ask", "say", "topics"}], each leading to more
    trainer = models.BooleanField(default=False)  # promotes players to a higher class
    smith = models.BooleanField(default=False)  # does everything with an anvil
    enchanter = models.BooleanField(default=False)  # enchantments and gems

    class Meta:
        db_table = "npcs"


class NpcShopItem(models.Model):
    npc = models.ForeignKey(Npc, on_delete=models.CASCADE, related_name="sells")
    item_def = models.ForeignKey(ItemDef, on_delete=models.CASCADE)
    price = models.PositiveBigIntegerField()

    class Meta:
        db_table = "npc_shop_items"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["npc", "item_def"], name="shop_item_once"),
            models.CheckConstraint(condition=Q(price__gte=1), name="shop_price_positive"),
        ]


class MonsterDef(models.Model):
    class Retarget(models.TextChoices):
        NEAREST = "NEAREST"
        HIGHEST_THREAT = "HIGHEST_THREAT"
        LOWEST_HP = "LOWEST_HP"
        RANDOM = "RANDOM"

    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=50)
    look = models.JSONField(default=dict)  # see looks.py
    is_boss = models.BooleanField(default=False)
    phases = models.JSONField(default=list, blank=True)  # bosses only; see sync.PHASE
    enrage_seconds = models.PositiveIntegerField(default=0)  # bosses only; 0 is never
    is_dummy = models.BooleanField(default=False)  # to train on: it cannot be destroyed and pays nothing
    is_exercise = models.BooleanField(default=False)  # such a dummy, but only for exercise weapons
    level = models.PositiveIntegerField()
    hp_max = models.PositiveBigIntegerField()
    xp_reward = models.PositiveBigIntegerField()
    step_ms = models.PositiveIntegerField()
    armor = models.PositiveIntegerField(default=0)
    resist = models.JSONField(default=dict)  # percent by element; negative takes extra damage
    aggro_range = models.PositiveSmallIntegerField(default=7)
    leash_range = models.PositiveSmallIntegerField(default=20)
    preferred_range = models.PositiveSmallIntegerField(default=1)
    flee_hp_bp = models.PositiveIntegerField(default=0)
    retarget_ms = models.PositiveIntegerField(default=4000)
    retarget_rule = models.CharField(max_length=20, choices=Retarget, default=Retarget.HIGHEST_THREAT)
    gold_min = models.PositiveIntegerField(default=0)
    gold_max = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "monster_defs"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    hp_max__gte=1, step_ms__gte=100, preferred_range__gte=1, flee_hp_bp__lte=10000, gold_min__lte=F("gold_max")
                ),
                name="monster_numbers_sane",
            )
        ]


class MonsterAbility(models.Model):
    class Kind(models.TextChoices):
        MELEE = "MELEE"
        RANGED = "RANGED"
        AOE = "AOE"
        HEAL = "HEAL"

    class Shape(models.TextChoices):
        CIRCLE = "CIRCLE"
        NOVA = "NOVA"
        CONE = "CONE"
        LINE = "LINE"
        RING = "RING"
        CROSS = "CROSS"
        EACH = "EACH"

    monster = models.ForeignKey(MonsterDef, on_delete=models.CASCADE, related_name="abilities")
    key = models.CharField(max_length=50)
    kind = models.CharField(max_length=10, choices=Kind)
    element = models.CharField(max_length=10)
    power_min = models.PositiveIntegerField()
    power_max = models.PositiveIntegerField()
    range_tiles = models.PositiveSmallIntegerField(default=1)
    radius = models.PositiveSmallIntegerField(default=0)
    telegraph_ms = models.PositiveIntegerField(default=0)
    cooldown_ms = models.PositiveIntegerField()
    chance_bp = models.PositiveIntegerField(default=10000)
    shape = models.CharField(max_length=10, choices=Shape, default=Shape.CIRCLE)  # AOE only
    from_phase = models.PositiveSmallIntegerField(default=0)
    linger_ms = models.PositiveIntegerField(default=0)  # AOE only: how long the ground goes on hurting

    class Meta:
        db_table = "monster_abilities"
        ordering = ["id"]  # also the order in which a monster tries them
        constraints = [
            models.UniqueConstraint(fields=["monster", "key"], name="ability_key_unique"),
            models.CheckConstraint(
                condition=Q(power_min__lte=F("power_max"), cooldown_ms__gte=1, chance_bp__lte=10000),
                name="ability_numbers_sane",
            ),
        ]


class MonsterLoot(models.Model):
    monster = models.ForeignKey(MonsterDef, on_delete=models.CASCADE, related_name="loot")
    item_def = models.ForeignKey(ItemDef, on_delete=models.PROTECT)
    chance_ppm = models.PositiveIntegerField()  # parts per million, before the loot rate
    quantity_min = models.PositiveIntegerField(default=1)
    quantity_max = models.PositiveIntegerField(default=1)
    rank = models.PositiveSmallIntegerField(default=0)  # bosses only: the least rank that can get it; see raids.json

    class Meta:
        db_table = "monster_loot"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    chance_ppm__gte=1, chance_ppm__lte=1_000_000, quantity_min__gte=1, quantity_min__lte=F("quantity_max")
                ),
                name="loot_numbers_sane",
            )
        ]


class MonsterSpawn(models.Model):
    monster = models.ForeignKey(MonsterDef, on_delete=models.CASCADE)
    map = models.ForeignKey(GameMap, on_delete=models.CASCADE)
    x = models.IntegerField()
    y = models.IntegerField()
    z = models.SmallIntegerField(default=0)
    radius = models.PositiveSmallIntegerField(default=3)
    amount = models.PositiveSmallIntegerField(default=1)
    respawn_seconds = models.PositiveIntegerField()

    class Meta:
        db_table = "monster_spawns"


class MapLink(models.Model):
    """A way from one tile to another. Quests are named by their key, here and below."""

    class Kind(models.TextChoices):
        STAIRS = "STAIRS"
        HOLE = "HOLE"
        PORTAL = "PORTAL"
        DOOR = "DOOR"
        LADDER = "LADDER"
        ROPE = "ROPE"

    map = models.ForeignKey(GameMap, on_delete=models.CASCADE, related_name="links")
    kind = models.CharField(max_length=10, choices=Kind)
    x = models.IntegerField()
    y = models.IntegerField()
    to_map = models.ForeignKey(GameMap, on_delete=models.CASCADE, related_name="ways_in")
    to_x = models.IntegerField()
    to_y = models.IntegerField()
    item_def = models.ForeignKey(ItemDef, on_delete=models.PROTECT, null=True, blank=True)
    consumes = models.BooleanField(default=False)
    level_required = models.PositiveIntegerField(default=1)
    quest = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "map_transitions"
        constraints = [models.UniqueConstraint(fields=["map", "x", "y"], name="one_way_per_tile")]


class Chest(models.Model):
    """A treasure chest. Kept under its key, because players remember which ones they have opened."""

    key = models.CharField(max_length=50, unique=True)
    map = models.ForeignKey(GameMap, on_delete=models.CASCADE)
    x = models.IntegerField()
    y = models.IntegerField()
    retired = models.BooleanField(default=False)
    gold = models.PositiveIntegerField(default=0)
    items = models.JSONField(default=list, blank=True)  # [{"item": key, "quantity": number}]
    level_required = models.PositiveIntegerField(default=1)
    quest = models.CharField(max_length=50, blank=True)
    hours = models.PositiveIntegerField(default=0)  # until the same player can open it again; 0 is never

    class Meta:
        db_table = "chests"


class Quest(models.Model):
    """Never deleted, only retired, because characters remember what they have done."""

    key = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=60)
    retired = models.BooleanField(default=False)
    data = models.JSONField(default=dict)  # the entry in quests.json, as checked by sync

    class Meta:
        db_table = "quests"
