"""The book in which players keep what they have killed.

Every kill of a creature brings them closer to knowing it: in three steps they
learn what it can take, what it leaves and where it lives. Knowing one all the
way earns points for marks, and each mark makes one creature they know easier
to hunt. Bosses have a chapter of their own; their points make favorites leave
more. How many kills it takes and what marks do is in bestiary.json.

What players keep is only what they did. Steps and points are worked out from
that, so that editing the rules never leaves anybody with wrong numbers.
"""

from . import items
from . import protocol as p
from .content import LadderDef, MonsterDef
from .creatures import Monster, Player
from .words import coins

STEPS = 3
MOST_TRACKED = 10
SAVE_SECONDS = 10  # kills are written down this often, and when somebody leaves
EFFECTS = ("DAMAGE", "GUARD", "LOOT", "XP")


def entries(world) -> dict[str, MonsterDef]:
    """What the book is about: whatever is worth killing. Helpers and dummies are not."""
    return {key: kind for key, kind in world.content.monsters.items() if kind.xp or kind.boss}


def ladder(world, kind: MonsterDef) -> LadderDef:
    rules = world.content.bestiary
    steps = rules.bosses if kind.boss else rules.creatures
    return next((step for step in reversed(steps) if kind.level >= step.from_level), steps[0])


def step(world, player: Player, kind: MonsterDef) -> int:
    """How many of the three steps they have reached."""
    kills = player.book.kills.get(kind.key, 0)
    return sum(kills >= needed for needed in ladder(world, kind).kills)


def points(world, player: Player, bosses: bool) -> int:
    """Everything they ever earned, whether they still have it or not."""
    total = 0
    for key, kind in entries(world).items():
        if kind.boss == bosses and key in player.book.kills:
            total += sum(ladder(world, kind).points[: step(world, player, kind)])
    if not bosses:
        total += world.content.echoes.points * len(player.book.wardens)
    return total


def left(world, player: Player) -> int:
    marks = world.content.bestiary.marks
    return max(0, points(world, player, False) - sum(marks[key].price for key in player.book.marks if key in marks))


def favorites(world, player: Player) -> int:
    """How many bosses they can favor."""
    return 1 + (points(world, player, True) >= world.content.bestiary.second)


