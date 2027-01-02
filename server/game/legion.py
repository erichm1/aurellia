"""Necromancers: what dies near them leaves a corpse, and corpses can be woken, or blown up.

A corpse lies there for a short while. A spell makes it stand up again as a servant:
a skeleton, a skeletal mage that fights from afar, or the creature it was. Servants
follow whoever has woken them, go for whatever that player attacks or is attacked by,
and take a part of the blows meant for the player. What they do counts as done by their
owner. They block nobody's way, and fall apart after a while.
"""

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import combat, pvp, rules
from . import protocol as p
from .content import MonsterDef, SpellDef
from .creatures import Monster, Player, Servant
from .movement import direction_to, distance, find_path, try_step

if TYPE_CHECKING:
    from .world import World

CLASS = "necromancer"
LASTS = 25.0  # seconds that a corpse lies there
SHOWN_EVERY = 2.0  # so that whoever arrives sees them as well
MOST_CORPSES = 200
FIRST = 2  # servants at the first level
MORE_AT = (10, 20, 35, 55, 80)  # levels at which there is one more
OVER = 4  # as many more may come with an ultimate spell
STRIKES_EVERY = 2.0  # seconds
THINKS_EVERY = 0.2
CLOSE = 2  # they stay this close when there is nothing to do
GUARDS = 4  # and take blows from this far away
LOST = 13  # from here on they do not walk any more, but appear beside their owner
SIGHT = 9  # tiles around the owner in which they fight
SHARE = 0.3  # of every blow against the owner


@dataclass(frozen=True, slots=True)
class Form:
    name: str
    look: dict
    health: float  # part of that of its owner
    reach: int
    element: str


#: What a corpse can become, by `raises` of the spell.
FORMS = {
    "BONES": Form("Skeleton", {"sprite": "skeleton", "tint": "#a9d69a", "strength": 35, "scale": 90}, 0.5, 1, "PHYSICAL"),
    "MAGE": Form("Skeletal Mage", {"sprite": "cultist", "tint": "#8f7ad0", "strength": 45, "scale": 95}, 0.35, 5, "ARCANE"),
    "REVIVED": Form("Risen", {"tint": "#6fcf8a", "strength": 50}, 0.8, 1, "PHYSICAL"),
}


@dataclass(slots=True, eq=False)
class Corpse:
    kind: MonsterDef
    x: int
    y: int
    until: float


def limit(player: Player) -> int:
    """How many servants somebody can have. 0 for all other classes."""
    if not player.vocation.is_a((CLASS,)):
        return 0
    return max(0, FIRST + sum(player.level >= level for level in MORE_AT) + int(player.powers.get("SERVANTS", 0)))


