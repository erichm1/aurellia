"""Fights against bosses: who did how much, what that is worth, and what makes a boss harder the longer it lives.

What somebody contributes is the damage they do, the wounds of others they
heal, and what they take from ordinary blows so that others do not have to.
How much healing and blows count, and which share earns which rank, is part of
the content (raids.json). Dying does not take anything away: what somebody did
counts until the boss gives up or is dead, as long as they are in the game.
"""

import time
from dataclasses import dataclass

from . import endurance, ordeals
from . import protocol as p
from .content import RankDef, SpawnDef
from .creatures import Monster, Player
from .ground import listing
from .tilemap import SPAN, off_plane

GUARD_SECONDS = 60  # helpers never protect their boss for longer, in case one cannot be reached
ENRAGED = 3.0  # times the damage once a boss has had enough
ENRAGED_SPEED = 1.3
CROWD = 10  # with more fighters than this, a smaller share is enough for each rank
MOST_SHOWN = 10  # names in the result of a fight
MOST_RECORDED = 100


@dataclass(slots=True)
class Merit:
    """What somebody did in one fight."""

    name: str
    damage: float = 0
    healing: float = 0
    taken: float = 0
    wounds: float = 0  # made by the boss and not healed yet: only healing these counts


def behind(monster: Monster | None) -> Monster | None:
    """The boss a monster belongs to: itself, or whoever called it."""
    if monster is None or monster.boss:
        return monster
    return monster.summoner


def _merit(world, boss: Monster, player: Player) -> Merit:
    if boss.fighting_since is None:
        boss.fighting_since = world.now
    merit = boss.merits.get(player.id)
    if merit is None:
        merit = boss.merits[player.id] = Merit(player.name)
    return merit


def struck(world, monster: Monster, player: Player, damage: float) -> None:
    """Hurting the helpers of a boss counts like hurting the boss."""
    if boss := behind(monster):
        _merit(world, boss, player).damage += damage


def bled(world, monster: Monster, player: Player, damage: float, marked: bool) -> None:
    """Standing in marked ground is no merit, but healing it is."""
    if boss := behind(monster):
        merit = _merit(world, boss, player)
        merit.wounds += damage
        if not marked:
            merit.taken += damage


def healed(world, healer: Player, patient: Player, amount: float) -> None:
    for other in patient.known:
        if isinstance(other, Monster) and other.boss and (merit := other.merits.get(patient.id)) and merit.wounds > 0:
            counted = min(amount, merit.wounds)
            merit.wounds -= counted
            if healer is not patient:
                _merit(world, other, healer).healing += counted


def shares(world, boss: Monster) -> list[tuple[int, Merit, float]]:
    """Everybody who fought it and their part of the work, the largest first."""
    rules = world.content.bosses
    score = {i: m.damage + m.healing * rules.healing + m.taken * rules.taken for i, m in boss.merits.items()}
    total = sum(score.values())
    return sorted(((i, boss.merits[i], score[i] / total) for i in score if score[i] > 0), key=lambda row: -row[2]) if total else []


def rank_of(world, share: float, fighters: int) -> int:
    """Counted from 0, or -1 for too little. Ranks are meant for up to CROWD fighters; with more, everybody's share shrinks."""
    crowd = min(1.0, CROWD / max(1, fighters))
    return sum(share >= rank.share * crowd for rank in world.content.bosses.ranks) - 1


# ------------------------------------------------------------- in the fight


def guarded(world, monster: Monster) -> bool:
    """Whether helpers protect it. Kill them first."""
    return world.now < monster.guarded_until and any(m.id in world.monsters for m in monster.minions)


def strength(monster: Monster) -> tuple[float, float]:
    """How many times the damage and the speed it has now."""
    phase = monster.kind.phases[monster.phase - 1] if monster.phase else None
    power, speed = (phase.power, phase.speed) if phase else (1.0, 1.0)
    return (power * ENRAGED, speed * ENRAGED_SPEED) if monster.enraged else (power, speed)


def lose_patience(world, boss: Monster) -> None:
    """Call now and then: a boss that is not dead in time becomes far too strong."""
    if not boss.kind.enrage or boss.enraged or boss.fighting_since is None or world.now - boss.fighting_since < boss.kind.enrage:
        return
    boss.enraged = True
    boss.power, boss.speed = strength(boss)
    world.show(boss.x, boss.y, p.E_TEXT, boss.x, boss.y, "Enraged!")
    tell(world, boss)


def forget(boss: Monster) -> None:
    boss.merits.clear()
    boss.fighting_since, boss.enraged, boss.guarded_until = None, False, 0.0


def tell(world, boss: Monster) -> None:
    """How the fight goes, for everybody who sees the boss."""
    left = None
    if boss.kind.enrage and boss.fighting_since is not None:
        left = 0 if boss.enraged else max(1, round(boss.fighting_since + boss.kind.enrage - world.now))
    news = (p.E_FIGHT, boss.id, boss.phase, guarded(world, boss), left)
    for player in boss.watchers():
        player.events.append(news)


