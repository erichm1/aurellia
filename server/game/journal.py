"""What still has to be written to the database about items and gold.

Everything that changes who owns what goes through here. The server writes the
journal a moment after every change, in one transaction and in order, so the
database always holds one consistent moment: a crash can undo the last fraction
of a second, but it can never copy an item or lose half of a trade.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date

from . import arrange, ordeals

CONSUMED_SECONDS = 60  # arrows and potions are logged once a minute, not one by one
ALIKE = frozenset(("LOOT", "NPC_SELL"))  # of these, several alike in one operation are one row: a cavebot finds and sells hundreds of thousands a day
SPAN = 2000  # the ids of the items in one row are closer together than this, so that one of them can be found


@dataclass(slots=True)
class Batch:
    """One consistent moment, ready to be stored."""

    items: list[tuple] = field(default_factory=list)  # id, item def, owner, quantity, place, slot, test, tier, enchantments, craft
    removed: list[int] = field(default_factory=list)
    purses: list[tuple[int, int, int]] = field(default_factory=list)  # character, gold, bank
    kits: list[int] = field(default_factory=list)  # characters that received their starting items
    item_log: list[tuple] = field(default_factory=list)
    gold_log: list[tuple] = field(default_factory=list)
    quests: list[tuple] = field(default_factory=list)  # character, quest, and the progress or None if there is none any more
    chests: list[tuple[int, int, float]] = field(default_factory=list)  # character, chest, when it was opened
    lockouts: list[tuple[int, int, float]] = field(default_factory=list)  # character, map, until when
    classes: list[tuple[int, str]] = field(default_factory=list)  # characters that were promoted
    ascended: list[tuple] = field(default_factory=list)  # character, how often, level, experience, attribute points
    passives: list[tuple[int, dict]] = field(default_factory=list)  # character, what it learned in the tree
    timers: list[tuple[str, list]] = field(default_factory=list)  # what a restart must not forget; see bosses.py and raids.py
    kills: list[dict] = field(default_factory=list)  # of bosses; see bosses.reward
    pets: list[tuple] = field(default_factory=list)  # character, key, stage, level, experience, active
    offers: list[tuple] = field(default_factory=list)  # id, owner, buying, item, tier, quantity, price, until. Nothing left: gone
    parcels: list[tuple] = field(default_factory=list)  # id, owner, item or "", tier, quantity. Nothing left: gone
    crowns: list[tuple[int, int]] = field(default_factory=list)  # character, what its account has now
    crown_log: list[tuple] = field(default_factory=list)
    boosts: list[tuple[int, dict]] = field(default_factory=list)  # character, by rate
    autosell: list[tuple[int, dict]] = field(default_factory=list)  # character, what it sells by itself
    outfits: list[tuple[int, dict | None]] = field(default_factory=list)  # character, the clothes it chose
    destinies: list[tuple[int, dict]] = field(default_factory=list)  # character, points on the wheel by attribute
    arranged: list[tuple[int, list]] = field(default_factory=list)  # character, how its backpacks are arranged
    books: list[tuple[int, dict]] = field(default_factory=list)  # character, what it has killed
    trials: list[tuple[int, dict, int]] = field(default_factory=list)  # character, how far it is in its ordeals, best room of endurance
    progress: list[tuple] = field(default_factory=list)  # character, day, and what came on top: experience, level-ups, and how much of each deaths took
    vips: list[tuple[int, int]] = field(default_factory=list)  # character, VIP points its account has now
    achievements: list[tuple] = field(default_factory=list)  # character, key, whether for its account, when
    deaths: list[tuple] = field(default_factory=list)  # character, killer, map, level before it, levels and experience lost, when
    slain: list[tuple] = field(default_factory=list)  # who killed another player, name and level of that one, map, whether it was unjustified, experience for it, when
    guilds: list[tuple] = field(default_factory=list)  # id, name, tag, notice, members as (character, rank). Nobody left: gone


class Journal:
    def __init__(self, next_id: int = 1):
        self._next_id = next_id
        self._items: dict[int, object | None] = {}  # None: gone
        self._purses: dict[int, object] = {}  # players by id
        self._kits: set[int] = set()
        # Kept here so that a reward and the note that it was given are stored together or not at all.
        self._quests: dict[tuple[int, int], object | None] = {}
        self._chests: dict[tuple[int, int], float] = {}
        self._lockouts: dict[tuple[int, int], float] = {}
        self._classes: dict[int, object] = {}  # players by id
        self._ascended: dict[int, object] = {}  # players by id
        self._pets: dict[tuple[int, str], object] = {}
        self._passives: dict[int, object] = {}  # players by id
        self._timers: dict[str, list] = {}
        self._kills: list[dict] = []
        self._offers: dict[int, object] = {}
        self._parcels: dict[int, object] = {}
        self._crowns: dict[int, object] = {}  # players by id
        self._boosts: dict[int, object] = {}  # players by id
        self._crown_log: list[tuple] = []
        self._autosell: dict[int, object] = {}  # players by id
        self._outfits: dict[int, dict | None] = {}
        self._arranged: dict[int, object] = {}  # likewise
        self._taken_arranged: dict[int, object] = {}
        self._destinies: dict[int, object] = {}  # likewise
        self._taken_destinies: dict[int, object] = {}
        self._books: dict[int, object] = {}  # likewise
        self._trials: dict[int, object] = {}  # likewise
        self._taken_trials: dict[int, object] = {}
        self._progress: dict[tuple[int, date], list[int]] = {}  # by player and day, since the last save
        self._vips: dict[int, object] = {}  # players by id
        self._achievements: list[tuple] = []
        self._deaths: list[tuple] = []
        self._slain: list[tuple] = []
        self._guilds: dict[int, object] = {}
        self._item_log: list[tuple] = []
        self._gold_log: list[tuple] = []
        self._alike: dict[tuple, tuple[int, list[int]]] = {}  # where in the item log such a row is, and which items are in it
        self._consumed: dict[tuple[int, int, int], int] = {}
        self._consumed_since = 0.0
        # Computer players never deal with people and hunt day and night, so what they own is stored but not written into the ledgers.
        self.unlogged: set[int] = set()

    def new_id(self) -> int:
        self._next_id += 1
        return self._next_id - 1

    @staticmethod
    def operation() -> str:
        """Ties together everything logged about one trade, sale or pickup."""
        return uuid.uuid4().hex

    @property
    def pending(self) -> bool:
        return bool(
            self._items or self._purses or self._kits or self._item_log or self._gold_log
            or self._quests or self._chests or self._lockouts or self._classes or self._ascended or self._pets or self._passives
            or self._offers or self._parcels or self._crowns or self._boosts or self._guilds
            or self._timers or self._kills or self._autosell or self._outfits or self._books or self._trials or self._arranged or self._destinies or self._progress or self._vips or self._achievements or self._deaths or self._slain
        )  # fmt: skip

    # ---------------------------------------------------------------- record

    def item(self, item) -> None:
        self._items[item.id] = item

    def gone(self, item) -> None:
        self._items[item.id] = None

    def purse(self, player) -> None:
        self._purses[player.id] = player

    def kit(self, player) -> None:
        self._kits.add(player.id)

    def quest(self, player, quest_id: int, progress) -> None:
        self._quests[player.id, quest_id] = progress

    def chest(self, player, chest_id: int, at: float) -> None:
        self._chests[player.id, chest_id] = at

    def lockout(self, player, map_id: int, until: float) -> None:
        self._lockouts[player.id, map_id] = until

    def promoted(self, player) -> None:
        self._classes[player.id] = player

    def ascended(self, player) -> None:
        self._ascended[player.id] = player

    def passives(self, player) -> None:
        self._passives[player.id] = player

    def timer(self, key: str, value: list) -> None:
        self._timers[key] = value

    def kill(self, kill: dict) -> None:
        self._kills.append(kill)

    def pet(self, player, pet) -> None:
        self._pets[player.id, pet.key] = pet

    def log_item(self, operation, kind, item_id, item_def, delta, giver=None, taker=None, **detail) -> None:
        if {giver, taker} - {None} - self.unlogged or giver is taker is None:
            if kind in ALIKE and self._joins((operation, kind, item_id, item_def.id, delta, giver, taker, detail)):
                return
            self._item_log.append((operation, kind, item_id, item_def.id, delta, giver, taker, detail))

    def _joins(self, row: tuple) -> bool:
        """Adds it to the row of others like it, if there is one."""
        operation, kind, item_id, def_id, delta, giver, taker, detail = row
        key = operation, kind, def_id, delta, giver, taker, *detail.items()
        at, ids = self._alike.get(key, (0, ()))
        if not ids or max(*ids, item_id) - min(*ids, item_id) >= SPAN:
            self._alike[key] = len(self._item_log), [item_id]
            return False
        ids.append(item_id)
        self._item_log[at] = operation, kind, max(ids), def_id, delta * len(ids), giver, taker, detail | {"ids": list(ids)}
        return True

    def log_gold(self, operation, player, purse, delta, reason) -> None:
        if player.id in self.unlogged:
            return
        if reason in ALIKE and self._gold_log:  # what is sold together is paid together
            *same, before, _, why = self._gold_log[-1]
            if same == [operation, player.id, purse] and why == reason and (before > 0) == (delta > 0):
                self._gold_log.pop()
                delta += before
        self._gold_log.append((operation, player.id, purse, delta, player.gold if purse == "GOLD" else player.bank, reason))

    def consumed(self, player, item, amount: int) -> None:
        if player.id in self.unlogged:
            return
        key = (player.id, item.id, item.kind.id)
        self._consumed[key] = self._consumed.get(key, 0) + amount

    def offer(self, offer) -> None:
        self._offers[offer.id] = offer

    def parcel(self, parcel) -> None:
        self._parcels[parcel.id] = parcel

    def crowns(self, player, operation: str, delta: int, reason: str, detail: dict) -> None:
        self._crowns[player.id] = player
        self._crown_log.append((operation, player.id, delta, player.crowns, reason, detail))

    def vip(self, player) -> None:
        self._vips[player.id] = player

    def death(self, player, *what) -> None:
        self._deaths.append((player.id, *what))

    def slain(self, player, *what) -> None:
        self._slain.append((player.id, *what))

    def achievement(self, player, key: str, account: bool, at: float) -> None:
        self._achievements.append((player.id, key, account, at))

    def boosts(self, player) -> None:
        self._boosts[player.id] = player

    def autosell(self, player) -> None:
        self._autosell[player.id] = player

    def outfit(self, player) -> None:
        self._outfits[player.id] = player.outfit

    def destiny(self, player) -> None:
        self._destinies[player.id] = player

    def arranged(self, player) -> None:
        self._arranged[player.id] = player

    def book(self, player) -> None:
        self._books[player.id] = player

    def trials(self, player) -> None:
        self._trials[player.id] = player

    def guild(self, guild) -> None:
        self._guilds[guild.id] = guild

    def progress(self, player, xp: int = 0, levels: int = 0, lost_xp: int = 0, lost_levels: int = 0) -> None:
        """For the ranking: added to what they have done today."""
        self._add_progress((player.id, date.today()), (xp, levels, lost_xp, lost_levels))

    def _add_progress(self, key: tuple[int, date], more: tuple[int, ...]) -> None:
        self._progress[key] = [a + b for a, b in zip(self._progress.get(key, (0, 0, 0, 0)), more, strict=True)]

    # ------------------------------------------------------------------ save

    def take(self, now: float, everything: bool = False) -> Batch:
        """Call between ticks, so that no operation is half done. Give it back with `restore` if saving fails."""
        if self._consumed and (everything or now - self._consumed_since >= CONSUMED_SECONDS):
            operation = self.operation()
            for (player_id, item_id, def_id), amount in self._consumed.items():
                self._item_log.append((operation, "CONSUME", item_id, def_id, -amount, player_id, None, {}))
            self._consumed, self._consumed_since = {}, now
        batch = Batch(
            items=[
                (i.id, i.kind.id, i.owner, i.quantity, i.place, i.slot, i.test, i.tier, [list(e) for e in i.enchants], i.craft)
                for i in self._items.values() if i is not None
            ],
            removed=[key for key, item in self._items.items() if item is None],
            purses=[(player.id, player.gold, player.bank) for player in self._purses.values()],
            kits=list(self._kits),
            item_log=self._item_log,
            gold_log=self._gold_log,
            quests=[
                (*key, state and (state.state, state.stage, list(state.counts), state.times, state.available_at))
                for key, state in self._quests.items()
            ],
            chests=[(*key, at) for key, at in self._chests.items()],
            lockouts=[(*key, until) for key, until in self._lockouts.items()],
            classes=[(player.id, player.vocation.key) for player in self._classes.values()],
            ascended=[(player.id, player.ascension, player.level, player.xp, player.points) for player in self._ascended.values()],
            passives=[
                (player.id, {"nodes": list(player.passives.items()), "gems": list(player.augments.items())}) for player in self._passives.values()
            ],
            timers=list(self._timers.items()),
            kills=self._kills,
            pets=[(owner, pet.key, pet.stage, pet.level, pet.xp, pet.active) for (owner, _), pet in self._pets.items()],
            offers=[(o.id, o.owner, o.buying, o.key, o.tier, o.quantity, o.price, o.until) for o in self._offers.values()],
            parcels=[(x.id, x.owner, x.key, x.tier, x.quantity) for x in self._parcels.values()],
            crowns=[(player.id, player.crowns) for player in self._crowns.values()],
            crown_log=self._crown_log,
            boosts=[(player.id, {key: list(boost) for key, boost in player.boosts.items()}) for player in self._boosts.values()],
            autosell=[(player.id, player.autosell.stored()) for player in self._autosell.values()],
            outfits=list(self._outfits.items()),
            destinies=[(player.id, dict(player.destiny)) for player in self._destinies.values()],
            arranged=[(player.id, [list(entry) for entry in arrange.describe(player)]) for player in self._arranged.values()],
            books=[(player.id, player.book.stored()) for player in self._books.values()],
            trials=[(player.id, ordeals.stored(player.trials), player.endurance) for player in self._trials.values()],
            progress=[(*key, *done) for key, done in self._progress.items()],
            vips=[(player.id, player.vip_points) for player in self._vips.values()],
            achievements=self._achievements,
            deaths=self._deaths,
            slain=self._slain,
            guilds=[(g.id, g.name, g.tag, g.notice, [(m.id, m.rank) for m in g.members.values()]) for g in self._guilds.values()],
        )
        self._taken = self._items, self._purses, self._kits, self._quests, self._chests, self._lockouts, self._classes
        self._taken_too = self._offers, self._parcels, self._crowns, self._boosts, self._guilds, self._ascended, self._pets, self._passives
        self._guilds, self._ascended, self._pets, self._passives = {}, {}, {}, {}
        self._timers, self._kills, self._outfits, self._taken_lists, self._autosell = {}, [], {}, self._autosell, {}
        self._taken_books, self._books = self._books, {}
        self._taken_arranged, self._arranged = self._arranged, {}
        self._taken_destinies, self._destinies = self._destinies, {}
        self._taken_trials, self._trials = self._trials, {}
        self._taken_vips, self._vips, self._achievements, self._deaths, self._slain = self._vips, {}, [], [], []
        self._progress = {}
        self._quests, self._chests, self._lockouts, self._classes = {}, {}, {}, {}
        self._offers, self._parcels, self._crowns, self._boosts, self._crown_log = {}, {}, {}, {}, []
        self._items, self._purses, self._kits, self._item_log, self._gold_log, self._alike = {}, {}, set(), [], [], {}
        return batch

    def restore(self, batch: Batch) -> None:
        """Saving failed: everything in the batch is still to be done, unless it changed again since."""
        items, purses, kits, quests, chests, lockouts, classes = self._taken
        offers, parcels, crowns, boosts, guilds, ascended, pets, passives = self._taken_too
        self._timers = dict(batch.timers) | self._timers
        self._kills = batch.kills + self._kills
        self._autosell = self._taken_lists | self._autosell
        self._outfits = dict(batch.outfits) | self._outfits
        self._books = self._taken_books | self._books
        self._arranged = self._taken_arranged | self._arranged
        self._destinies = self._taken_destinies | self._destinies
        self._trials = self._taken_trials | self._trials
        self._vips = self._taken_vips | self._vips
        self._achievements = batch.achievements + self._achievements
        self._deaths = batch.deaths + self._deaths
        self._slain = batch.slain + self._slain
        for player_id, day, *done in batch.progress:
            self._add_progress((player_id, day), tuple(done))
        self._ascended = ascended | self._ascended
        self._pets = pets | self._pets
        self._passives = passives | self._passives
        self._guilds = guilds | self._guilds
        self._offers = offers | self._offers
        self._parcels = parcels | self._parcels
        self._crowns = crowns | self._crowns
        self._boosts = boosts | self._boosts
        self._crown_log = batch.crown_log + self._crown_log
        self._quests = quests | self._quests
        self._chests = chests | self._chests
        self._lockouts = lockouts | self._lockouts
        self._classes = classes | self._classes
        self._items = items | self._items
        self._purses = purses | self._purses
        self._kits |= kits
        self._item_log, self._alike = batch.item_log + self._item_log, {}
        self._gold_log = batch.gold_log + self._gold_log
