"""Exercise weapons: they teach one skill, far faster than a fight does, until their charges are used up.

They come from the store, and work only on an exercise dummy. Whoever uses one near such a
dummy goes on by themselves, one charge after another, until they stop, walk away, attack
something or have no charges left. The charges of one are simply how many there are in its
stack. An exercise dummy never strikes back, and nothing else can be learned from it.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import protocol as p
from . import rules, training
from .gear import BAG, unusable
from .movement import direction_to, distance

if TYPE_CHECKING:
    from .content import ItemDef
    from .creatures import Monster, Player

INTERVAL = 2.0  # seconds for one charge
TRIES = 7  # what a charge is worth in hits, or blocks, on an ordinary dummy
LEAST = 100  # so many charges, times the level of the skill, are always worth a whole level of it: each level takes longer than all before it
FAR = {"DISTANCE": 7, "MAGIC": 7}  # how far away it still works; everything else has to touch the dummy
ELEMENT = {"DISTANCE": "PHYSICAL", "MAGIC": "ARCANE"}


@dataclass(slots=True)
class Exercise:
    kind: "ItemDef"
    dummy: "Monster"
    next_at: float


def _reaches(world, player: "Player", kind: "ItemDef", dummy: "Monster") -> bool:
    if dummy not in player.known or distance(player.x, player.y, dummy.x, dummy.y) > FAR.get(kind.exercise, 1):
        return False
    return world.tiles.in_sight(player.x, player.y, dummy.x, dummy.y)


def _dummies(player: "Player") -> list["Monster"]:
    from .creatures import Monster

    found = [c for c in player.known if isinstance(c, Monster) and c.kind.exercise]
    return sorted(found, key=lambda c: (distance(player.x, player.y, c.x, c.y), -c.id))


def _stack(player: "Player", kind: "ItemDef"):
    """The one that is nearly used up goes first."""
    return min((item for item in player.places[BAG].values() if item.kind is kind), key=lambda item: item.quantity, default=None)


def worth(world, player: "Player", skill: str) -> float:
    """Of one charge, in tries and before rates. High levels take millions of them, so there it is a share of the level instead."""
    known = player.skills[skill]
    needed = rules.progress_needed(skill, known.level, player.vocation.skill_factors.get(skill, 2.0)) / rules.PROGRESS_UNIT
    rate = max(0.01, world.rate("MAGIC" if skill == "MAGIC" else "SKILL", player.level))  # boosts of their own still count
    return max(TRIES * (training.WAND if skill == "MAGIC" else 1), needed / (LEAST * known.level) / rate)


def begin(world, player: "Player", kind: "ItemDef", dummy: "Monster | None" = None) -> str | None:
    """Starts to train with it, or stops if they are already doing so."""
    if dummy is None and player.exercise and player.exercise.kind is kind:
        stop(player, "You stop to exercise.")
        return None
    if problem := unusable(player.level, player.vocation, kind):
        return problem
    if player.trade:
        return "Finish your trade first."
    near = [dummy] if dummy else _dummies(player)
    if not near:
        return "That needs an exercise dummy. They stand in the court behind the training yard."
    reached = next((it for it in near if _reaches(world, player, kind, it)), None)
    if reached is None:
        return f"Come closer to the {near[0].name}." if kind.exercise in FAR else f"Stand next to the {near[0].name}."
    player.target = None
    player.exercise = Exercise(kind, reached, world.now + INTERVAL)  # so that starting over again is never faster
    player.sheet_changed = True
    world.turn(player, direction_to(player.x, player.y, reached.x, reached.y))
    return None


def choose(world, player: "Player", dummy: "Monster") -> None:
    """They click on an exercise dummy: whatever they carry for it is used, first what fits their weapon."""
    if player.exercise and player.exercise.dummy is dummy:
        return
    mine = {item.kind.key: item.kind for item in player.places[BAG].values() if item.kind.exercise}
    kinds = [kind for kind in mine.values() if not unusable(player.level, player.vocation, kind)]
    kinds.sort(key=lambda kind: (kind.exercise != player.weapon.weapon_skill, kind.exercise == "SHIELDING", kind.stack))
    if not kinds:
        player.events.append((p.E_HINT, "This one is for exercise weapons. The store has them."))
    elif problem := begin(world, player, kinds[0], dummy):
        player.events.append((p.E_HINT, problem))


def stop(player: "Player", why: str = "") -> None:
    if player.exercise is None:
        return
    player.exercise = None
    player.sheet_changed = True
    if why:
        player.events.append((p.E_HINT, why))


def tick(world, player: "Player") -> None:
    from .combat import train  # which needs this module

    mine = player.exercise
    if mine is None or world.now < mine.next_at:
        return
    if player.target or player.trade:
        return stop(player)
    if not _reaches(world, player, mine.kind, mine.dummy):
        return stop(player, "You have left the exercise dummy.")
    item = _stack(player, mine.kind)
    if item is None:
        return stop(player, f"You have no {mine.kind.name} left.")
    from . import items

    last = item.quantity == 1
    world.journal.consumed(player, item, 1)
    items.reduce(world, player, item, 1)
    mine.next_at = world.now + INTERVAL
    skill, dummy = mine.kind.exercise, mine.dummy
    world.turn(player, direction_to(player.x, player.y, dummy.x, dummy.y))
    if skill in FAR:
        world.show(dummy.x, dummy.y, p.E_PROJECTILE, player.x, player.y, dummy.x, dummy.y, ELEMENT[skill], "ARROW" if skill == "DISTANCE" else "")
    world.show(dummy.x, dummy.y, p.E_SPARK, dummy.x, dummy.y)
    train(world, player, skill, worth(world, player, skill))
    if last and _stack(player, mine.kind) is None:
        player.events.append((p.E_NOTE, f"The last charge of your {mine.kind.name} is used up."))
        stop(player)