def boss_loot(world, player: Player) -> int:
    """Percent more that their favorites leave them."""
    rules = world.content.bestiary
    return min(rules.loot_most, rules.loot + points(world, player, True) // rules.loot_per)


def bonus(world, player: Player, kind: MonsterDef, effect: str) -> float:
    """What a mark or favor does against one kind, as a factor to multiply by. This runs for every blow."""
    percent = 0
    if player.book.marks:
        for key, monster in player.book.marks.items():
            if monster == kind.key and (mark := world.content.bestiary.marks.get(key)) and mark.effect == effect:
                percent += mark.percent
    if kind.boss and effect == "LOOT" and kind.key in player.book.favorites[: favorites(world, player)]:
        percent += boss_loot(world, player)
    return 1 - percent / 100 if effect == "GUARD" else 1 + percent / 100


# ------------------------------------------------------------------- kills


def killed(world, player: Player, monster: Monster) -> None:
    kind = monster.kind
    if player.cpu or not (kind.xp or kind.boss):
        return
    book, before = player.book, step(world, player, kind)
    book.kills[kind.key] = book.kills.get(kind.key, 0) + (world.content.echoes.counts if monster.echo else 1)
    now = step(world, player, kind)
    if now > before:
        earned = sum(ladder(world, kind).points[before:now])
        more = f" You earn {earned} {'boss ' if kind.boss else ''}points." if earned else ""
        text = f"You know everything about {kind.name} now." if now == STEPS else f"You learned more about {kind.name}."
        player.events += [(p.E_NOTE, text + more), (p.E_HINT, text)]
    if monster.echo and monster is monster.echo.warden and kind.key not in book.wardens:
        book.wardens.add(kind.key)
        player.events.append((p.E_NOTE, f"Your first {monster.name}: you earn {world.content.echoes.points} points."))
    if kind.key in book.tracked:
        player.track_changed = True
    if now > before or world.now >= player.book_saved_at + SAVE_SECONDS:
        remember(world, player)
    else:
        player.book_unsaved = True


def remember(world, player: Player) -> None:
    player.book_saved_at, player.book_unsaved = world.now, False
    world.journal.book(player)


# ----------------------------------------------------------------- changes


def _known(world, player: Player, key: str) -> MonsterDef | None:
    kind = entries(world).get(key)
    return kind if kind and key in player.book.kills else None


def _pay(world, player: Player, kind: MonsterDef | None) -> str | None:
    price = world.content.bestiary.move_gold * (kind.level if kind else 1)
    if player.gold < price:
        return f"Changing that costs {coins(price)}."
    items.change_gold(world, player, -price, "BESTIARY", world.journal.operation())
    return None


def change(world, player: Player, action: str, key: str, value: str) -> str | None:
    problem = _change(world, player, action, key, value)
    if problem is None:
        remember(world, player)
    return problem


def _change(world, player: Player, action: str, key: str, value: str) -> str | None:
    book, marks = player.book, world.content.bestiary.marks
    if action == "track":
        if not value:
            book.tracked = [other for other in book.tracked if other != key]
        elif key not in entries(world):
            return "There is no such creature."
        elif len([other for other in book.tracked if other in entries(world)]) >= MOST_TRACKED:
            return f"You can follow {MOST_TRACKED} creatures at a time."
        elif key not in book.tracked:
            book.tracked = [other for other in book.tracked if other in entries(world)] + [key]
        player.track_changed = True
        return None
    if action == "favor":
        kind = _known(world, player, key)
        if kind is None or not kind.boss:
            return "You have not defeated that boss yet."
        if key in book.favorites:
            if problem := _pay(world, player, kind):
                return problem
            book.favorites.remove(key)
            return None
        book.favorites = [other for other in book.favorites if other in entries(world)]
        if len(book.favorites) >= favorites(world, player):
            return "Give up another favorite first."
        book.favorites.append(key)
        return None
    mark = marks.get(key)
    if mark is None:
        return "There is no such mark."
    if action == "buy":
        if key in book.marks:
            return "You have that mark already."
        if left(world, player) < mark.price:
            return f"{mark.name} costs {mark.price} points."
        book.marks[key] = ""
        return None
    if key not in book.marks:
        return "You do not have that mark."
    if value:
        kind = _known(world, player, value)
        if kind is None or kind.boss or step(world, player, kind) < STEPS:
            return "You have to know everything about a creature first."
        if value in book.marks.values():
            return f"{kind.name} has a mark already."
    if (old := book.marks[key]) and (problem := _pay(world, player, world.content.monsters.get(old))):
        return problem
    book.marks[key] = value
    return None


# -------------------------------------------------------------- what they see


def _homes(world) -> dict[str, list[str]]:
    homes: dict[str, dict[str, None]] = {}
    for spawn in world.content.spawns:
        homes.setdefault(spawn.monster.key, {})[world.where(spawn.x, spawn.y)[0]] = None
    for raid in world.content.raids.values():
        for wave in raid.waves:
            homes.setdefault(wave.monster.key, {})[raid.name] = None
    return {key: list(names) for key, names in homes.items()}


def _often(chance: float) -> str:
    return "always" if chance >= 1 else "often" if chance >= 0.2 else "sometimes" if chance >= 0.05 else "rarely" if chance >= 0.005 else "very rarely"


def page(world, player: Player) -> dict:
    """The whole book, with no more about each creature than they have learned."""
    book, rules, homes = player.book, world.content.bestiary, _homes(world)
    on = {monster: key for key, monster in book.marks.items() if monster}
    rows = []
    for key, kind in sorted(entries(world).items(), key=lambda row: (row[1].level, row[1].name)):
        kills, reached, goal = book.kills.get(key, 0), step(world, player, kind), ladder(world, kind)
        row = {
            "key": key, "boss": kind.boss, "group": goal.name, "kills": kills, "step": reached, "needs": goal.kills, "points": goal.points,
            "level": kind.level,
        }  # fmt: skip
        if kills:
            row |= {"name": kind.name, "look": kind.look, "homes": homes.get(key, []), "mark": on.get(key, ""), "warden": key in book.wardens}
        if reached >= 1:
            row |= {"hp": kind.hp, "xp": kind.xp, "armor": kind.armor, "step_ms": kind.step_ms}
        if reached >= 2:
            row |= {"resist": kind.resist, "gold": kind.gold}
            row["loot"] = [(loot.item.key, round(loot.chance * 100, 2) if reached == STEPS else _often(loot.chance)) for loot in kind.loot]
        rows.append(row)
    return {
        "rows": rows, "points": left(world, player), "earned": points(world, player, False), "boss_points": points(world, player, True),
        "marks": [(m.key, m.name, m.effect, m.percent, m.price, book.marks.get(m.key)) for m in rules.marks.values()],
        "favorites": [key for key in book.favorites if key in world.content.monsters], "slots": favorites(world, player), "loot": boss_loot(world, player),
        "rules": (rules.move_gold, rules.loot, rules.loot_per, rules.loot_most, rules.second, world.content.echoes.points),
        "tracked": book.tracked,
    }  # fmt: skip


def tracker(world, player: Player) -> tuple:
    """What they follow, for the edge of the screen, and the echo raid around them."""
    rows, known = [], entries(world)
    for key in player.book.tracked:
        if kind := known.get(key):
            kills = player.book.kills.get(key, 0)
            rows.append((key, kind.name if kills else "", kills, step(world, player, kind), ladder(world, kind).kills, kind.boss))
    return rows, world.echoes.shown.get(player.id)
