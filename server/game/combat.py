"""Attacks, spells, healing, experience and death."""

import math
import time
from dataclasses import dataclass

from . import achievements, ai, bestiary, bosses, endurance, exercise, forge, hunt, items, ordeals, outfit, party, pets, pvp, quests, rules, training, wheel
from . import protocol as p
from .content import AbilityDef, SpellDef
from .creatures import Monster, Player
from .gear import ATTRIBUTE_FOR, DEADLY, weapon_skills
from .movement import DIRECTIONS, direction_to, distance

ALMOST_DEAD = 0.3  # of the health of a monster
COMBAT_SECONDS = 10  # leaving the game this soon after a fight keeps the character in the world
GROUP_COOLDOWN = {"ATTACK": 2.0, "HEALING": 1.0, "SUPPORT": 1.0, "POTION": 1.0}
MIN_ROLL = 0.5  # damage lands between half and full power
LINGERS = 0.25  # part of an attack's damage that the ground does every second afterwards


@dataclass(slots=True)
class Strike:
    """A telegraphed attack: the tiles are marked now and hit later."""

    due: float
    caster: Monster
    ability: AbilityDef
    tiles: list[tuple[int, int]]
    middle: tuple[int, int]


@dataclass(slots=True)
class Field:
    """Ground that goes on hurting for a while."""

    until: float
    next_at: float
    strike: Strike
    fresh: bool = True  # only shown so far


# ------------------------------------------------------------------- areas


def circle(x: int, y: int, radius: int) -> list[tuple[int, int]]:
    limit = (radius + 0.5) ** 2
    span = range(-radius, radius + 1)
    return [(x + dx, y + dy) for dy in span for dx in span if dx * dx + dy * dy <= limit]


def cone(x: int, y: int, direction: int, length: int) -> list[tuple[int, int]]:
    """Widens by one tile on each side per step away."""
    dx, dy = DIRECTIONS[direction]
    if dx and dy:
        span = range(1, length + 1)
        return [(x + dx * a, y + dy * b) for a in span for b in span if max(a, b) <= length and abs(a - b) < length]
    tiles = []
    for step in range(1, length + 1):
        for side in range(-(step - 1), step):
            tiles.append((x + dx * step + dy * side, y + dy * step + dx * side))
    return tiles


def line(x: int, y: int, to_x: int, to_y: int, length: int) -> list[tuple[int, int]]:
    """Straight through a tile and on, up to `length` steps."""
    dx, dy = to_x - x, to_y - y
    steps = max(abs(dx), abs(dy))
    if not steps:
        return []
    return [(x + round(dx * i / steps), y + round(dy * i / steps)) for i in range(1, length + 1)]


def visible_tiles(world, x: int, y: int, tiles):
    """The part of an area that is open ground or water in sight of its centre."""
    return [t for t in tiles if world.tiles.inside(*t) and world.tiles.in_sight(x, y, *t)]


# ------------------------------------------------------------------ players


def update_player(world, player: Player) -> None:
    now = world.now
    if player.haste != 1.0 and now >= player.haste_until:
        player.haste = 1.0
    if now >= player.next_regen_at:
        player.next_regen_at = now + 1
        regenerate(world, player)
        ordeals.drain(world, player)
        if player.boosts:
            _end_boosts(player)
        if player.enchanted and now < player.combat_until:
            forge.wear(world, player)
        outfit.tick(world, player)
        achievements.tick(world, player)
        pvp.tick(world, player)
        if player.jailed and time.time() >= player.jailed:
            world.release(player)
            player.events.append((p.E_NOTE, "Your time in jail is over."))
    if player.exercise:
        exercise.tick(world, player)
    if now >= player.next_attack_at and (isinstance(player.target, Monster) or player.target and not pvp.forbids(world, player, player.target)):
        basic_attack(world, player, player.target)


def _end_boosts(player: Player) -> None:
    for kind, (_, until) in list(player.boosts.items()):
        if until <= time.time():
            del player.boosts[kind]
            player.sheet_changed = True
            player.events.append((p.E_NOTE, f"Your {'experience' if kind == 'XP' else kind.lower()} boost is over."))


