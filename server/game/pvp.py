"""Players against players, as in Tibia.

Staff choose the kind of world. OFF: nobody can hurt another player. OPEN: everybody can, but whoever
attacks or kills without a reason gets a skull. HARDCORE: there are no skulls, and killing a player is
worth experience.

In both, beginners are protected, a group never hurts itself, and nobody is hurt by accident: in secure mode,
which everybody starts with, you only hit those who have attacked you. Whoever has attacked somebody
cannot walk into a safe zone for a while.
"""

import time

from . import protocol as p
from . import rules
from .creatures import Creature, Player

KINDS = ("OFF", "OPEN", "HARDCORE")
# Characters are made to fell monsters with many times the health of a player. This much of the damage lets a fight
# between equals last 5 to 30 seconds, as measured with real ones, and healing prolongs it.
PART = 0.1
OUTLAW_PART = 0.2  # for those with a black skull
MOST = 1 / 3  # of somebody's whole health with one blow
FIGHT = 60  # seconds after a blow in which those who were attacked may hit back, and whoever struck has to stay outside
HUNTED = 15 * 60  # and after a death that they did not ask for; also how long a white skull stays then
DAY = 86_400
# Deaths that nobody asked for, within so many days, until somebody gets the skull, and how many days it stays.
RED = ((1, 3), (7, 5), (30, 10)), 30
BLACK = ((1, 6), (7, 10), (30, 20)), 45
REMEMBERED = 30 + BLACK[1]  # days after which such a death cannot matter any more
OUTLAW_HP = 40  # what somebody with a black skull wakes up with
SKULLS = ("white", "red", "black")


def skull_for(kills: list[float], now: float) -> str:
    """The lasting skull for these moments by the clock on the wall, or ""."""
    found = ""
    for (limits, days), skull in ((RED, "red"), (BLACK, "black")):
        for at in kills:
            if now - at < days * DAY and any(sum(at - span * DAY < other <= at for other in kills) >= most for span, most in limits):
                found = skull
    return found


def provoked(world, me: Player, other: Player) -> bool:
    """Whether they have asked for it: they attacked you or your group a moment ago, or wear a skull."""
    return me.attackers.get(other.id, 0.0) > world.now or other.skull in SKULLS


def forbids(world, me: Player, other: Player) -> str | None:
    """Why somebody cannot hurt another player, or None."""
    if world.pvp == "OFF":
        return "Players cannot attack each other in this world."
    if other is me:
        return "You cannot attack yourself."
    if other.invisible or "god" in other.modes:
        return "Nothing can hurt them."
    if me.party and me.party is other.party:
        return f"{other.name} is in your group."
    if world.is_safe(me.x, me.y) or world.is_safe(other.x, other.y):
        return "Nobody can fight in a safe zone."
    if me.level < world.pvp_level:
        return f"You are protected until level {world.pvp_level}, and cannot attack players before that either."
    if other.level < world.pvp_level:
        return f"{other.name} is protected until level {world.pvp_level}."
    if provoked(world, me, other):
        return None
    if me.secure:
        return f"Secure mode is on. Switch it off to attack {other.name}."
    if me.skull == "black":
        return "With a black skull you can only fight those who attack you."
    return None


def attackers(world, me: Player) -> list[Player]:
    """Those in view who have attacked somebody a moment ago and may be hit back."""
    if not me.attackers:
        return []
    return [c for c in me.known if c.is_player and me.attackers.get(c.id, 0.0) > world.now and not forbids(world, me, c)]


def eased(victim: Player, damage: float) -> int:
    """How much a blow that would do this to a monster takes from a player."""
    return max(1, round(min(damage * (OUTLAW_PART if victim.skull == "black" else PART), victim.max_hp * MOST)))


def struck(world, me: Player, other: Player) -> None:
    """Somebody attacks another player, whether it hurts or not."""
    if not provoked(world, me, other):
        for friend in other.party.members if other.party else [other]:
            if me.id not in friend.attackers:
                friend.events.append((p.E_NOTE, f"{me.name} attacks {'you' if friend is other else other.name}. You may hit back."))
            friend.attackers[me.id] = world.now + FIGHT
            friend.pvp_changed = True
        if world.pvp == "OPEN":
            me.white_until = max(me.white_until, world.now + FIGHT)
            settle(world, me)
    shut_out(world, me, FIGHT)


