"""Training dummies: something to hit for as long as you like.

A dummy heals itself faster than anybody can hurt it, so it is never destroyed and
never pays anything. Whoever hits it learns from it as from any other creature, and
wands and rods teach magic here too. It strikes back at everybody who trains on it,
however far away they stand, which teaches shielding. Its blows are held back: they
hurt a little and never bring anybody into danger. Nothing here counts as a fight.
"""

from typing import TYPE_CHECKING

from . import hunt, rules
from . import protocol as p
from .movement import direction_to, distance

if TYPE_CHECKING:
    from .creatures import Monster, Player

PATIENCE = 5.0  # seconds without a hit until it leaves somebody alone
HEALS_EVERY = 1.0
BLOW = 0.01  # of the health of whoever it strikes
SPARES = 0.9  # it stops hurting somebody who has no more than this part of their health
WAND = rules.SKILL_BASE["MAGIC"] / rules.SKILL_BASE["SWORD"]  # a hit with a wand teaches magic as fast as a swing teaches swords


def struck(world, dummy: "Monster", player: "Player", damage: int, element: str, critical: bool) -> None:
    """It takes whatever comes."""
    dummy.hp = max(1, dummy.hp - damage)
    world.show(dummy.x, dummy.y, p.E_HIT, dummy.x, dummy.y, damage, element, critical)
    world.health_changed(dummy)
    hunt.note(world, player, "damage", damage, "elements", element)
    if dummy.kind.exercise:  # that one never strikes back
        dummy.next_think_at = min(dummy.next_think_at, world.now + HEALS_EVERY)
        return
    if player.id not in dummy.partners:
        dummy.partners[player.id] = [world.now, world.now + rules.ATTACK_INTERVAL / 2]
    dummy.partners[player.id][0] = world.now
    dummy.next_think_at = min(dummy.next_think_at, world.now + HEALS_EVERY)


def think(world, dummy: "Monster") -> None:
    now = world.now
    dummy.next_think_at = now + (0.1 if dummy.partners else HEALS_EVERY)
    if dummy.hp < dummy.max_hp and now >= dummy.heals_at:
        dummy.heals_at = now + HEALS_EVERY
        world.show(dummy.x, dummy.y, p.E_HEAL, dummy.x, dummy.y, dummy.max_hp - dummy.hp)
        dummy.hp = dummy.max_hp
        world.health_changed(dummy)
    for player_id, (hit_at, due) in list(dummy.partners.items()):
        player = world.players.get(player_id)
        if player not in dummy.known or now - hit_at > PATIENCE:
            del dummy.partners[player_id]
        elif now >= due:
            dummy.partners[player_id][1] = now + rules.ATTACK_INTERVAL
            _strike(world, dummy, player)


def _strike(world, dummy: "Monster", player: "Player") -> None:
    from .combat import train  # which needs this module

    if world.is_safe(player.x, player.y) or not world.tiles.in_sight(dummy.x, dummy.y, player.x, player.y):
        return
    world.turn(dummy, direction_to(dummy.x, dummy.y, player.x, player.y))
    if distance(dummy.x, dummy.y, player.x, player.y) > 1:
        world.show(player.x, player.y, p.E_PROJECTILE, dummy.x, dummy.y, player.x, player.y, "PHYSICAL")
    train(world, player, "SHIELDING", 1)
    damage = min(round(player.max_hp * BLOW), player.hp - round(player.max_hp * SPARES))
    if damage < 1 or "god" in player.modes:
        world.show(player.x, player.y, p.E_TEXT, player.x, player.y, "Blocked")
        return
    player.hp -= damage
    hunt.note(world, player, "taken", damage)
    world.show(player.x, player.y, p.E_HIT, player.x, player.y, damage, "PHYSICAL", False)
    world.health_changed(player)