def regenerate(world, player: Player) -> None:
    growth = (1 + player.level / 20) / 10 * max(0, 1 + player.powers.get("REGEN", 0) / 100)
    before = player.hp
    for i, per_10s in enumerate((player.vocation.hp_regen, player.vocation.mp_regen)):
        player.regen_carry[i] += per_10s * growth
        whole = int(player.regen_carry[i])
        player.regen_carry[i] -= whole
        if i == 0:
            player.hp = min(player.max_hp, player.hp + whole)
        else:
            player.mp = min(player.max_mp, player.mp + whole)
    if player.hp != before:
        world.health_changed(player)


def is_dummy(target: Player | Monster | None) -> bool:
    return isinstance(target, Monster) and target.kind.dummy


def basic_attack(world, player: Player, target: Player | Monster) -> None:
    weapon = player.weapon
    if distance(player.x, player.y, target.x, target.y) > weapon.attack_range:
        return
    if world.is_safe(player.x, player.y) or not world.tiles.in_sight(player.x, player.y, target.x, target.y):
        return
    player.next_attack_at = world.now + rules.ATTACK_INTERVAL / max(0.5, 1 + player.powers.get("SWIFT", 0) / 100)
    if problem := _ammo_missing(world, player):
        player.events.append((p.E_HINT, problem))
        return
    world.turn(player, direction_to(player.x, player.y, target.x, target.y))
    power, element = weapon_power(player), _weapon_element(player)
    if weapon.attack_range > 1:
        world.show(target.x, target.y, p.E_PROJECTILE, player.x, player.y, target.x, target.y, element, weapon.ammo)
    if weapon.ammo and not is_dummy(target):  # out of a dummy they can be pulled again
        items.spend_ammo(world, player)
    if hurt(world, target, power, element, player):
        if weapon.weapon_skill == "MELEE" and "MELEE" not in weapon_skills(player.vocation):
            pass  # only monks learn to fight with their fists
        elif weapon.weapon_skill != "MAGIC":
            train(world, player, weapon.weapon_skill, 1)
        elif is_dummy(target):
            train(world, player, "MAGIC", training.WAND)


def _ammo_missing(world, player: Player) -> str | None:
    missing = player.weapon.ammo and (player.ammo is None or player.ammo.ammo != player.weapon.ammo)
    if missing and not items.reload(world, player):
        return f"Your {player.weapon.name} needs {player.weapon.ammo.lower()}s."
    return None


def _weapon_element(player: Player) -> str:
    return player.ammo.element if player.weapon.ammo else player.weapon.element


def weapon_power(player: Player) -> float:
    weapon = player.weapon
    attack = weapon.attack + (player.ammo.attack if weapon.ammo else 0)
    skill = player.skill(weapon.weapon_skill) + (10 if weapon.weapon_skill == "MAGIC" else 0)
    attribute = ATTRIBUTE_FOR[weapon.weapon_skill]
    return rules.weapon_power(player.level, attack, skill, player.attribute(attribute), player.scale(attribute))


def train(world, player: Player, skill_key: str, tries: float) -> None:
    """Skills grow with use. For MAGIC, `tries` is mana spent."""
    skill = player.skills[skill_key]
    factor = player.vocation.skill_factors.get(skill_key, 2.0)
    rate = world.rate_for(player, "MAGIC" if skill_key == "MAGIC" else "SKILL")
    skill.progress = min(rules.MAX_PROGRESS, skill.progress + round(tries * rate * rules.PROGRESS_UNIT))
    advanced = False
    while (needed := rules.progress_needed(skill_key, skill.level, factor)) <= skill.progress < rules.MAX_PROGRESS:
        skill.progress -= needed
        skill.level += 1
        advanced = True
    if advanced:
        world.show(player.x, player.y, p.E_TEXT, player.x, player.y, f"{'Fist' if skill_key == 'MELEE' else skill_key.title()} {skill.level}")
    player.sheet_changed = True


