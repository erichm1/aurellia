"""The database itself refuses to change or delete rows of these tables."""

LEDGERS = ("item_ledger", "gold_ledger")
CROWNS = ("crown_ledger",)
AUDIT = ("audit_logs",)
# What hunting writes by the thousand: the column that says so, and what is in it. See items/ledgers.py.
# The triggers know these too: whoever changes them has to call `let_go` again in a migration.
SETTLED = {"item_ledger": ("kind", ("LOOT", "NPC_SELL", "NPC_BUY", "CONSUME")), "gold_ledger": ("reason", ("LOOT", "NPC_SELL", "NPC_BUY"))}


def install(connection, tables) -> None:
    if connection.vendor != "sqlite":
        raise NotImplementedError("Write these triggers for the new database before moving to it.")
    with connection.cursor() as cursor:
        for table in tables:
            for action in ("UPDATE", "DELETE"):
                cursor.execute(
                    f"CREATE TRIGGER {table}_no_{action.lower()} BEFORE {action} ON {table} "
                    f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"
                )


def let_go(connection) -> None:
    """From now on, rows that have been added to the totals can be deleted, and still no others."""
    with connection.cursor() as cursor:
        for table, (column, kinds) in SETTLED.items():
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_no_delete")
            cursor.execute(
                f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} "
                f"WHEN OLD.{column} NOT IN ({', '.join(repr(kind) for kind in kinds)}) "
                f"OR OLD.id > coalesce((SELECT last_id FROM ledger_marks WHERE ledger = '{table}'), 0) "
                f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"
            )


def remove(connection, tables) -> None:
    with connection.cursor() as cursor:
        for table in tables:
            for action in ("update", "delete"):
                cursor.execute(f"DROP TRIGGER IF EXISTS {table}_no_{action}")
