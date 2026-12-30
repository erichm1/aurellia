"""The passive tree: a huge web of small bonuses, notables, keystones and augment sockets.

Everybody starts at the place of their class and spreads out from there: a node
can only be learned next to one they already have. Points come with levels and
ascensions and are never stored, only counted, so nobody can have too many.

    START      where a class begins; free
    ATTRIBUTE  a step on the way; adds points to an attribute of your choice
    SMALL      a small bonus
    NOTABLE    a big one, in the middle of a cluster
    KEYSTONE   changes how you fight, and has a price
    SOCKET     takes a gem, whose effect on armor counts several times
"""

from collections import deque

from . import rules
from .content import TreeDef

KINDS = ("START", "ATTRIBUTE", "SMALL", "NOTABLE", "KEYSTONE", "SOCKET")
# What nodes can do, and the most of it that the whole tree gives one player.
EFFECTS = {
    "POWER": 200, "HEALTH": 150, "MANA": 200, "ARMOR": 150, "GUARD": 35, "HEALING": 150, "REGEN": 300, "CRIT": 40, "DODGE": 25, "DEADLY": 30,
    "SWIFT": 60, "SPEED": 30, "CLARITY": 40, "COOLDOWN": 30, "LIFE_LEECH": 15, "MANA_LEECH": 15, "DAMAGE": 100, "RESIST": 60, "SKILL": 60,
    "ATTRIBUTE": 1000,
    "LEGION": 200,  # stronger servants, for necromancers
    # Only on notables and keystones:
    "RAGE": 100,  # more damage, the more health you have lost
    "EXECUTE": 100,  # more damage to what is almost dead
    "OPENING": 100,  # more damage to what is unhurt
    "SHIELD": 60,  # this much of the damage takes mana instead of health
    "BLOOD": 100,  # spells take this much of their cost from health
    "SERVANTS": 5,  # so many more servants
}  # fmt: skip


# ----------------------------------------------------------------- the web


def start(tree: TreeDef, player) -> int | None:
    return next((id for key, id in tree.starts.items() if key in player.vocation.line or key == player.vocation.key), None)


def reached(tree: TreeDef, first: int | None, taken) -> set[int]:
    """Those of `taken` that hang together with the start."""
    if first is None:
        return set()
    found, queue = {first}, deque([first])
    while queue:
        for near in tree.links.get(queue.popleft(), ()):
            if near in taken and near not in found:
                found.add(near)
                queue.append(near)
    return found - {first}


def points(tree: TreeDef, player) -> int:
    """All they ever got, spent or not. Without a limit on those from levels, they go on until the whole tree is learned."""
    if not tree.most:
        whole = len(tree.nodes) - len(tree.starts)
        return min(whole, (player.peak_level - 1) * tree.per_level + player.ascension * tree.per_ascension)
    return min(tree.most, (player.peak_level - 1) * tree.per_level) + player.ascension * tree.per_ascension


def left(tree: TreeDef, player) -> int:
    return points(tree, player) - len(player.passives)


def add_up(tree: TreeDef, player, gems: dict) -> dict[tuple[str, str], float]:
    """What everything learned does together, by effect and target."""
    found: dict[tuple[str, str], float] = {}

    def add(effect, target, value):
        found[effect, target] = found.get((effect, target), 0) + value

    for id, choice in player.passives.items():
        if (node := tree.nodes.get(id)) is None:
            continue
        if node.kind == "ATTRIBUTE" and choice is not None:
            add("ATTRIBUTE", rules.ATTRIBUTES[choice], tree.attribute)
        for effect in node.effects:
            add(*effect)
        if node.kind == "SOCKET" and (gem := gems.get(player.augments.get(id))):
            effect, target, value = gem.gem.armor
            add(effect, target, value * tree.socket)
    return {key: min(value, EFFECTS.get(key[0], 10**6)) for key, value in found.items() if value}


def price(tree: TreeDef, player, amount: int) -> int:
    return 0 if player.level < tree.free_until else amount * tree.refund * player.level


def describe(player) -> dict:
    """How many points there are is on the character sheet, because levels change it."""
    return {"nodes": list(player.passives.items()), "gems": list(player.augments.items())}
