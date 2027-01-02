"""Things that stand on tiles: players, monsters and townspeople."""

import time
from collections import deque
from dataclasses import dataclass, field

from . import rules, tree as web, wheel as destiny
from .content import SLOTS, AbilityDef, ItemDef, MonsterDef, NpcDef, PetDef, SpawnDef, StrainDef, TreeDef, VocationDef, WheelDef, Workshop
from .gear import (
    AMMO, BAG, ENCHANT_EFFECTS, LEECHES, MAIN_HAND, MAX_RESIST, OFF_HAND, TIER_EFFECTS, UNARMED, WORN, Item, effects, improved, unusable,
)  # fmt: skip
from .hunt import Tally

VIEW_X = 14  # the client draws at most 13 x 8 tiles around you; one or two spare hide pop-in
VIEW_Y = 10

VISIBLE = frozenset(("HEAD", "CHEST", "LEGS", "FEET", "MAIN_HAND", "OFF_HAND", "BACKPACK"))  # what others see somebody wear


class Creature:
    is_player = False
    boss = False
    invisible = False

    def __init__(self, id: int, name: str, look: dict, level: int, x: int, y: int, z: int):
        self.id = id
        self.name = name
        self.look = look
        self.level = level
        self.x = x
        self.y = y
        self.z = z
        self.direction = 4
        self.hp = self.max_hp = 1
        self.next_step_at = 0.0
        # Who can see whom, always mutual. Monsters do not track each other.
        self.known: set[Creature] = set()

    def describe(self) -> dict:
        return {
            "id": self.id, "name": self.name, "look": self.look, "monster": not self.is_player, "boss": self.boss,
            "level": self.level,
            "x": self.x, "y": self.y, "z": self.z, "dir": self.direction, "hp": self.health_permille(),
        }  # fmt: skip

    def health_permille(self) -> int:
        """Others see only a proportion, never exact hit points."""
        return -(-self.hp * 1000 // self.max_hp)

    def sees(self, other: "Creature") -> bool:
        return self.z == other.z and abs(self.x - other.x) <= VIEW_X and abs(self.y - other.y) <= VIEW_Y

    def watchers(self) -> list["Player"]:
        """The players who can see this."""
        return [] if self.invisible else [other for other in self.known if other.is_player]

    def appear(self, other: "Creature") -> None:
        self.known.add(other)

    def vanish(self, other: "Creature") -> None:
        self.known.discard(other)


@dataclass(slots=True)
class Skill:
    level: int
    progress: int


@dataclass(slots=True, eq=False)
class Pet:
    key: str
    stage: int = 0
    level: int = 1
    xp: int = 0  # towards the next level
    active: bool = False


def pet_bonuses(kind: PetDef, pet: Pet, powers: tuple) -> list[tuple[str, str, float]]:
    """Half of its worth from the start, the rest as it grows, and more with every stage."""
    share = (0.5 + 0.5 * min(pet.level, kind.most_level) / kind.most_level) * _worth(pet.stage, powers)
    return [
        (effect, target, round(value * share) if effect in ("ATTRIBUTE", "SKILL") else round(value * share, 1))
        for effect, target, value in kind.bonuses
    ]


def _worth(stage: int, steps: tuple) -> float:
    return 1 + (steps[min(stage, len(steps)) - 1].power / 100 if stage and steps else 0)


@dataclass(slots=True)
class Arranged:
    """Where somebody keeps one of their backpacks or bags, see arrange.py."""

    id: int  # of the item
    inside: int = 0  # the id of the one it is in, or 0
    name: str = ""
    holds: str = ""  # what it is for, one of packs.SORTS


@dataclass(slots=True)
class AutoSell:
    """What somebody sells by themselves, see autosell.py."""

    mode: int = 0
    common: bool = False  # all common equipment, whether it is on the list or not
    keys: set[str] = field(default_factory=set)
    wear: bool = True  # not selling, but as automatic: better things go on by themselves, see outfit.py
    locked: set[int] = field(default_factory=set)  # ids of items that they want to keep, see items.lock
    full: bool = True  # everything that is not locked goes when there is no room left
    show: bool = True  # what they wear can be seen on them, instead of the outfit they chose

    def stored(self) -> dict:
        return {"mode": self.mode, "common": self.common, "keys": sorted(self.keys), "wear": self.wear, "locked": sorted(self.locked), "full": self.full, "show": self.show}


@dataclass(slots=True)
class Book:
    """What somebody has killed and learned from it, see bestiary.py."""

    kills: dict[str, int] = field(default_factory=dict)  # by monster
    marks: dict[str, str] = field(default_factory=dict)  # those they bought, and the monster each one is on
    favorites: list[str] = field(default_factory=list)  # bosses
    tracked: list[str] = field(default_factory=list)
    wardens: set[str] = field(default_factory=set)  # monsters whose warden they have beaten

    def stored(self) -> dict:
        return {
            "kills": dict(self.kills), "marks": dict(self.marks), "favorites": list(self.favorites), "tracked": list(self.tracked),
            "wardens": sorted(self.wardens),
        }  # fmt: skip

    @classmethod
    def load(cls, stored: dict) -> "Book":
        return cls(**stored | {"wardens": set(stored.get("wardens", ()))})


class Player(Creature):
    is_player = True
    cpu = False  # played by the computer, see cpu.py

    def __init__(
        self,
        id: int,
        name: str,
        vocation: VocationDef,
        x: int,
        y: int,
        z: int,
        *,
        town: tuple[int, int] = (0, 0),
        town_id: int = 0,
        xp: int = 0,
        peak_level: int = 1,
        points: int = 0,
        attributes: dict[str, int] | None = None,
        overrides: frozenset[str] = frozenset(),
        skills: dict[str, tuple[int, int]] | None = None,
        hp: int | None = None,
        mp: int | None = None,
        outfit: dict | None = None,
        items: list[Item] | None = None,
        gold: int = 0,
        bank: int = 0,
        title: str = "",
        quests: dict[str, "Progress"] | None = None,
        chests: dict[int, float] | None = None,
        lockouts: dict[int, float] | None = None,
        workshop: Workshop | None = None,
        wheel: WheelDef | None = None,
        destiny: dict[str, int] | None = None,
        tree: TreeDef | None = None,
        passives: dict[int, int | None] | None = None,
        augments: dict[int, str] | None = None,
        crowns: int = 0,
        boosts: dict[str, tuple[int, float]] | None = None,
        ascension: int = 0,
        pets: dict[str, Pet] | None = None,
    ):
        super().__init__(id, name, outfit or vocation.look, rules.level_for_xp(xp), x, y, z)
        self.vocation = vocation
        self.workshop = workshop or Workshop()  # what tiers and enchantments are worth
        self.wheel = wheel or WheelDef()
        self.destiny = destiny or {}  # points on the wheel, by attribute
        self.tree = tree or TreeDef()
        self.passives = passives or {}  # learned nodes of the tree, with the attribute chosen for those that offer one
        self.augments = augments or {}  # gems in the sockets of the tree, by node
        self.passives_changed = bool(self.passives)
        self.crowns = crowns  # of the whole account
        self.boosts = boosts or {}  # by rate: percent more, and until when by the clock on the wall
        self.ascension = ascension  # how often they have started again from a lower level
        self.pets = pets or {}  # by key
        self.gains: tuple = (None, {})  # how much better things are than what they wear, see outfit.finds
        self._learned: tuple = ((), {})  # what the tree adds up to, and from what
        self.pets_changed = bool(self.pets)
        self.pets_saved_at = 0.0
        self.market: tuple[str, int] | None = None  # what they look at in the market, None while it is closed
        self.market_changed = False
        self.outfit = outfit  # chosen by the player; without one, the class decides
        self.town = town
        self.town_id = town_id
        self.xp = xp
        self.peak_level = max(peak_level, self.level)  # attribute points are granted once per level
        self.points = points
        self.attributes = {key: 10 for key in rules.ATTRIBUTES} | (attributes or {})
        self.overrides = overrides  # attributes staff allowed past the cap
        self.skills = {
            key: Skill(*((skills or {}).get(key) or (rules.SKILL_START[key], 0))) for key in rules.SKILLS
        }

        self.places: tuple[dict[int, Item], ...] = {}, {}, {}, {}  # by BAG, WORN, DEPOT and PACKS, then slot
        for item in items or ():
            item.owner = id
            self.places[item.place][item.slot] = item
        self.gold = gold
        self.bank = bank
        self.trade = None  # trade.Trade, while one is open
        self.asked: dict[int, float] = {}  # players who want to trade with us, until when

        self.quests = quests or {}  # by key
        self.chests = chests or {}  # those they opened, by id, and when
        self.lockouts = lockouts or {}  # dungeons they may not enter yet, by map id, until when
        self.party = None  # party.Party, while in one
        self.invited: dict[int, float] = {}  # players who want us in their group, until when

        self.title = title  # of their staff role, for everyone to see
        self.modes: set[str] = set()  # special powers staff have switched on, see world.MODES
        self.may: tuple[str, ...] = ()  # what their staff role allows, for their client to offer
        self.modes_changed = False
        self.jailed = 0.0  # until this moment by the clock on the wall

        self.moves: deque[tuple[int, int]] = deque()
        self.target: Creature | None = None
        self.next_attack_at = 0.0
        self.next_regen_at = 0.0
        self.regen_carry = [0.0, 0.0]
        self.haste_until = 0.0
        self.haste = 1.0
        self.combat_until = 0.0
        self.active_at = float("-inf")  # when they last hit a monster or healed somebody else
        self.drained_at = 0.0
        # Fights with other players, see pvp.py
        self.secure = True  # only hits those who have attacked them
        self.skull = ""
        self.white_until = 0.0
        self.locked_until = 0.0  # no safe zone before that
        self.attackers: dict[int, float] = {}  # players whom they may hit back, until when
        self.hurts: dict[int, tuple[int, float]] = {}  # damage and when, by player; 0 is for monsters
        self.unjust: list[float] = []  # when they killed somebody who had not asked for it, by the clock on the wall
        self.frags = 0  # how many players they have killed
        self.pvp_changed = False  # their client takes it that nobody fights here until it hears otherwise
        self.exercise = None  # an exercise.Exercise, while they train with an exercise weapon
        self.trials: dict = {}  # ordeals.Trial, by the key of the ordeal
        self.endurance = 0  # the furthest room cleared, see endurance.py
        self.spell_ready: dict[int, float] = {}
        self.group_ready: dict[str, float] = {}

        # Changes to send at the end of the tick
        self.ack: tuple[int, int, int] | None = None
        self.spawned: dict[int, dict] = {}
        self.moved: dict[int, tuple] = {}
        self.turned: dict[int, int] = {}
        self.health: dict[int, int] = {}
        self.gone: set[int] = set()
        self.events: list[tuple] = []
        self.sheet_changed = True
        self.sent_vitals: tuple | None = None
        self.sent_look: dict | None = self.look  # the welcome tells them this one
        self.sent_target = 0
        self.items_changed: dict[int, Item | None] = {i.id: i for place in self.places for i in place.values()}
        self.purse_changed = True
        self.pile_icons: dict[tuple[int, int], str] = {}  # things on the ground, as the client knows them
        self.piles_changed: set[tuple[int, int]] = set()
        self.looking: tuple[int, int] | None = None  # the pile whose contents are open
        self.looking_changed = False
        self.trade_changed = False
        self.autosell = AutoSell()
        self.vip_points = 0  # of the whole account, see achievements.py
        self.vip = 0
        self.achieved: dict[str, float] = {}  # when they earned what, by the clock on the wall
        self.honors: dict[str, float] = {}  # likewise, of the whole account
        self.family: list[tuple[str, int]] = []  # class and level of the other characters of the account
        self.honors_changed = True
        self.next_honors_at = 0.0
        self.hauls = False  # their cavebot walks to town when there is no room, see autosell.make_room
        self.keeps: dict[str, int] = {}  # what it needs of each kind, such as potions, so that these stay
        self.autosell_changed = True
        self.unseen: set[int] = set()  # what has come to them and was not compared with what they wear yet, by id
        self.dressed_at = self.level  # the level at which that was last done
        self.next_look_at = 0.0
        self.arrangement: list[Arranged] = []  # of backpacks and bags, in order. What is not in it comes after the rest
        self.arrangement_changed = True
        self.book = Book()
        self.book_saved_at = 0.0
        self.book_unsaved = False
        self.track_changed = True
        self.quests_changed: set[str] = set(self.quests)
        self.marks: dict[int, str] = {}  # over the heads of townspeople, as the client knows them
        self.next_marks_at = 0.0
        self.leeched = [0, 0]  # health and mana that nobody has been shown yet
        self.next_leech_at = 0.0
        self.party_changed = False
        self.hunt = Tally()  # what the analyser shows, since they came in or cleared it
        self.hunt_changed = True
        self.next_hunt_at = 0.0
        self.guild_tag = ""
        self.guild_changed = False

        self.recompute()
        self.hp = self.max_hp if hp is None else max(1, min(hp, self.max_hp))
        self.mp = self.max_mp if mp is None else min(mp, self.max_mp)

    @property
    def invisible(self) -> bool:
        return "ghost" in self.modes

    def describe(self) -> dict:
        extra = {"title": self.title, "guild": self.guild_tag, "ascension": self.ascension, "skull": self.skull, "pet": None, "mount": None}
        for pet, kind in self.with_them():
            extra["mount" if kind.mount else "pet"] = kind.look
        return super().describe() | {key: value for key, value in extra.items() if value}

    def with_them(self) -> list[tuple[Pet, PetDef]]:
        """The pet at their side and the one they ride."""
        known = self.workshop.pets
        return [(pet, known[pet.key]) for pet in self.pets.values() if pet.active and pet.key in known]

    def attribute(self, key: str) -> int:
        return rules.total_attribute(self.attributes[key], self.bonuses.get(key, 0), key in self.overrides)

    def scale(self, key: str) -> float:
        """How much more an attribute does for a higher class."""
        return self.vocation.scaling.get(key, 1.0)

    def dressed(self) -> dict:
        """What others see: the outfit or the clothes of the class, and over it what they wear."""
        look = self.outfit or self.vocation.look
        worn = {SLOTS[slot]: item.kind.sprite for slot, item in sorted(self.places[WORN].items()) if SLOTS[slot] in VISIBLE and item.kind.sprite}
        return look | {"worn": worn} if worn and self.autosell.show else look

    def recompute(self) -> None:
        """Call after a change of level, attributes or equipment."""
        self.gear_changed = False
        self.look_changed = True
        self._add_up_gear()
        self.max_hp = rules.max_hp(self.vocation.hp_per_level, self.level, self.attribute("VITALITY"), self.scale("VITALITY"))
        self.max_mp = rules.max_mp(
            self.vocation.mp_per_level, self.level, self.attribute("INTELLIGENCE"), self.scale("INTELLIGENCE")
        )
        self.max_hp = max(1, round(self.max_hp * (1 + self.powers.get("HEALTH", 0) / 100)))
        self.max_mp = max(0, round(self.max_mp * (1 + self.powers.get("MANA", 0) / 100)))
        self.hp = min(self.hp, self.max_hp)
        self.mp = min(getattr(self, "mp", 0), self.max_mp)
        sturdy = max(0, 1 + self.powers.get("ARMOR", 0) / 100)
        self.gear_armor = round(self.gear_armor * sturdy)
        self.armor = rules.effective(self.attribute("DEFENSE")) * self.scale("DEFENSE") * sturdy
        self.sheet_changed = True

    def _add_up_gear(self) -> None:
        """Anything worn without the level or class for it counts for nothing, for example after losing a level."""
        worn = {slot: improved(item, self.workshop) for slot, item in self.places[WORN].items()}
        worn = {slot: kind for slot, kind in worn.items() if not unusable(self.level, self.vocation, kind)}
        self.bonuses: dict[str, int] = {}
        self.resist: dict[str, int] = {}
        self.gear_armor = 0
        for kind in worn.values():
            self.gear_armor += kind.armor
            for key, value in kind.bonuses.items():
                if key not in LEECHES:
                    self.bonuses[key] = self.bonuses.get(key, 0) + value
            for element, percent in kind.resist.items():
                self.resist[element] = min(MAX_RESIST, self.resist.get(element, 0) + percent)
        self.weapon: ItemDef = worn.get(MAIN_HAND, UNARMED)
        self.ammo: ItemDef | None = worn.get(AMMO)
        self.shield = OFF_HAND in worn
        self.enchanted = [item for item in self.places[WORN].values() if item.enchants]
        self._add_up_magic([self.places[WORN][slot] for slot in worn])

    def _add_up_magic(self, worn) -> None:
        """What tiers, enchantments, gems, rare bonuses, pets and ascension do beyond plain attack and armor."""
        self.skill_bonuses: dict[str, int] = {}
        self.added_damage: dict[str, int] = {}  # percent of your damage once more, by element
        self.powers: dict[str, float] = destiny.bonuses(self.wheel, self.vocation.line, self.destiny)  # percent, by effect
        for item in worn:
            effect = TIER_EFFECTS.get(item.kind.slot)
            if effect and (tier := self.workshop.forge.tiers[: item.tier]):
                self.powers[effect] = self.powers.get(effect, 0) + tier[-1].effect
            for effect in effects(item, self.workshop):
                self._add_effect(*effect)
        evolution = self.workshop.evolution
        for pet, kind in self.with_them():
            for effect in pet_bonuses(kind, pet, evolution.pets):
                self._add_effect(*effect)
        for step in evolution.ascensions[: self.ascension]:
            for power, percent in step.powers:
                self.powers[power] = self.powers.get(power, 0) + percent
        for (effect, target), value in self._from_tree().items():
            into = self._sums(effect)
            name = effect if into is self.powers else target
            most = MAX_RESIST if into is self.resist else 10**6
            into[name] = min(most, round(into.get(name, 0) + value, 1))

    def _from_tree(self) -> dict[tuple[str, str], float]:
        """Adding up thousands of nodes takes longer than all the rest, and they only change by being replaced as a whole."""
        now = self.tree, self.passives, self.augments, self.workshop.gems.kinds
        before, found = self._learned
        if len(before) != len(now) or any(a is not b for a, b in zip(before, now, strict=True)):
            found = web.add_up(self.tree, self, self.workshop.gems.kinds)
            self._learned = now, found
        return found

    def _sums(self, effect: str) -> dict:
        """Where an effect is added up."""
        return {
            "RESIST": self.resist, "ATTRIBUTE": self.bonuses, "SKILL": self.skill_bonuses, "DAMAGE": self.added_damage,
        }.get(effect, self.powers)  # fmt: skip

    def _add_effect(self, effect: str, target: str, value: float) -> None:
        into = self._sums(effect)
        name = target if into is not self.powers else effect
        most = ENCHANT_EFFECTS.get(effect) or (MAX_RESIST if into is self.resist else 10**6)
        into[name] = max(into.get(name, 0), min(most, round(into.get(name, 0) + value, 1)))

    def carried(self) -> list[Item]:
        return [item for _, item in sorted(self.places[BAG].items())]

    def skill(self, key: str) -> int:
        """The level that counts, with what enchantments add."""
        return self.skills[key].level + self.skill_bonuses.get(key, 0)

    def chance(self, power: str, rng) -> bool:
        """Whether something that only happens now and then happens now."""
        percent = self.powers.get(power, 0)
        return percent > 0 and rng.random() * 100 < percent

    def step_ms(self) -> int:
        faster = self.powers.get("SPEED", 0) + self.powers.get("RIDE", 0)
        return round(rules.BASE_STEP_MS * self.haste / max(0.5, 1 + faster / 100))

    def appear(self, other: Creature) -> None:
        self.known.add(other)
        self.show(other)

    def show(self, other: Creature) -> None:
        """Tell the client what somebody in view looks like."""
        if not other.invisible:
            self.spawned[other.id] = other.describe()

    def vanish(self, other: Creature) -> None:
        self.known.discard(other)
        self.hide(other)

    def hide(self, other: Creature) -> None:
        for changes in (self.moved, self.turned, self.health):
            changes.pop(other.id, None)
        if self.spawned.pop(other.id, None) is None and not other.invisible:
            self.gone.add(other.id)
        if self.target is other:
            self.target = None

    def resend_view(self) -> None:
        """Forget what the client was told, for a new connection taking over this player."""
        self.ack = None
        self.moved, self.turned, self.health, self.gone, self.events = {}, {}, {}, set(), []
        self.spawned = {other.id: other.describe() for other in self.known if not other.invisible}
        self.modes_changed = bool(self.modes or self.may)
        self.sheet_changed = True
        self.sent_vitals = None
        self.sent_look = None
        self.sent_target = 0
        self.items_changed = {i.id: i for place in self.places for i in place.values()}
        self.purse_changed = True
        self.piles_changed, self.pile_icons = set(self.pile_icons), {}
        self.looking, self.looking_changed = None, False
        self.trade_changed = self.trade is not None
        self.autosell_changed = self.track_changed = self.arrangement_changed = True
        self.passives_changed = bool(self.passives)
        self.hauls, self.keeps = False, {}  # the cavebot has stopped with the connection
        self.quests_changed = set(self.quests)
        self.marks, self.next_marks_at = {}, 0.0
        self.party_changed = self.party is not None
        self.hunt_changed, self.next_hunt_at = True, 0.0
        self.guild_changed = True
        self.pets_changed = bool(self.pets)


@dataclass(slots=True)
class Progress:
    """How far somebody is with a quest."""

    id: int  # of the quest in the database
    state: str  # ACTIVE, READY (to be handed in) or DONE
    stage: int
    counts: list[int]  # for each objective of the stage
    times: int = 0  # finished so far
    available_at: float = 0.0  # when it can be done again, by the clock on the wall


class Npc(Creature):
    def __init__(self, id: int, kind: NpcDef):
        super().__init__(id, kind.name, kind.look, 0, kind.x, kind.y, 0)
        self.kind = kind
        self.direction = kind.direction

    def describe(self) -> dict:
        return super().describe() | {"monster": False, "npc": True}


class Echo(Creature):
    """What a monster left behind. Whoever steps on it wakes it; see echoes.py."""

    def __init__(self, id: int, kind: MonsterDef, x: int, y: int, leaves_at: float):
        super().__init__(id, f"Echo of {kind.name}", kind.look, kind.level, x, y, 0)
        self.kind = kind
        self.leaves_at = leaves_at

    def describe(self) -> dict:
        return super().describe() | {"monster": False, "echo": True}


class Servant(Creature):
    """What a necromancer has woken. It goes where its owner goes and blocks nobody's way; see legion.py."""

    def __init__(self, id: int, name: str, look: dict, owner: Player, x: int, y: int, reach: int, element: str, power: float):
        super().__init__(id, name, look, owner.level, x, y, 0)
        self.owner = owner
        self.reach = reach
        self.element = element
        self.power = power  # as that of a spell
        self.until = 0.0
        self.next_think_at = 0.0
        self.next_attack_at = 0.0
        self.path: deque[int] = deque()

    def describe(self) -> dict:
        return super().describe() | {"monster": False, "servant": self.owner.id}


class Monster(Creature):
    def describe(self) -> dict:
        # The name of the strain, and how many times as hard it hits.
        info = super().describe()
        if self.strain:
            info["strain"] = [self.strain.name, self.strain.damage]
        if self.kind.dummy:
            info["dummy"] = True
        if self.kind.exercise:
            info["exercise"] = True
        if self.kind.phases:
            info["phases"] = [round(phase.below * 100) for phase in self.kind.phases]
        return info

    def __init__(
        self, id: int, kind: MonsterDef, spawn: SpawnDef, x: int, y: int, z: int, summoner: "Monster | None" = None,
        strain: StrainDef | None = None,
    ):  # fmt: skip
        name, look = (f"{strain.name} {kind.name}", strain.look(kind.look)) if strain else (kind.name, kind.look)
        super().__init__(id, name, look, kind.level, x, y, z)
        self.kind = kind
        self.strain = strain
        self.leaves_at = 0.0  # when it is gone if nobody fights it; 0 is never
        self.boss = kind.boss
        self.spawn = spawn
        self.summoner = summoner  # it vanishes with its summoner, gives no experience and never respawns
        self.minions: list[Monster] = []
        self.once = False  # called up by staff: it does not come back
        self.phase = 0  # how many of a boss's phases have begun
        self.power = self.speed = 1.0
        self.merits: dict = {}  # of a boss: what everybody did in this fight, by player id; see bosses.py
        self.fighting_since: float | None = None
        self.guarded_until = 0.0
        self.enraged = False
        self.raid = ""  # the key of the raid it came with
        self.echo = None  # echoes.Run, if it came with one
        self.run = None  # endurance.Run, likewise
        self.appeared_at = time.time()
        self.home = x, y
        self.hp = self.max_hp = round(kind.hp * strain.health) if strain else kind.hp
        self.target: Player | None = None
        self.threat: dict[int, float] = {}  # by player id; also the damage each one dealt
        self.next_think_at = 0.0
        self.next_retarget_at = 0.0
        self.ability_ready: dict[AbilityDef, float] = {}
        self.busy_until = 0.0
        self.path: deque[int] = deque()
        self.path_goal: tuple[int, int] | None = None
        self.unreachable_since: float | None = None
        self.partners: dict[int, list[float]] = {}  # of a dummy, by player id: when they last hit it, and when it strikes them next
        self.heals_at = 0.0
        self.returning = False  # walking home after giving up; cannot be hurt until it arrives


def no_answer(player: Player) -> str:
    """To whoever wants something from somebody that the computer plays."""
    return f"{player.name} is played by the computer and does not answer."
