"""The simulation. Plain synchronous code with no I/O, driven by `tick(now)`."""

import heapq
import random
import time
from collections import Counter, defaultdict, deque

from . import achievements, ai, bestiary, bosses, combat, cpu, endurance, exercise, forge, packs, party, passives, pets, pvp, quests, rules, tree, wheel
from . import protocol as p
from .content import Content, MonsterDef, NpcDef, Rates, SpawnDef, StrainDef, fingerprint
from .creatures import VIEW_X, VIEW_Y, Creature, Echo, Monster, Npc, Player, Servant
from .echoes import Echoes
from .ground import Ground
from .guild import Guilds
from .journal import Journal
from .legion import Legion, limit
from .market import Market
from .movement import DIRECTIONS, distance, step_duration_ms, try_step
from .raids import Raids
from .tilemap import SPAN, Plane, TileMap, off_plane
from .tides import Tides
from .travel import Travel

TICK_SECONDS = 0.05
CHUNK = 16
MAX_QUEUED_MOVES = 3  # absorbs network jitter; anything beyond it is refused
TELEPORT_SEQ = 2**32 - 1  # newer than any move, so the client drops its predictions
NAP = 0.5  # seconds: monsters with nothing to do for longer than this are not even looked at until then
LEECH_SECONDS = 0.6  # how often to show what leech gives back
RESPAWN_CLEARANCE = 5  # monsters never appear closer than this to a player
MAX_MINIONS = 12  # per boss
RECENT_KILLS = 20
MODES = {  # powers for staff, and the permission each one needs
    "ghost": "game.ghost",  # nobody sees them
    "noclip": "game.ghost",  # walls do not stop them
    "god": "game.god",  # nothing hurts them and spells cost nothing
    "slayer": "game.god",  # whatever they hit dies
}


