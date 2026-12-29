"""Learning and unlearning in the passive tree, and gems in its sockets. tree.py has the rules."""

from . import items
from . import protocol as p
from . import tree as web
from .content import TreeDef
from .creatures import Player
from .words import coins


def act(world, player: Player, action: str, value, key: str) -> str | None:
    tree = world.content.tree
    if not tree.nodes:
        return "There is no passive tree."
    if player.trade:
        return "Finish your trade first."
    if action == "learn":
        return _learn(world, player, tree, value)
    if world.now < player.combat_until:
        return "Not while you are fighting."
    if action == "gem":
        return _augment(world, player, tree, value, key)
    if action == "forget":
        return _forget(world, player, tree, value)
    return _reset(world, player, tree)


def _changed(world, player: Player) -> None:
    player.recompute()
    player.passives_changed = True
    world.health_changed(player)
    world.journal.passives(player)


def _learn(world, player: Player, tree: TreeDef, wanted: list[tuple[int, int | None]]) -> str | None:
    """All of it or nothing, in an order in which each one is next to those before."""
    if len(wanted) == 1 and wanted[0][0] in player.passives:
        return _choose(world, player, tree, *wanted[0])
    if len(wanted) > web.left(tree, player):
        return "You do not have enough points."
    taken = dict(player.passives)
    first = web.start(tree, player)
    for id, choice in wanted:
        node = tree.nodes.get(id)
        if node is None or node.kind == "START" or id in taken:
            return "That cannot be learned."
        if not any(near == first or near in taken for near in tree.links.get(id, ())):
            return "Learn something next to it first."
        if node.kind == "ATTRIBUTE" and choice is None:
            return "Choose an attribute."
        taken[id] = choice if node.kind == "ATTRIBUTE" else None
    player.passives = taken
    _changed(world, player)
    return None


def _choose(world, player: Player, tree: TreeDef, id: int, choice: int | None) -> str | None:
    """Another attribute for a node they have. Costs as much as unlearning it."""
    if tree.nodes[id].kind != "ATTRIBUTE" or choice is None or choice == player.passives[id]:
        return "You have learned that already."
    if world.now < player.combat_until:
        return "Not while you are fighting."
    if problem := _pay(world, player, web.price(tree, player, 1)):
        return problem
    player.passives = player.passives | {id: choice}
    _changed(world, player)
    return None


def _forget(world, player: Player, tree: TreeDef, id: int) -> str | None:
    if id not in player.passives:
        return "You have not learned that."
    if id in player.augments:
        return "Take the gem out first."
    rest = {key: choice for key, choice in player.passives.items() if key != id}
    if len(web.reached(tree, web.start(tree, player), rest)) < len(rest):
        return "Something else depends on it."
    if problem := _pay(world, player, web.price(tree, player, 1)):
        return problem
    player.passives = rest
    _changed(world, player)
    return None


def _reset(world, player: Player, tree: TreeDef) -> str | None:
    if not player.passives:
        return "You have not learned anything yet."
    kinds = world.content.items
    gems = [(kinds[key], 1) for key in player.augments.values() if key in kinds]
    if not items.fits(player, gems):
        return "Make some room in your backpack for the gems first."
    if problem := _pay(world, player, web.price(tree, player, len(player.passives))):
        return problem
    for id in list(player.augments):
        _return_gem(world, player, id)
    player.passives = {}
    _changed(world, player)
    return None


def _pay(world, player: Player, gold: int) -> str | None:
    if player.gold < gold:
        return f"That costs {coins(gold)}. You carry {coins(player.gold)}."
    items.change_gold(world, player, -gold, "FORGET", world.journal.operation())
    return None


def _augment(world, player: Player, tree: TreeDef, id: int, key: str) -> str | None:
    """Puts a gem into a socket of the tree, or takes it out again. It is never lost."""
    if id not in player.passives or tree.nodes[id].kind != "SOCKET":
        return "Learn the socket first."
    if not key:
        if id not in player.augments:
            return "There is nothing in it."
        if (kind := world.content.items.get(player.augments[id])) and not items.fits(player, [(kind, 1)]):
            return "Make some room in your backpack first."
        _return_gem(world, player, id)
    else:
        gem = world.content.workshop.gems.kinds.get(key)
        if id in player.augments:
            return "Take the other gem out first."
        if gem is None or not items.spare(player, gem):
            return "You do not have that gem."
        items.spend(world, player, gem, 1, world.journal.operation(), "GEM", into=f"passive {id}")
        player.augments = player.augments | {id: key}
    _changed(world, player)
    return None


def _return_gem(world, player: Player, id: int) -> None:
    """Check that there is room before."""
    key = player.augments[id]
    player.augments = {other: gem for other, gem in player.augments.items() if other != id}
    if kind := world.content.items.get(key):
        items.reward(world, player, 0, ((kind, 1),), "GEM", out_of=f"passive {id}")


# ------------------------------------------------------ when it is edited


def tidy(world, player: Player) -> None:
    """Frees the points of nodes that are gone or hang in the air, after the tree or the class has changed."""
    tree = world.content.tree
    if not tree.nodes or not (player.passives or player.augments):
        return
    keep = web.reached(tree, web.start(tree, player), {id for id in player.passives if id in tree.nodes and tree.nodes[id].kind != "START"})
    if len(keep) > web.points(tree, player):
        keep = set()
    lost = len(player.passives) - len(keep)
    loose = [id for id in player.augments if id not in keep or tree.nodes[id].kind != "SOCKET"]
    if not lost and not loose:
        return
    player.passives = {id: choice for id, choice in player.passives.items() if id in keep}
    for id in loose:
        kind = world.content.items.get(player.augments[id])
        if kind is None or items.fits(player, [(kind, 1)]):  # or it waits until there is room
            _return_gem(world, player, id)
    if lost:
        player.events.append((p.E_NOTE, f"The passive tree has changed. {lost} of your points are free again."))
    _changed(world, player)