def tick(world) -> None:
    """Call about once a second."""
    for monster in world.monsters.values():
        if monster.boss and monster.fighting_since is not None:
            lose_patience(world, monster)
            tell(world, monster)


# ------------------------------------------------------------------ the end


def reward(world, boss: Monster) -> list[str]:
    """Leaves everybody what they earned, tells them, and writes the fight down. Returns the names, the best first."""
    rows = shares(world, boss)
    ranks = world.content.bosses.ranks
    ranked = [(player_id, merit, share, rank_of(world, share, len(rows))) for player_id, merit, share in rows]
    winners: list[tuple[Player, RankDef, int]] = [
        (world.players[i], ranks[rank], rank) for i, _, _, rank in ranked if i in world.players and rank >= 0
    ]
    found = world.ground.leave_loot(boss, winners)
    for player, _, _ in winners:
        world.ground.auto_loot(player, boss.x, boss.y)
    seconds = round(world.now - boss.fighting_since) if boss.fighting_since is not None else 0
    name = lambda rank: ranks[rank].name if rank >= 0 else ""  # noqa: E731
    table = [
        (n, merit.name, round(merit.damage), round(merit.healing), round(merit.taken), round(share * 1000), name(rank))
        for n, (_, merit, share, rank) in enumerate(ranked, start=1)
    ]
    for row, (player_id, _, _, rank) in zip(table, ranked, strict=True):
        if player := world.players.get(player_id):
            # Their own row as well, if it is further down.
            shown = table[:MOST_SHOWN] + ([row] if row[0] > MOST_SHOWN else [])
            news = {
                "boss": boss.name, "level": boss.level, "seconds": seconds, "fighters": len(table), "rows": shown, "place": row[0],
                "rank": name(rank), "loot": [listing(quantity, thing) for quantity, thing in found.get(player_id, ())],
                "where": world.where(boss.x, boss.y),
            }  # fmt: skip
            player.events.append((p.E_RESULT, news))
    if table:
        _, x, y, _ = off_plane(boss.x, boss.y)
        kill = {
            "boss": boss.kind.key, "name": boss.name, "level": boss.level, "raid": boss.raid, "map": world.where(boss.x, boss.y)[0],
            "x": x, "y": y, "appeared_at": boss.appeared_at, "killed_at": time.time(), "seconds": seconds,
            "fighters": [
                (i, round(m.damage), round(m.healing), round(m.taken), round(share * 10_000), name(rank))
                for i, m, share, rank in ranked[:MOST_RECORDED]
            ],
        }  # fmt: skip
        world.journal.kill(kill)
        world.remember_kill(kill | {"names": [row[1] for row in table[:3]], "count": len(table)})
    return [merit.name for _, merit, _, _ in ranked]


# -------------------------------------------------------------- when and where


def spot_key(world, spawn: SpawnDef) -> str:
    """Names a place where a boss appears, so that a restart does not bring it back early."""
    slot = spawn.x // SPAN
    where = world.content.maps[slot].key if slot in world.content.maps else ""
    return f"boss:{where}:{spawn.x % SPAN},{spawn.y % SPAN}:{spawn.monster.key}"


def board(world, player: Player) -> dict:
    """What the window about bosses shows: who is where, what is about to happen, and what has been done."""
    places = []
    for monster in world.monsters.values():
        if monster.boss and monster.summoner is None and not monster.once:
            places.append((monster.name, monster.level, *world.where(monster.x, monster.y), 0, monster.health_permille(), 0))
    for due, spawn in world.waiting_spawns():
        if spawn.monster.boss:
            back = time.time() + max(1.0, due - world.now)
            places.append((spawn.monster.name, spawn.monster.level, *world.where(spawn.x, spawn.y), round(back), 0, 0))
    for slot, game_map in world.travel.dungeons.items():
        for spawn in world.content.spawns:
            if spawn.monster.boss and spawn.x // SPAN == slot:
                closed = player.lockouts.get(game_map.id, 0.0)
                until = round(closed) if closed > time.time() else 0
                places.append((spawn.monster.name, spawn.monster.level, *world.where(spawn.x, spawn.y), until, 0, game_map.dungeon.level))
    return {
        "bosses": sorted(places, key=lambda row: (row[1], row[0])),
        "raids": world.raids.describe(),
        "ordeals": ordeals.board(world, player),
        "endurance": endurance.board(world, player),
        "kills": [(k["name"], k["map"], round(k["killed_at"]), k["names"], k["count"], k["seconds"]) for k in world.kills],
        "ranks": [(rank.name, round(rank.share * 100), round(rank.loot * 100), round(rank.gold * 100)) for rank in world.content.bosses.ranks],
        "counts": (round(world.content.bosses.healing * 100), round(world.content.bosses.taken * 100)),
    }
