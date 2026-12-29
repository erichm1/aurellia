"""The ledgers in the long run. Hunting writes tens of thousands of rows an hour, and nobody asks years later which
arrow was found when. After LEDGER_DAYS those are only kept as totals for each day. Everything rare stays for good:
trades, the market, crafting, quests, what staff did.

A row is added to the totals and deleted in one transaction, so that ledgers and totals together always explain what
players own. The database itself makes sure of it: see `let_go` in append_only.py.
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from apps.append_only import SETTLED

from .models import GoldLedger, ItemLedger, LedgerMark

STEP = 1000  # rows in one go: the game waits this long to save something, so it has to be over in a moment

TOTALS = {
    ItemLedger: """
        INSERT INTO item_totals (day, kind, item_def_id, from_character_id, to_character_id, quantity, times)
        SELECT date(created_at, 'localtime'), kind, item_def_id, coalesce(from_character_id, 0), coalesce(to_character_id, 0), sum(quantity_delta), count(*)
        FROM item_ledger WHERE id > %s AND id <= %s AND kind IN ({kinds}) GROUP BY 1, 2, 3, 4, 5
        ON CONFLICT (day, kind, item_def_id, from_character_id, to_character_id)
        DO UPDATE SET quantity = quantity + excluded.quantity, times = times + excluded.times""",
    GoldLedger: """
        INSERT INTO gold_totals (day, character_id, purse, reason, gained, paid, times)
        SELECT date(created_at, 'localtime'), character_id, purse, reason, sum(max(delta, 0)), sum(max(-delta, 0)), count(*)
        FROM gold_ledger WHERE id > %s AND id <= %s AND reason IN ({kinds}) GROUP BY 1, 2, 3, 4
        ON CONFLICT (day, character_id, purse, reason)
        DO UPDATE SET gained = gained + excluded.gained, paid = paid + excluded.paid, times = times + excluded.times""",
}


def first_since(ledger, moment: datetime) -> int:
    """The first row that is not older. The rows are in the order of their time, which has no index of its own."""
    ids = ledger.objects.values_list("pk", flat=True)
    low, high = ids.order_by("pk").first(), ids.order_by("-pk").first()  # asking for both at once would read the whole table
    if low is None:
        return 0
    high += 1
    while low < high:
        middle = (low + high) // 2
        at = ledger.objects.filter(pk__gte=middle).order_by("pk").values_list("created_at", flat=True).first()
        if at < moment:
            low = middle + 1
        else:
            high = middle
    return low


def settle() -> int:
    """Moves some of what is old enough into the totals. Returns how many rows it has looked at: 0 when nothing is left to do."""
    if not settings.LEDGER_DAYS:
        return 0
    before = timezone.now() - timedelta(days=settings.LEDGER_DAYS)
    return next((looked_at for ledger in TOTALS if (looked_at := _step(ledger, before))), 0)


def _step(ledger, before: datetime) -> int:
    table = ledger._meta.db_table
    column, kinds = SETTLED[table]
    places = ", ".join(["%s"] * len(kinds))
    end = first_since(ledger, before) - 1
    with transaction.atomic(), connection.cursor() as cursor:
        mark = LedgerMark.objects.filter(ledger=table).first() or LedgerMark(ledger=table, last_id=0, last_item=0)
        first = ledger.objects.filter(pk__gt=mark.last_id).order_by("pk").values_list("pk", flat=True).first()
        if first is None or first > end:
            return 0
        start, stop = first - 1, min(first - 1 + STEP, end)
        if ledger is ItemLedger:
            last = ledger.objects.filter(pk__gt=start, pk__lte=stop).aggregate(last=Max("item_id"))["last"]
            mark.last_item = max(mark.last_item, last or 0)
        cursor.execute(TOTALS[ledger].format(kinds=places), [start, stop, *kinds])
        mark.last_id = stop
        mark.save()  # before deleting, because the database only lets go of rows up to here
        cursor.execute(f"DELETE FROM {table} WHERE id > %s AND id <= %s AND {column} IN ({places})", [start, stop, *kinds])
    return stop - start


def shrink(least: int = 200_000_000) -> int:
    """Gives the space of deleted rows back to the disk, if there is much of it. Returns how much. Nobody may be using the database."""
    with connection.cursor() as cursor:
        free, pages, size = (cursor.execute(f"PRAGMA {name}").fetchone()[0] for name in ("freelist_count", "page_count", "page_size"))
        if free * size < least or free < pages / 4:
            return 0
        cursor.execute("VACUUM")
        cursor.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return free * size
