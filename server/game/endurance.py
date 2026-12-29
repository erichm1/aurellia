"""Endurance: room after room of monsters, each stronger than the last, until you leave or fall.

The numbers and the map are part of the content (endurance.json). The rooms of the
map are used in turn, over and over, and everybody has a copy of it to themselves.
What lives in a room is chosen from the ordinary monsters of the world and brought
to the level of the room, so there is no last one.

Nothing is earned by the monster. A room pays when it is clear: all of its
experience, with a bonus for each room before it, and loot that the player can use.
Dying costs nothing, but the room it happens in pays nothing either.
"""

from dataclasses import dataclass, field, replace

from . import anvil, combat, gear, generator, ground
from . import protocol as p
from .content import ItemDef, MonsterDef, SpawnDef, VocationDef
from .creatures import Monster, Player
from .gear import WORN, Item
from .movement import distance
from .tilemap import SPAN

SOURCE = "endurance"  # where the loot comes from, in the log
KINDS = 3  # different monsters in one room
APART = 5  # tiles between whoever comes in and what waits there, if there is room
NEAREST = 10  # they are chosen from this many, closest to its level
CHAMPION = {"hp": 3.0, "damage": 1.4, "xp": 4.0}  # the last one of some rooms, compared to an ordinary monster
GEAR_CHANCE = 0.30  # of something to wear, for each room; certain where there was a champion
BOSS_GEAR_CHANCE = 0.08  # that a champion has something which otherwise only bosses leave
CLOTHES = ("HEAD", "CHEST", "LEGS", "FEET")
MAIN = {"SWORD": {"STRENGTH"}, "AXE": {"STRENGTH"}, "CLUB": {"STRENGTH"}, "MELEE": {"STRENGTH", "DEXTERITY"}, "DISTANCE": {"DEXTERITY"}, "MAGIC": {"INTELLIGENCE"}}


@dataclass(slots=True, eq=False)
class Run:
    """One player's way through the rooms. It belongs to a copy of the map, see travel.py."""

    player: int
    room: int = 0  # from 1 on
    left: set[int] = field(default_factory=set)  # monsters still alive, by id
    xp: int = 0  # what the room pays, before any bonus
    gold: tuple[int, int] = (0, 0)
    paid: bool = True


def level_of(rules, room: int) -> int:
    return rules.level + rules.step * (room - 1)


def has_champion(rules, room: int) -> bool:
    return room % rules.champion_every == 0


# ---------------------------------------------------------------- monsters


def fit(kind: MonsterDef, level: int, champion: bool = False) -> MonsterDef:
    """The same monster at another level: whatever grows with levels is scaled as the generator would."""
    times = lambda grow: grow(level) / grow(kind.level)  # noqa: E731
    hp, damage, xp = CHAMPION.values() if champion else (1.0, 1.0, 1.0)
    hits, heals = times(generator.hardest_hit) * damage, times(generator.health)
    abilities = tuple(
        replace(a, power=tuple(max(1, round(n * (heals if a.kind == "HEAL" else hits))) for n in a.power)) for a in kind.abilities
    )
    look = kind.look | {"scale": round(kind.look.get("scale", 100) * 1.35), "aura": "#ffc24a"} if champion else kind.look
    return replace(
        kind, level=level, hp=max(1, round(kind.hp * times(generator.health) * hp)), xp=max(1, round(kind.xp * times(generator.experience) * xp)),
        armor=round(kind.armor * times(generator.armor)), abilities=abilities, look=look, name=f"Champion {kind.name}" if champion else kind.name,
        gold=tuple(round(n * times(generator.gold) * xp) for n in kind.gold), flee_below=0.0, loot=(),
    )  # fmt: skip


def candidates(content, level: int) -> list[MonsterDef]:
    """Ordinary monsters that live somewhere in the world, those closest to a level."""
    living = {spawn.monster.key: spawn.monster for spawn in content.spawns if not spawn.monster.boss and spawn.monster.xp}
    return sorted(living.values(), key=lambda kind: (abs(kind.level - level), kind.key))[:NEAREST]


