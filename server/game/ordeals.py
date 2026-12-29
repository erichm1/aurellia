"""Ordeals: long quests against many bosses. Which ones there are is part of the content (ordeals.json).

Every boss of an ordeal that somebody beats counts towards opening the last one.
It also leaves a taint on them, always in the same order: on the maps of that
ordeal life becomes harder for them, and what they find there better. Beating
the last boss, or letting too much time pass, washes the taints off and closes
the last door again, unless the ordeal keeps what was done.
"""

import time
from dataclasses import dataclass, field

from . import combat
from . import protocol as p
from .content import OrdealDef, SpawnDef, TaintDef
from .creatures import Monster, Player
from .movement import distance
from .tilemap import SPAN

DAY = 86400
DRAIN_EVERY = 10.0  # seconds
SNARED_SECONDS = 3.0
SNARED = 2.0  # times as long for each step

# What a taint can do, and the most of it in percent.
EFFECTS = {
    "BLINK": 100,  # a monster that is hit may appear next to them
    "AMBUSH": 100,  # something may come for them when they kill a monster
    "FRAIL": 200,  # monsters hurt them more
    "UNDYING": 50,  # a monster may heal completely instead of dying
    "DRAIN": 50,  # they lose this part of their health and mana every ten seconds of a fight
    "SNARE": 100,  # a hit may slow them down
}


@dataclass(slots=True)
class Trial:
    """How far somebody has come in one ordeal."""

    beaten: list[str] = field(default_factory=list)  # bosses, by key, the first one first
    since: float = 0.0  # when they beat the first, by the clock on the wall
    wins: int = 0  # how often they beat the last one


def load(stored: dict) -> dict[str, Trial]:
    return {key: Trial(list(row.get("beaten", ())), row.get("since", 0.0), row.get("wins", 0)) for key, row in stored.items()}


def stored(trials: dict[str, Trial]) -> dict:
    return {key: {"beaten": list(t.beaten), "since": t.since, "wins": t.wins} for key, t in trials.items()}


def beaten(player: Player, ordeal: OrdealDef) -> list[str]:
    """Bosses that still count, as long as they are part of the ordeal and not too long ago."""
    trial = player.trials.get(ordeal.key)
    if trial is None or ordeal.days and time.time() >= trial.since + ordeal.days * DAY:
        return []
    return [key for key in trial.beaten if key in ordeal.bosses]


def taints(player: Player, ordeal: OrdealDef) -> tuple[TaintDef, ...]:
    return ordeal.taints[: len(beaten(player, ordeal))]


def _here(world, creature) -> OrdealDef | None:
    slot = creature.x // SPAN
    return next((ordeal for ordeal in world.content.ordeals.values() if slot in ordeal.maps), None)


def _percent(world, player: Player, effect: str) -> int:
    ordeal = _here(world, player)
    return sum(taint.percent for taint in taints(player, ordeal) if taint.effect == effect) if ordeal else 0


def _strikes(world, player: Player, effect: str) -> bool:
    percent = _percent(world, player, effect)
    return percent > 0 and world.rng.random() * 100 < percent


# ------------------------------------------------------------- in the fight


def _ordinary(monster: Monster) -> bool:
    return not monster.boss and monster.summoner is None


def undying(world, monster: Monster, player: Player) -> bool:
    """Call when a monster should die. True if it lives on."""
    if not _ordinary(monster) or "slayer" in player.modes or not _strikes(world, player, "UNDYING"):
        return False
    monster.hp = monster.max_hp
    world.show(monster.x, monster.y, p.E_AREA, "ARCANE", [(monster.x, monster.y)])
    world.show(monster.x, monster.y, p.E_TEXT, monster.x, monster.y, "Refuses to die!")
    world.health_changed(monster)
    return True


def hit(world, monster: Monster, player: Player) -> None:
    """Call when a player hurt a monster that is still alive."""
    if not _ordinary(monster) or distance(monster.x, monster.y, player.x, player.y) < 2 or not _strikes(world, player, "BLINK"):
        return
    around = [t for t in combat.circle(player.x, player.y, 1) if t != (player.x, player.y)]
    free = [t for t in around if world.can_enter_monster(*t) and not world.player_on(*t)]
    if free:
        world.show(monster.x, monster.y, p.E_AREA, "ARCANE", [(monster.x, monster.y)])
        monster.path.clear()
        spot = world.rng.choice(sorted(free))
        world.jump(monster, *spot)
        world.show(*spot, p.E_AREA, "ARCANE", [spot])


def hurt(world, player: Player) -> None:
    """Call when a monster hurt a player that is still alive."""
    if player.haste < SNARED and _strikes(world, player, "SNARE"):
        player.haste, player.haste_until = SNARED, world.now + SNARED_SECONDS
        world.show(player.x, player.y, p.E_TEXT, player.x, player.y, "Rooted")


