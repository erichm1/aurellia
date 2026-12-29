"""Echo raids: now and then a creature leaves an echo of itself where it died.

Nothing happens as long as nobody steps on it, and after a while it is gone.
Whoever does step on it calls up more of its kind, wave after wave. Sometimes a
warden leads them, which makes all of them near it stronger while it lives.
What comes, and how often, is in echoes.json.
"""

import time
from collections import deque
from dataclasses import dataclass, field

from . import bestiary, combat
from . import protocol as p
from .content import EchoGroup, MonsterDef, SpawnDef, StrainDef
from .creatures import Echo, Monster, Player
from .movement import distance
from .tilemap import SPAN

GRACE = 60  # it lasts up to this much longer while somebody is fighting
APART = 16  # tiles between two of them
MOST = 12  # monsters of one raid at a time


@dataclass(slots=True, eq=False)
class Run:
    kind: MonsterDef
    x: int
    y: int
    until: float
    ends_at: float  # by the clock on the wall
    waves: deque[tuple[float, int, StrainDef | None]]  # when, how many
    monsters: list[Monster] = field(default_factory=list)
    warden: Monster | None = None
    led: bool = False  # whether a warden comes with the last wave
    fought: set[int] = field(default_factory=set)  # players who killed some of them

    @property
    def left(self) -> int:
        return len(self.monsters) + sum(amount for _, amount, _ in self.waves)