def tell_learned(player: Player, spells: list[SpellDef]) -> None:
    """Nobody has to teach spells: they come with the level, the class, or a mastered attribute."""
    if spells:
        player.events.append((p.E_NOTE, f"You have learned {' and '.join(spell.name for spell in spells)}."))


def gain_xp(world, player: Player, amount: int) -> None:
    pets.learn(world, player, amount)
    hunt.note(world, player, "xp", amount)
    player.xp += amount
    player.sheet_changed = True
    player.events.append((p.E_XP, amount))
    level = rules.level_for_xp(player.xp)
    world.journal.progress(player, xp=amount, levels=max(0, level - player.level))
    if level == player.level:
        return
    tell_learned(player, [s for s in world.content.spells.values() if player.peak_level < s.level <= level and not s.mastery and knows(player, s)])
    player.level = level
    player.points += max(0, level - player.peak_level) * rules.POINTS_PER_LEVEL
    player.peak_level = max(player.peak_level, level)
    player.recompute()
    player.hp, player.mp = player.max_hp, player.max_mp
    world.health_changed(player)
    world.show(player.x, player.y, p.E_TEXT, player.x, player.y, f"Level {level}!")


def heal(world, target: Player | Monster, amount: float, healer: Player | None = None) -> None:
    healed = min(round(amount), target.max_hp - target.hp)
    target.hp += healed
    if healer and healed > 0:
        bosses.healed(world, healer, target, healed)
        hunt.note(world, healer, "healing", healed)
        if target is not healer:
            healer.active_at = world.now
    world.health_changed(target)
    world.show(target.x, target.y, p.E_HEAL, target.x, target.y, healed)


# ------------------------------------------------------------------- damage


def hurt(world, target: Player | Monster, power: float, element: str, player: Player) -> bool:
    """Returns True if the target lost health."""
    return (hurt_monster if isinstance(target, Monster) else hurt_rival)(world, target, power, element, player)


def caught(world, player: Player, tiles: list[tuple[int, int]]) -> list[Player | Monster]:
    """Everybody on these tiles whom a player can hurt."""
    found: list[Player | Monster] = [world.monster_at[tile] for tile in tiles if tile in world.monster_at]
    if world.pvp != "OFF":
        covered = set(tiles)
        found += [c for c in player.known if c.is_player and (c.x, c.y) in covered and not pvp.forbids(world, player, c)]
    return found


def _sharpened(world, player: Player, target: Player | Monster, power: float) -> tuple[float, bool]:
    """What somebody adds to a blow, with some luck in it, and whether it is critical."""
    critical = world.rng.random() < rules.crit_chance(player.attribute("LUCK")) + player.powers.get("CRIT", 0) / 100
    more = player.powers.get("POWER", 0) + player.powers.get("RAGE", 0) * (1 - player.hp / player.max_hp)
    if target.hp >= target.max_hp:
        more += player.powers.get("OPENING", 0)
    elif target.hp < target.max_hp * ALMOST_DEAD:
        more += player.powers.get("EXECUTE", 0)
    power *= max(0.1, 1 + more / 100) * world.rng.uniform(MIN_ROLL, 1) * (rules.CRIT_MULTIPLIER if critical else 1)
    return power, critical


def _deadly(world, player: Player, target: Player | Monster) -> float:
    if not player.chance("DEADLY", world.rng):
        return 1
    world.show(target.x, target.y, p.E_TEXT, target.x, target.y, "Deadly!")
    return DEADLY