class Legion:
    def __init__(self, world: "World"):
        self.world = world
        self.corpses: dict[tuple[int, int], Corpse] = {}
        self.servants: dict[int, Servant] = {}
        self._next = 0.0

    def of(self, player: Player) -> list[Servant]:
        return [servant for servant in self.servants.values() if servant.owner is player]

    def wants(self, player: Player) -> bool:
        return len(self.of(player)) < limit(player)

    # --------------------------------------------------------------- corpses

    def fell(self, monster: Monster) -> None:
        """Call when a monster has died. Only corpses that somebody could use are kept."""
        if any(player.vocation.is_a((CLASS,)) for player in self.world.players_near(monster.x, monster.y)):
            self.leave(monster.kind, monster.x, monster.y)

    def leave(self, kind: MonsterDef, x: int, y: int) -> None:
        if len(self.corpses) < MOST_CORPSES or (x, y) in self.corpses:
            self.corpses[x, y] = Corpse(kind, x, y, self.world.now + LASTS)
            self._show(self.corpses[x, y])

    def _show(self, corpse: Corpse) -> None:
        lasts = min(corpse.until - self.world.now, SHOWN_EVERY * 1.5)
        self.world.show(corpse.x, corpse.y, p.E_CORPSE, corpse.x, corpse.y, max(0, round(lasts * 1000)))

    def _use_up(self, corpse: Corpse) -> None:
        if self.corpses.pop((corpse.x, corpse.y), None):
            self.world.show(corpse.x, corpse.y, p.E_CORPSE, corpse.x, corpse.y, 0)

    def _near(self, player: Player, reach: int) -> list[Corpse]:
        """The closest first."""
        found = [
            corpse for corpse in self.corpses.values()
            if distance(player.x, player.y, corpse.x, corpse.y) <= reach and self.world.tiles.in_sight(player.x, player.y, corpse.x, corpse.y)
        ]  # fmt: skip
        return sorted(found, key=lambda c: (distance(player.x, player.y, c.x, c.y), c.x, c.y))

    def _hit(self, player: Player, corpse: Corpse, size: int) -> list[Player | Monster]:
        """Whom it hurts when it bursts."""
        tiles = combat.visible_tiles(self.world, corpse.x, corpse.y, combat.circle(corpse.x, corpse.y, size))
        return combat.caught(self.world, player, tiles)

    def choose(self, player: Player, spell: SpellDef) -> tuple[list[Corpse], str | None]:
        """The corpses a spell uses, or why it cannot be cast."""
        found = self._near(player, spell.range)
        if not found:
            return [], "There is no corpse near."
        if spell.effect == "BURST":
            count = {id(corpse): len(self._hit(player, corpse, spell.size)) for corpse in found}
            best = max(found, key=lambda corpse: count[id(corpse)])
            return ([best], None) if count[id(best)] else ([], "There is no enemy near a corpse.")
        if spell.raises == "REVIVED":
            found = sorted((corpse for corpse in found if not corpse.kind.boss), key=lambda corpse: -corpse.kind.level)
            if not found:
                return [], "What lies here does not obey anybody."
        return found[: max(1, spell.size)], None

    def burst(self, player: Player, spell: SpellDef, corpse: Corpse, power: float) -> None:
        world = self.world
        self._use_up(corpse)
        tiles = combat.visible_tiles(world, corpse.x, corpse.y, combat.circle(corpse.x, corpse.y, spell.size))
        world.show(corpse.x, corpse.y, p.E_AREA, spell.element, tiles)
        for target in self._hit(player, corpse, spell.size):
            if target.is_player or target.id in world.monsters:
                combat.hurt(world, target, power, spell.element, player)

    # -------------------------------------------------------------- servants

    def wake(self, player: Player, spell: SpellDef, corpses: list[Corpse], over: int = 0) -> None:
        """They stand up. If there are too many, those that would fall apart next make room."""
        most = limit(player) + over
        for corpse in corpses[:most]:
            self._use_up(corpse)
            mine = sorted(self.of(player), key=lambda servant: servant.until)
            for servant in mine[: max(0, len(mine) + 1 - most)]:
                self.crumble(servant)
            self._rise(player, corpse, spell.raises, spell.power, spell.duration)

    def wake_all(self, player: Player, spell: SpellDef, reach: int) -> None:
        """What an ultimate spell does afterwards: every corpse around rises, as strong as their own spell for that makes it."""
        known = [s for s in self.world.content.spells.values() if s.effect == "RAISE" and s.raises == spell.raises and s.level <= player.level and combat.knows(player, s)]
        if known:
            self.wake(player, max(known, key=lambda s: s.level), self._near(player, reach), OVER)

    def _rise(self, player: Player, corpse: Corpse, raises: str, power: float, lasts: float) -> None:
        world, form = self.world, FORMS[raises]
        name, look, health = form.name, form.look, form.health
        stronger = max(0.1, 1 + player.powers.get("LEGION", 0) / 100)
        if raises == "REVIVED":
            name = f"{form.name} {corpse.kind.name}"
            look = {key: value for key, value in corpse.kind.look.items() if key != "aura"} | form.look
            look["scale"] = min(120, look.get("scale", 100))
        x, y = self._free(corpse.x, corpse.y) or (corpse.x, corpse.y)
        servant = Servant(world.next_id(), name, look, player, x, y, form.reach, form.element, power * stronger)
        servant.hp = servant.max_hp = max(1, round(player.max_hp * health * stronger))
        servant.until = world.now + lasts
        servant.next_attack_at = servant.next_think_at = world.now + 0.5
        world.add(servant)
        world.show(x, y, p.E_AREA, "ARCANE", [(x, y)])

    def crumble(self, servant: Servant) -> None:
        self.world.show(servant.x, servant.y, p.E_DEATH, servant.x, servant.y)
        self.world.remove(servant)

    def dismiss(self, player: Player) -> None:
        for servant in self.of(player):
            self.world.remove(servant)

    def shield(self, player: Player, damage: int, element: str) -> int:
        """The healthiest servant near takes a part of a blow. Returns how much."""
        near = [s for s in self.of(player) if distance(s.x, s.y, player.x, player.y) <= GUARDS]
        taken = int(damage * SHARE)
        if not near or taken < 1:
            return 0
        servant = max(near, key=lambda s: s.hp)
        taken = min(taken, servant.hp)
        servant.hp -= taken
        self.world.show(servant.x, servant.y, p.E_HIT, servant.x, servant.y, taken, element, False)
        if servant.hp > 0:
            self.world.health_changed(servant)
        else:
            self.crumble(servant)
        return taken

    # ---------------------------------------------------------------- course

    def tick(self) -> None:
        now = self.world.now
        if now >= self._next:
            self._next = now + SHOWN_EVERY
            for corpse in list(self.corpses.values()):
                if now >= corpse.until:
                    self._use_up(corpse)
                else:
                    self._show(corpse)
        for servant in list(self.servants.values()):
            if now >= servant.next_think_at and servant.id in self.servants:
                servant.next_think_at = now + THINKS_EVERY
                self._think(servant)

    def reload(self) -> None:
        """The content or the map was edited."""
        self.corpses.clear()
        for servant in list(self.servants.values()):
            if not self.world.tiles.walkable(servant.x, servant.y):
                self.world.remove(servant)

    def _think(self, servant: Servant) -> None:
        world, owner = self.world, servant.owner
        if world.now >= servant.until or world.players.get(owner.id) is not owner:
            self.crumble(servant)
            return
        if distance(servant.x, servant.y, owner.x, owner.y) > LOST:
            self._follow_at_once(servant)
            return
        foe = self._foe(servant)
        if foe is None:
            aside = (servant.x, servant.y) in world.monster_at
            if aside or distance(servant.x, servant.y, owner.x, owner.y) > CLOSE:
                self._walk(servant, (owner.x, owner.y), CLOSE)
        elif distance(servant.x, servant.y, foe.x, foe.y) > servant.reach or not world.tiles.in_sight(servant.x, servant.y, foe.x, foe.y):
            self._walk(servant, (foe.x, foe.y), 1)
        elif world.now >= servant.next_attack_at:
            servant.next_attack_at = world.now + STRIKES_EVERY
            self._strike(servant, foe)

    def _foe(self, servant: Servant) -> Player | Monster | None:
        """What their owner attacks, or else whatever attacks their owner."""
        world, owner = self.world, servant.owner
        if world.is_safe(owner.x, owner.y):
            return None
        fits = lambda m: not m.returning and distance(owner.x, owner.y, m.x, m.y) <= SIGHT  # noqa: E731
        if isinstance(owner.target, Monster) and fits(owner.target):
            return owner.target
        if isinstance(owner.target, Player) and not pvp.forbids(world, owner, owner.target) and distance(owner.x, owner.y, owner.target.x, owner.target.y) <= SIGHT:
            return owner.target
        near = [c for c in owner.known if isinstance(c, Monster) and c.target is owner and fits(c)]
        return min(near, key=lambda m: (distance(servant.x, servant.y, m.x, m.y), m.id), default=None)

    def _strike(self, servant: Servant, foe: Player | Monster) -> None:
        world, owner = self.world, servant.owner
        world.turn(servant, direction_to(servant.x, servant.y, foe.x, foe.y))
        if servant.reach > 1:
            world.show(foe.x, foe.y, p.E_PROJECTILE, servant.x, servant.y, foe.x, foe.y, servant.element)
        power = rules.spell_power(servant.power, owner.level, owner.skill("MAGIC"), owner.attribute("INTELLIGENCE"), owner.scale("INTELLIGENCE"))
        combat.hurt(world, foe, power, servant.element, owner)

    # --------------------------------------------------------------- walking

    def _taken(self, x: int, y: int) -> bool:
        world = self.world
        return (x, y) in world.monster_at or (x, y) in world.npc_at or world.player_on(x, y) or any((s.x, s.y) == (x, y) for s in self.servants.values())

    def _free(self, x: int, y: int) -> tuple[int, int] | None:
        """The closest place where nobody stands."""
        spots = combat.visible_tiles(self.world, x, y, combat.circle(x, y, 2))
        spots.sort(key=lambda spot: (spot[0] - x) ** 2 + (spot[1] - y) ** 2)
        return next((spot for spot in spots if self.world.tiles.walkable(*spot) and not self._taken(*spot)), None)

    def _follow_at_once(self, servant: Servant) -> None:
        """Its owner has gone through a portal, or is simply too fast. Nobody sees it glide there."""
        owner = servant.owner
        spot = self._free(owner.x, owner.y) or (owner.x, owner.y)
        for other in list(servant.known):
            other.vanish(servant)
            servant.vanish(other)
        servant.path.clear()
        self.world._place(servant, *spot)

    def _walk(self, servant: Servant, goal: tuple[int, int], reach: int) -> None:
        world = self.world
        if world.now < servant.next_step_at:
            return
        here = servant.x, servant.y
        gap = lambda x, y: (x - goal[0]) ** 2 + (y - goal[1]) ** 2  # noqa: E731
        if not servant.path:
            way = direction_to(*here, *goal)
            for turn in (0, 1, -1, 2, -2) if way is not None else (0, 2, 4, 6, 1, 3, 5, 7):
                direction = ((way or 0) + turn) % 8
                spot = try_step(world.tiles, *here, direction)
                if spot and not self._taken(*spot) and (way is None or gap(*spot) < gap(*here) or here in world.monster_at):
                    self._enter(servant, spot, direction)
                    return
            if distance(*here, *goal) <= reach + 1 and world.tiles.in_sight(*here, *goal):
                return  # there is only a crowd in the way
            found = find_path(world.tiles, here, goal, reach, lambda x, y: 3.0 if self._taken(x, y) else 0, 200)
            if not found:
                servant.next_step_at = world.now + 1  # searching is the expensive part
                if goal == (servant.owner.x, servant.owner.y):
                    self._follow_at_once(servant)
                return
            servant.path = deque(found[:6])  # then it looks again
        direction = servant.path.popleft()
        spot = try_step(world.tiles, *here, direction)
        if spot and not self._taken(*spot):
            self._enter(servant, spot, direction)
        else:
            servant.path.clear()
            servant.next_step_at = world.now + 0.3

    def _enter(self, servant: Servant, spot: tuple[int, int], direction: int) -> None:
        self.world.move(servant, spot, direction, round(servant.owner.step_ms() * 0.85))