def harder(world, player: Player) -> float:
    """How many times as much monsters hurt them."""
    return 1 + _percent(world, player, "FRAIL") / 100


def better(world, player: Player) -> float:
    """How many times as likely they are to find something, for all they endure."""
    ordeal = _here(world, player)
    return 1 + ordeal.loot * len(taints(player, ordeal)) / 100 if ordeal else 1.0


def drain(world, player: Player) -> None:
    """Call once a second."""
    if world.now >= player.combat_until or player.invisible or "god" in player.modes:
        return
    if world.now < player.drained_at + DRAIN_EVERY or not (percent := _percent(world, player, "DRAIN")):
        return
    player.drained_at = world.now
    lost = min(player.hp - 1, player.max_hp * percent // 100)  # it never kills by itself
    player.mp = max(0, player.mp - player.max_mp * percent // 100)
    if lost > 0:
        player.hp -= lost
        world.show(player.x, player.y, p.E_HIT, player.x, player.y, lost, "ARCANE", False)
        world.health_changed(player)


# ------------------------------------------------------------------ progress


def killed(world, player: Player, monster: Monster) -> None:
    """Call for everybody who had a part in the death of a monster."""
    if _ordinary(monster):
        _ambush(world, player, monster)
        return
    for ordeal in world.content.ordeals.values() if monster.boss else ():
        if monster.kind.key == ordeal.final:
            _won(world, player, ordeal)
        elif monster.kind.key in ordeal.bosses:
            _step(world, player, ordeal, monster)


def _ambush(world, player: Player, monster: Monster) -> None:
    ordeal = _here(world, player)
    if ordeal is None or monster.kind.key == ordeal.stalker or monster.x // SPAN not in ordeal.maps or not _strikes(world, player, "AMBUSH"):
        return
    kind = world.content.monsters.get(ordeal.stalker)
    spots = [t for t in combat.circle(player.x, player.y, 3) if world.can_enter_monster(*t) and not world.player_on(*t)]
    if kind is None or not spots:
        return
    spot = world.rng.choice(sorted(spots))
    world.appear_once(kind, SpawnDef(kind, *spot, 4, 1, 0), spot)
    player.events.append((p.E_HINT, f"{kind.name} has smelled your taint!"))


def _step(world, player: Player, ordeal: OrdealDef, monster: Monster) -> None:
    done = beaten(player, ordeal)
    if monster.kind.key in done:
        return
    trial = player.trials.setdefault(ordeal.key, Trial())
    if not done:
        trial.since = time.time()
    trial.beaten = [*done, monster.kind.key]
    world.journal.trials(player)
    count = len(trial.beaten)
    text = f"{ordeal.name}: {count} of {len(ordeal.bosses)}."
    if count <= len(ordeal.taints):
        text += f" {ordeal.taints[count - 1].name}: {ordeal.taints[count - 1].text}"
    player.events.append((p.E_NOTE, text))
    if count == len(ordeal.bosses):
        player.events += [(p.E_NOTE, ordeal.opened), (p.E_HINT, ordeal.opened)]


def _won(world, player: Player, ordeal: OrdealDef) -> None:
    trial = player.trials.setdefault(ordeal.key, Trial())
    trial.wins += 1
    if not ordeal.keeps:
        if ordeal.taints and trial.beaten:
            player.events.append((p.E_NOTE, "The taints leave you."))
        trial.beaten, trial.since = [], 0.0
    world.journal.trials(player)


def closed(world, player: Player, slot: int) -> str | None:
    """Why somebody cannot go to a map yet, or None."""
    for ordeal in world.content.ordeals.values():
        if ordeal.throne == slot and (left := len(ordeal.bosses) - len(beaten(player, ordeal))) > 0:
            return f"The way is sealed. {left} of the {len(ordeal.bosses)} still {'stands' if left == 1 else 'stand'} between you and the end."
    return None


def board(world, player: Player) -> list[dict]:
    """How far somebody is, for the window about bosses."""
    rows = []
    for ordeal in world.content.ordeals.values():
        done, trial = beaten(player, ordeal), player.trials.get(ordeal.key)
        names = lambda key: world.content.monsters[key].name if key in world.content.monsters else key  # noqa: E731
        rows.append(
            {
                "key": ordeal.key, "name": ordeal.name, "text": ordeal.text, "level": ordeal.level, "final": names(ordeal.final),
                "bosses": [(names(key), key in done) for key in ordeal.bosses],
                "taints": [(taint.name, taint.text, n < len(done)) for n, taint in enumerate(ordeal.taints)],
                "loot": ordeal.loot, "wins": trial.wins if trial else 0,
                "until": round(trial.since + ordeal.days * DAY) if done and ordeal.days else 0,
            }
        )  # fmt: skip
    return rows
