"""Compares what players own with what the ledgers say they should own."""

import threading
from collections import Counter
from contextlib import contextmanager

from django.db import connection
from django.db.models import Sum

from apps.characters.models import Character
from apps.world.models import ItemDef

from .models import GoldLedger, Item, ItemLedger


@contextmanager
def one_moment():
    """Everything read inside is from the same moment, while the game goes on writing.

    Not `atomic`: that takes the lock for writing (see DATABASES in the settings), and the game would have to wait.
    """
    if connection.in_atomic_block:
        yield
        return
    with connection.cursor() as cursor:
        cursor.execute("BEGIN DEFERRED")
        try:
            yield
        finally:
            cursor.execute("ROLLBACK")  # nothing was written


class _Totals:
    """The ledgers added up. Their rows never change, so the next check only has to add what is new."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clear()

    def clear(self) -> None:
        self.items: Counter[tuple[int, int]] = Counter()  # by character and kind of item
        self.gold: Counter[tuple[int, str]] = Counter()  # by character and purse
        self.read = {ItemLedger: None, GoldLedger: None}  # the last row that is in here: id, operation, time

    def catch_up(self) -> None:
        for ledger, last in self.read.items():
            if last and ledger.objects.filter(pk=last[0]).values_list("id", "operation", "created_at").first() != last:
                self.clear()  # another database, for example a backup that was put back
                break
        items, gold = (model.objects.filter(pk__gt=last[0] if last else 0).order_by() for model, last in self.read.items())
        # A trade is one row with both sides; everything else has a sign and only one side.
        for row in items.filter(to_character_id__isnull=False).values("item_def_id", "to_character_id").annotate(n=Sum("quantity_delta")):
            self.items[row["to_character_id"], row["item_def_id"]] += row["n"]
        for row in items.filter(from_character_id__isnull=False).values("item_def_id", "from_character_id", "kind").annotate(n=Sum("quantity_delta")):
            self.items[row["from_character_id"], row["item_def_id"]] += -row["n"] if row["kind"] == "TRADE" else row["n"]
        for row in gold.values("character_id", "purse").annotate(n=Sum("delta")):
            self.gold[row["character_id"], row["purse"]] += row["n"]
        self.read = {model: model.objects.order_by("-pk").values_list("id", "operation", "created_at").first() for model in self.read}


_totals = _Totals()


def find_problems() -> list[dict]:
    """Things nobody can explain. An empty list is what it should be.

    Used-up arrows and potions reach the ledger up to a minute late, so owning
    a little less than expected is normal. Owning more never is.

    Computer players are left out: what they own is never written into the ledgers, see `unlogged` in game/journal.py.
    """
    people = Character.objects.filter(account__cpu="")
    problems = []
    with _totals.lock, one_moment():
        try:
            _totals.catch_up()
        except BaseException:
            _totals.clear()  # half of it may have been added
            raise
        names = dict(ItemDef.objects.values_list("id", "name"))
        for row in Item.objects.filter(character__in=people).values("character_id", "item_def_id").annotate(n=Sum("quantity")):
            extra = row["n"] - _totals.items[row["character_id"], row["item_def_id"]]
            if extra > 0:
                problems.append({"character": row["character_id"], "what": names[row["item_def_id"]], "extra": extra})
        for character_id, gold, bank in people.values_list("id", "gold", "bank_gold"):
            for purse, held, what in (("GOLD", gold, "gold carried"), ("BANK", bank, "gold in the bank")):
                if held != _totals.gold[character_id, purse]:
                    problems.append({"character": character_id, "what": what, "extra": held - _totals.gold[character_id, purse]})
        owners = dict(Character.objects.filter(pk__in={p["character"] for p in problems}).values_list("id", "name"))
    return [problem | {"name": owners[problem["character"]]} for problem in problems]