def _fill(world, copy) -> None:
    """The next room, with everything that lives in it."""
    rules, run = world.content.endurance, copy.run
    run.room, run.left, run.xp, run.gold, run.paid = run.room + 1, set(), 0, (0, 0), False
    middle_x, middle_y, radius = rules.rooms[(run.room - 1) % len(rules.rooms)]
    middle_y += copy.number * SPAN
    level, near = level_of(rules, run.room), candidates(world.content, level_of(rules, run.room))
    kinds = [fit(kind, level) for kind in world.rng.sample(near, min(KINDS, len(near)))]
    amount = min(rules.most, rules.monsters + (run.room - 1) // 2)
    chosen = [world.rng.choice(kinds) for _ in range(amount)] if kinds else []
    if chosen and has_champion(rules, run.room):
        chosen[0] = fit(world.rng.choice(near), level, champion=True)
    spots = [t for t in combat.circle(middle_x, middle_y, radius) if world.can_enter_monster(*t) and not world.player_on(*t)]
    world.rng.shuffle(spots)
    player = world.players[run.player]
    spots.sort(key=lambda t: distance(player.x, player.y, *t) < APART)  # those too close only if the others are taken
    for kind, spot in zip(chosen, spots):
        monster = world.appear_once(kind, SpawnDef(kind, middle_x, middle_y, radius, 1, 0), spot)
        monster.run = run
        run.left.add(monster.id)
        run.xp += kind.xp
        run.gold = run.gold[0] + kind.gold[0], run.gold[1] + kind.gold[1]


# ------------------------------------------------------------------ the way


def begin(world, player: Player, copy) -> None:
    """Call when somebody comes into a new copy of the map."""
    rules = world.content.endurance
    if rules is None or copy.map.slot != rules.map or copy.run:
        return
    copy.run = Run(player.id)
    _fill(world, copy)
    _announce(world, player, copy.run)


def closed(world, player: Player, copy) -> str | None:
    """Why somebody cannot go on to the next room, or None."""
    if copy is None or copy.run is None or not copy.run.left:
        return None
    left = len(copy.run.left)
    return f"The way opens when the room is clear. {left} {'monster is' if left == 1 else 'monsters are'} left."


def onward(world, player: Player, copy) -> None:
    """Call when somebody has gone from one room to the next."""
    if copy is None or copy.run is None:
        return
    for monster_id in list(copy.run.left):  # only staff can get past them
        if monster_id in world.monsters:
            world.remove(world.monsters[monster_id])
    _fill(world, copy)
    _announce(world, player, copy.run)


def _announce(world, player: Player, run: Run) -> None:
    rules = world.content.endurance
    text = f"Room {run.room}: {len(run.left)} monsters of level {level_of(rules, run.room)}."
    if has_champion(rules, run.room):
        text += " One of them is a champion."
    player.events += [(p.E_NOTE, text), (p.E_HINT, text)]


def moved(world, player: Player) -> None:
    """Call when somebody was taken elsewhere: whoever is no longer in their rooms has ended their run."""
    for copy in list(world.travel.copies):
        run = copy.run
        if run and run.player == player.id and not copy.holds(player.x, player.y):
            copy.run = None
            cleared = run.room - (not run.paid)
            player.events.append((p.E_NOTE, f"Endurance is over. Rooms cleared: {cleared}. Your best: {player.endurance}."))
            world.travel.close(copy)


def spares(world, player: Player) -> bool:
    """Whether dying here costs nothing."""
    copy = world.travel.copy_at(player.x, player.y)
    return bool(copy and copy.run)


# --------------------------------------------------------------------- pay


def fell(world, monster: Monster) -> None:
    """Call when a monster of a run dies."""
    monster.run.left.discard(monster.id)
    _check(world, monster.run)


def tick(world, copy) -> None:
    """Call about once a second: monsters that staff removed do not keep a room closed."""
    if run := copy.run:
        run.left = {i for i in run.left if i in world.monsters}
        _check(world, run)


def _check(world, run: Run) -> None:
    player = world.players.get(run.player)
    if run.left or run.paid or player is None:
        return
    run.paid = True
    rules = world.content.endurance
    bonus = rules.bonus * (run.room - 1)
    xp = max(1, round(run.xp * (1 + bonus / 100) * world.rate_for(player, "XP")))
    combat.gain_xp(world, player, xp)
    found = treasure(world, player, run)
    for item, quantity in found:
        world.ground.add(
            player.x, player.y, item, quantity, ground.BOSS_SECONDS, owner=player.id, owner_name=player.name, private=True, source=SOURCE,
            reserved_until=world.now + ground.BOSS_SECONDS,
        )  # fmt: skip
    if run.room > player.endurance:
        player.endurance = run.room
        world.journal.trials(player)
    words = ", ".join(ground.listing(quantity, item) for item, quantity in found)
    more = f" (+{bonus}%)" if bonus else ""
    player.events += [
        (p.E_NOTE, f"Room {run.room} is clear: {xp:,} experience{more}, {words or 'and nothing else'}."),
        (p.E_HINT, f"Room {run.room} is clear! The way on is open, and the next room pays {bonus + rules.bonus}% more."),
    ]
    world.ground.auto_loot(player, player.x, player.y)


# -------------------------------------------------------------------- loot


def weapon_skills(vocation: VocationDef) -> set[str]:
    """What a class is best with. Bare hands only count if there is nothing else, which makes a monk."""
    skills = {skill: vocation.skill_factors.get(skill, 9.0) for skill in MAIN}
    best = {skill for skill, factor in skills.items() if factor == min(skills.values())}
    return best - {"MELEE"} or best


def suits(player: Player, kind: ItemDef) -> bool:
    """Whether something is made for a class, and not just allowed."""
    if gear.unusable(player.level, player.vocation, kind):
        return False
    skills, factors = weapon_skills(player.vocation), player.vocation.skill_factors
    if kind.kind == "POTION":
        return kind.use.effect != "MANA" or player.vocation.mp_per_level >= player.vocation.hp_per_level
    if kind.kind == "RUNE":
        return "MAGIC" in skills and player.skills["MAGIC"].level >= kind.use.magic
    if kind.kind != "EQUIPMENT" or kind.room:
        return False
    if kind.slot == "AMMO":
        weapon = player.places[WORN].get(gear.SLOTS.index("MAIN_HAND"))
        return "DISTANCE" in skills and kind.ammo == (weapon and weapon.kind.ammo or "ARROW")
    if kind.slot == "MAIN_HAND":
        return kind.weapon_skill in skills
    if kind.slot == "OFF_HAND" and not kind.vocations:  # a shield
        return factors.get("SHIELDING", 9.0) <= min(factors.values())
    wanted, own = set(kind.bonuses) & {"STRENGTH", "DEXTERITY", "INTELLIGENCE"}, set().union(*(MAIN[skill] for skill in skills))
    return not wanted or bool(wanted & own)


def equipment(world, player: Player, level: int, bosses: bool = False) -> list[ItemDef]:
    """What there is to wear for somebody, up to a level: what ordinary monsters leave, or what only bosses do."""
    ordinary = {loot.item.key for kind in world.content.monsters.values() if not kind.boss for loot in kind.loot}
    theirs = {loot.item.key for kind in world.content.monsters.values() if kind.boss for loot in kind.loot} - ordinary
    wearable = [k for k in world.content.items.values() if k.kind == "EQUIPMENT" and k.slot != "AMMO" and k.level <= level and suits(player, k)]
    own = {kind.slot for kind in wearable if kind.vocations}  # clothes made for the class go before those for anybody
    return [k for k in wearable if k.key in (theirs if bosses else ordinary) and (bosses or k.vocations or k.slot not in CLOTHES or k.slot not in own)]


def treasure(world, player: Player, run: Run) -> list[tuple[Item | None, int]]:
    """What a room holds for somebody. Nothing in it is above their level or made for another class."""
    rules, rng = world.content.endurance, world.rng
    level, rate = level_of(rules, run.room), world.rate_for(player, "LOOT")
    found: list[tuple[Item | None, int]] = []
    if gold := round(rng.randint(*run.gold) * rate):
        found.append((None, gold))
    supplies = [k for k in world.content.items.values() if (k.kind in ("POTION", "RUNE") or k.slot == "AMMO") and k.value and suits(player, k)]
    kinds = {(k.kind, k.use.effect if k.use else "") for k in supplies}
    for each in sorted(kinds):  # the best of each that they can use
        best = max((k for k in supplies if (k.kind, k.use.effect if k.use else "") == each), key=lambda k: (k.level, k.value))
        if rng.random() < 0.5:
            found.append((Item(0, best, amount := rng.randint(10, 30) if best.slot == "AMMO" else rng.randint(1, 3)), amount))
    champion, most = has_champion(rules, run.room), min(level, player.level)
    chance = 1.0 if champion else GEAR_CHANCE * rate
    if rng.random() < chance:
        rare = equipment(world, player, most, bosses=True) if champion and rng.random() < BOSS_GEAR_CHANCE * rate else []
        if pool := rare or equipment(world, player, most):
            kind = rng.choices(pool, [k.level for k in pool])[0]  # rather something for their level than for a beginner
            found.append((_piece(world, player, kind, 3 if champion else 1, most), 1))
    return found


def _piece(world, player: Player, kind: ItemDef, rolls: int, level: int) -> Item:
    """Rare things take a higher level to wear, so one that they could not wear yet is an ordinary one instead."""
    item = Item(0, kind, 1, craft=anvil.roll(world, kind, rolls, level))
    if gear.unusable(player.level, player.vocation, gear.improved(item, world.content.workshop)):
        return Item(0, kind, 1)
    return item


def board(world, player: Player) -> dict | None:
    """For the window about bosses."""
    rules = world.content.endurance
    return rules and {"map": world.content.maps[rules.map].name, "level": rules.level, "step": rules.step, "bonus": rules.bonus, "best": player.endurance}
