"""What monsters decide to do: patrol, chase, keep their distance, flee, cast and go home."""

from . import bosses, combat, training
from . import protocol as p
from .content import AbilityDef
from .creatures import Monster, Player
from .movement import DIRECTIONS, direction_to, distance, find_path, try_step

GIVE_UP_AFTER = 4.0  # seconds without any way to reach the target
CROWD_COST = 4.0  # prefer walking around others to waiting behind them
DIAGONAL_COST = 3.0  # monsters walk straight, and only step diagonally past something that is in the way

DOZE = 5  # seconds from one look to the next while nobody is near


def think(world, m: Monster) -> None:
    if m.kind.dummy:
        training.think(world, m)
        return
    now = world.now
    m.next_think_at = now + 0.1
    if m.returning:
        _go_home(world, m)
        return
    if not m.known and m.target is None:
        # Nobody is watching. Sleep, unless there is something to recover from.
        if (m.x, m.y) != m.home and distance(m.x, m.y, *m.home) > m.spawn.radius or m.hp < m.max_hp:
            give_up(m)
        else:
            m.next_think_at = now + DOZE + m.id % 9 * 0.1  # the world wakes it when somebody comes; not all at the same moment
        return
    if now < m.busy_until:
        return

    _choose_target(world, m)
    target = m.target
    if target is None:
        if m.threat or m.hp < m.max_hp or distance(m.x, m.y, *m.home) > m.spawn.radius + 2:
            give_up(m)
        else:
            _patrol(world, m)
        return
    if distance(m.x, m.y, *m.home) > m.kind.leash_range:
        give_up(m)
        return

    acted = _use_ability(world, m, target)
    if m.id not in world.monsters or m.target is not target:
        return
    if now < m.next_step_at or now < m.busy_until:
        return
    gap = distance(m.x, m.y, target.x, target.y)
    if m.hp < m.max_hp * m.kind.flee_below and m.kind.preferred_range > 1:  # who fights with teeth and claws never backs off
        _step_away(world, m, target)
    elif gap > m.kind.preferred_range or not world.tiles.in_sight(m.x, m.y, target.x, target.y):
        reached = _approach(world, m, target)
        if reached or acted:
            m.unreachable_since = None
        elif m.unreachable_since is None:
            m.unreachable_since = now
        elif now - m.unreachable_since > GIVE_UP_AFTER:
            give_up(m)  # e.g. shot at from across the river
    else:
        m.unreachable_since = None
        if gap < m.kind.preferred_range - 1:
            _step_away(world, m, target)
        else:
            world.turn(m, direction_to(m.x, m.y, target.x, target.y))


# ----------------------------------------------------------------- targets


def _valid(world, m: Monster, player: Player) -> bool:
    return player in m.known and not player.invisible and not world.is_safe(player.x, player.y)


def _choose_target(world, m: Monster) -> None:
    if m.target and not _valid(world, m, m.target):
        m.target = None
    if m.target and world.now < m.next_retarget_at:
        return
    m.next_retarget_at = world.now + m.kind.retarget
    options = [
        c
        for c in m.known
        if _valid(world, m, c)
        and (
            c.id in m.threat
            or distance(m.x, m.y, c.x, c.y) <= m.kind.aggro_range
            and world.tiles.in_sight(m.x, m.y, c.x, c.y)
        )
    ]
    if not options:
        m.target = None
        return
    near = lambda c: (distance(m.x, m.y, c.x, c.y), c.id)  # noqa: E731
    match m.kind.retarget_rule:
        case "HIGHEST_THREAT":
            choice = min(options, key=lambda c: (-m.threat.get(c.id, 0), *near(c)))
        case "LOWEST_HP":
            choice = min(options, key=lambda c: (c.hp, *near(c)))
        case "RANDOM":
            choice = world.rng.choice(sorted(options, key=near))
        case _:
            choice = min(options, key=near)
    if choice is not m.target:
        m.target = choice
        m.path.clear()


def provoke(world, m: Monster, player: Player, damage: float) -> None:
    m.threat[player.id] = m.threat.get(player.id, 0) + damage
    if m.target is None:
        m.target = player
        m.next_retarget_at = world.now + m.kind.retarget
    world.wake(m)


def forget(m: Monster, player: Player) -> None:
    """The player left the game or died: they earn nothing from this monster any more."""
    m.threat.pop(player.id, None)
    if m.target is player:
        m.target = None


