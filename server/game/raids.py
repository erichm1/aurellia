"""Raids: monsters and bosses that come to a place at set times, in waves, for everybody who wants to fight them.

When raids happen is part of the content (raids.json), in the server's local
time. Staff can start one at any moment. Times here are by the clock on the wall.
"""

import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .content import RaidDef, SpawnDef, WaveDef
from .creatures import Monster
from .tilemap import off_plane
from .words import duration

LATE = 300  # a raid still begins this many seconds after its time, if the server was down
GRACE = 600  # and lasts up to this much longer while somebody is fighting


def next_time(raid: RaidDef, after: float) -> float | None:
    """The first moment later than `after` at which it is due."""
    today = date.fromtimestamp(after)
    for ahead in range(9):
        day = today + timedelta(days=ahead)
        if raid.days and day.weekday() not in raid.days:
            continue
        for hour, minute in sorted(raid.times):
            at = datetime(day.year, day.month, day.day, hour, minute).timestamp()
            if at > after:
                return at
    return None


@dataclass(slots=True, eq=False)
class Run:
    raid: RaidDef
    started: float
    until: float
    waves: deque[tuple[WaveDef, int]]  # and how many of each are still to come
    monsters: list[Monster] = field(default_factory=list)


class Raids:
    def __init__(self, world):
        self.world = world
        self.clock = time.time
        self.running: dict[str, Run] = {}
        self.due: dict[str, float] = {}  # by key: the next time by the calendar
        self.called: dict[str, float] = {}  # by key: when staff want it
        self._warned: dict[tuple[str, float], int] = {}  # the least minutes already announced for a raid and its time
        self._next_check = 0.0
        self.plan()

    @property
    def known(self) -> dict[str, RaidDef]:
        return self.world.content.raids

    def plan(self, after: float | None = None) -> None:
        """Looks at the calendar again."""
        after = self.clock() if after is None else after
        self.due = {key: at for key, raid in self.known.items() if (at := next_time(raid, after))}
        self.called = {key: at for key, at in self.called.items() if key in self.known}

    def load(self, stored: dict[str, list]) -> None:
        """Call when the server starts. A raid that a restart cut off begins again, for as long as it had left."""
        now = self.clock()
        for key, raid in self.known.items():
            began, over = stored.get(f"raid:{key}", (0, True))
            missed = next_time(raid, now - LATE)
            if not over and began + raid.minutes * 60 > now:
                self.start(key, began)
            elif missed and began < missed <= now:
                self.start(key)

    def coming(self) -> dict[str, float]:
        """When each raid begins next, whoever wants it."""
        return self.due | {key: min(at, self.due.get(key, at)) for key, at in self.called.items()}

    def tick(self) -> None:
        if self.world.now < self._next_check:
            return
        self._next_check = self.world.now + 1
        now = self.clock()
        for key, at in self.coming().items():
            if key in self.running:
                continue
            if now >= at:
                self.start(key)
            else:
                self._warn(self.known[key], at, now)
        for run in list(self.running.values()):
            self._go_on(run, now)

    def _warn(self, raid: RaidDef, at: float, now: float) -> None:
        minutes = min((m for m in raid.warn if at - now <= m * 60), default=None)
        if minutes is None or minutes >= self._warned.get((raid.key, at), 10**9):
            return
        self._warned = {key: least for key, least in self._warned.items() if key[1] > now} | {(raid.key, at): minutes}
        left = duration(max(60, round((at - now) / 60) * 60))
        self.world.announcements.append(f"{raid.name} in {left}: {self.place(raid)}. {raid.warning}".strip())

    def place(self, raid: RaidDef) -> str:
        """Every map it touches, the first wave first."""
        return ", ".join(dict.fromkeys(self.world.where(*wave.at)[0] for wave in raid.waves))

    # ------------------------------------------------------------------ course

    def call(self, key: str, seconds: float) -> None:
        """Staff want it. It is announced like any other."""
        self.called[key] = self.clock() + seconds
        if not seconds:
            self.start(key)

    def start(self, key: str, began: float | None = None) -> None:
        raid, now = self.known[key], self.clock()
        self.called.pop(key, None)
        if at := next_time(raid, now):
            self.due[key] = at
        if key in self.running:
            return
        began = now if began is None else began
        waves = deque((wave, wave.amount) for wave in sorted(raid.waves, key=lambda wave: wave.after))
        run = self.running[key] = Run(raid, now, began + raid.minutes * 60, waves)
        self.world.journal.timer(f"raid:{key}", [began, False])
        self.world.announcements.append(raid.text or f"{raid.name} has begun: {self.place(raid)}.")
        self._go_on(run, now)

    def _go_on(self, run: Run, now: float) -> None:
        world = self.world
        later = deque()
        for wave, amount in run.waves:
            left = amount - self._send(run, wave, amount) if now >= run.started + wave.after else amount
            if left:
                later.append((wave, left))
        run.waves = later
        run.monsters = [monster for monster in run.monsters if monster.id in world.monsters]
        if not run.waves and not run.monsters:
            self.stop(run.raid.key, f"{run.raid.name} was beaten back!")
        elif now >= run.until + (GRACE if any(monster.threat for monster in run.monsters) else 0):
            boss = next((monster.name for monster in run.monsters if monster.boss), "")
            self.stop(run.raid.key, f"{run.raid.name} is over. {boss and f'{boss} got away.'}".strip())

    def _send(self, run: Run, wave: WaveDef, amount: int) -> int:
        """Returns how many found room."""
        world, (x, y) = self.world, wave.at
        reach = range(-wave.radius, wave.radius + 1)
        spots = [(x + dx, y + dy) for dx in reach for dy in reach]
        spots = [spot for spot in spots if world.can_enter_monster(*spot) and not world.player_on(*spot)]
        world.rng.shuffle(spots)
        for spot in spots[:amount]:
            monster = world.appear_once(wave.monster, SpawnDef(wave.monster, x, y, wave.radius, 1, 0), spot)
            monster.raid = run.raid.key
            run.monsters.append(monster)
        if wave.monster.boss and spots:
            world.notices.append(f"{wave.monster.name} has appeared: {world.where(x, y)[0]}.")
        return min(amount, len(spots))

    def stop(self, key: str, text: str) -> None:
        run = self.running.pop(key)
        if key in self.known and (at := next_time(self.known[key], self.clock())):
            self.due[key] = at  # one that would have begun meanwhile is left out
        for monster in run.monsters:
            self.world.dismiss_minions(monster)
            self.world.remove(monster)
        self.world.journal.timer(f"raid:{key}", [run.started, True])
        self.world.announcements.append(text)

    # ------------------------------------------------------------------- words

    def describe(self) -> list[dict]:
        coming = self.coming()
        rows = []
        for key, raid in self.known.items():
            run = self.running.get(key)
            slot, x, y, _ = off_plane(*raid.waves[0].at)
            bosses = [wave.monster for wave in raid.waves if wave.monster.boss]
            rows.append(
                {
                    "key": key, "name": raid.name, "place": self.place(raid), "spot": [slot, x, y],
                    "level": max(wave.monster.level for wave in raid.waves), "bosses": [boss.name for boss in bosses],
                    "at": round(coming[key]) if key in coming else 0, "minutes": raid.minutes, "until": round(run.until) if run else 0,
                    "left": len(run.monsters) + sum(amount for _, amount in run.waves) if run else 0,
                }
            )  # fmt: skip
        return sorted(rows, key=lambda row: (not row["until"], row["at"] or 1e12, row["name"]))