def wounded(world, victim: Player, by: int, damage: int) -> None:
    """Remembers who has hurt them, as long as it is one and the same fight."""
    before, at = victim.hurts.get(by, (0, 0.0))
    victim.hurts[by] = (damage + (before if world.now - at <= FIGHT else 0), world.now)


def shut_out(world, me: Player, seconds: float) -> None:
    before = me.locked_until
    me.locked_until = max(before, world.now + seconds)
    me.pvp_changed |= before <= world.now or me.locked_until - before > 5  # the client counts down by itself


def locked(world, me: Player, x: int, y: int) -> str | None:
    """Why somebody cannot go to a tile, because they have just attacked a player."""
    if world.now >= me.locked_until or not world.is_safe(x, y) or world.is_safe(me.x, me.y) or world.noclip(me):
        return None
    left = round(me.locked_until - world.now)
    return f"You have attacked a player and cannot enter a safe zone for {left // 60}:{left % 60:02}."


def fell(world, victim: Player, killer: Creature, level: int, xp: int, lost: int, place: str) -> None:
    """Somebody has died. Whatever other players have done for that counts now. `level` and `xp` are from before."""
    hurts, victim.hurts = victim.hurts, {}
    victim.locked_until, victim.pvp_changed = 0.0, True
    victim.attackers.clear()
    recent = {id: damage for id, (damage, at) in hurts.items() if world.now - at <= FIGHT}
    total = sum(recent.values())
    shares = {world.players[id]: damage / total for id, damage in recent.items() if id in world.players}
    if not shares:
        return
    most = max(shares, key=shares.get)
    credit = killer if killer in shares else most
    for player, share in shares.items():
        asked_for = provoked(world, player, victim)
        gained = 0
        if world.pvp == "HARDCORE":
            # Never more than what is lost: two friends cannot make experience out of nothing.
            gained = int(min(lost, rules.xp_for_kill(player.level, level, xp)) * share)
        if player is credit:
            player.frags += 1
        if player in (credit, most):
            unjust = world.pvp == "OPEN" and not asked_for
            if unjust:
                player.unjust.append(time.time())
                player.white_until = world.now + HUNTED
            if not asked_for:
                shut_out(world, player, HUNTED)
            if not player.cpu:
                world.journal.slain(player, victim.name, level, place, unjust, gained, time.time())
            if unjust:
                player.events.append((p.E_NOTE, f"Warning! The death of {victim.name} was not justified."))
        player.pvp_changed = True
        settle(world, player)
        if gained:
            from .combat import gain_xp  # which needs this module

            player.events.append((p.E_NOTE, f"You gained {gained:,} experience for killing {victim.name}."))
            gain_xp(world, player, gained)
        elif world.pvp == "HARDCORE":
            player.events.append((p.E_NOTE, f"{victim.name} was too weak to be worth experience."))
    names = sorted(shares, key=lambda player: (player is not credit, -shares[player]))
    others = f" and {len(names) - 3} more" if len(names) > 3 else ""
    world.notices.append(f"{victim.name} (level {level}) was killed by {', '.join(player.name for player in names[:3])}{others}.")


def settle(world, player: Player) -> None:
    """Which skull somebody wears now."""
    skull = ""
    if world.pvp == "OPEN":
        player.unjust = [at for at in player.unjust if time.time() - at < REMEMBERED * DAY]
        skull = skull_for(player.unjust, time.time()) or ("white" if player.white_until > world.now else "")
    if skull != player.skull:
        player.skull = skull
        player.pvp_changed = True
        world.redraw(player)


def tick(world, player: Player) -> None:
    """Called once a second."""
    if player.attackers and min(player.attackers.values()) <= world.now:
        player.attackers = {id: until for id, until in player.attackers.items() if until > world.now}
        player.pvp_changed = True
    if player.skull or player.unjust or player.white_until:
        if player.white_until <= world.now:
            player.white_until = 0.0
        settle(world, player)


def describe(world, player: Player) -> tuple:
    """For their client: the kind of world, until which level one is protected, their skull, how many ms they stay out of
    safe zones, how many players they have killed, and whom they may hit back."""
    return (
        world.pvp, world.pvp_level, player.skull, max(0, round((player.locked_until - world.now) * 1000)), player.frags,
        [id for id, until in player.attackers.items() if until > world.now], player.secure,
    )  # fmt: skip