def give_up(m: Monster) -> None:
    m.returning = True
    m.target = None
    m.threat.clear()
    m.merits.clear()
    m.path.clear()
    m.unreachable_since = None


# --------------------------------------------------------------- abilities


def _use_ability(world, m: Monster, target: Player) -> bool:
    """Use whatever is ready. Returns True if the target is within reach of an attack."""
    gap = distance(m.x, m.y, target.x, target.y)
    sight = world.tiles.in_sight(m.x, m.y, target.x, target.y)
    in_reach = False
    for ability in m.kind.abilities:
        if ability.kind == "HEAL":
            if m.hp > m.max_hp * 0.6 or m.phase < ability.from_phase:
                continue
        elif m.phase < ability.from_phase or gap > ability.range or not sight:
            continue
        else:
            in_reach = True
        if world.now < m.ability_ready.get(ability, 0):
            continue
        m.ability_ready[ability] = world.now + ability.cooldown
        if world.rng.random() >= ability.chance:
            continue
        _perform(world, m, target, ability)
        break  # one action at a time
    return in_reach


def _perform(world, m: Monster, target: Player, ability: AbilityDef) -> None:
    if ability.kind == "HEAL":
        world.show(m.x, m.y, p.E_AREA, ability.element, [(m.x, m.y)])
        combat.heal(world, m, world.rng.randint(*ability.power) * (m.strain.health if m.strain else 1))
        return
    world.turn(m, direction_to(m.x, m.y, target.x, target.y))
    if ability.kind == "AOE":
        tiles = _area(world, m, target, ability)
        if not tiles:
            return
        middle = (target.x, target.y) if ability.shape == "CIRCLE" else (m.x, m.y)
        world.show(*middle, p.E_WARNING, tiles, round(ability.telegraph * 1000))
        if m.boss and ability.telegraph:
            world.show(m.x, m.y, p.E_CAST, m.id, ability.key.replace("_", " ").capitalize(), round(ability.telegraph * 1000))
        world.strikes.append(combat.Strike(world.now + ability.telegraph, m, ability, tiles, middle))
        m.busy_until = world.now + ability.telegraph
        return
    if ability.kind == "RANGED":
        world.show(target.x, target.y, p.E_PROJECTILE, m.x, m.y, target.x, target.y, ability.element)
    combat.hurt_player(world, target, world.rng.randint(*ability.power) * m.power, ability.element, m)