def hurt_rival(world, victim: Player, power: float, element: str, player: Player) -> bool:
    """A player hits another one. Returns True if they lost health."""
    if pvp.forbids(world, player, victim):
        return False
    pvp.struck(world, player, victim)
    player.combat_until = victim.combat_until = world.now + COMBAT_SECONDS
    player.active_at = world.now
    if victim.chance("DODGE", world.rng):
        world.show(victim.x, victim.y, p.E_TEXT, victim.x, victim.y, "Dodged")
        return False
    power, critical = _sharpened(world, player, victim, power)
    power *= _deadly(world, player, victim)
    damage = _what_hurts(victim, power, element)
    for added, percent in player.added_damage.items():
        damage += _what_hurts(victim, power * percent / 100, added)
    damage = _soaked(world, victim, pvp.eased(victim, damage), element)
    victim.hp -= damage
    pvp.wounded(world, victim, player.id, damage)
    world.show(victim.x, victim.y, p.E_HIT, victim.x, victim.y, damage, element, critical)
    hunt.note(world, player, "damage", damage, "elements", element)
    hunt.note(world, victim, "taken", damage)
    _leech(world, player, damage)
    if element == "PHYSICAL" and victim.shield:
        train(world, victim, "SHIELDING", 1)
    if victim.hp > 0:
        world.health_changed(victim)
    else:
        _player_dies(world, victim, player)
    return True


def hurt_monster(world, monster: Monster, power: float, element: str, player: Player) -> bool:
    """Returns True if the monster lost health."""
    if not monster.kind.dummy:
        player.combat_until = world.now + COMBAT_SECONDS
    if monster.returning and "slayer" not in player.modes:
        world.show(monster.x, monster.y, p.E_TEXT, monster.x, monster.y, "Evade")
        return False
    if monster.boss and "slayer" not in player.modes and bosses.guarded(world, monster):
        world.show(monster.x, monster.y, p.E_TEXT, monster.x, monster.y, "Protected")
        return False
    power, critical = _sharpened(world, player, monster, power)
    power *= bestiary.bonus(world, player, monster.kind, "DAMAGE")
    power *= _deadly(world, player, monster)
    damage = _what_lands(monster, power, element)
    for added, percent in player.added_damage.items():
        damage += _what_lands(monster, power * percent / 100, added)
    if monster.kind.dummy:
        training.struck(world, monster, player, max(1, round(damage)), element, critical)
        _leech(world, player, max(1, round(damage)))
        return True
    damage = monster.hp if "slayer" in player.modes else min(monster.hp, max(1, round(damage)))
    monster.hp -= damage
    player.active_at = world.now
    world.show(monster.x, monster.y, p.E_HIT, monster.x, monster.y, damage, element, critical)
    ai.provoke(world, monster, player, damage)
    bosses.struck(world, monster, player, damage)
    hunt.note(world, player, "damage", damage, "elements", element)
    _leech(world, player, damage)
    if monster.hp > 0:
        world.health_changed(monster)
        if monster.phase < len(monster.kind.phases):
            ai.check_phase(world, monster)
        ordeals.hit(world, monster, player)
    elif not ordeals.undying(world, monster, player):
        _monster_dies(world, monster)
    return True


def _what_lands(monster: Monster, power: float, element: str) -> float:
    if element == "PHYSICAL":
        power = rules.mitigate(power, monster.kind.armor)
    return power * (1 - monster.kind.resist.get(element, 0) / 100)


def _leech(world, player: Player, damage: int) -> None:
    if (life := player.powers.get("LIFE_LEECH", 0)) > 0 and player.hp < player.max_hp:
        back = min(player.max_hp - player.hp, max(1, round(damage * life / 100)))
        player.hp += back
        player.leeched[0] += back
        hunt.note(world, player, "healing", back)
        world.health_changed(player)
    if (mana := player.powers.get("MANA_LEECH", 0)) > 0:
        back = min(player.max_mp - player.mp, max(1, round(damage * mana / 100)))
        player.mp += back
        player.leeched[1] += back


