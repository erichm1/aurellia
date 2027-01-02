"""Players that the computer plays: they hunt, loot, heal, shop, learn and get stronger, one of each class.

They are ordinary characters under the same rules as everybody else and use the
same doors: steps, spells, shops. A mind only decides. It keeps out of the way
of people: it leaves their monsters and their loot alone, hunts elsewhere, and
never trades, joins their groups or fights bosses. It never attacks a player first,
but it hits back, and its friends help it.

Those of about the same level are one group that shares experience. The first one leads:
it chooses a hunting ground that suits even the weakest, the others go where it goes,
help each other, and shop at the same time. Whoever is far below the others, such as a
newcomer, hunts alone until they have caught up.
"""

import heapq
from collections import defaultdict, deque

from . import combat, items, packs, party, passives, pvp, quests, rules, wheel
from . import tree as web
from .content import SLOTS, ItemDef, NpcDef, SpawnDef
from .creatures import Monster, Player
from .gear import AMMO, ATTRIBUTE_FOR, BAG, MAIN_HAND, WORN, Item, improved, unusable
from .movement import DIAGONAL_FACTOR, distance, find_path, try_step
from .tilemap import SPAN

TITLE = "CPU"  # in front of their names, so that nobody takes them for a person

THINK = (0.12, 0.25)  # seconds between two thoughts; people are not faster either
SIGHT = 9  # how far away it looks for something to fight or pick up
SEARCH = 100  # tiles a mind may look at in one thought while it looks for a way
ROUND = 22  # monsters this close together are one hunting ground
STAY = (600, 1200)  # seconds in one hunting ground
BORED = 45  # seconds without a fight until it looks for a better one
BRAVER = 900  # seconds without dying until it dares more again
STUCK = 8  # seconds without getting anywhere
TOGETHER = 12  # tiles from the leader at most
LAG = 20  # when one of the others is further behind than this, the leader waits
PATIENCE = 240  # seconds that it does
FORGET = 60  # seconds until it tries again what did not work
TRIP_PAUSE = 180  # seconds between two trips to town, unless the backpack is full
JOIN, STAY_IN = 2 / 3, 1 / 2  # of the level of the highest: who may join a group (as for shared experience), and who may stay
BEGINNERS = 20  # up to this level, all can hunt together
COUNT_PAUSE = 2.0  # seconds from one look at what it lacks to the next

HEAL_AT, MANA_AT, FLEE_AT = 0.6, 0.35, 0.3  # of health and mana
RESTED = 0.85
MOVING = 300  # how many steps further away another map counts as, because all have to get there
POTIONS, AMMUNITION = 20, 200  # what it likes to carry
PLENTY = 200  # potions of a kind: whatever it finds beyond that is for the shop
FEW_SHOTS = 30  # with fewer than this it goes to buy more
HOPELESS = 1.5  # times its level: from a player that much stronger it runs away
NODES_AT_ONCE = 3  # of the passive tree: finding the next one takes a moment
SHARES = (("", 5), ("VITALITY", 3), ("DEFENSE", 1))  # how it spreads attribute points; "" is what its weapon needs


def search(world, start: tuple[int, int], goal: tuple[int, int], reach: int, avoid: set):
    """A generator that finds the way across a whole map without ever holding up the game: it yields None
    after every few tiles, and at last the directions, or an empty list if there is no way."""

    goal_x, goal_y = goal
    if (part := world.tiles.part(*start)) is None:
        yield []
        return
    around, left, top = part
    came, best = {}, {start: 0.0}
    queue, done, looked = [(0, start)], set(), 0
    while queue:
        _, here = heapq.heappop(queue)
        if here in done:
            continue
        done.add(here)
        if distance(*here, goal_x, goal_y) <= reach:
            path = []
            while here != start:
                here, direction = came[here]
                path.append(direction)
            yield path[::-1]
            return
        looked += 1
        if looked % SEARCH == 0:
            yield None
        x, y = here
        so_far = best[here]
        for direction, dx, dy in around.steps(x - left, y - top):
            there = x + dx, y + dy
            if there in done or there in avoid and there != goal:
                continue
            price = so_far + (DIAGONAL_FACTOR if direction % 2 else 1)
            if price < best.get(there, float("inf")):
                best[there], came[there] = price, (here, direction)
                across, down = abs(there[0] - goal_x), abs(there[1] - goal_y)  # written out, because it runs for every tile
                left_to_go = (across if across > down else down) - reach
                heapq.heappush(queue, (price + left_to_go if left_to_go > 0 else price, there))
    yield []


def _alike(players: list[Player], part: float) -> bool:
    """Whether they can hunt together: the weakest decides where, and has to be able to get there."""
    levels = [player.level for player in players]
    return max(levels) <= BEGINNERS or min(levels) >= max(levels) * part