def _area(world, m: Monster, target: Player, ability: AbilityDef) -> list[tuple[int, int]]:
    """The tiles an area attack covers. The first one is near its middle."""
    x, y = (target.x, target.y) if ability.shape == "CIRCLE" else (m.x, m.y)
    if ability.shape == "EACH":
        marked = [c for c in m.known if _valid(world, m, c) and distance(x, y, c.x, c.y) <= ability.range and world.tiles.in_sight(x, y, c.x, c.y)]
        spots = [combat.visible_tiles(world, c.x, c.y, combat.circle(c.x, c.y, ability.radius)) for c in marked]
        return list(dict.fromkeys(tile for tiles in spots for tile in tiles))
    if ability.shape == "CONE":
        tiles = combat.cone(x, y, m.direction, ability.radius)
    elif ability.shape == "LINE":
        tiles = combat.line(x, y, target.x, target.y, ability.radius)
    elif ability.shape == "CROSS":
        turned = world.rng.randrange(2)  # like a plus or like an X, so that no spot is always safe
        ways = [DIRECTIONS[way] for way in range(turned, 8, 2)]
        tiles = [(x + dx * step, y + dy * step) for dx, dy in ways for step in range(1, ability.radius + 1)]
    elif ability.shape == "RING":
        middle = set(combat.circle(x, y, ability.radius // 2))
        tiles = [tile for tile in combat.circle(x, y, ability.radius) if tile not in middle]
    else:
        tiles = sorted(combat.circle(x, y, ability.radius), key=lambda t: t != (x, y))
    return combat.visible_tiles(world, x, y, tiles)


# ------------------------------------------------------------------ bosses


def check_phase(world, m: Monster) -> None:
    """Call after a monster lost health. A very hard hit can start several phases at once."""
    while m.phase < len(m.kind.phases) and m.hp <= m.max_hp * m.kind.phases[m.phase].below:
        phase = m.kind.phases[m.phase]
        m.phase += 1
        m.power, m.speed = bosses.strength(m)
        world.show(m.x, m.y, p.E_AREA, "PHYSICAL", combat.visible_tiles(world, m.x, m.y, combat.circle(m.x, m.y, 1)))
        if phase.say:
            world.show(m.x, m.y, p.E_TEXT, m.x, m.y, phase.say)
        if phase.summon:
            world.summon(m, phase.summon, phase.amount)
            if phase.guard:
                m.guarded_until = world.now + bosses.GUARD_SECONDS
    bosses.tell(world, m)


def calm(world, m: Monster) -> None:
    """Back to how a boss was before the fight."""
    m.phase, m.power, m.speed = 0, 1.0, 1.0
    if m.boss:
        bosses.forget(m)
        bosses.tell(world, m)
    world.dismiss_minions(m)


# ----------------------------------------------------------------- walking


def _enter(world, m: Monster, direction: int) -> bool:
    tile = try_step(world.tiles, m.x, m.y, direction)
    if tile is None or not world.can_enter_monster(*tile) or world.player_on(*tile):
        return False
    world.move(m, tile, direction, round(m.kind.step_ms / m.speed))
    return True


def _straight(m: Monster, goal: tuple[int, int], reach: int) -> list[int]:
    """The straight steps that bring it closer, best first: it goes on the way it faces for as long as that helps, instead of zigzagging."""
    dx, dy = goal[0] - m.x, goal[1] - m.y
    ways = [(abs(dx), 2 if dx > 0 else 6), (abs(dy), 4 if dy > 0 else 0)]
    return [way for gap, way in sorted(ways, key=lambda it: (it[1] != m.direction, -it[0])) if gap > reach]


def _walk_to(world, m: Monster, goal: tuple[int, int], reach: int) -> bool:
    """One step towards a tile. Returns False only when there is no way there at all."""
    if m.path_goal is None or distance(*m.path_goal, *goal) > 1:
        m.path.clear()
    if not m.path:
        if any(_enter(world, m, way) for way in _straight(m, goal, reach)):
            return True

        def cost(x, y):
            if world.is_safe(x, y):
                return None
            if (x, y) in world.npc_at:
                return None
            return CROWD_COST if (x, y) in world.monster_at else 0

        found = find_path(world.tiles, (m.x, m.y), goal, reach, cost, diagonal=DIAGONAL_COST)
        if found is None:
            m.next_step_at = world.now + 1  # searching is the expensive part, so do not repeat it at once
            return False
        m.path.extend(found)
        m.path_goal = goal
    if m.path:
        if _enter(world, m, m.path[0]):
            m.path.popleft()
        else:
            m.path.clear()  # someone stepped in the way
            m.next_step_at = world.now + 0.3
    return True


def _approach(world, m: Monster, target: Player) -> bool:
    return _walk_to(world, m, (target.x, target.y), max(1, m.kind.preferred_range - 1))


def _step_away(world, m: Monster, target: Player) -> None:
    m.path.clear()

    def score(direction):
        dx, dy = DIRECTIONS[direction]
        x, y = m.x + dx, m.y + dy
        return (x - target.x) ** 2 + (y - target.y) ** 2

    here = (m.x - target.x) ** 2 + (m.y - target.y) ** 2
    for direction in sorted(range(8), key=lambda way: (way % 2, -score(way))):  # straight if there is any way
        if score(direction) > here and _enter(world, m, direction):
            return
    world.turn(m, direction_to(m.x, m.y, target.x, target.y))  # cornered


def _patrol(world, m: Monster) -> None:
    if world.now < m.next_step_at:
        return
    straight, across = [0, 2, 4, 6], [1, 3, 5, 7]
    world.rng.shuffle(straight)
    world.rng.shuffle(across)
    inside = lambda way: distance(m.x + DIRECTIONS[way][0], m.y + DIRECTIONS[way][1], *m.home) <= m.spawn.radius  # noqa: E731
    any(inside(way) and _enter(world, m, way) for way in straight + across)
    m.next_step_at = world.now + world.rng.uniform(1.5, 5)


def _go_home(world, m: Monster) -> None:
    if (m.x, m.y) == m.home or distance(m.x, m.y, *m.home) <= 1 and m.home in world.monster_at:
        m.returning = False
        m.hp = m.max_hp
        calm(world, m)
        world.health_changed(m)
        return
    if world.now >= m.next_step_at and not _walk_to(world, m, m.home, 0) and not m.known:
        # Cut off from home with nobody looking: simply put it back.
        if m.home not in world.monster_at:
            world._place(m, *m.home)