def _monster_dies(world, monster: Monster) -> None:
    world.show(monster.x, monster.y, p.E_DEATH, monster.x, monster.y)
    world.legion.fell(monster)
    if monster.run:  # it pays nothing by itself
        pass
    elif monster.boss and monster.summoner is None:
        fighters = bosses.reward(world, monster)
        others = f" and {len(fighters) - 3} more" if len(fighters) > 3 else ""
        world.travel.notify(monster, f"{monster.name} was slain by {', '.join(fighters[:3])}{others}.")
    elif monster.summoner is None:
        strongest = max((i for i in monster.threat if i in world.players), key=monster.threat.get, default=None)
        world.ground.leave_loot(monster, [(world.players[strongest], None, 0)] if strongest else [])
        if strongest:
            world.ground.auto_loot(world.players[strongest], monster.x, monster.y)
    for player, part in party.earnings(world, monster) if monster.summoner is None and not monster.run else ():
        if share := monster.kind.xp * (monster.strain.xp if monster.strain else 1) * part * world.rate_for(player, "XP") * bestiary.bonus(world, player, monster.kind, "XP"):
            gain_xp(world, player, max(1, round(share)))
    if monster.summoner is None:
        fighters = party.helpers(world, monster)
        for player in fighters:
            quests.killed(world, player, monster.kind.key)
            bestiary.killed(world, player, monster)
            hunt.note(world, player, "", 1, "kills", monster.kind.name)
            ordeals.killed(world, player, monster)
        world.echoes.died(monster, fighters)
        world.travel.beaten(monster)
    world.dismiss_minions(monster)
    world.remove(monster)
    world.schedule_respawn(monster)
    if monster.run:
        endurance.fell(world, monster)


def _what_hurts(player: Player, power: float, element: str) -> float:
    """What armor and resistance let through. Armor and shields only stop weapons. Defense works on everything, but half as well against magic."""
    armor = player.armor / 2
    if element == "PHYSICAL":
        armor = player.armor + player.gear_armor + (2 * player.skill("SHIELDING") if player.shield else 0)
    return rules.mitigate(power * (1 - player.resist.get(element, 0) / 100) * (1 - player.powers.get("GUARD", 0) / 100), armor)


def _soaked(world, player: Player, damage: int, element: str) -> int:
    """What is left once servants and mana have taken their part, and never more than they have."""
    damage -= world.legion.shield(player, damage, element)
    if shield := min(player.mp, round(damage * player.powers.get("SHIELD", 0) / 100)):
        player.mp -= shield
        damage -= shield
    return min(player.hp, damage)


def hurt_player(world, player: Player, power: float, element: str, monster: Monster, marked: bool = False) -> None:
    """`marked` is for attacks that could be seen coming."""
    if world.is_safe(player.x, player.y) or player.invisible or "god" in player.modes:
        return
    player.combat_until = world.now + COMBAT_SECONDS
    if player.chance("DODGE", world.rng):
        world.show(player.x, player.y, p.E_TEXT, player.x, player.y, "Dodged")
        return
    times = monster.strain.damage if monster.strain else 1  # of what gets through, or armor would count for less
    times *= bestiary.bonus(world, player, monster.kind, "GUARD") * (world.echoes.strength(monster) if monster.echo else 1)
    times *= ordeals.harder(world, player)
    damage = _soaked(world, player, max(1, round(_what_hurts(player, power, element) * times)), element)
    player.hp -= damage
    if player.hurts:  # by other players: then it counts how much of it was them
        pvp.wounded(world, player, 0, damage)
    hunt.note(world, player, "taken", damage)
    bosses.bled(world, monster, player, damage, marked)
    world.show(player.x, player.y, p.E_HIT, player.x, player.y, damage, element, False)
    if element == "PHYSICAL" and player.shield:
        train(world, player, "SHIELDING", 1)
    if player.hp > 0:
        world.health_changed(player)
        ordeals.hurt(world, player)
    else:
        _player_dies(world, player, monster)


def _player_dies(world, player: Player, killer: Player | Monster) -> None:
    world.show(player.x, player.y, p.E_DEATH, player.x, player.y)
    place = world.where(player.x, player.y)[0]
    lost = 0 if endurance.spares(world, player) else achievements.lost_to_death(world, player)
    xp, outlaw = player.xp, player.skull == "black"
    player.xp -= lost
    before, player.level = player.level, rules.level_for_xp(player.xp)  # points already spent are kept
    if lost:
        world.journal.progress(player, lost_xp=lost, lost_levels=before - player.level)
    if not player.cpu:
        world.journal.death(player, killer.name, place, before, max(0, before - player.level), lost, time.time())
    player.haste, player.combat_until = 1.0, 0.0
    world.legion.dismiss(player)
    player.recompute()
    player.hp, player.mp = (min(pvp.OUTLAW_HP, player.max_hp), 0) if outlaw else (player.max_hp, player.max_mp)
    pvp.fell(world, player, killer, before, xp, lost, place)
    world.teleport(player, *player.town)
    player.events.append((p.E_DIED, killer.name, lost, player.level))
    if mind := world.minds.get(player.id):
        mind.died()


