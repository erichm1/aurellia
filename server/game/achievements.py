"""Achievements, and the VIP levels they lead to.

What an achievement asks for is read off what is known about a character
anyway, so whatever they did before it existed counts as well. Every character
can earn those of characters, each for itself. Those of the account are earned
once, by whichever character gets there.

Each brings points for the VIP level of the account, and so do crowns spent in
the store. The level makes everything a little better for all its characters.
"""

import time

from . import protocol as p, rules
from .content import AchievementDef, VipDef
from .creatures import Player
from .gear import WORN

CHECK_SECONDS = 3
MOST_POINTS = 10**9
TOLD_ONE_BY_ONE = 3  # more at the same time are told as a number
RATES = {"XP": "xp", "SKILL": "skill", "MAGIC": "skill", "LOOT": "loot"}  # the part of a VIP level that raises each rate


def _kills(world, player: Player, bosses: bool) -> list[int]:
    kinds = world.content.monsters
    return [n for key, n in player.book.kills.items() if n and key in kinds and kinds[key].boss == bosses]


# What an achievement can count, for one character.
MEASURES = {
    "LEVEL": lambda world, me: max(me.level, me.peak_level),
    "KILLS": lambda world, me: sum(_kills(world, me, False)),
    "KINDS": lambda world, me: len(_kills(world, me, False)),
    "BOSSES": lambda world, me: sum(_kills(world, me, True)),
    "BOSS_KINDS": lambda world, me: len(_kills(world, me, True)),
    "WARDENS": lambda world, me: len(me.book.wardens),
    "QUESTS": lambda world, me: sum(quest.times > 0 for quest in me.quests.values()),
    "TRIALS": lambda world, me: sum(trial.wins for trial in me.trials.values()),
    "ENDURANCE": lambda world, me: me.endurance,
    "PROMOTION": lambda world, me: me.vocation.tier,
    "ASCENSION": lambda world, me: me.ascension,
    "SKILL": lambda world, me: max(skill.level for skill in me.skills.values()),
    "TREE": lambda world, me: len(me.passives),
    "WHEEL": lambda world, me: sum(points >= me.wheel.full for points in me.destiny.values()),
    "RARITY": lambda world, me: max((item.rarity for item in me.places[WORN].values()), default=0),
    "PLUS": lambda world, me: max((item.plus for item in me.places[WORN].values()), default=0),
    "PETS": lambda world, me: len(me.pets),
    "WEALTH": lambda world, me: me.gold + me.bank,
}
# What only makes sense for an account. `AchievementDef.level` says from which level on a character counts.
OF_ACCOUNTS = ("CHARACTERS", "CLASSES", "LEVELS", "VIP")


def _first_class(world, key: str) -> str:
    """What somebody was before any promotion."""
    classes = world.content.vocations
    return next((k for k in classes[key].line if k in classes and classes[k].tier == 1), key) if key in classes else key


def _of_account(world, player: Player, it: AchievementDef) -> int:
    if it.measure == "VIP":
        return player.vip
    everybody = [*player.family, (player.vocation.key, player.level)]
    if it.measure == "LEVELS":
        return sum(level for _, level in everybody)
    grown = [_first_class(world, key) for key, level in everybody if level >= it.level]
    return len(grown) if it.measure == "CHARACTERS" else len(set(grown))


def progress(world, player: Player) -> dict[str, int]:
    """How far they are with everything they have not earned yet."""
    known: dict[str, int] = {}
    found = {}
    for it in world.content.achievements.values():
        if it.key in (player.honors if it.account else player.achieved):
            continue
        if it.measure in OF_ACCOUNTS:
            found[it.key] = _of_account(world, player, it)
        else:
            if it.measure not in known:
                known[it.measure] = MEASURES[it.measure](world, player)
            found[it.key] = known[it.measure]
    return found


def vip_level(levels: tuple[VipDef, ...], points: int) -> int:
    return max((n for n, level in enumerate(levels) if points >= level.points), default=0)


def perks(world, player: Player) -> VipDef:
    levels = world.content.vip
    return levels[min(player.vip, len(levels) - 1)] if levels else VipDef()


def boost(world, player: Player, kind: str) -> float:
    """How many times as fast something goes for them, by the kind of rate."""
    return 1 + getattr(perks(world, player), RATES[kind]) / 100 if kind in RATES and player.vip else 1


def death_part(world, player: Player) -> float:
    """How much of what dying costs they still pay."""
    return 1 - perks(world, player).death / 100


def welcome(world, player: Player) -> None:
    """They come into the game, or the levels were changed."""
    player.vip = vip_level(world.content.vip, player.vip_points)
    player.honors_changed = player.sheet_changed = True


def add_points(world, player: Player, points: int) -> None:
    if not points or player.cpu:
        return
    player.vip_points = max(0, min(MOST_POINTS, player.vip_points + points))
    world.journal.vip(player)
    before, player.vip = player.vip, vip_level(world.content.vip, player.vip_points)
    player.honors_changed = True
    if player.vip != before:
        player.sheet_changed = True
        if player.vip > before:
            it = perks(world, player)
            player.events.append((p.E_NOTE, f"You are now VIP {player.vip}: {it.xp}% more experience, {it.skill}% faster skills, {it.loot}% more loot, and dying costs {it.death}% less."))


def tick(world, player: Player) -> None:
    """Called once a second."""
    if player.cpu or world.now < player.next_honors_at or not world.content.achievements:
        return
    player.next_honors_at = world.now + CHECK_SECONDS
    rows = world.content.achievements
    earned = [rows[key] for key, amount in progress(world, player).items() if amount >= rows[key].amount]
    if not earned:
        return
    now = time.time()
    for it in earned:
        (player.honors if it.account else player.achieved)[it.key] = now
        world.journal.achievement(player, it.key, it.account, now)
    if len(earned) > TOLD_ONE_BY_ONE:
        player.events.append((p.E_NOTE, f"You earned {len(earned)} achievements."))
    else:
        for it in earned:
            player.events.append((p.E_NOTE, f"{'Account achievement' if it.account else 'Achievement'}: {it.name}. {it.description}"))
    add_points(world, player, sum(it.points for it in earned))


def describe(world, player: Player) -> tuple:
    """What the window shows; the client has the texts."""
    return player.vip_points, player.vip, player.achieved, player.honors, progress(world, player)


def lost_to_death(world, player: Player) -> int:
    return round(rules.xp_lost_on_death(player.xp, player.level, player.vocation.death_loss_bp) * death_part(world, player))
