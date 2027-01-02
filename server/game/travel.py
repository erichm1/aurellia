"""Ways between places: stairs, holes, ladders, ropes, portals and doors, treasure chests, and dungeons with a copy for each group."""

import time

from . import endurance, items, ordeals, pvp, quests
from . import protocol as p
from .content import ChestDef, LinkDef, MapDef, VeinDef
from .creatures import Monster, Player
from .movement import distance
from .tilemap import MAX_SLOTS, SPAN
from .words import coins, duration, needs

EMPTY_SECONDS = 300  # a dungeon nobody is in stays open this long, for those who lost their connection
WARN_MINUTES = (10, 5, 1)


class Copy:
    """One group's own version of a dungeon."""

    def __init__(self, map: MapDef, number: int, closes_at: float, now: float):
        self.map = map
        self.number = number
        self.closes_at = closes_at
        self.members: dict[int, tuple[int, int]] = {}  # everybody who came in, by id, and where they came from
        self.empty_since = now
        self.warned = 10**9
        self.run: endurance.Run | None = None

    def holds(self, x: int, y: int) -> bool:
        return x // SPAN == self.map.slot and y // SPAN == self.number


class Travel:
    def __init__(self, world):
        self.world = world
        self.copies: list[Copy] = []
        self._next_check = 0.0
        self.worked: dict[tuple[int, int], float] = {}  # veins of ore that are empty, and until when
        self.set_content()

    def set_content(self) -> None:
        content = self.world.content
        self.links: dict[tuple[int, int], LinkDef] = {link.at: link for link in content.links}
        self.chests: dict[tuple[int, int], ChestDef] = {chest.at: chest for chest in content.chests}
        self.veins: dict[tuple[int, int], VeinDef] = {vein.at: vein for vein in content.veins}
        self.dungeons = {map.slot: map for map in content.maps.values() if map.dungeon}
        # Where you end up outside a dungeon: next to the first way in from somewhere else.
        self.entrances = {}
        for link in content.links:
            slot = link.to[0] // SPAN
            if slot in self.dungeons and link.at[0] // SPAN != slot:
                self.entrances.setdefault(slot, link.at)

    # ----------------------------------------------------------------- links

    def arrived(self, player: Player) -> None:
        """Call after a step: some tiles take you somewhere else."""
        link = self.links.get((player.x, player.y % SPAN))
        if link and link.on_step and (problem := self.follow(player, link)):
            player.events.append((p.E_HINT, problem))

    def use(self, player: Player, x: int, y: int) -> str | None:
        """Climb a ladder, throw a rope, open a chest or dig for ore, on this tile or next to you."""
        if distance(player.x, player.y, x, y) > 1:
            return "Step closer first."
        if chest := self.chests.get((x, y % SPAN)):
            return self.open_chest(player, chest, x, y)
        if vein := self.veins.get((x, y % SPAN)):
            return self.dig(player, vein, x, y)
        if link := self.links.get((x, y % SPAN)):
            return self.follow(player, link)
        return "Nothing happens."

    def follow(self, player: Player, link: LinkDef) -> str | None:
        world, slot = self.world, link.to[0] // SPAN
        copy = player.y // SPAN if player.x // SPAN == slot else 0  # stay in the same copy of a dungeon
        target = None
        entering = slot in self.dungeons and player.x // SPAN != slot
        inside = None if entering or slot not in self.dungeons else self.copy_at(player.x, player.y)
        known = entering and any(c.map.slot == slot and player.id in c.members for c in self.copies)
        free = world.noclip(player) or known  # who has paid to get in can come back in after dying
        if not free:
            if player.level < link.level:
                return f"You need level {link.level} to go there."
            if link.quest and not quests.finished(player, link.quest):
                return "You cannot go there yet."
            if link.item and not items.spare(player, link.item):
                return f"You need {needs(link.item.name)} for that."
            if entering and (problem := ordeals.closed(world, player, slot)):
                return problem
            if problem := endurance.closed(world, player, inside):
                return problem
        if problem := pvp.locked(world, player, link.to[0], link.to[1] + copy * SPAN):
            return problem
        if entering:
            target = self._copy_for(player, self.dungeons[slot])
            if isinstance(target, str):
                return target
            copy = target.number
        if link.item and link.consumes and not free:
            items.spend(world, player, link.item, 1, world.journal.operation(), "KEY")
        if target:
            self._let_in(player, target)
        x, y = link.to[0], link.to[1] + copy * SPAN
        world.teleport(player, *(world.open_tile(x, y, 3) or (x, y)))
        if target:
            endurance.begin(world, player, target)
        endurance.onward(world, player, inside)
        return None

    # ---------------------------------------------------------------- chests

    def open_chest(self, player: Player, chest: ChestDef, x: int, y: int) -> str | None:
        now, opened = time.time(), player.chests.get(chest.id)
        if opened is not None:
            if not chest.hours:
                return "It is empty."
            if (left := opened + chest.hours * 3600 - now) > 0:
                return f"It is empty. It fills up again in {duration(left)}."
        if player.level < chest.level:
            return f"It does not open. You need level {chest.level}."
        if chest.quest and not quests.finished(player, chest.quest):
            return "It is locked."
        if problem := items.reward(self.world, player, chest.gold, chest.items, "CHEST", chest=chest.key):
            return problem
        player.chests[chest.id] = now
        self.world.journal.chest(player, chest.id, now)
        found = [coins(chest.gold)] if chest.gold else []
        found += [kind.name if quantity == 1 else f"{quantity}x {kind.name}" for kind, quantity in chest.items]
        player.events.append((p.E_NOTE, f"You found {', '.join(found)}."))
        self.world.show(x, y, p.E_AREA, "HOLY", [(x, y)])
        return None

    def dig(self, player: Player, vein: VeinDef, x: int, y: int) -> str | None:
        """Ore for whoever comes first. Then the vein is empty for everybody, for a while."""
        world = self.world
        if (left := self.worked.get((x, y), 0.0) - world.now) > 0:
            return f"There is nothing left. Come back in {duration(left)}."
        if player.level < vein.level:
            return f"You need level {vein.level} to dig here."
        quantity = world.rng.randint(*vein.quantity)
        if problem := items.reward(world, player, 0, ((vein.item, quantity),), "GATHER"):
            return problem
        self.worked[x, y] = world.now + vein.minutes * 60
        player.events.append((p.E_NOTE, f"You dug up {quantity}x {vein.item.name}."))
        world.show(x, y, p.E_TEXT, x, y, f"+{quantity} {vein.item.name}")
        return None

    # -------------------------------------------------------------- dungeons

    def copy_at(self, x: int, y: int) -> Copy | None:
        return next((copy for copy in self.copies if copy.holds(x, y)), None) if y >= SPAN else None

    def _mine(self, player: Player, map: MapDef) -> Copy | None:
        """The copy somebody has already been in, or else that of their group."""
        open_now = [copy for copy in self.copies if copy.map.id == map.id]
        group = {member.id for member in player.party.members} if player.party else set()
        return next(
            (c for c in open_now if player.id in c.members), next((c for c in open_now if group & c.members.keys()), None)
        )

    def _copy_for(self, player: Player, map: MapDef) -> Copy | str:
        """Where this player goes when they enter a dungeon, or why they cannot."""
        rules, mine = map.dungeon, self._mine(player, map)
        if mine and player.id in mine.members or self.world.noclip(player):
            return mine or self._open(map)
        if player.level < rules.level:
            return f"{map.name} is for level {rules.level} and up."
        if (left := player.lockouts.get(map.id, 0.0) - time.time()) > 0:
            return f"You have cleared {map.name}. You can go in again in {duration(left)}."
        if mine and len(mine.members) >= rules.max_players:
            return f"At most {rules.max_players} players can go in together."
        return mine or self._open(map)

    def _open(self, map: MapDef) -> Copy | str:
        world, taken = self.world, {copy.number for copy in self.copies if copy.map.slot == map.slot}
        number = next((n for n in range(1, MAX_SLOTS) if n not in taken), None)
        if number is None:
            return f"{map.name} is full. Try again in a few minutes."
        copy = Copy(map, number, world.now + map.dungeon.minutes * 60, world.now)
        self.copies.append(copy)
        for spawn in world.content.spawns:
            if spawn.x // SPAN == map.slot:
                world.populate(spawn, copy.number)
        return copy

    def _let_in(self, player: Player, copy: Copy) -> None:
        if player.id not in copy.members:
            copy.members[player.id] = player.x, player.y
        left = max(60, copy.closes_at - self.world.now)
        player.events.append((p.E_NOTE, f"{copy.map.name} closes in {duration(left)}."))

    def come_back(self, player: Player) -> None:
        """Somebody enters the game on the map of a dungeon: back to their copy if it is still open, else to its entrance.
        The tide may have turned meanwhile."""
        player.x, player.y = self.world.tides.settle(player.x, player.y)
        slot = player.x // SPAN
        if slot not in self.dungeons:
            return
        copy = next((c for c in self.copies if c.map.slot == slot and player.id in c.members), None)
        if copy:
            player.y = player.y % SPAN + copy.number * SPAN
        else:
            player.x, player.y = self.entrances.get(slot, player.town)

    def way_into(self, slot: int) -> tuple[int, int] | None:
        """Where to put a member of staff who wants to see a map: for a dungeon a copy that is open, or else its entrance."""
        if tide := self.world.tides.sides.get(slot):
            slot = tide.low  # which leads to the other side while that is open
        arrivals = [link.to for link in self.links.values() if link.to[0] // SPAN == slot != link.at[0] // SPAN]
        if slot in self.dungeons:
            copy = next((copy for copy in self.copies if copy.map.slot == slot), None)
            if copy is None or not arrivals:
                return self.entrances.get(slot)
            return arrivals[0][0], arrivals[0][1] + copy.number * SPAN
        towns = [town for town in self.world.content.towns.values() if town[0] // SPAN == slot]
        return next(iter(towns + arrivals), None)

    def notify(self, monster: Monster, text: str) -> None:
        """News about a boss: for everybody, or only for those in the same dungeon."""
        copy = self.copy_at(monster.x, monster.y)
        if copy is None:
            self.world.notices.append(text)
        else:
            self._tell(copy, text)

    def inside(self, copy: Copy) -> list[Player]:
        return [player for player in self.world.players.values() if copy.holds(player.x, player.y)]

    def _tell(self, copy: Copy, text: str) -> None:
        for player in self.inside(copy):
            player.events += [(p.E_NOTE, text), (p.E_HINT, text)]

    def beaten(self, monster: Monster) -> None:
        """Call when a monster dies. Beating the last boss of a dungeon closes it to those inside for a while."""
        copy = self.copy_at(monster.x, monster.y) if monster.boss else None
        if copy is None or not copy.map.dungeon.lockout_minutes:
            return
        others = (m for m in self.world.monsters.values() if m.boss and m is not monster and copy.holds(m.x, m.y))
        if any(others):
            return
        until = time.time() + copy.map.dungeon.lockout_minutes * 60
        for player in self.inside(copy):
            player.lockouts[copy.map.id] = until
            self.world.journal.lockout(player, copy.map.id, until)
        self._tell(copy, f"{copy.map.name} is cleared.")

    def tick(self) -> None:
        world = self.world
        if not self.copies or world.now < self._next_check:
            return
        self._next_check = world.now + 1
        for copy in list(self.copies):
            if self.inside(copy):
                copy.empty_since = world.now
            left = copy.closes_at - world.now
            if left <= 0 or world.now - copy.empty_since >= EMPTY_SECONDS:
                self.close(copy)
                continue
            endurance.tick(world, copy)
            for minutes in WARN_MINUTES:
                if left <= minutes * 60 < copy.warned * 60 and minutes < copy.map.dungeon.minutes:
                    copy.warned = minutes
                    self._tell(copy, f"{copy.map.name} closes in {duration(left)}.")

    def close(self, copy: Copy) -> None:
        world, copy.run = self.world, None
        for player in self.inside(copy):
            back = copy.members.get(player.id) or self.entrances.get(copy.map.slot)
            if back is None or not world.tiles.walkable(*back):
                back = player.town
            world.teleport(player, *back)
            player.events.append((p.E_NOTE, f"{copy.map.name} has closed."))
        for monster in [m for m in world.monsters.values() if copy.holds(m.x, m.y)]:
            world.remove(monster)
        world.strikes = [strike for strike in world.strikes if not copy.holds(*strike.tiles[0])]
        world.ground.clear(copy.holds)
        self.copies.remove(copy)

    def reload(self) -> None:
        """The content was edited. Dungeons that are open stay as they are unless their map is gone."""
        self.set_content()
        for copy in list(self.copies):
            now = self.dungeons.get(copy.map.slot)
            if now is None or now.id != copy.map.id:
                self.close(copy)
            else:
                copy.map = now
