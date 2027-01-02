"""Looking at somebody or something: "You see …", as in the client with both mouse buttons at once."""

from . import protocol as p
from .creatures import VIEW_X, VIEW_Y, Echo, Monster, Player, Servant
from .guild import RANKS
from .words import listing, needs


def creature(world, me: Player, creature_id: int) -> str | None:
    """They look at whoever that is."""
    other = me if creature_id == me.id else next((c for c in me.known if c.id == creature_id), None)
    if other is None or other is not me and other.is_player and other.invisible:
        return "There is nobody any more."
    me.events.append((p.E_SEEN, f"You see {_who(world, me, other)}"))
    return None


def pile(world, me: Player, x: int, y: int) -> str | None:
    """They look at what lies on a tile, also from further away."""
    near = abs(x - me.x) <= VIEW_X and abs(y - me.y) <= VIEW_Y
    stacks = [stack for stack in world.ground.piles.get((x, y), ()) if stack.visible_to(me)] if near else []
    if not stacks:
        return "Nothing lies there any more."
    names = [listing(stack.quantity, stack.item and stack.item.kind if stack.quantity > 1 else stack.item) for stack in stacks[:3]]
    more = len(stacks) - len(names)
    me.events.append((p.E_SEEN, f"You see {', '.join(names)}{f' and {more} more' if more else ''}."))
    return None


def _who(world, me: Player, other) -> str:
    if isinstance(other, Player):
        return _player(world, me, other)
    if isinstance(other, Monster):
        return _monster(other)
    if isinstance(other, Echo):
        return f"{needs(other.name)} (level {other.level}). Step on it to call up more of its kind."
    if isinstance(other, Servant):
        whose = "you have" if other.owner is me else f"{other.owner.name} has"
        return f"{needs(other.name)}, which {whose} woken from the dead."
    return f"{other.name}, who lives here. Talk to them with Ctrl and a left click, or with E."


def _player(world, me: Player, other: Player) -> str:
    myself = other is me
    they = "You" if myself else "They"
    said = [f"{'yourself' if myself else other.name} (level {other.level}). {they} are {needs(other.vocation.name)}."]
    if other.title:
        said.append(f"{they} belong to the staff ({other.title}).")
    if other.ascension:
        said.append(f"{they} have ascended {'once' if other.ascension == 1 else f'{other.ascension} times'}.")
    if guild := world.guilds.of.get(other.id):
        count, online = len(guild.members), len(world.guilds.online(guild))
        rank = RANKS[guild.members[other.id].rank]
        said.append(f"{they} are {'' if rank == 'leader' else needs(rank).split()[0] + ' '}{rank} of {guild.name}, which has {count} member{'s' * (count > 1)}, {online} of them online.")
    if other.skull:
        said.append(f"{they} wear a {other.skull} skull.")
    if other.frags:
        said.append(f"{they} have killed {other.frags} player{'s' * (other.frags > 1)}.")
    if other.party and not myself and other.party is me.party:
        said.append("They are in your group.")
    return " ".join(said)


def _monster(monster: Monster) -> str:
    if monster.kind.dummy:
        use = "Use an exercise weapon on it." if monster.kind.exercise else "Attack it to train your skills."
        return f"{needs(monster.name)}. {use} It cannot be destroyed."
    health = monster.health_permille()
    state = "unharmed" if health >= 1000 else f"at {max(1, health // 10)}% of its health"
    name = f"{monster.name}, a boss" if monster.boss else needs(monster.name)
    return f"{name} (level {monster.level}). It is {state}."