class World:
    def __init__(
        self,
        tiles: Plane | TileMap,  # a single map will do
        content: Content | None = None,
        rng: random.Random | None = None,
        journal: Journal | None = None,
    ):
        self.tiles = tiles
        self.content = content or Content()
        self.rates = Rates()
        self.hunt_prices: tuple = (None, {})  # of what content, and what things cost there, see hunt.py
        self.notices: list[str] = []  # for everyone in the game
        self.announcements: list[str] = []  # likewise, in large letters
        self.kills: deque[dict] = deque(maxlen=RECENT_KILLS)  # of bosses, the latest first
        self.rng = rng or random.Random()
        self.now = 0.0
        self.journal = journal or Journal()
        self.ground = Ground(self)
        self.trades: set = set()
        self.market = Market(self)
        self.guilds = Guilds(self)
        self.npc_at: dict[tuple[int, int], Npc] = {}
        self.players: dict[int, Player] = {}
        self.auto_sell_percent = 80  # of a merchant's price for what is sold where it was found
        self.density = 100  # percent of the monsters that the maps ask for, see crowded
        self.pvp, self.pvp_level = "OFF", 1  # one of pvp.KINDS, and until which level players are left alone
        self.minds: dict[int, cpu.Mind] = {}  # of the players that the computer plays
        self.monsters: dict[int, Monster] = {}
        self.monster_at: dict[tuple[int, int], Monster] = {}
        self.awake: dict[int, Monster] = {}  # the few that may have something to do right now
        self._asleep: list[tuple[float, int]] = []  # a heap of when to look at which of the others again
        self.strikes: list[combat.Strike] = []  # telegraphed areas about to land
        self.fields: list[combat.Field] = []  # and those that go on burning
        self._chunks: defaultdict[tuple[int, int], set[Creature]] = defaultdict(set)
        self._player_chunks: defaultdict[tuple[int, int], set[Player]] = defaultdict(set)  # the players among them
        self._waiting: set[Player] = set()  # players with queued moves
        self._set_zones()
        self.tides = Tides(self)
        self.travel = Travel(self)
        self._next_refresh = 0.0
        self._last_monster_id = 0
        self._passing: list[Monster] = []  # those that leave after a while
        self._respawns: list[tuple[float, SpawnDef]] = [
            (0.0, spawn) for spawn in self._open_spawns() for _ in range(self.crowded(spawn))
        ]
        self._place_npcs(self.content.npcs)
        self.echoes = Echoes(self)
        self.legion = Legion(self)
        self.raids = Raids(self)

    def resume(self, timers: dict[str, list], kills: list[dict], now: float) -> None:
        """Call before the first tick, with what was stored: bosses that were killed stay away for as long as they had left."""
        self.now, wall = now, time.time()
        self.kills.extend(kills)
        waiting = {key: sorted(at for at in due if at > wall) for key, due in timers.items() if key.startswith("boss:")}
        respawns = []
        for due, spawn in self._respawns:
            if spawn.monster.boss and (left := waiting.get(bosses.spot_key(self, spawn))):
                due = now + left.pop(0) - wall
            respawns.append((due, spawn))
        self._respawns = respawns
        self.raids.load(timers)

    def remember_kill(self, kill: dict) -> None:
        self.kills.appendleft(kill)

    def _set_zones(self) -> None:
        def tiles(zones):
            return {(x, y) for x1, y1, x2, y2 in zones for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)}

        self.jail = {tile for tile in tiles(self.content.jails) if self.tiles.walkable(*tile)}
        self._safe = tiles(self.content.safe_zones) | self.jail
        self._places: defaultdict[tuple[int, int], list[str]] = defaultdict(list)  # where quests lead
        for key, zone in self.content.places:
            for tile in tiles([zone]):
                self._places[tile].append(key)

    def _open_spawns(self) -> list[SpawnDef]:
        """Those outside dungeons, which fill their copies themselves."""
        return [spawn for spawn in self.content.spawns if spawn.x // SPAN not in self.travel.dungeons]

    def reload(self, tiles: Plane | TileMap, content: Content) -> None:
        """Switch to edited content without a restart. Monsters that were not edited carry on as they were."""
        self.tiles, self.content = tiles, content
        self._set_zones()
        self.tides.reload()
        self.travel.reload()
        self._fill_spawns()
        self.raids.plan()
        self.echoes.reload()
        self.legion.reload()

        self._place_npcs(content.npcs)
        self.ground.update_kinds(content.items)
        for player in self.players.values():
            for place in player.places:
                for item in place.values():
                    item.kind = content.items.get(item.kind.key, item.kind)
            player.workshop, player.wheel, player.tree = content.workshop, content.wheel, content.tree
            achievements.welcome(self, player)
            player.vocation = content.vocations.get(player.vocation.key, player.vocation)
            player.town = content.towns.get(player.town_id, player.town)
            player.quests_changed |= player.quests.keys()
            player.next_marks_at = 0.0
            player.pets_changed = bool(player.pets)
            player.passives_changed = player.track_changed = True
            packs.tidy(self, player)
            player.recompute()
            passives.tidy(self, player)
            self.set_look(player, player.dressed())
            if self.tides.settle(player.x, player.y) != (player.x, player.y):
                self.teleport(player, player.x, player.y)
            if not tiles.walkable(player.x, player.y) and not self.noclip(player):
                self.teleport(player, *player.town)
            if player.jailed:
                self.lock_up(player, player.jailed)
        for mind in self.minds.values():
            mind.start_over()

    def crowded(self, spawn: SpawnDef) -> int:
        """How many monsters of a spawn there are to be."""
        place = self.content.maps.get(spawn.x // SPAN)
        return rules.crowd(spawn.amount, self.density, spawn.monster.level, spawn.monster.boss, place.kind if place else "")

    def crowd(self, percent: int) -> None:
        if percent != self.density:
            self.density = percent
            self._fill_spawns()

    def _fill_spawns(self) -> None:
        """Lets as many monsters come as there should be, and sends away those that are too many or that nobody asks for any more."""
        wanted: dict[tuple, SpawnDef] = {}  # by fingerprint
        missing: Counter[tuple] = Counter()
        known: dict[MonsterDef, str] = {}
        for spawn in self._open_spawns():
            key = fingerprint(spawn, known)
            wanted[key] = spawn
            missing[key] += self.crowded(spawn)

        for monster in sorted(self.monsters.values(), key=lambda monster: not monster.threat):  # if some have to go, not those in a fight
            if monster.id not in self.monsters:
                continue
            if monster.summoner or monster.once:  # not from the map: stays or goes with its boss, or until somebody kills it
                if not self.tiles.walkable(monster.x, monster.y) or self.is_safe(monster.x, monster.y):
                    self.remove(monster)
                continue
            key = fingerprint(monster.spawn, known)
            if missing[key] > 0 and self.tiles.walkable(monster.x, monster.y) and not self.is_safe(monster.x, monster.y):
                missing[key] -= 1
                monster.spawn, monster.path = wanted[key], deque()
            else:
                self.dismiss_minions(monster)
                self.remove(monster)
        respawns = []
        for due, spawn in self._respawns:  # those already waiting keep their place in the queue
            key = fingerprint(spawn, known)
            if missing[key] > 0:
                missing[key] -= 1
                respawns.append((due, wanted[key]))
        for key, amount in missing.items():
            respawns += [(self.now, wanted[key])] * max(0, amount)
        self._respawns = respawns

    def set_pvp(self, kind: str, level: int) -> None:
        if (kind, level) == (self.pvp, self.pvp_level):
            return
        self.pvp, self.pvp_level = kind, level
        for player in self.players.values():
            player.attackers.clear()
            player.hurts.clear()
            player.white_until = player.locked_until = 0.0
            player.pvp_changed = True
            pvp.settle(self, player)

    def pay_for_auto_sell(self, percent: int) -> None:
        if percent != self.auto_sell_percent:
            self.auto_sell_percent = percent
            for player in self.players.values():
                player.autosell_changed = True

    def _place_npcs(self, wanted: list[NpcDef]) -> None:
        for npc in list(self.npc_at.values()):
            self.remove(npc)
        for kind in wanted:
            self._last_monster_id -= 1
            self.add(Npc(self._last_monster_id, kind))

    def set_look(self, player: Player, look: dict) -> None:
        if look == player.look:
            return
        player.look = look
        self.redraw(player)

    def redraw(self, player: Player) -> None:
        """Their looks, name or title changed: tell everyone who sees them."""
        for other in player.watchers():
            other.show(player)

    # ------------------------------------------------------------ membership

    def add(self, creature: Creature) -> None:
        if isinstance(creature, Player):
            self.travel.come_back(creature)
            if not self.tiles.walkable(creature.x, creature.y):  # the map changed since the last visit
                creature.x, creature.y = creature.town
            self.players[creature.id] = creature
            pvp.settle(self, creature)
            creature.pvp_changed |= self.pvp != "OFF"
            creature.look, creature.look_changed = creature.dressed(), False
            if creature.cpu:
                self.minds[creature.id] = cpu.Mind(self, creature)
                self.journal.unlogged.add(creature.id)
            self.guilds.arrived(creature)
        elif isinstance(creature, Npc):
            self.npc_at[creature.x, creature.y] = creature
        elif isinstance(creature, Echo):
            self.echoes.at[creature.x, creature.y] = creature
        elif isinstance(creature, Servant):
            self.legion.servants[creature.id] = creature
        else:
            self.monsters[creature.id] = self.awake[creature.id] = creature
            self.monster_at[creature.x, creature.y] = creature
        for chunks in self._chunks_of(creature):
            chunks[creature.x // CHUNK, creature.y // CHUNK].add(creature)
        self._refresh_visibility(creature)

    def remove(self, creature: Creature) -> None:
        if isinstance(creature, Player):
            if self.players.pop(creature.id, None) is None:
                return
            self._waiting.discard(creature)
            self.minds.pop(creature.id, None)
            creature.target = None
            forge.remember_wear(self, creature)
            pets.remember(self, creature)
            if creature.book_unsaved:
                bestiary.remember(self, creature)
            party.leave(creature)
            self.guilds.left(creature)
            self.legion.dismiss(creature)
            if creature.trade:
                creature.trade.end("The trade with {} ended.")
        elif isinstance(creature, Npc):
            del self.npc_at[creature.x, creature.y]
        elif isinstance(creature, Echo):
            if self.echoes.at.pop((creature.x, creature.y), None) is None:
                return
        elif isinstance(creature, Servant):
            if self.legion.servants.pop(creature.id, None) is None:
                return
        else:
            if self.monsters.pop(creature.id, None) is None:
                return
            self.awake.pop(creature.id, None)
            del self.monster_at[creature.x, creature.y]
        for chunks in self._chunks_of(creature):
            chunks[creature.x // CHUNK, creature.y // CHUNK].discard(creature)
        for other in list(creature.known):
            other.vanish(creature)
            if isinstance(other, Monster):
                ai.forget(other, creature)
        creature.known.clear()

    def is_safe(self, x: int, y: int) -> bool:
        return (x, y % SPAN) in self._safe  # the same in every copy of a map

    def where(self, x: int, y: int) -> list:
        """The name of the map, and the place on it: what people understand."""
        slot, x, y, _ = off_plane(x, y)
        return [self.content.maps[slot].name if slot in self.content.maps else "", x, y]

    def places_at(self, x: int, y: int) -> list[str]:
        return self._places.get((x, y % SPAN), [])

    # ---------------------------------------------------------------- input

    def queue_move(self, player: Player, seq: int, direction: int) -> None:
        if len(player.moves) >= MAX_QUEUED_MOVES:
            # Faster than anyone can walk. Drop the backlog and put the client
            # back where the server knows it to be.
            player.moves.clear()
            self._waiting.discard(player)
            player.ack = (seq, player.x, player.y)
            return
        player.moves.append((seq, direction))
        self._waiting.add(player)

    def halt(self, player: Player) -> None:
        """Stop walking and attacking, because nobody is at the controls."""
        player.moves.clear()
        self._waiting.discard(player)
        player.target = None

    def set_target(self, player: Player, target_id: int) -> None:
        """Target something in view. Anything else clears the target."""
        found = next((c for c in player.known if c.id == target_id), None)
        player.target = None if found is None or found.invisible or isinstance(found, Npc | Echo | Servant) else found
        if isinstance(player.target, Monster) and player.target.kind.exercise:
            exercise.choose(self, player, player.target)
            player.target = None
        player.sent_target = target_id

    def cast(self, player: Player, spell_id: int, spot: tuple[int, int] | None) -> str | None:
        """Returns why it failed, or None."""
        spell = self.content.spells.get(spell_id)
        return combat.cast(self, player, spell, spot) if spell else "You do not know that spell."

    def spend_points(self, player: Player, attribute: str, amount: int) -> int:
        """Raise an attribute, never past the points available or what all attributes together may have. Returns points spent."""
        spent = 0 if attribute in player.overrides else max(0, min(amount, player.points, rules.room(player.attributes, player.overrides)))
        if spent:
            player.points -= spent
            player.attributes[attribute] += spent
            player.recompute()
        return spent

    def fill_slice(self, player: Player, attribute: str, amount: int) -> str | None:
        """Puts points into a slice of the wheel of destiny, as many as there are and as fit."""
        now = wheel.filled(player.wheel, player.vocation.line, player.destiny)
        if attribute not in now:
            return "Your wheel has no such slice."
        spent = min(amount, wheel.left(player.wheel, player), player.wheel.full - now[attribute])
        if spent <= 0:
            return "This slice is full." if now[attribute] >= player.wheel.full else "You have no points for the wheel left."
        player.destiny = now | {attribute: now[attribute] + spent}
        if player.destiny[attribute] >= player.wheel.full:
            combat.tell_learned(player, [s for s in self.content.spells.values() if s.mastery == attribute and combat.knows(player, s)])
        self._wheel_turned(player)
        return None

    def empty_wheel(self, player: Player) -> str | None:
        """All of its points are free again."""
        if self.now < player.combat_until:
            return "Not while you are fighting."
        player.destiny = {}
        self._wheel_turned(player)
        return None

    def _wheel_turned(self, player: Player) -> None:
        player.recompute()
        self.health_changed(player)
        self.journal.destiny(player)

    # ----------------------------------------------------------------- tick

    def tick(self, now: float) -> None:
        self.now = now
        self.ground.sweep()
        for trade in list(self.trades):
            trade.check()
        combat.land_strikes(self)
        for mind in list(self.minds.values()):
            mind.think()
        for player in list(self._waiting):
            if now < player.next_step_at:
                continue
            seq, direction = player.moves.popleft()
            if not player.moves:
                self._waiting.discard(player)
            player.ack = None
            self._player_step(player, direction)
            player.ack = player.ack or (seq, player.x, player.y)  # stairs have already answered
        for player in list(self.players.values()):
            combat.update_player(self, player)
            if player.look_changed:
                player.look_changed = False
                self.set_look(player, player.dressed())
        self._monsters_think()
        self.legion.tick()
        self._respawn_due()
        self.travel.tick()
        self.tides.tick()
        self.raids.tick()
        self.echoes.tick()
        self.market.tick()
        if now >= self._next_refresh:
            self._next_refresh = now + 1
            self._leave_due()
            bosses.tick(self)
            cpu.gather(self)
            for group in {player.party for player in self.players.values() if player.party}:
                group.refresh()

    def wake(self, monster: Monster, after: float = 0.0) -> None:
        """Call when it has to think earlier than it meant to."""
        monster.next_think_at = min(monster.next_think_at, self.now + after)
        if monster.id in self.monsters:
            self.awake[monster.id] = monster

    def _monsters_think(self) -> None:
        """There are thousands, and nearly all of them sleep because nobody is near."""
        now, asleep = self.now, self._asleep
        while asleep and asleep[0][0] <= now:
            _, id = heapq.heappop(asleep)
            if monster := self.monsters.get(id):
                self.awake[id] = monster
        for monster in [m for m in self.awake.values() if now >= m.next_think_at]:
            if monster.id not in self.monsters:
                continue
            ai.think(self, monster)
            if monster.next_think_at - now > NAP and self.awake.pop(monster.id, None):
                heapq.heappush(asleep, (monster.next_think_at, monster.id))

    def _respawn_due(self) -> None:
        if not any(due <= self.now for due, _ in self._respawns):
            return
        waiting = []
        for due, spawn in self._respawns:
            if self.now < due or not self._try_spawn(spawn):
                waiting.append((max(due, self.now + 1) if self.now >= due else due, spawn))
        self._respawns = waiting

    def _try_spawn(self, spawn: SpawnDef) -> bool:
        x = spawn.x + self.rng.randint(-spawn.radius, spawn.radius)
        y = spawn.y + self.rng.randint(-spawn.radius, spawn.radius)
        if not self.can_enter_monster(x, y):
            return False
        if any(distance(x, y, c.x, c.y) < RESPAWN_CLEARANCE and not c.invisible for c in self.players_near(x, y)):
            return False
        self._last_monster_id -= 1  # negative, so ids never collide with characters
        self._appear(Monster(self._last_monster_id, spawn.monster, spawn, x, y, 0, strain=self._strain(spawn.monster)))
        if spawn.monster.boss:
            self.notices.append(f"{spawn.monster.name} has appeared.")
            self._store_timer(spawn)
        return True

    def _strain(self, kind: MonsterDef) -> StrainDef | None:
        """Now and then an ordinary monster appears as something much worse. The rarest kind is tried first."""
        if kind.boss or not kind.xp:
            return None
        possible = (strain for strain in self.content.strains if kind.level >= strain.from_level)
        return next((s for s in sorted(possible, key=lambda s: s.chance) if self.rng.random() < s.chance), None)

    def _appear(self, monster: Monster) -> None:
        self.add(monster)
        if (strain := monster.strain) is None:
            return
        if strain.lifetime:
            monster.leaves_at = self.now + strain.lifetime
            self._passing.append(monster)
        if strain.announce:
            article = "An" if strain.name[:1] in "AEIOU" else "A"
            self.travel.notify(monster, f"{article} {monster.name} has appeared: {self.where(monster.x, monster.y)[0]}.")

    def _leave_due(self) -> None:
        """Monsters nobody fights make room for others after a while."""
        staying = []
        for monster in self._passing:
            if self.now < monster.leaves_at or monster.threat:
                staying.append(monster)
            elif monster.id in self.monsters:
                self.remove(monster)
                self.schedule_respawn(monster)
        self._passing = [monster for monster in staying if monster.id in self.monsters]

    def populate(self, spawn: SpawnDef, copy: int) -> None:
        """Puts the monsters of a dungeon into one copy of it. They do not come back once they are dead."""
        reach = range(-spawn.radius, spawn.radius + 1)
        spots = [(spawn.x + dx, spawn.y + copy * SPAN + dy) for dx in reach for dy in reach]
        spots = [spot for spot in spots if self.can_enter_monster(*spot)]
        self.rng.shuffle(spots)
        there = SpawnDef(spawn.monster, spawn.x, spawn.y + copy * SPAN, spawn.radius, spawn.amount, spawn.respawn)
        for x, y in spots[: spawn.amount]:
            self._last_monster_id -= 1
            monster = Monster(self._last_monster_id, spawn.monster, there, x, y, 0, strain=self._strain(spawn.monster))
            monster.once = True
            self._appear(monster)

    def waiting_spawns(self) -> list[tuple[float, SpawnDef]]:
        return self._respawns

    def schedule_respawn(self, monster: Monster) -> None:
        if monster.summoner is None and not monster.once:
            self._respawns.append((self.now + self._respawn_time(monster.spawn), monster.spawn))
            if monster.boss:
                self._store_timer(monster.spawn)

    def _respawn_time(self, spawn: SpawnDef) -> float:
        """Events can make it shorter, but not for bosses."""
        return spawn.respawn if spawn.monster.boss else spawn.respawn / max(1.0, self.rate("RESPAWN", 1))

    def hurry_respawns(self) -> None:
        """When an event begins, those who are away already come back sooner, too."""
        self._respawns = [
            (due if spawn.monster.boss else min(due, self.now + self._respawn_time(spawn)), spawn) for due, spawn in self._respawns
        ]

    def _store_timer(self, spawn: SpawnDef) -> None:
        """So that a restart does not bring a boss back early."""
        due = [time.time() + at - self.now for at, waiting in self._respawns if waiting is spawn and at > self.now]
        self.journal.timer(bosses.spot_key(self, spawn), due)

    def bring_back(self, key: str) -> str | None:
        """A boss that is away appears as soon as there is room. Returns its name, or None if none is away."""
        for i, (_, spawn) in enumerate(self._respawns):
            if spawn.monster.boss and bosses.spot_key(self, spawn) == key:
                self._respawns[i] = (self.now, spawn)
                return spawn.monster.name
        return None

    def next_id(self) -> int:
        self._last_monster_id -= 1  # negative, so ids never collide with characters
        return self._last_monster_id

    def appear_once(self, kind: MonsterDef, spawn: SpawnDef, spot: tuple[int, int], strain: StrainDef | None = None) -> Monster:
        """It does not come back once it is dead."""
        self._last_monster_id -= 1
        monster = Monster(self._last_monster_id, kind, spawn, *spot, 0, strain=strain)
        monster.once = True
        self.add(monster)
        return monster

    def summon(self, boss: Monster, key: str, amount: int) -> None:
        """Helpers appear around a boss and go for whoever it is fighting."""
        kind = self.content.monsters.get(key)
        if kind is None:
            return
        boss.minions = [m for m in boss.minions if m.id in self.monsters]
        spots = [t for t in combat.circle(boss.x, boss.y, 2) if self.can_enter_monster(*t) and not self.player_on(*t)]
        self.rng.shuffle(spots)
        for x, y in spots[: min(amount, MAX_MINIONS - len(boss.minions))]:
            self._last_monster_id -= 1
            minion = Monster(self._last_monster_id, kind, SpawnDef(kind, x, y, 2, 1, 0), x, y, 0, summoner=boss)
            boss.minions.append(minion)
            self.add(minion)
            if boss.target:
                ai.provoke(self, minion, boss.target, 1)

    def dismiss_minions(self, boss: Monster) -> None:
        for minion in boss.minions:
            self.remove(minion)
        boss.minions = []

    # ------------------------------------------------------------- movement

    def can_enter_monster(self, x: int, y: int) -> bool:
        free = (x, y) not in self.monster_at and (x, y) not in self.npc_at and (x, y) not in self.echoes.at
        return free and self.tiles.walkable(x, y) and not self.is_safe(x, y)

    def player_on(self, x: int, y: int) -> bool:
        return any(c.x == x and c.y == y for c in self._player_chunks.get((x // CHUNK, y // CHUNK), ()))

    def _player_step(self, player: Player, direction: int) -> None:
        if self.noclip(player):
            dx, dy = DIRECTIONS[direction]
            x, y = player.x + dx, player.y + dy
            target = (x, y) if self.tiles.inside(x, y) else None
        else:
            target = try_step(self.tiles, player.x, player.y, direction)
            # Monsters and townspeople block the way; other players do not, so nobody can be boxed in on purpose.
            if target in self.monster_at or target in self.npc_at:
                target = None
        if target and (problem := pvp.locked(self, player, *target)):
            player.events.append((p.E_HINT, problem))
            target = None
        if target is None or player.jailed and self.jail and target not in self.jail:
            self.turn(player, direction)
            return
        self.move(player, target, direction, player.step_ms())
        self.echoes.stepped(player)
        self.travel.arrived(player)

    def turn(self, creature: Creature, direction: int | None) -> None:
        if direction is None or direction == creature.direction:
            return
        creature.direction = direction
        for other in creature.watchers():
            other.turned[creature.id] = direction

    def move(self, creature: Creature, target: tuple[int, int], direction: int, step_ms: int) -> None:
        """Take one step onto a tile already checked to be free."""
        creature.direction = direction
        duration = step_duration_ms(direction, step_ms)
        # Count from when the step was due, not from this tick, so rounding to
        # ticks never slows anyone down. At most one tick is ever credited.
        creature.next_step_at = max(creature.next_step_at, self.now - TICK_SECONDS) + duration / 1000
        before = set(creature.known)
        self._place(creature, *target)
        event = (creature.id, creature.x, creature.y, direction, duration)
        for other in creature.watchers():
            if other in before:
                other.turned.pop(creature.id, None)
                other.moved[creature.id] = event

    def teleport(self, player: Player, x: int, y: int) -> None:
        # Leave and come back, so nobody sees a glide across the map.
        x, y = self.tides.settle(x, y)
        for other in list(player.known):
            other.vanish(player)
            player.vanish(other)
            if isinstance(other, Monster):
                ai.forget(other, player)
        self.halt(player)
        self._place(player, x, y)
        player.ack = (TELEPORT_SEQ, x, y)
        endurance.moved(self, player)

    # ----------------------------------------------------------------- staff

    @staticmethod
    def noclip(player: Player) -> bool:
        return "noclip" in player.modes

    def set_mode(self, player: Player, mode: str, on: bool) -> None:
        if on == (mode in player.modes):
            return
        player.modes_changed = True
        if mode == "ghost" and on:
            if player.trade:
                player.trade.end("The trade with {} ended.")
            for other in player.known:
                if other.is_player:
                    other.hide(player)
                elif isinstance(other, Monster):
                    ai.forget(other, player)
        (player.modes.add if on else player.modes.discard)(mode)
        if mode == "ghost" and not on:
            self.redraw(player)
        if mode == "noclip" and not on and not self.tiles.walkable(player.x, player.y):
            self.teleport(player, *(self.open_tile(player.x, player.y) or player.town))

    def open_tile(self, x: int, y: int, reach: int = 12) -> tuple[int, int] | None:
        """The free tile closest to a spot, or None if there is none nearby."""
        spots = ((x + dx, y + dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1))
        free = [t for t in spots if self.tiles.walkable(*t) and t not in self.monster_at and t not in self.npc_at]
        return min(free, key=lambda t: ((t[0] - x) ** 2 + (t[1] - y) ** 2, t), default=None)

    def conjure(self, kind: MonsterDef, x: int, y: int, amount: int, strain: StrainDef | None = None) -> int:
        """Monsters that appear once, around a spot. They stay until somebody kills them. Returns how many fit."""
        spots = [t for t in combat.circle(x, y, 4) if self.can_enter_monster(*t) and not self.player_on(*t)]
        self.rng.shuffle(spots)
        for spot in spots[:amount]:
            self.appear_once(kind, SpawnDef(kind, x, y, 4, 1, 0), spot, strain)
        if kind.boss and spots:
            self.notices.append(f"{kind.name} has appeared.")
        return min(amount, len(spots))

    def lock_up(self, player: Player, until: float) -> None:
        """Keep somebody in jail until a moment by the clock on the wall."""
        player.jailed = until
        if self.jail and (player.x, player.y) not in self.jail:
            for mode in list(player.modes):
                self.set_mode(player, mode, False)
            self.teleport(player, *self.rng.choice(sorted(self.jail)))

    def release(self, player: Player) -> None:
        player.jailed = 0.0
        if (player.x, player.y) in self.jail:
            self.teleport(player, *player.town)

    def _place(self, creature: Creature, x: int, y: int) -> None:
        old_chunk = creature.x // CHUNK, creature.y // CHUNK
        if isinstance(creature, Monster):
            del self.monster_at[creature.x, creature.y]
            self.monster_at[x, y] = creature
        creature.x, creature.y = x, y
        new_chunk = x // CHUNK, y // CHUNK
        if old_chunk != new_chunk:
            for chunks in self._chunks_of(creature):
                chunks[old_chunk].discard(creature)
                chunks[new_chunk].add(creature)
        self._refresh_visibility(creature)

    def jump(self, monster: Monster, x: int, y: int) -> None:
        """Puts a monster somewhere else at once, so that nobody sees it glide there. It still knows whom it hates."""
        hunters = [other for other in monster.known if other.is_player and other.target is monster]
        for other in list(monster.known):
            other.vanish(monster)
            monster.vanish(other)
        self._place(monster, x, y)
        for player in hunters:
            if monster in player.known:
                player.target, player.sent_target = monster, 0  # to be told again, because their client has just lost it
        self.wake(monster)

    # ------------------------------------------------------------ visibility

    def _refresh_visibility(self, creature: Creature) -> None:
        # Monsters do not need to know about each other.
        visible = self._in_view(self._chunks if creature.is_player else self._player_chunks, creature.x, creature.y)
        visible.discard(creature)
        if visible != creature.known:
            for other in creature.known - visible:
                creature.vanish(other)
                other.vanish(creature)
            for other in visible - creature.known:
                creature.appear(other)
                other.appear(creature)
                if other.id in self.monsters and creature.id not in self.monsters:
                    self.wake(other, other.id % 10 / 10)  # it takes a moment to notice
        if isinstance(creature, Player):
            self.ground.look_around(creature)
            if (creature.x, creature.y % SPAN) in self._places:
                quests.explored(self, creature)

    def _chunks_of(self, creature: Creature) -> tuple:
        return (self._chunks, self._player_chunks) if creature.is_player else (self._chunks,)

    @staticmethod
    def _in_view(chunks, x: int, y: int) -> set:
        """Runs for every step anybody takes, more often than anything else, so it is written for speed."""
        left, right, top, bottom = x - VIEW_X, x + VIEW_X, y - VIEW_Y, y + VIEW_Y
        near = [
            here
            for cx in range(left // CHUNK, right // CHUNK + 1)
            for cy in range(top // CHUNK, bottom // CHUNK + 1)
            if (here := chunks.get((cx, cy)))
        ]
        return {c for here in near for c in here if left <= c.x <= right and top <= c.y <= bottom}

    def players_near(self, x: int, y: int) -> list[Player]:
        """Players whose screen shows this tile."""
        return list(self._in_view(self._player_chunks, x, y))

    def show(self, x: int, y: int, *event) -> None:
        for player in self.players_near(x, y):
            player.events.append(event)

    def health_changed(self, creature: Creature) -> None:
        permille = creature.health_permille()
        for other in creature.watchers():
            other.health[creature.id] = permille

    # ---------------------------------------------------------------- output

    def rate(self, kind: str, level: int) -> float:
        return self.rates.get(kind, level, time.time())

    def rate_for(self, player: Player, kind: str) -> float:
        """With what they bought in the store and what their VIP level gives."""
        percent, until = player.boosts.get(kind, (0, 0.0))
        boost = 1 + percent / 100 if percent and time.time() < until else 1
        return round(self.rate(kind, player.level) * boost * achievements.boost(self, player, kind), 4)

    def take_update(self, player: Player) -> dict | None:
        """Everything that changed for this player since the last call."""
        update = {}
        if player.ack:
            update["a"], player.ack = player.ack, None
        if any(player.leeched) and self.now >= player.next_leech_at:  # one spell can hit many at once, so they are added up
            player.next_leech_at = self.now + LEECH_SECONDS
            player.events.append((p.E_LEECH, *player.leeched))
            player.leeched = [0, 0]
        if player.events:
            update["e"], player.events = player.events, []
        if player.gone:
            update["g"], player.gone = list(player.gone), set()
        if player.spawned:
            update["s"], player.spawned = list(player.spawned.values()), {}
        if player.moved:
            update["m"], player.moved = list(player.moved.values()), {}
        if player.turned:
            update["d"], player.turned = list(player.turned.items()), {}
        if player.health:
            update["h"], player.health = list(player.health.items()), {}
        vitals = (player.hp, player.max_hp, player.mp, player.max_mp, player.step_ms(), self.is_safe(player.x, player.y))
        if vitals != player.sent_vitals:
            update["v"] = player.sent_vitals = vitals
        if player.look != player.sent_look:  # others are told by `redraw`
            update["z"] = player.sent_look = player.look
        target = player.target.id if player.target else 0
        if target != player.sent_target:
            update["t"] = player.sent_target = target
        if player.pvp_changed:
            player.pvp_changed = False
            update["x"] = pvp.describe(self, player)
        if player.modes_changed:
            player.modes_changed = False
            update["f"] = sorted(player.modes), player.may
        if player.sheet_changed:
            player.sheet_changed = False
            update["c"] = self._sheet(player)
        if player.items_changed:
            update["i"] = [item.describe() if item else (key,) for key, item in player.items_changed.items()]
            player.items_changed = {}
        if player.purse_changed:
            player.purse_changed = False
            update["w"] = player.gold, player.bank, player.crowns
        if player.quests_changed:
            update["q"] = [(key, quests.describe(self, player, key)) for key in player.quests_changed]
            player.quests_changed = set()
        if self.now >= player.next_marks_at:
            player.next_marks_at = self.now + 2
            if (marks := quests.marks(self, player)) != player.marks:
                player.marks = marks
                update["n"] = list(marks.items())
        if player.party_changed:
            player.party_changed = False
            update["p"] = player.party.summary() if player.party else None
        if player.guild_changed:
            player.guild_changed = False
            update["u"] = self.guilds.describe(player)
        if player.passives_changed:
            player.passives_changed = False
            update["y"] = tree.describe(player)
        if player.pets_changed:
            player.pets_changed = False
            update["k"] = pets.describe(player)
        if player.piles_changed and (piles := self.ground.take_changes(player)):
            update["l"] = piles
        if player.looking_changed:
            player.looking_changed = False
            things = self.ground.contents(player, player.looking) if player.looking else []
            if not things:
                player.looking = None
            update["o"] = [*player.looking, things] if player.looking else None
        return update or None

    def _sheet(self, player: Player) -> dict:
        factors = player.vocation.skill_factors
        return {
            "level": player.level,
            "class": player.vocation.name,
            "ascension": player.ascension,
            "xp": player.xp,
            "xp_from": rules.xp_for_level(player.level),
            "xp_to": rules.xp_for_level(player.level + 1),
            "points": min(player.points, rules.room(player.attributes, player.overrides)),  # only those that can still be spent
            "passives": tree.points(player.tree, player),
            "wheel": [player.destiny.get(key, 0) for key in rules.ATTRIBUTES],
            "wheel_points": wheel.left(player.wheel, player),
            "attributes": [player.attributes[key] for key in rules.ATTRIBUTES],
            "bonuses": [player.bonuses.get(key, 0) for key in rules.ATTRIBUTES],
            "armor": player.gear_armor,
            "resist": player.resist,
            "scaling": [player.scale(key) for key in rules.ATTRIBUTES],
            "skills": [
                (skill.level, skill.progress * 100 // rules.progress_needed(key, skill.level, factors.get(key, 2.0)))
                for key, skill in player.skills.items()
            ],
            "skill_bonuses": [player.skill_bonuses.get(key, 0) for key in player.skills],
            "powers": player.powers,
            "added": player.added_damage,
            "rates": [self.rate_for(player, kind) for kind in ("XP", "SKILL", "MAGIC", "LOOT")],
            "boosts": player.boosts,
            "servants": limit(player),
            "exercise": player.exercise.kind.key if player.exercise else "",
            "vip": [player.vip, achievements.perks(self, player).xp],
        }
