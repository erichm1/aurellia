"""Putting numbers and names into sentences."""


def duration(seconds: float) -> str:
    """Rounded up, in the largest unit that makes sense: "3 minutes"."""
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds > size * 1.5 or unit == "minute":
            count = max(1, -int(-seconds // size))
            return f"{count} {unit}{'' if count == 1 else 's'}"
    raise AssertionError  # the last unit always matches


def needs(name: str) -> str:
    return f"{'an' if name[:1].lower() in 'aeiou' else 'a'} {name}"


def several(quantity: int, name: str) -> str:
    return name if quantity == 1 else f"{quantity:,}x {name}"


# Coins, the most valuable first. 100 of one kind are one of the next. Everybody has a single amount of gold,
# so it is always exchanged already; this is only how it is shown.
COINS = (("purple", 1_000_000), ("crystal", 10_000), ("platinum", 100), ("gold", 1))


def coins(amount: int) -> str:
    """12,345 is "1 crystal, 23 platinum, 45 gold"."""
    found = []
    for name, worth in COINS:
        many, amount = divmod(amount, worth)
        if many:
            found.append(f"{many:,} {name}")
    return ", ".join(found) or "0 gold"


def listing(quantity: int, kind) -> str:
    """So many of an item, or of a kind of item. None is gold."""
    if kind is None:
        return coins(quantity)
    return kind.name if quantity == 1 else f"{quantity:,}x {kind.name}"