def gather(world) -> None:
    """Whoever of them is in no group joins others of about their level, and leaves those who have grown far above them. Call now and then."""
    players = [mind.me for mind in world.minds.values()]
    for group in {id(player.party): player.party for player in players if player.party}.values():
        if not _alike(group.members, STAY_IN):
            weakest = min(group.members, key=lambda member: member.level)
            party.leave(weakest)
            world.minds[weakest.id].start_over()  # what the others were after is too hard for them
    for player in players:
        if player.party:
            continue
        fitting = [
            other for other in players
            if other is not player and _alike([player, *(other.party.members if other.party else [other])], JOIN)
            and (other.party is None or len(other.party.members) < party.MOST_MEMBERS)
        ]  # fmt: skip
        if fitting:
            other = min(fitting, key=lambda one: one.party is None)  # rather a group than somebody alone
            group = other.party or party.Party(world, player)
            group.shared = True
            party.join(group, player if player.party is None else other)


class Mind:
    def __init__(self, world, me: Player):
        self.world, self.me = world, me
        self.next_thought = 0.0
        self.path_from = self.enemy_since = self.enemy_hp = None
        self.courage = 0  # lower after dying, so that it picks something easier
        self.start_over()

    def start_over(self) -> None:
        """Also when the world was edited: whatever it had in mind may not exist any more."""
        self.path: deque[int] = deque()
        self.path_to = None
        self.searching = None
        self.ground: list[SpawnDef] = []
        self.leave_at = self.came_at = 0.0
        self.together_at = self.world.now  # when nobody was far behind
        self.fought_at = self.world.now
        self.braver_at = self.world.now + BRAVER
        self.stops: deque[tuple[int, int]] = deque()
        self.meeting: tuple[int, int] | None = None  # where it goes to be with the leader again
        self.errands: list[NpcDef] | None = None  # whom to see in town; None while not on a trip
        self.trip_after = 0.0
        self.counts_at = 0.0  # when it looks again at whether it needs anything from town
        self.resting = False
        self.useless: dict = {}  # places and monsters that did not work out, and until when
        self.last_place, self.last_moved = None, self.world.now
        self.gear_at = 0.0
        self.learned: tuple[int, int] | None = None  # the tree, and how much of it it had, when there was nothing left to learn
        kinds = (self.world.content.items.get(key) for key, _ in self._beginning().starting_items)
        weapon = next((kind for kind in kinds if kind and kind.slot == "MAIN_HAND"), None)
        self.shoots = weapon.ammo if weapon else ""  # other bows and crossbows would need other ammunition
        self.skill = weapon.weapon_skill if weapon else "MELEE"  # it sticks to what its class begins with
        self.two_handed = bool(weapon and weapon.two_handed)

    def died(self) -> None:
        self.courage = max(-self.me.level // 2, self.courage - 2)
        self.start_over()
        chief = self._chief()
        if any(spawn.monster.level > self._strongest() + 3 for spawn in chief.ground):
            chief.ground = []  # too hard for one of them is too hard for all

    def _band(self) -> list["Mind"]:
        """Everybody in its group, the leader first, itself included."""
        group = self.me.party
        return [self.world.minds[player.id] for player in group.members if player.id in self.world.minds] if group else [self]

    def _chief(self) -> "Mind":
        return self._band()[0]

    def _beginning(self):
        """The class it had before any promotion."""
        vocations = self.world.content.vocations
        found = self.me.vocation
        while found.promotes_from in vocations:
            found = vocations[found.promotes_from]
        return found

    # -------------------------------------------------------------- thinking

    def think(self) -> None:
        world, me = self.world, self.me
        if world.now < self.next_thought:
            return
        self.next_thought = world.now + world.rng.uniform(*THINK)
        if me.jailed:
            return
        self.useless = {what: until for what, until in self.useless.items() if until > world.now}
        self._look_after_itself()
        if self._step_out_of_danger():
            return
        if not (self._flee() or self._fight() or self._loot() or self._town()):
            self._hunt()

    def _look_after_itself(self) -> None:
        world, me = self.world, self.me
        if me.hp < me.max_hp * (RESTED if self.resting else HEAL_AT) and not self._cast("HEAL"):
            self._drink("HEAL", me.max_hp - me.hp)
        elif hurt := [mind.me for mind in self._band() if mind is not self and mind.me.hp < mind.me.max_hp * HEAL_AT]:
            self._help(min(hurt, key=lambda friend: friend.hp / friend.max_hp))
        self._wake_the_dead()
        if me.mp < me.max_mp * MANA_AT:
            self._drink("MANA", me.max_mp - me.mp)
        if world.now >= self.braver_at:
            self.courage, self.braver_at = min(3, self.courage + 1), world.now + BRAVER
        if world.now >= self.gear_at:
            self.gear_at = world.now + 5
            self._grow()
            self._dress()

    def _wake_the_dead(self) -> None:
        """A necromancer never lets a corpse lie as long as there is room for another servant."""
        world, me = self.world, self.me
        if world.legion.corpses and world.legion.wants(me) and not world.is_safe(me.x, me.y):
            self._cast("RAISE")

    def _help(self, friend: Player) -> None:
        me = self.me
        if friend not in me.known:
            return
        for spell in self._spells("HEAL"):
            reaches = spell.target == "FRIEND" or spell.target == "AROUND" and distance(me.x, me.y, friend.x, friend.y) <= spell.size
            if reaches and combat.cast(self.world, me, spell, (friend.x, friend.y) if spell.target == "FRIEND" else None) is None:
                return

    def _drink(self, effect: str, missing: int) -> None:
        potions = [i.kind for i in self.me.places[BAG].values() if i.kind.kind == "POTION" and i.kind.use.effect == effect]
        if potions:
            enough = [kind for kind in potions if kind.use.power >= missing] or [max(potions, key=lambda kind: kind.use.power)]
            items.use(self.world, self.me, min(enough, key=lambda kind: kind.use.power).key, None)

    def _spells(self, effect: str):
        me = self.me
        known = [s for s in self.world.content.spells.values() if s.effect == effect and s.level <= me.level and combat.knows(me, s)]
        return sorted(known, key=lambda spell: -spell.level)

    def _cast(self, effect: str) -> bool:
        return any(combat.cast(self.world, self.me, spell, None) is None for spell in self._spells(effect) if spell.target != "SPOT")

    # -------------------------------------------------------------- learning

    def _grow(self) -> None:
        """Spends what new levels have brought."""
        world, me = self.world, self.me
        main = ATTRIBUTE_FOR[self.skill]
        while me.points > 0:
            wanted = min(SHARES, key=lambda share: me.attributes[share[0] or main] / share[1])
            if not world.spend_points(me, wanted[0] or main, min(5, me.points)):
                break  # at the cap
        for part in sorted(wheel.slices(me.wheel, me.vocation.line), key=lambda part: part.attribute != main):
            if wheel.left(me.wheel, me) and me.destiny.get(part.attribute, 0) < me.wheel.full:
                world.fill_slice(me, part.attribute, me.wheel.full)
        for _ in range(NODES_AT_ONCE):
            if web.left(world.content.tree, me) <= 0 or self.learned == (id(world.content.tree), len(me.passives)):
                break
            if not (step := self._next_node()):
                self.learned = id(world.content.tree), len(me.passives)  # it has all it wants: no need to go through the whole tree again
                break
            if passives.act(world, me, "learn", [step], ""):
                break

    def _next_node(self) -> tuple[int, int | None] | None:
        """The first step towards the nearest notable it does not have. Keystones change too much to take one blindly."""
        tree, me = self.world.content.tree, self.me
        first = web.start(tree, me)
        if first is None:
            return None
        queue, seen = deque((id, None) for id in (first, *me.passives)), {first, *me.passives}
        while queue:
            here, step = queue.popleft()
            for near in sorted(tree.links.get(here, ())):
                if near in seen or tree.nodes[near].kind in ("START", "KEYSTONE", "SOCKET"):
                    continue
                seen.add(near)
                if tree.nodes[near].kind == "NOTABLE":
                    id = near if step is None else step
                    attribute = rules.ATTRIBUTES.index(ATTRIBUTE_FOR[self.skill])
                    return id, attribute if tree.nodes[id].kind == "ATTRIBUTE" else None
                queue.append((near, near if step is None else step))
        return None

    # ------------------------------------------------------------- equipment

    def _worth(self, kind: ItemDef) -> float:
        """How good something is to wear, 0 if it is of no use."""
        me = self.me
        if not kind.slot or unusable(me.level, me.vocation, kind):
            return 0
        value = kind.armor * 3 + kind.attack * 3 + sum(kind.bonuses.values()) + sum(kind.resist.values()) / 2 + kind.room * 2
        if kind.slot == "MAIN_HAND":
            fits = (kind.weapon_skill, kind.two_handed, kind.ammo) == (self.skill, self.two_handed, self.shoots)
            return value if fits else 0
        if kind.slot == "AMMO":
            return value if kind.ammo and kind.ammo == self.shoots else 0
        return 0 if kind.slot == "OFF_HAND" and self.two_handed else value

    def _wearing(self, slot: str) -> float:
        item = self.me.places[WORN].get(SLOTS.index(slot))
        return self._worth(improved(item, self.me.workshop)) if item else 0

    def _dress(self) -> None:
        world, me = self.world, self.me
        out_of_shots = self._ammunition() == 0
        if out_of_shots and me.weapon.ammo and me.gold < self._price_of_shots(FEW_SHOTS):  # too poor to shoot: with bare hands until it has some gold
            if free := items.free_slots(me):
                items.move(world, me, me.places[WORN][MAIN_HAND].id, BAG, free[0], 0)
        for item in packs.carried(me):
            if not item.kind.slot or items.find(me, item.id) is not item or out_of_shots and item.kind.ammo:
                continue
            worth, worn = self._worth(improved(item, me.workshop)), me.places[WORN].get(SLOTS.index(item.kind.slot))
            more_of_it = worn and worn.kind is item.kind and item.kind.stack > 1 and worn.quantity <= item.kind.stack // 2
            if worth > self._wearing(item.kind.slot) or worth and more_of_it:
                items.move(world, me, item.id, WORN, SLOTS.index(item.kind.slot), 0)

    def _ammunition(self) -> int:
        """How many shots are left. Plenty if the weapon needs none."""
        me = self.me
        if not self.shoots:
            return 10**6
        carried = [*me.places[BAG].values(), *filter(None, [me.places[WORN].get(AMMO)])]
        return sum(item.quantity for item in carried if item.kind.ammo == self.shoots and item.kind.slot == "AMMO")

    def _keeps(self, item: Item) -> bool:
        kind = item.kind
        if kind.kind == "POTION":
            others = sum(i.quantity for i in self.me.places[BAG].values() if i is not item and self._real(i.kind) and i.kind.use.effect == kind.use.effect)
            return self._real(kind) and others < PLENTY
        return bool(kind.slot == "AMMO" and self._worth(kind)) or self._worth(improved(item, self.me.workshop)) > self._wearing(kind.slot or "HEAD")

    @staticmethod
    def _real(kind: ItemDef) -> bool:
        """A potion, not something to eat, which takes too long in a fight."""
        return kind.kind == "POTION" and kind.use.cooldown <= 2

    def _potions(self, effect: str) -> int:
        return sum(i.quantity for i in self.me.places[BAG].values() if self._real(i.kind) and i.kind.use.effect == effect)

    @staticmethod
    def _sells(item: Item) -> bool:
        """Whether it is plain enough to go to a shopkeeper."""
        return bool(item.kind.value) and not (item.test or item.tier or item.plus or item.stage or item.gems or item.rarity > 1)

    # --------------------------------------------------------------- walking

    def _step(self, direction: int) -> None:
        if not self.me.moves:
            self.world.queue_move(self.me, 0, direction)

    def _go(self, goal: tuple[int, int], reach: int) -> bool:
        """Walks there, over as many maps as it takes. Returns whether it is there."""
        world, me = self.world, self.me
        here = me.x, me.y
        if here != self.last_place:
            self.last_place, self.last_moved = here, world.now
        if here[0] // SPAN != goal[0] // SPAN or here[1] // SPAN != goal[1] // SPAN:
            link = self._link_towards(goal[0] // SPAN)
            if link is None:
                self._give_up(goal)
                return False
            if not link.on_step and distance(*here, *link.at) <= 1:
                if world.travel.use(me, *link.at):
                    self._give_up(goal)
                return False
            final, goal, reach = goal, link.at, 0 if link.on_step else 1
        else:
            final = goal
        if distance(*here, *goal) <= reach:
            self.last_moved = world.now
            return True
        if world.now - self.last_moved > STUCK:
            self.last_moved = world.now
            self._give_up(final)
            return False
        if self.path_to != (goal, reach):
            avoid = {link.at for link in world.content.links if link.on_step} | set(world.npc_at)
            self.path, self.path_to = deque(), (goal, reach)
            self.searching = search(world, here, goal, reach, avoid)
        if self.searching:
            if (found := next(self.searching)) is None:
                self.last_moved = world.now  # still thinking about it
                return False
            self.searching, self.path = None, deque(found)
            self.path_from = here
            if not found:
                self.useless[goal] = world.now + FORGET
                self._give_up(final)
                return False
        if me.moves or world.now < me.next_step_at - 0.05:
            return False
        if here != self.path_from:  # something else has moved it, or a step was not possible
            self.path_to = None
            return False
        if self.path:
            there = try_step(world.tiles, *here, self.path[0])
            if there is None or there in world.monster_at:
                around = find_path(world.tiles, here, goal, max(reach, distance(*here, *goal) - 6), self._price, 200)
                if around:
                    self.path_to = None
                    self._step(around[0])
                return False
            self.path_from = there
            self._step(self.path.popleft())
        else:
            self.path_to = None
        return False

    def _price(self, x: int, y: int) -> float | None:
        blocked = (x, y) in self.world.monster_at or (x, y) in self.world.npc_at or (x, y % SPAN) in self.world.travel.links
        return None if blocked else 0

    def _give_up(self, goal) -> None:
        self.useless[goal] = self.world.now + FORGET
        self.path_to, self.searching, self.path = None, None, deque()
        for spawn in self.ground:
            if (spawn.x, spawn.y) == goal:
                self.ground = []
                return

    def _ways(self) -> list:
        """The links it can take. Dungeons are for people, so it stays out of them, and out of places with a tide."""
        world, me = self.world, self.me
        return [
            link for link in world.content.links
            if link.level <= me.level and not link.item and (not link.quest or quests.finished(me, link.quest))
            and link.to[0] // SPAN not in world.travel.dungeons and link.to[0] // SPAN not in world.tides.sides and link.at not in self.useless
        ]  # fmt: skip

    def _maps(self) -> dict[int, int]:
        """Every map it can reach, and over how many others."""
        ways, found = self._ways(), {self.me.x // SPAN: 0}
        queue = deque(found)
        while queue:
            here = queue.popleft()
            for link in ways:
                if link.at[0] // SPAN == here and (into := link.to[0] // SPAN) not in found:
                    found[into] = found[here] + 1
                    queue.append(into)
        return found

    def _link_towards(self, slot: int):
        """The first of the ways that lead to another map."""
        me, ways = self.me, defaultdict(list)
        for link in sorted(self._ways(), key=lambda link: distance(me.x, me.y % SPAN, *link.at)):
            ways[link.at[0] // SPAN].append(link)
        queue, seen = deque([(me.x // SPAN, None)]), {me.x // SPAN}
        while queue:
            here, first = queue.popleft()
            for link in ways[here]:
                into = link.to[0] // SPAN
                if into not in seen:
                    if into == slot:
                        return first or link
                    seen.add(into)
                    queue.append((into, first or link))
        return None

    # -------------------------------------------------------------- fighting

    def _step_out_of_danger(self) -> bool:
        world, me = self.world, self.me
        marked = {tile for strike in world.strikes for tile in strike.tiles} | {tile for field in world.fields for tile in field.strike.tiles}
        here = me.x, me.y
        if here not in marked:
            return False
        ways, seen = deque([(here, None)]), {here}
        while ways and len(seen) < 120:
            tile, first = ways.popleft()
            if tile not in marked:
                self._step(first)
                self.path_to = None
                return True
            for direction in range(8):
                there = try_step(world.tiles, *tile, direction)
                if there and there not in seen and there not in world.monster_at and there not in world.npc_at:
                    seen.add(there)
                    ways.append((there, direction if first is None else first))
        return False

    def _flee(self) -> bool:
        """Home when it gets too dangerous, and rest there."""
        world, me = self.world, self.me
        if me.hp < me.max_hp * FLEE_AT:
            self.resting = True
        if not self.resting and any(isinstance(m, Monster) and m.target is me and not self._dares(m) for m in me.known):
            self.resting, self.ground = True, []  # something far too strong: away from here
        hunted = pvp.attackers(world, me)
        if any(foe.level > me.level * HOPELESS for foe in hunted):
            self.resting = True
        if not self.resting:
            return False
        me.target = None
        if world.is_safe(me.x, me.y):
            if me.hp >= me.max_hp * RESTED:
                self.resting = False
            elif not self._town():  # the shops are close, and have potions
                self.last_moved = world.now
        elif hunted or any(isinstance(m, Monster) and m.target is me for m in me.known):
            self._go(me.town, 1)
        else:  # nobody is after it any more, so it can rest right there
            self.resting, self.last_moved = me.hp < me.max_hp * RESTED, world.now
        return True

    def _strongest(self) -> int:
        level = self.me.level * (0.5 if self.shoots and not self.me.weapon.ammo else 0.9)  # half as brave without its bow
        return max(1, round(level) + self.courage)

    def _dares(self, monster: Monster) -> bool:
        """Rare strong forms count for more than their level. Bosses and raids are for people."""
        if monster.boss or monster.raid or monster.kind.dummy:
            return False
        level = monster.level
        if monster.strain and sum(party.gap(self.world, self.me, mind.me) <= SIGHT for mind in self._band()) < 3:
            level *= (1 + monster.strain.damage) / 2
        return level <= self._strongest() + 3

    def _opponents(self) -> list[Player | Monster]:
        """Whom it could fight here: first what attacks it, then what attacks its friends, the closest first."""
        world, me, found = self.world, self.me, []
        ours = {mind.me.id for mind in self._band()}
        for other in me.known:
            if not isinstance(other, Monster) or other.returning or other.id in self.useless:
                continue
            gap = distance(me.x, me.y, other.x, other.y)
            attacks_me = other.target is me
            if not self._dares(other):
                continue
            if other.target and other.target.id not in ours or not ours.issuperset(other.threat):
                continue  # somebody else is fighting it
            if gap <= SIGHT and not world.is_safe(other.x, other.y):
                found.append((not attacks_me, not other.target, gap, other.id, other))
        rivals = [c for c in pvp.attackers(world, me) if c.id not in self.useless and distance(me.x, me.y, c.x, c.y) <= SIGHT]
        rivals.sort(key=lambda c: (distance(me.x, me.y, c.x, c.y), c.id))
        return rivals + [entry[-1] for entry in sorted(found, key=lambda entry: entry[:4])]

    def _fight(self) -> bool:
        world, me = self.world, self.me
        if me.weapon.ammo and self._ammunition() == 0 or world.is_safe(me.x, me.y) and not self.ground:
            return False
        opponents = self._opponents()
        if self.errands is not None:  # on the way to town only what is in the way
            opponents = [foe for foe in opponents if foe.is_player or foe.target is me]
        if not opponents:
            me.target = None
            return False
        self.fought_at = world.now
        enemy = me.target if me.target in opponents else opponents[0]
        if me.target is not enemy:
            world.set_target(me, enemy.id)
            self.enemy_since, self.enemy_hp = world.now, enemy.hp
        if enemy.hp < self.enemy_hp:
            self.enemy_since, self.enemy_hp = world.now, enemy.hp
        elif world.now - self.enemy_since > STUCK + 4:  # cannot be reached, or heals faster than it is hurt
            self.useless[enemy.id] = world.now + FORGET
            me.target = None
            return False
        gap = distance(me.x, me.y, enemy.x, enemy.y)
        clear = world.tiles.in_sight(me.x, me.y, enemy.x, enemy.y)
        crowd = sum(distance(me.x, me.y, monster.x, monster.y) <= 2 for monster in opponents)
        reserve = me.max_mp * 0.25 if self._spells("HEAL") else 0
        for spell in self._spells("DAMAGE"):
            near = spell.target not in ("AROUND", "CONE") or gap <= max(1, spell.size) and (crowd > 1 or spell.target == "CONE")
            if near and me.mp - spell.mana >= reserve and combat.cast(world, me, spell, None) is None:
                break
        if world.legion.corpses and not world.legion.wants(me):  # what nobody needs any more
            self._cast("BURST")
        reach = max(1, me.weapon.attack_range - 1) if me.weapon.attack_range > 1 else 1
        if gap > reach or not clear:
            if not me.moves and world.now >= me.next_step_at - 0.05:
                way = find_path(world.tiles, (me.x, me.y), (enemy.x, enemy.y), reach if clear else 1, self._price)
                if way:
                    self._step(way[0])
                elif way is None:
                    self.useless[enemy.id] = world.now + FORGET
            self.path_to = None
        self.last_moved = world.now
        return True

    def _loot(self) -> bool:
        """Only what is its own. What nobody else would pay for stays for whoever comes along."""
        world, me = self.world, self.me
        found = [
            (gap, x, y, stack.id, stack.item)
            for (x, y), stacks in world.ground.piles.items()
            if (gap := distance(me.x, me.y, x, y)) <= SIGHT and (x, y) not in self.useless
            for stack in stacks if stack.owner == me.id
        ]  # fmt: skip
        if not found:
            return False
        found.sort(key=lambda entry: entry[:4])
        space = self._space()  # once for all: they carry a lot, and a lot can lie around
        nearest = next((entry for entry in found if entry[4] is None or self._takes(entry[4], space)), None)
        if nearest is None:
            return False
        gap, x, y, stack, _ = nearest
        if gap > 1:
            self._go((x, y), 1)
        elif world.ground.take(me, x, y, stack):
            self.useless[x, y] = world.now + FORGET  # no room
        return True

    def _space(self) -> set[str] | None:
        """The kinds of which one more goes into a stack it has. None if it has a slot left for anything."""
        carried = self.me.places[BAG]
        if len(carried) < items.room(self.me):
            return None
        return {item.kind.key for item in carried.values() if not item.test and item.quantity < item.kind.stack}

    def _takes(self, item: Item, space: set[str] | None) -> bool:
        if packs.is_pack(item.kind):  # they are carried next to the others
            return (self._sells(item) or self._keeps(item)) and packs.allowed(self.me, [(item.kind, 1)])
        return (space is None or item.kind.key in space) and (self._sells(item) or self._keeps(item))

    # ------------------------------------------------------------------ town

    def _offers(self, wanted) -> list[tuple[ItemDef, int, NpcDef]]:
        return [(kind, price, npc) for npc in self.world.content.npcs for kind, price in npc.sells if wanted(kind)]

    def _price_of_shots(self, number: int) -> int:
        """In the cheapest shop. 0 for those who do not shoot."""
        prices = [price for _, price, _ in self._offers(lambda kind: kind.slot == "AMMO" and self._worth(kind))]
        return number * min(prices, default=0)

    def _shopping(self) -> list[tuple[ItemDef, int, NpcDef]]:
        """What it wants and can pay, the most important first: kind, how many, and who sells it."""
        me, gold, cart = self.me, self.me.gold, []

        def add(kind, price, npc, most, budget):
            nonlocal gold
            amount = min(most, int(budget // price)) if price else 0
            if amount > 0:
                cart.append((kind, amount, npc))
                gold -= amount * price

        if (missing := AMMUNITION - self._ammunition()) > 0:
            arrows = [offer for offer in self._offers(lambda kind: kind.slot == "AMMO" and self._worth(kind)) if offer[1] * 100 <= gold]
            arrows = arrows or self._offers(lambda kind: kind.slot == "AMMO" and self._worth(kind))
            short = self._ammunition() < FEW_SHOTS
            if short and gold < self._price_of_shots(FEW_SHOTS):
                return []  # it saves up for the next arrows
            if arrows:
                add(*(max if len(arrows) > 1 and gold > 5000 else min)(arrows, key=lambda offer: offer[1]), missing, gold if short else gold * 0.7)
        for effect, stock in (("HEAL", POTIONS), ("MANA", POTIONS if self.skill == "MAGIC" else POTIONS // 4)):
            drinks = self._offers(lambda kind: self._real(kind) and kind.use.effect == effect and not unusable(me.level, me.vocation, kind))
            have = self._potions(effect)
            drinks = [offer for offer in drinks if offer[1] * stock <= gold * 0.5] or sorted(drinks, key=lambda offer: offer[1])[:1]
            if drinks and have < stock:
                most = me.max_hp if effect == "HEAL" else me.max_mp
                fitting = [offer for offer in drinks if offer[0].use.power <= most * 0.6] or drinks
                add(*max(fitting, key=lambda offer: offer[0].use.power), stock - have, gold * 0.6)
        gold -= self._price_of_shots(100) or 20  # never the last of it for clothes
        best: dict[str, tuple] = {}
        carried = {item.kind.key for item in packs.carried(me)}
        wearing: dict[str, float] = {}
        for kind, price, npc in self._offers(lambda kind: kind.slot and kind.slot != "AMMO" and max(1, kind.level) <= max(1, me.level - 1)):
            if price > gold or kind.key in carried:
                continue
            if kind.slot not in wearing:
                wearing[kind.slot] = self._wearing(kind.slot)
            gain = self._worth(kind) - wearing[kind.slot]
            if gain > 0 and gain > best.get(kind.slot, (0,))[0]:
                best[kind.slot] = gain, price, kind, npc
        for gain, price, kind, npc in sorted(best.values(), key=lambda entry: entry[1] / entry[0]):
            if price <= gold:
                add(kind, price, npc, 1, gold)
        return cart

    def _promotion(self):
        """The ceremony takes gold and a level. For people there is a quest as well."""
        me = self.me
        for higher in quests.promotions(self.world, me):
            trainer = next((npc for npc in self.world.content.npcs if npc.trainer), None)
            if trainer and me.level >= higher.level and me.gold >= higher.gold * 1.2:
                return higher, trainer
        return None

    def _town(self) -> bool:
        world, me = self.world, self.me
        if self.errands is None:
            if not self._wants_to_town():
                return False
            self.errands = self._whom_to_see()
            for mind in self._band():  # then everybody goes, so that they are together again afterwards
                if mind.errands is None and not mind.resting and world.now >= mind.trip_after:
                    mind.errands = mind._whom_to_see()
        while self.errands and (self.errands[0].x, self.errands[0].y) in self.useless:
            self.errands.pop(0)
        if not self.errands:
            self.errands, self.trip_after = None, world.now + TRIP_PAUSE
            return False
        npc = self.errands[0]
        if self._go((npc.x, npc.y), 2):
            self._deal(npc)
            self.errands.pop(0)
            self.next_thought = world.now + world.rng.uniform(1, 4)
        return True

    def _wants_to_town(self) -> bool:
        world, me = self.world, self.me
        full = len(items.free_slots(me)) <= 1
        if full and any(self._sells(i) and not self._keeps(i) for i in me.places[BAG].values()) and world.now >= self.trip_after - TRIP_PAUSE + 20:
            return True
        if world.now < max(self.trip_after, self.counts_at):
            return False
        self.counts_at = world.now + COUNT_PAUSE  # going through all shops takes long
        if self._promotion():
            return True
        cart = self._shopping()
        if self._potions("HEAL") < 4 or self._ammunition() < FEW_SHOTS:
            return bool(cart) or any(self._sells(i) and not self._keeps(i) for i in me.places[BAG].values())
        return any(kind.slot not in ("", "AMMO") for kind, _, _ in cart)  # something better to wear

    def _whom_to_see(self) -> list[NpcDef]:
        """First somebody who buys, because that pays for the rest."""
        me, people = self.me, self.world.content.npcs
        near = sorted(people, key=lambda npc: (npc.x // SPAN != me.x // SPAN, distance(me.x, me.y, npc.x, npc.y)))
        buyers = [npc for npc in near if npc.buys and npc.sells][:1]
        rest = [npc for npc in near if npc not in buyers and npc.sells and any(self._useful(kind) for kind, _ in npc.sells)]
        promotion = self._promotion()
        return buyers + rest + buyers[: bool(rest)] + ([promotion[1]] if promotion else [])

    def _useful(self, kind: ItemDef) -> bool:
        return self._real(kind) or self._worth(kind) > 0

    def _deal(self, kind: NpcDef) -> None:
        world, me = self.world, self.me
        npc = world.npc_at.get((kind.x, kind.y))
        if npc is None:
            return
        if (promotion := self._promotion()) and promotion[1] is kind:
            quests.become(world, me, promotion[0])
        if kind.buys:
            for item in packs.carried(me):
                if self._sells(item) and not self._keeps(item):
                    items.sell(world, me, npc.id, item.id, 0)
        for thing, amount, seller in self._shopping():
            if seller is kind:
                items.buy(world, me, npc.id, thing.key, amount)
        self._dress()

    # --------------------------------------------------------------- hunting

    def _at_ground(self, player: Player) -> bool:
        return any(distance(player.x, player.y, spawn.x, spawn.y) <= ROUND for spawn in self.ground)

    def _waits(self) -> bool:
        """The leader does not run away from the others, unless one of them takes too long."""
        world, me = self.world, self.me
        if all(party.gap(world, me, mind.me) <= LAG for mind in self._band()):
            self.together_at = world.now
        if world.now == self.together_at or world.now - self.together_at > PATIENCE:
            return False
        self.last_moved = world.now
        return True

    def _accompany(self, chief: "Mind") -> None:
        """Hunts where the leader does and stays close."""
        world, me, leader = self.world, self.me, chief.me
        if chief.ground and chief.ground is not self.ground:
            self.ground, self.came_at = chief.ground, world.now
        if not self.ground:  # nobody has decided where to go yet
            if self._go(me.town, 3):
                self.next_thought = world.now + 1
            return
        if party.gap(world, me, leader) > TOGETHER:
            if self.meeting is None or distance(*self.meeting, leader.x, leader.y) > TOGETHER // 2:
                self.meeting = leader.x, leader.y
            if self._go(self.meeting, 3):
                self.meeting = None
            return
        self.meeting = None
        stop = chief.stops[0] if chief.stops and chief.ground is self.ground else (self.ground[0].x, self.ground[0].y)
        if stop not in self.useless:
            self._go(stop, 3)

    def _hunt(self) -> None:
        world, me = self.world, self.me
        if (chief := self._chief()) is not self:
            self._accompany(chief)
            return
        fought_at = max(mind.fought_at for mind in self._band())
        if self.ground and world.now - max(fought_at, self.came_at) > BORED:
            self.useless[self.ground[0].x, self.ground[0].y] = world.now + 2 * FORGET  # empty: somewhere else, then
            self.ground = []
        if self.ground and world.now >= self.leave_at:
            self.ground = []
        if not self.ground:
            self._choose_ground()
            if not self.ground:  # nothing it dares to fight; it waits, and gets bolder
                self.courage = min(3, self.courage + 1)
                self.next_thought = world.now + 5
                return
        if not self.stops:
            around = list(self.ground)
            world.rng.shuffle(around)
            self.stops.extend((spawn.x, spawn.y) for spawn in around)
        if not self._at_ground(me):
            self.came_at = world.now  # still on the way
        if self._waits():
            return
        if self.stops[0] in self.useless or self._go(self.stops[0], 2):
            self.stops.popleft()

    def _choose_ground(self) -> None:
        world, me = self.world, self.me
        band, dungeons = self._band(), world.travel.dungeons
        strongest = min(mind._strongest() for mind in band)
        everywhere = [spawn for spawn in world.content.spawns if spawn.x // SPAN not in dungeons]
        possible = [
            spawn for spawn in everywhere
            if spawn.monster.level <= strongest and spawn.monster.xp and not spawn.monster.boss and (spawn.x, spawn.y) not in self.useless
        ]  # fmt: skip
        danger, near = defaultdict(list), defaultdict(list)  # by map: comparing all with all would hold up the game
        for spawn in everywhere:
            if spawn.monster.boss or spawn.monster.level > strongest + 4:
                danger[spawn.x // SPAN].append(spawn)
        for spawn in possible:
            if not any(distance(spawn.x, spawn.y, other.x, other.y) <= spawn.radius + other.radius + 4 for other in danger[spawn.x // SPAN]):
                near[spawn.x // SPAN].append(spawn)
        taken = [mind.ground[0] for mind in world.minds.values() if mind not in band and mind.ground]
        hops = [mind._maps() for mind in band]
        worths = {id(spawn): min(3, world.crowded(spawn) * 60 / max(1, spawn.respawn)) * spawn.monster.xp for spawns in near.values() for spawn in spawns}
        scored = []
        for slot, centre in ((slot, spawn) for slot, spawns in near.items() if all(slot in reached for reached in hops) for spawn in spawns):
            group = [spawn for spawn in near[slot] if distance(centre.x, centre.y, spawn.x, spawn.y) <= ROUND]
            worth = sum(worths[id(spawn)] for spawn in group)
            if centre.x // SPAN == me.x // SPAN:
                steps = distance(me.x, me.y, centre.x, centre.y)
            else:
                steps = 150 * hops[0].get(centre.x // SPAN, 0) + MOVING
            if any(distance(centre.x, centre.y, other.x, other.y) <= ROUND for other in taken):
                worth /= 4
            if any(not player.cpu for player in world.players_near(centre.x, centre.y)):
                worth /= 10  # people first
            scored.append((worth / (1 + steps / 300), centre.x, centre.y, group))
        if not scored:
            return
        scored.sort(key=lambda entry: -entry[0])
        _, _, _, self.ground = world.rng.choice(scored[:3])
        self.came_at = world.now
        self.leave_at = world.now + world.rng.uniform(*STAY)
        self.stops.clear()
