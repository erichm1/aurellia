"""The database itself refuses to change or delete rows of these tables."""

LEDGERS = ("item_ledger", "gold_ledger")
CROWNS = ("crown_ledger",)
AUDIT = ("audit_logs",)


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


def remove(connection, tables) -> None:
    with connection.cursor() as cursor:
        for table in tables:
            for action in ("update", "delete"):
                cursor.execute(f"DROP TRIGGER IF EXISTS {table}_no_{action}")
