"""Who owns what, and how it got there. Only the game server writes these tables.

The kinds of items are content and live in apps.world.
"""

from django.db import models
from django.db.models import Q

from apps.characters.models import Character
from apps.world.models import ItemDef


class Item(models.Model):
    """One row per stack: exactly one owner, place and slot."""

    class Place(models.IntegerChoices):  # the same numbers as in game/gear.py
        BAG = 0
        WORN = 1
        DEPOT = 2
        PACK = 3

    character = models.ForeignKey(Character, on_delete=models.PROTECT, related_name="items")
    item_def = models.ForeignKey(ItemDef, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    place = models.PositiveSmallIntegerField(choices=Place)
    slot = models.PositiveSmallIntegerField()
    tier = models.PositiveSmallIntegerField(default=0)
    enchants = models.JSONField(default=list, blank=True)  # [key, level, seconds of fighting left]
    # What else has been done to it, see game/gear.py
    plus = models.PositiveSmallIntegerField(default=0)
    rarity = models.PositiveSmallIntegerField(default=0)
    stage = models.PositiveSmallIntegerField(default=0)
    affixes = models.JSONField(default=list, blank=True)  # the bonuses of its rarity: [key, value]
    gems = models.JSONField(default=list, blank=True)  # keys
    level = models.PositiveSmallIntegerField(default=0)  # the item level of something rare
    is_test = models.BooleanField(default=False)  # given out by staff to try things; it can never reach another player

    class Meta:
        db_table = "items"
        constraints = [
            models.UniqueConstraint(fields=["character", "place", "slot"], name="one_item_per_slot"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="item_quantity_positive"),
            models.CheckConstraint(condition=Q(place__lte=3), name="item_place_known"),
            models.CheckConstraint(condition=Q(plus__lte=15, rarity__lte=5, stage__lte=3), name="item_craft_known"),
        ]


class ItemLedger(models.Model):
    """Every item that was created, handed over or used up. Rows can never be changed, and only deleted once they are in the totals.

    The ids are plain numbers on purpose: the ledger outlives what it is about.
    Several alike from one monster or in one sale are one row: then `item_id` is the last of them, and `detail` has all in "ids".
    """

    operation = models.CharField(max_length=32, db_index=True)  # the same for everything in one trade or sale
    kind = models.CharField(max_length=10)  # START, LOOT, PICKUP, DROP, NPC_BUY, NPC_SELL, TRADE, CONSUME, QUEST, CHEST, KEY, FORGE, ENCHANT, REFINE, REFORGE, MELT, CRAFT, EVOLVE, GEM, GATHER, PET, MARKET, MARKETSALE, STORE or STAFF
    item_id = models.BigIntegerField(db_index=True)
    item_def_id = models.BigIntegerField()
    quantity_delta = models.BigIntegerField()
    from_character_id = models.BigIntegerField(null=True, db_index=True)
    to_character_id = models.BigIntegerField(null=True, db_index=True)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "item_ledger"


class GoldLedger(models.Model):
    """Every change of a purse or bank account, with the balance after it."""

    operation = models.CharField(max_length=32, db_index=True)
    character_id = models.BigIntegerField()
    purse = models.CharField(max_length=4)  # GOLD or BANK
    delta = models.BigIntegerField()
    balance = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "gold_ledger"
        indexes = [models.Index(fields=["character_id", "id"], name="gold_ledger_by_character")]


class ItemTotal(models.Model):
    """What is left of the item ledger after some days, see ledgers.py."""

    day = models.DateField()  # by the clock of the server
    kind = models.CharField(max_length=10)
    item_def_id = models.BigIntegerField()
    from_character_id = models.BigIntegerField()  # 0: nobody
    to_character_id = models.BigIntegerField()  # likewise
    quantity = models.BigIntegerField()
    times = models.PositiveBigIntegerField()  # how many rows it was

    class Meta:
        db_table = "item_totals"
        constraints = [models.UniqueConstraint(fields=["day", "kind", "item_def_id", "from_character_id", "to_character_id"], name="one_item_total")]


class GoldTotal(models.Model):
    """What is left of the gold ledger after some days."""

    day = models.DateField()
    character_id = models.BigIntegerField()
    purse = models.CharField(max_length=4)
    reason = models.CharField(max_length=10)
    gained = models.PositiveBigIntegerField()
    paid = models.PositiveBigIntegerField()
    times = models.PositiveBigIntegerField()

    class Meta:
        db_table = "gold_totals"
        constraints = [models.UniqueConstraint(fields=["day", "character_id", "purse", "reason"], name="one_gold_total")]


class LedgerMark(models.Model):
    """How far a ledger has been added to the totals. The database does not let go of any row after that."""

    ledger = models.CharField(max_length=20, primary_key=True)  # the name of its table
    last_id = models.PositiveBigIntegerField()
    last_item = models.PositiveBigIntegerField()  # the highest id of an item up to there, so that no id is ever used twice

    class Meta:
        db_table = "ledger_marks"


class CrownLedger(models.Model):
    """Every change of an account's crowns, with the balance after it."""

    operation = models.CharField(max_length=32, db_index=True)
    account_id = models.BigIntegerField(db_index=True)
    character_id = models.BigIntegerField()
    delta = models.BigIntegerField()
    balance = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=10)  # STORE or STAFF
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "crown_ledger"


class MarketOffer(models.Model):
    """What it offers has already been taken from its owner."""

    character = models.ForeignKey(Character, on_delete=models.PROTECT, related_name="offers")
    item_def = models.ForeignKey(ItemDef, on_delete=models.PROTECT)
    buying = models.BooleanField()
    tier = models.PositiveSmallIntegerField(default=0)
    quantity = models.PositiveIntegerField()  # what is left
    price = models.PositiveBigIntegerField()  # for one
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "market_offers"
        constraints = [models.CheckConstraint(condition=Q(quantity__gte=1, price__gte=1), name="offer_positive")]


class MarketParcel(models.Model):
    """Something the market keeps for a character until they collect it. Gold has no item."""

    character = models.ForeignKey(Character, on_delete=models.PROTECT, related_name="parcels")
    item_def = models.ForeignKey(ItemDef, on_delete=models.PROTECT, null=True)
    tier = models.PositiveSmallIntegerField(default=0)
    quantity = models.PositiveBigIntegerField()

    class Meta:
        db_table = "market_parcels"