def land_strikes(world) -> None:
    _burn(world)
    due = [strike for strike in world.strikes if world.now >= strike.due]
    if not due:
        return
    world.strikes = [strike for strike in world.strikes if world.now < strike.due]
    for strike in due:
        if strike.caster.id not in world.monsters:
            continue  # killing the caster in time cancels it
        ability = strike.ability
        world.show(*strike.middle, p.E_AREA, ability.element, strike.tiles)
        _hit_ground(world, strike)
        if ability.linger:
            world.fields.append(Field(world.now + ability.linger, world.now, strike))


def _hit_ground(world, strike: Strike, part: float = 1) -> None:
    tiles, ability, caster = set(strike.tiles), strike.ability, strike.caster
    for player in list(world.players.values()):
        if (player.x, player.y) in tiles:
            power = world.rng.randint(*ability.power) * caster.power * part
            hurt_player(world, player, power, ability.element, caster, marked=True)


def _burn(world) -> None:
    """Ground that burns goes out when its time is over or whoever set it alight is dead or gone home."""
    if not world.fields:
        return
    world.fields = [f for f in world.fields if world.now < f.until and f.strike.caster.id in world.monsters and not f.strike.caster.returning]
    for field in world.fields:
        if world.now < field.next_at:
            continue
        if not field.fresh:  # the attack itself has only just hit
            _hit_ground(world, field.strike, LINGERS)
        field.fresh = False
        # Shown again every second, so that whoever arrives sees it as well.
        lasts = min(1.0, field.until - world.now)
        world.show(*field.strike.middle, p.E_FIELD, field.strike.ability.element, field.strike.tiles, round(lasts * 1000))
        field.next_at += 1


# ------------------------------------------------------------------- spells


def knows(player: Player, spell: SpellDef) -> bool:
    return player.vocation.is_a(spell.vocations)


def spoken(world, player: Player, text: str) -> SpellDef | None:
    """The spell of theirs that these words cast."""
    said = text.lower()
    return next((spell for spell in world.content.spells.values() if spell.words and spell.words == said and knows(player, spell)), None)


def cast(world, player: Player, spell: SpellDef, spot: tuple[int, int] | None) -> str | None:
    """Cast a spell, or return the reason it cannot be cast. Nothing is spent on failure."""
    if not knows(player, spell):
        return "You do not know that spell."
    if spell.mastery and (problem := wheel.missing(player.wheel, spell.mastery, player.destiny)):
        return problem
    return perform(world, player, spell, spot)


def _shot(player: Player, spell: SpellDef) -> str:
    """What a spell throws: what the weapon shoots, bones, or "" for something that looks like its element."""
    if spell.scaling == "WEAPON":
        return player.weapon.ammo
    return "BONE" if spell.element == "PHYSICAL" else ""