class Echoes:
    def __init__(self, world):
        self.world = world
        self.at: dict[tuple[int, int], Echo] = {}
        self.running: list[Run] = []
        self.shown: dict[int, tuple] = {}  # by player: what is said about the one around them
        self._next = 0.0

    # ------------------------------------------------------------- beginning

    def died(self, monster: Monster, fighters: set[Player]) -> None:
        """Call whenever a monster is killed."""
        world, rules = self.world, self.world.content.echoes
        if monster.echo:
            monster.echo.fought |= {player.id for player in fighters}
            return
        if monster.boss or monster.summoner or monster.once or monster.kind.level < rules.from_level or not monster.kind.xp:
            return
        if monster.x // SPAN in world.travel.dungeons or all(player.cpu for player in fighters) or world.rng.random() >= rules.chance:
            return
        self.leave(monster.kind, monster.x, monster.y)

    def leave(self, kind: MonsterDef, x: int, y: int) -> bool:
        """An echo appears. False if there is another one too close."""
        world = self.world
        if any(distance(x, y, *spot) < APART for spot in [*self.at, *((run.x, run.y) for run in self.running)]):
            return False
        world.add(Echo(world.next_id(), kind, x, y, world.now + world.content.echoes.seconds))
        for player in world.players_near(x, y):
            player.events.append((p.E_NOTE, f"An echo of {kind.name} stays behind. Whoever steps on it calls up more of its kind."))
        return True

    def stepped(self, player: Player) -> None:
        """Call when somebody has walked."""
        if not self.at or player.cpu or player.invisible or player.jailed:
            return
        if echo := self.at.get((player.x, player.y)):
            self.begin(echo, player)

    def begin(self, echo: Echo, player: Player) -> Run:
        world, rules = self.world, self.world.content.echoes
        world.remove(echo)
        near = {player} | {other for other in (player.party.members if player.party else ()) if player.sees(other)}
        known = any(bestiary.step(world, other, echo.kind) == bestiary.STEPS for other in near)
        [group] = world.rng.choices(rules.groups, [group.weight for group in rules.groups])
        run = Run(echo.kind, echo.x, echo.y, world.now + rules.minutes * 60, time.time() + rules.minutes * 60, self._waves(group))
        run.led = world.rng.random() < (rules.chance_known if known else rules.chance_warden)
        self.running.append(run)
        self._tell(run, f"The echo awakes! {group.name} of {echo.kind.name}: {run.left} are coming.")
        self._go_on(run)
        return run

    def _waves(self, group: EchoGroup) -> deque:
        strain = next((strain for strain in self.world.content.strains if strain.key == group.strain), None)
        return deque((self.world.now + after, amount, strain) for after, amount in group.waves)

    def _tell(self, run: Run, text: str) -> None:
        for player in self.world.players_near(run.x, run.y):
            player.events += [(p.E_NOTE, text), (p.E_HINT, text)]

    # ---------------------------------------------------------------- course

    def tick(self) -> None:
        world = self.world
        if world.now < self._next:
            return
        self._next = world.now + 1
        for echo in [echo for echo in self.at.values() if world.now >= echo.leaves_at]:
            world.remove(echo)
        for run in list(self.running):
            self._go_on(run)
        self._show()

    def _go_on(self, run: Run) -> None:
        world = self.world
        run.monsters = [monster for monster in run.monsters if monster.id in world.monsters]
        if run.waves and (world.now >= run.waves[0][0] or not run.monsters):  # those who are quick need not wait
            due, amount, strain = run.waves.popleft()
            room = max(0, MOST - len(run.monsters))
            came = self._send(run, min(amount, room), strain)
            if came < amount:
                run.waves.appendleft((world.now + 3, amount - came, strain))
            if not run.waves and run.led and not run.warden:
                self._send_warden(run)
        if not run.monsters and not run.waves:
            self._beaten(run)
        elif world.now >= run.until + (GRACE if any(monster.threat for monster in run.monsters) else 0):
            self.end(run)
            self._tell(run, "The echo fades away.")

    def _send(self, run: Run, amount: int, strain: StrainDef | None) -> int:
        """Returns how many found room."""
        world, radius = self.world, self.world.content.echoes.radius
        spots = [
            spot for spot in combat.circle(run.x, run.y, radius)
            if world.can_enter_monster(*spot) and not world.player_on(*spot) and world.tiles.in_sight(run.x, run.y, *spot)
        ]  # fmt: skip
        world.rng.shuffle(spots)
        for spot in spots[:amount]:
            monster = world.appear_once(run.kind, SpawnDef(run.kind, run.x, run.y, radius, 1, 0), spot, strain)
            monster.echo = run
            run.monsters.append(monster)
        return min(amount, len(spots))

    def _send_warden(self, run: Run) -> None:
        if self._send(run, 1, self.world.content.echoes.warden):
            run.warden = run.monsters[-1]
            self._tell(run, f"{run.warden.name} has come! The others are stronger as long as it lives.")

    def strength(self, monster: Monster) -> float:
        """How many times as hard it hits, with its warden near."""
        warden, rules = monster.echo.warden, self.world.content.echoes
        near = warden and warden is not monster and warden.id in self.world.monsters
        return rules.stronger if near and distance(monster.x, monster.y, warden.x, warden.y) <= rules.reach else 1.0

    def _beaten(self, run: Run) -> None:
        world = self.world
        self.running.remove(run)
        self._tell(run, "The echo is silent. You have beaten all of them!")
        for player in world.players_near(run.x, run.y):
            if player.id in run.fought and (xp := round(run.kind.xp * world.content.echoes.reward * world.rate_for(player, "XP"))):
                combat.gain_xp(world, player, xp)

    def end(self, run: Run) -> None:
        self.running.remove(run)
        for monster in run.monsters:
            self.world.remove(monster)

    def _show(self) -> None:
        """Tells everybody close to one how it goes."""
        around: dict[int, tuple] = {}
        for run in self.running:
            alive = run.warden is not None and run.warden.id in self.world.monsters
            for player in self.world.players_near(run.x, run.y):
                around[player.id] = run.kind.name, run.left, round(run.ends_at), alive
        for player_id in around.keys() | self.shown.keys():
            if around.get(player_id) != self.shown.get(player_id) and (player := self.world.players.get(player_id)):
                player.track_changed = True
        self.shown = around

    def reload(self) -> None:
        """The content or the map was edited."""
        kinds = self.world.content.monsters
        for echo in list(self.at.values()):
            if echo.kind.key in kinds and self.world.tiles.walkable(echo.x, echo.y):
                echo.kind = kinds[echo.kind.key]
            else:
                self.world.remove(echo)
        for run in list(self.running):
            if run.kind.key in kinds:
                run.kind = kinds[run.kind.key]
            else:
                self.end(run)