def _ends(player: Player, spell: SpellDef, tiles: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Where something flies to when a spell goes out from you: the farthest tile of each direction that it covers.
    Blows with a blade or the body throw nothing."""
    if spell.element == "PHYSICAL" and not _shot(player, spell):
        return []
    ends: dict[int, tuple[int, int]] = {}
    for x, y in tiles:
        if (x, y) == (player.x, player.y):
            continue
        # Sixteen directions, so that a wave is a fan and not a single line.
        way = round(math.atan2(y - player.y, x - player.x) / math.tau * 16) % 16
        far = ends.get(way)
        if far is None or math.dist((x, y), (player.x, player.y)) > math.dist(far, (player.x, player.y)):
            ends[way] = (x, y)
    return [end for way, end in sorted(ends.items()) if spell.target == "CONE" or way % 2 == 0]


def perform(world, player: Player, spell: SpellDef, spot: tuple[int, int] | None) -> str | None:
    """A spell, a potion or a rune: the rules are the same, only what it costs is not."""
    now = world.now
    if player.level < spell.level:
        return f"{spell.name} needs level {spell.level}."
    if player.skills["MAGIC"].level < spell.magic:
        return f"{spell.name} needs magic level {spell.magic}."
    if now < max(player.spell_ready.get(spell.id, 0), player.group_ready.get(spell.group, 0)):
        return "Not ready yet."
    mana = 0 if "god" in player.modes else spell.mana
    blood = round(mana * min(100, player.powers.get("BLOOD", 0)) / 100) if spell.group != "POTION" else 0
    if player.mp < mana - blood:
        return "Not enough mana."
    if blood >= player.hp:
        return "Not enough health."
    if spell.effect in ("DAMAGE", "BURST") and world.is_safe(player.x, player.y):
        return "You cannot attack from a safe zone."
    drinker = player
    if spot and spell.group == "POTION" and spot != (player.x, player.y):  # given to somebody else
        drinker = next((c for c in player.known if c.is_player and not c.invisible and (c.x, c.y) == spot), None)
        if drinker is None or spell.effect not in ("HEAL", "MANA"):
            return "You can only use that on yourself." if drinker else "Use it on yourself or on another player."
        if distance(player.x, player.y, *spot) > 1:
            return f"Stand next to {drinker.name} first."
        if drinker.level < spell.level:
            return f"{drinker.name} needs level {spell.level} for that."
    if spell.effect == "HEAL" and spell.group == "POTION" and drinker.hp >= drinker.max_hp:
        return f"{'You are' if drinker is player else drinker.name + ' is'} already at full health."
    if spell.effect == "MANA" and drinker.mp >= drinker.max_mp:
        return f"{'Your' if drinker is player else drinker.name + '’s'} mana is already full."
    if spell.scaling == "WEAPON":
        if spell.range > 1 and player.weapon.attack_range == 1:
            return f"{spell.name} needs a ranged weapon."
        if problem := _ammo_missing(world, player):
            return problem

    # Work out where it lands before paying for it.
    single: Player | Monster | None = None
    x, y = player.x, player.y
    corpses: list = []
    if spell.effect in ("RAISE", "BURST"):
        corpses, problem = world.legion.choose(player, spell)
        if problem:
            return problem
    if spell.target in ("SINGLE", "SPOT", "FRIEND"):
        aimed = player.target
        if spot:
            aimed = world.monster_at.get(spot) if spell.target != "FRIEND" else None
            if aimed is None and spell.target == "SINGLE":
                aimed = next((c for c in player.known if c.is_player and not c.invisible and (c.x, c.y) == spot), None)
            if spell.target == "FRIEND":
                aimed = next((c for c in player.known if c.is_player and not c.invisible and (c.x, c.y) == spot), None)
        if spell.target == "FRIEND":
            single = aimed if isinstance(aimed, Player) else player
        elif isinstance(aimed, Monster):
            single = aimed
        elif isinstance(aimed, Player) and world.pvp != "OFF" and (spell.target == "SINGLE" or not spot):
            if problem := pvp.forbids(world, player, aimed):
                return problem
            single = aimed
        elif not (spot and spell.target == "SPOT"):
            return "Choose a target first."
        x, y = (single.x, single.y) if single else spot
        if distance(player.x, player.y, x, y) > spell.range:
            return "Too far away."
        if not world.tiles.in_sight(player.x, player.y, x, y):
            return "Something is in the way."
        world.turn(player, direction_to(player.x, player.y, x, y))
    elif spell.target == "CONE" and (player.target or spot):
        aim = spot or (player.target.x, player.target.y)
        world.turn(player, direction_to(player.x, player.y, *aim))

    if mana:
        player.mp -= mana - blood
        if blood:
            player.hp -= blood
            world.health_changed(player)
        train(world, player, "MAGIC", mana)
    cooldown = spell.cooldown
    if spell.group != "POTION":
        cooldown *= 1 - min(50, player.powers.get("COOLDOWN", 0)) / 100
    if spell.group != "POTION" and player.chance("CLARITY", world.rng):
        cooldown /= 2
        world.show(player.x, player.y, p.E_TEXT, player.x, player.y, "Clarity")
    player.spell_ready[spell.id] = now + cooldown
    player.group_ready[spell.group] = now + GROUP_COOLDOWN[spell.group]
    player.events.append(
        (p.E_COOLDOWN, spell.id, round(cooldown * 1000), spell.group, round(GROUP_COOLDOWN[spell.group] * 1000))
    )

    if spell.effect == "HASTE":
        player.haste, player.haste_until = 1 / spell.power, now + spell.duration
        world.show(player.x, player.y, p.E_AREA, "HASTE", [(player.x, player.y)])
        return None

    if spell.effect == "RAISE":
        world.legion.wake(player, spell, corpses)
        return None

    if spell.effect == "MANA":
        gained = min(drinker.max_mp - drinker.mp, round(spell.power * world.rng.uniform(0.8, 1)))
        drinker.mp += gained
        world.show(drinker.x, drinker.y, p.E_AREA, "ARCANE", [(drinker.x, drinker.y)])
        world.show(drinker.x, drinker.y, p.E_TEXT, drinker.x, drinker.y, f"+{gained} mana")
        return None

    if spell.scaling == "FLAT":
        power = spell.power
    elif spell.scaling == "WEAPON":
        power = weapon_power(player) * spell.power
        if player.weapon.ammo and not is_dummy(single):
            items.spend_ammo(world, player)
    else:
        power = rules.spell_power(
            spell.power, player.level, player.skill("MAGIC"), player.attribute("INTELLIGENCE"), player.scale("INTELLIGENCE")
        )

    if spell.effect == "BURST":
        world.legion.burst(player, spell, corpses[0], power)
        return None

    if spell.effect == "HEAL":
        power *= max(0, 1 + player.powers.get("HEALING", 0) / 100)
    if spell.target in ("SINGLE", "FRIEND", "SELF"):
        single = single or drinker
        x, y = single.x, single.y
        if single is not player and spell.range > 1:
            world.show(x, y, p.E_PROJECTILE, player.x, player.y, x, y, spell.element, _shot(player, spell))
        else:
            world.show(x, y, p.E_AREA, spell.element, [(x, y)])
        if spell.effect == "HEAL":
            heal(world, single, power * world.rng.uniform(0.8, 1), player)
        else:
            hurt(world, single, power, spell.element, player)
            if spell.raises == "CORPSE" and isinstance(single, Monster) and not single.kind.dummy and (single.x, single.y) not in world.legion.corpses:
                world.legion.leave(single.kind, single.x, single.y)
        return None

    if spell.target == "CONE":
        tiles = cone(x, y, player.direction, spell.size)
    else:
        if spell.target == "SPOT":
            world.show(x, y, p.E_PROJECTILE, player.x, player.y, x, y, spell.element, _shot(player, spell))
        tiles = circle(x, y, spell.size)
    tiles = visible_tiles(world, x, y, tiles)
    if spell.effect == "DAMAGE" and spell.target in ("CONE", "AROUND"):
        for end in _ends(player, spell, tiles):
            world.show(x, y, p.E_PROJECTILE, x, y, *end, spell.element, _shot(player, spell))
    world.show(x, y, p.E_AREA, spell.element, tiles)
    if spell.effect == "HEAL":
        covered = set(tiles)
        for friend in [player, *(c for c in player.known if c.is_player and not c.invisible)]:
            if (friend.x, friend.y) in covered:
                heal(world, friend, power * world.rng.uniform(0.8, 1), player)
    else:
        for target in caught(world, player, tiles):
            if target.is_player or target.id in world.monsters:  # not a minion that vanished with its boss a moment ago
                hurt(world, target, power, spell.element, player)
        if spell.raises in ("BONES", "MAGE"):
            world.legion.wake_all(player, spell, spell.size + 3)
    return None
