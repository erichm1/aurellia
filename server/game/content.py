"""Read-only game data, as the simulation sees it. persistence.py fills it from the database."""

from dataclasses import asdict, dataclass, field

MOST_SCALE = 250  # percent of a sprite's own size; the same as in apps/world/looks.py


@dataclass(frozen=True, slots=True, eq=False)
class VocationDef:
    key: str
    hp_per_level: int
    mp_per_level: int
    hp_regen: int  # per 10 seconds
    mp_regen: int
    death_loss_bp: int
    skill_factors: dict[str, float]
    look: dict = field(default_factory=dict)
    starting_items: tuple[tuple[str, int], ...] = ()  # item key, quantity
    name: str = ""
    tier: int = 1
    line: frozenset[str] = frozenset()  # this class and those it was promoted from: whatever they can use, it can too
    promotes_from: str = ""
    level: int = 1  # and what else a promotion to it takes
    gold: int = 0
    quest: str = ""
    scaling: dict[str, float] = field(default_factory=dict)  # by attribute: how much more it does for this class

    def is_a(self, keys) -> bool:
        return self.key in keys or not self.line.isdisjoint(keys)


@dataclass(frozen=True, slots=True, eq=False)
class SpellDef:
    """A spell, or what happens when a potion or rune is used."""

    id: int | str  # text for items
    key: str
    name: str
    vocations: frozenset[str]
    level: int
    magic: int
    mana: int
    cooldown: float
    group: str  # ATTACK, HEALING, SUPPORT or POTION
    range: int
    effect: str  # DAMAGE, HEAL, MANA, HASTE, RAISE (wakes corpses) or BURST (blows one up)
    target: str  # SELF, SINGLE, FRIEND, AROUND, SPOT or CONE
    size: int  # radius, or length of a cone
    scaling: str  # MAGIC, WEAPON or FLAT
    power: float
    element: str
    duration: float
    mastery: str = ""  # the attribute that has to be mastered, for ultimate spells
    words: str = ""  # saying them casts it
    raises: str = ""  # what corpses become: BONES, MAGE or REVIVED, see legion.py. CORPSE: the spell leaves one


SLOTS = ("HEAD", "NECK", "BACKPACK", "MAIN_HAND", "CHEST", "OFF_HAND", "RING", "LEGS", "AMMO", "FEET")


@dataclass(frozen=True, slots=True, eq=False)
class TaintDef:
    """What beating a boss of an ordeal leaves on somebody, see ordeals.py."""

    name: str
    text: str
    effect: str
    percent: int


@dataclass(frozen=True, slots=True, eq=False)
class EnduranceDef:
    """Room after room of monsters, see endurance.py."""

    map: int  # by slot
    level: int  # of the monsters in the first room
    step: int  # levels more in each room after it
    bonus: int  # percent more experience for each room cleared before
    monsters: int  # in the first room
    most: int  # in any
    champion_every: int  # rooms
    rooms: tuple[tuple[int, int, int], ...]  # x and y on the plane, and a radius


@dataclass(frozen=True, slots=True, eq=False)
class TideDef:
    """Two maps that take turns, see tides.py."""

    low: int  # by slot
    high: int  # likewise
    seconds: int  # from one turn to the next
    warn: int  # seconds before it
    rises: str  # what players are told
    falls: str


@dataclass(frozen=True, slots=True, eq=False)
class OrdealDef:
    """A long quest against many bosses."""

    key: str
    name: str
    text: str
    opened: str  # said when all bosses before the last are beaten
    level: int
    days: int  # until what was done no longer counts, 0 for never
    keeps: bool  # beating the last boss does not start it all over
    loot: int  # percent more for each taint
    maps: frozenset[int]  # by slot
    throne: int  # the map of the last boss, likewise
    bosses: tuple[str, ...]
    final: str
    stalker: str  # comes for the tainted
    taints: tuple[TaintDef, ...]


@dataclass(frozen=True, slots=True, eq=False)
class GemDef:
    """What a gem does once it is set into equipment: (effect, target, value), one for weapons and one for anything else."""

    family: str
    grade: int
    weapon: tuple[str, str, int]
    armor: tuple[str, str, int]


@dataclass(frozen=True, slots=True, eq=False)
class ItemDef:
    """One kind of item. The things players own are `items.Item`."""

    id: int  # in the database
    key: str
    name: str
    kind: str  # EQUIPMENT, POTION, RUNE or GOODS
    slot: str = ""  # one of SLOTS, for equipment
    two_handed: bool = False
    level: int = 1
    vocations: frozenset[str] = frozenset()  # empty: anyone
    stack: int = 1
    value: int = 0  # what a merchant pays
    armor: int = 0
    attack: int = 0
    attack_range: int = 1
    weapon_skill: str = ""
    element: str = "PHYSICAL"
    ammo: str = ""  # what a weapon shoots, or what a stack of ammunition is
    bonuses: dict[str, int] = field(default_factory=dict)  # by attribute, or one of gear.LEECHES in percent
    resist: dict[str, int] = field(default_factory=dict)  # percent by element
    room: int = 0  # extra inventory slots, for backpacks
    tier_class: int = 0  # 1 to 4: how high its tier can get; 0 has none
    enchant_slots: int = 0
    most_plus: int = 0  # how far it can be refined
    sockets: int = 0  # for gems
    most_stage: int = 0  # how often it can evolve
    gem: GemDef | None = None
    use: SpellDef | None = None
    exercise: str = ""  # the skill it teaches on an exercise dummy, see exercise.py
    sprite: str = ""  # its picture, which also dresses whoever wears it
    made_for: tuple[frozenset[str], ...] = ()  # what each class that can use it is good at, see gear.serves; empty: not known


@dataclass(frozen=True, slots=True, eq=False)
class TierDef:
    """What one tier costs and gives."""

    gold: int
    dust: int
    power: int  # percent more attack and armor
    effect: float  # percent chance of what gear.TIER_EFFECTS says


@dataclass(frozen=True, slots=True, eq=False)
class ForgeDef:
    dust: ItemDef | None = None  # what every step uses up
    core: ItemDef | None = None  # what improves the odds
    chance: int = 50  # percent that a fusion works
    core_chance: int = 15  # what a core adds
    core_saves: int = 50  # percent that a core keeps the items whole after a failure
    most: tuple[int, ...] = ()  # the highest tier, for each class of items
    cost: tuple[int, ...] = ()  # multiplies the gold, for each class of items
    tiers: tuple[TierDef, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class EnchantLevel:
    value: int
    gold: int
    items: tuple[tuple[ItemDef, int], ...]


@dataclass(frozen=True, slots=True, eq=False)
class EnchantDef:
    key: str
    name: str
    slots: frozenset[str]  # of equipment
    effect: str  # see gear.ENCHANT_EFFECTS
    target: str  # the element, skill or attribute, for effects that have one
    hours: int  # of fighting
    levels: tuple[EnchantLevel, ...]


Goods = tuple[tuple[ItemDef, int], ...]


@dataclass(frozen=True, slots=True, eq=False)
class RefineDef:
    """One step from +0 to +15. The four chances are percent and always add up to 100."""

    gold: int  # for each level of the item
    items: Goods
    success: float
    fail: float  # nothing happens to the item
    downgrade: float  # it loses a step
    breaks: float  # it is gone
    power: int  # percent more attack, armor and bonuses once reached


@dataclass(frozen=True, slots=True, eq=False)
class RefiningDef:
    ward: ItemDef | None = None  # uses up one of these, and a failure does no harm
    levels: tuple[RefineDef, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class RarityDef:
    affixes: int  # how many bonuses it has
    weight: int  # how likely it is, compared with the others
    power: int  # percent more attack, armor and bonuses
    essence: int  # what melting one gives
    gold: int  # for each level of the item, to forge its bonuses anew
    items: Goods
    rise: float  # percent chance that it becomes one step rarer while doing that
    levels: int = 0  # how many item levels being that rare is worth
    from_level: int = 1  # weaker monsters never leave it


@dataclass(frozen=True, slots=True, eq=False)
class AffixDef:
    """A bonus that rare items can have."""

    key: str
    name: str
    effect: str  # see gear.ENCHANT_EFFECTS
    target: str
    slots: frozenset[str]
    rank: int  # the lowest rarity that can have it
    low: int
    high: int
    growth: int  # percent more for each level of the item
    weight: int


@dataclass(frozen=True, slots=True, eq=False)
class RaritiesDef:
    ranks: tuple[RarityDef, ...] = ()  # one for each of gear.RARITIES
    affixes: dict[str, AffixDef] = field(default_factory=dict)
    boss_rolls: int = 1  # how often a boss rolls the dice; the best counts
    scrap: ItemDef | None = None  # what melting gives
    scrap_levels: int = 5  # one more for each of so many levels
    essence: ItemDef | None = None  # and what melting rare things gives
    boss_levels: int = 0  # more item levels for what bosses leave
    level_power: int = 0  # percent more attack, armor and bonuses for each item level above the usual one
    ahead: int = 10  # how many levels below the item level somebody can already wear it


@dataclass(frozen=True, slots=True, eq=False)
class GradeDef:
    """What can be done with gems of one grade."""

    gold: int  # to combine some into one of the next grade
    chance: float
    shatter: float  # percent chance that it breaks when it is taken out for nothing
    safe_gold: int  # to take it out without that risk


@dataclass(frozen=True, slots=True, eq=False)
class GemsDef:
    combine: int = 3
    grades: tuple[GradeDef, ...] = ()
    kinds: dict[str, ItemDef] = field(default_factory=dict)  # every gem, by key


@dataclass(frozen=True, slots=True, eq=False)
class RecipeDef:
    key: str
    item: ItemDef
    quantity: int
    level: int
    gold: int
    items: Goods
    chance: float


@dataclass(frozen=True, slots=True, eq=False)
class EvolveDef:
    """What the next stage of an item or a pet takes, and what it gives."""

    gold: int
    items: Goods
    power: int  # percent
    plus: int = 0  # how far an item has to be refined first. It starts again from +0


@dataclass(frozen=True, slots=True, eq=False)
class AscensionDef:
    level: int
    back_to: int  # the level they start again from
    gold: int
    items: Goods
    points: int  # attribute points they get
    powers: tuple[tuple[str, int], ...]  # percent, for good


@dataclass(frozen=True, slots=True, eq=False)
class EvolutionDef:
    stages: tuple[EvolveDef, ...] = ()  # of items, from II to Awakened
    pets: tuple[EvolveDef, ...] = ()
    ascensions: tuple[AscensionDef, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class NodeDef:
    """Something to learn in the passive tree; see passives.py."""

    kind: str
    name: str
    effects: tuple[tuple[str, str, float], ...] = ()  # (effect, target, value)


@dataclass(frozen=True, slots=True, eq=False)
class TreeDef:
    nodes: dict[int, NodeDef] = field(default_factory=dict)
    links: dict[int, frozenset[int]] = field(default_factory=dict)  # both ways
    starts: dict[str, int] = field(default_factory=dict)  # by class
    per_level: int = 1  # points
    most: int = 0  # points from levels; 0: as many as the tree has room for
    per_ascension: int = 0
    attribute: int = 0  # what a node of that kind adds
    socket: float = 1  # how many times the effect of a gem counts
    refund: int = 0  # gold for each level to unlearn one
    free_until: int = 0  # below this level it costs nothing


@dataclass(frozen=True, slots=True, eq=False)
class PetDef:
    """An animal that comes along, or one to ride."""

    key: str
    name: str
    look: dict
    item: ItemDef  # what you use to win it over
    mount: bool
    most_level: int
    bonuses: tuple[tuple[str, str, int], ...]  # effect, target, value at its highest level


@dataclass(frozen=True, slots=True, eq=False)
class Workshop:
    forge: ForgeDef = ForgeDef()
    enchants: dict[str, EnchantDef] = field(default_factory=dict)
    refining: RefiningDef = RefiningDef()
    rarity: RaritiesDef = RaritiesDef()
    gems: GemsDef = GemsDef()
    recipes: dict[str, RecipeDef] = field(default_factory=dict)
    evolution: EvolutionDef = EvolutionDef()
    pets: dict[str, PetDef] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, eq=False)
class ProductDef:
    """Something in the store."""

    key: str
    name: str
    price: int  # crowns
    items: tuple[tuple[ItemDef, int], ...] = ()
    boost: tuple[str, int, int] | None = None  # a rate, percent more, seconds


@dataclass(frozen=True, slots=True, eq=False)
class SliceDef:
    attribute: str
    spell: str  # the ultimate spell it teaches


@dataclass(frozen=True, slots=True, eq=False)
class WheelDef:
    """See wheel.py."""

    full: int = 3000  # points that master an attribute
    bonuses: dict[str, tuple[str, float]] = field(default_factory=dict)  # by attribute: effect, percent
    classes: dict[str, tuple[SliceDef, ...]] = field(default_factory=dict)
    per_level: int = 5  # points


@dataclass(frozen=True, slots=True, eq=False)
class LootDef:
    item: ItemDef
    chance: float
    quantity: tuple[int, int]
    rank: int = 0  # bosses only: just for those who earned at least this rank


@dataclass(frozen=True, slots=True, eq=False)
class NpcDef:
    """Somebody in town. They stand still, block the way and cannot be hurt."""

    key: str
    name: str
    look: dict
    x: int
    y: int
    direction: int
    greeting: str
    bank: bool
    buys: bool  # pays every item's value
    sells: tuple[tuple[ItemDef, int], ...]  # item, price
    topics: tuple[dict, ...] = ()  # {"ask", "say", "topics"}: things to talk about, each leading to more
    trainer: bool = False  # promotes players to a higher class
    smith: bool = False  # does everything with an anvil: tiers, refining, recipes, melting, evolving
    enchanter: bool = False  # enchantments and gems


@dataclass(frozen=True, slots=True, eq=False)
class DungeonDef:
    """A map that every group gets its own copy of."""

    level: int
    max_players: int
    minutes: int  # until everybody has to leave
    lockout_minutes: int  # after beating its boss


@dataclass(frozen=True, slots=True, eq=False)
class MapDef:
    id: int  # in the database
    slot: int  # its place on the plane, see tilemap.Plane
    key: str
    name: str
    kind: str  # OVERWORLD, CAVE or DUNGEON
    file: str
    checksum: str
    dungeon: DungeonDef | None = None

    def describe(self) -> dict:
        return {"slot": self.slot, "name": self.name, "kind": self.kind, "file": self.file, "checksum": self.checksum}


@dataclass(frozen=True, slots=True, eq=False)
class LinkDef:
    """A way from one tile to another, on the same map or a different one. Places are on the plane."""

    kind: str  # STAIRS, HOLE, PORTAL and DOOR work when stepped on, LADDER and ROPE when used
    at: tuple[int, int]
    to: tuple[int, int]
    item: ItemDef | None = None  # what you need to have
    consumes: bool = False
    level: int = 1
    quest: str = ""  # that must have been finished

    @property
    def on_step(self) -> bool:
        return self.kind not in ("LADDER", "ROPE")


@dataclass(frozen=True, slots=True, eq=False)
class ChestDef:
    id: int
    key: str
    at: tuple[int, int]
    gold: int
    items: tuple[tuple[ItemDef, int], ...]
    level: int = 1
    quest: str = ""
    hours: int = 0  # until the same player can open it again; 0 is never


@dataclass(frozen=True, slots=True, eq=False)
class VeinDef:
    """Ore in the rock. It belongs to whoever digs first."""

    at: tuple[int, int]
    item: ItemDef
    quantity: tuple[int, int]
    minutes: int  # until there is some again
    level: int = 1


@dataclass(frozen=True, slots=True, eq=False)
class ObjectiveDef:
    kind: str  # KILL, DELIVER, EXPLORE or TALK
    target: str  # the key of a monster, item or zone; empty for TALK
    npc: str  # who to talk to or bring something to
    amount: int
    text: str  # as it stands in the quest log
    say: str = ""  # what the person answers


@dataclass(frozen=True, slots=True, eq=False)
class StageDef:
    journal: str
    objectives: tuple[ObjectiveDef, ...]


@dataclass(frozen=True, slots=True, eq=False)
class QuestDef:
    id: int
    key: str
    name: str
    level: int
    requires: str  # another quest, by key
    repeat: str  # NEVER, DAILY, WEEKLY or ALWAYS
    giver: str  # npc keys
    receiver: str
    offer: str
    done: str
    stages: tuple[StageDef, ...]
    xp: int
    gold: int
    items: tuple[tuple[ItemDef, int], ...]


@dataclass(frozen=True, slots=True, eq=False)
class AbilityDef:
    id: int
    kind: str  # MELEE, RANGED, AOE or HEAL
    element: str
    power: tuple[int, int]
    range: int
    radius: int
    telegraph: float
    cooldown: float
    chance: float
    # Of an AOE: CIRCLE on the target, EACH a circle on everybody, NOVA around the caster, RING the same without its middle,
    # CROSS four lines away from the caster, CONE or LINE towards the target.
    shape: str = "CIRCLE"
    from_phase: int = 0  # bosses only: not used before this phase
    linger: float = 0.0  # seconds for which the ground goes on hurting after an AOE
    key: str = ""


@dataclass(frozen=True, slots=True, eq=False)
class PhaseDef:
    """What changes when a boss falls below a share of its health."""

    below: float
    power: float  # damage multiplier from here on
    speed: float
    say: str
    summon: str | None  # monster key
    amount: int
    guard: bool = False  # nothing hurts the boss while its helpers live


@dataclass(frozen=True, slots=True, eq=False)
class MonsterDef:
    key: str
    name: str
    look: dict
    level: int
    hp: int
    xp: int
    step_ms: int
    armor: int
    resist: dict[str, int]  # percent; negative takes extra damage
    aggro_range: int
    leash_range: int
    preferred_range: int
    flee_below: float
    retarget: float
    retarget_rule: str
    abilities: tuple[AbilityDef, ...]
    boss: bool = False
    phases: tuple[PhaseDef, ...] = ()
    enrage: float = 0.0  # bosses only: seconds until it becomes far too strong; 0 is never
    dummy: bool = False  # to train on; see training.py
    exercise: bool = False  # such a dummy, but only for exercise weapons; see exercise.py
    gold: tuple[int, int] = (0, 0)
    loot: tuple[LootDef, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class StrainDef:
    """A rare, much stronger form that any ordinary monster can appear in."""

    key: str
    name: str  # goes in front of the monster's own
    chance: float  # for each monster that appears
    from_level: int  # weaker monsters never have it
    damage: float  # times as much; so are the next four
    health: float
    xp: float
    gold: float
    loot: float
    rolls: int  # how often the rarity of equipment is rolled; the best counts
    scale: int  # percent of the usual size
    aura: str
    lifetime: float  # seconds until it leaves if nobody fights it; 0 is never
    announce: bool
    item_levels: int = 0  # more for what they leave

    def look(self, look: dict) -> dict:
        return look | {"aura": self.aura, "scale": min(MOST_SCALE, look.get("scale", 100) * self.scale // 100)}


@dataclass(frozen=True, slots=True, eq=False)
class SpawnDef:
    monster: MonsterDef
    x: int
    y: int
    radius: int
    amount: int
    respawn: float


@dataclass(frozen=True, slots=True, eq=False)
class RankDef:
    """What a share of the work in a boss fight earns."""

    name: str
    share: float  # needed, with up to ten fighters
    loot: float  # times the chance of everything it leaves
    gold: float
    rolls: int  # further rolls for the rarity of equipment


@dataclass(frozen=True, slots=True, eq=False)
class BossRules:
    healing: float = 1.0  # what a point of healing counts, compared with a point of damage
    taken: float = 0.5  # and a point of damage from an ordinary blow
    ranks: tuple[RankDef, ...] = (RankDef("Fighter", 0.03, 1.0, 1.0, 0),)  # the least first


@dataclass(frozen=True, slots=True, eq=False)
class LadderDef:
    """How many kills it takes to know a creature, from some level on."""

    name: str
    from_level: int
    kills: tuple[int, int, int]
    points: tuple[int, int, int]  # earned with each of the three steps


@dataclass(frozen=True, slots=True, eq=False)
class MarkDef:
    """Bought with points and put on one creature."""

    key: str
    name: str
    effect: str  # DAMAGE, GUARD, LOOT or XP
    percent: int
    price: int


@dataclass(frozen=True, slots=True, eq=False)
class BestiaryDef:
    creatures: tuple[LadderDef, ...] = (LadderDef("Creature", 1, (25, 100, 300), (0, 0, 10)),)  # the lowest level first
    bosses: tuple[LadderDef, ...] = (LadderDef("Boss", 1, (1, 5, 15), (5, 10, 15)),)
    marks: dict[str, MarkDef] = field(default_factory=dict)
    move_gold: int = 0  # for each level of the creature, to take a mark or favor away from it
    loot: int = 10  # percent more that a favorite boss leaves
    loot_per: int = 10  # boss points for one percent more
    loot_most: int = 50
    second: int = 100  # boss points for a second favorite


@dataclass(frozen=True, slots=True, eq=False)
class EchoGroup:
    """What may come when somebody steps on an echo."""

    name: str
    weight: int
    strain: str  # key of the strain they all have, or empty
    waves: tuple[tuple[float, int], ...]  # after how many seconds, how many


@dataclass(frozen=True, slots=True, eq=False)
class EchoRules:
    chance: float = 0.0  # for each monster killed
    from_level: int = 1
    seconds: float = 120.0  # until an echo is gone
    minutes: float = 8.0  # until those who came are
    radius: int = 5
    counts: int = 1  # kills in the bestiary for each of them
    reward: float = 0.0  # for beating all: the experience of so many of them
    groups: tuple[EchoGroup, ...] = (EchoGroup("A horde", 1, "", ((0.0, 5),)),)
    warden: StrainDef | None = None
    chance_warden: float = 0.0
    chance_known: float = 0.0  # if somebody knows everything about the creature
    stronger: float = 1.0  # times the damage of the others near a warden
    reach: int = 7
    points: int = 0  # for the first warden of each kind


@dataclass(frozen=True, slots=True, eq=False)
class WaveDef:
    after: float  # seconds after the raid began
    monster: MonsterDef
    at: tuple[int, int]
    radius: int
    amount: int


@dataclass(frozen=True, slots=True, eq=False)
class RaidDef:
    """Monsters that come to a place at set times."""

    key: str
    name: str
    warning: str  # said with every announcement before it begins
    text: str  # and when it does
    days: tuple[int, ...]  # 0 is Monday; none means every day
    times: tuple[tuple[int, int], ...]  # hour and minute; none if only staff start it
    warn: tuple[int, ...]  # minutes before
    minutes: int  # until those that are left go away
    waves: tuple[WaveDef, ...]


@dataclass(frozen=True, slots=True, eq=False)
class Rates:
    """Level brackets multiplied by whatever events are running."""

    stages: tuple[tuple[str, int, int | None, float], ...] = ()  # kind, min level, max level, multiplier
    events: tuple[tuple[str, float, float, float, str], ...] = ()  # kind, start, end, multiplier, name

    def get(self, kind: str, level: int, wall_clock: float) -> float:
        rate = 1.0
        for stage_kind, low, high, multiplier in self.stages:
            if stage_kind == kind and low <= level and (high is None or level <= high):
                rate = multiplier
                break
        for event_kind, start, end, multiplier, _ in self.events:
            if event_kind == kind and start <= wall_clock < end:
                rate *= multiplier
        return rate

    def running(self, wall_clock: float) -> dict[str, dict[str, float]]:
        """The events going on right now: what each one multiplies, by name."""
        found: dict[str, dict[str, float]] = {}
        for kind, start, end, multiplier, name in self.events:
            if start <= wall_clock < end:
                found.setdefault(name, {})[kind] = multiplier
        return found


@dataclass(frozen=True, slots=True)
class AchievementDef:
    """Something to be proud of, see achievements.py."""

    key: str
    name: str
    description: str
    account: bool  # once for the whole account; otherwise every character can earn it
    points: int
    measure: str
    amount: int
    level: int = 0


@dataclass(frozen=True, slots=True)
class VipDef:
    """What a VIP level takes, and what it gives in percent."""

    points: int = 0
    xp: int = 0
    skill: int = 0
    loot: int = 0
    death: int = 0  # less is lost


@dataclass(slots=True)
class Content:
    vocations: dict[str, VocationDef] = field(default_factory=dict)
    spells: dict[int, SpellDef] = field(default_factory=dict)
    monsters: dict[str, MonsterDef] = field(default_factory=dict)
    spawns: list[SpawnDef] = field(default_factory=list)
    strains: tuple[StrainDef, ...] = ()
    bosses: BossRules = field(default_factory=BossRules)
    raids: dict[str, RaidDef] = field(default_factory=dict)
    ordeals: dict[str, OrdealDef] = field(default_factory=dict)
    endurance: EnduranceDef | None = None
    tides: tuple[TideDef, ...] = ()
    bestiary: BestiaryDef = field(default_factory=BestiaryDef)
    echoes: EchoRules = field(default_factory=EchoRules)
    towns: dict[int, tuple[int, int]] = field(default_factory=dict)
    safe_zones: list[tuple[int, int, int, int]] = field(default_factory=list)  # x1, y1, x2, y2
    jails: list[tuple[int, int, int, int]] = field(default_factory=list)  # likewise
    items: dict[str, ItemDef] = field(default_factory=dict)  # includes retired ones that players may still own
    npcs: list[NpcDef] = field(default_factory=list)
    workshop: Workshop = field(default_factory=Workshop)
    store: dict[str, ProductDef] = field(default_factory=dict)
    achievements: dict[str, AchievementDef] = field(default_factory=dict)
    vip: tuple[VipDef, ...] = ()
    wheel: WheelDef = field(default_factory=WheelDef)
    tree: TreeDef = field(default_factory=TreeDef)
    maps: dict[int, MapDef] = field(default_factory=dict)  # by slot
    links: list[LinkDef] = field(default_factory=list)
    chests: list[ChestDef] = field(default_factory=list)
    veins: list[VeinDef] = field(default_factory=list)
    quests: dict[str, QuestDef] = field(default_factory=dict)
    places: list[tuple[str, tuple[int, int, int, int]]] = field(default_factory=list)  # zones that quests lead to


def fingerprint(spawn: SpawnDef, known: dict[MonsterDef, str]) -> tuple:
    """Equal for two spawns that behave the same. How many monsters belong to it does not count: more or fewer
    of the same is no reason to replace those already there. `known` remembers the kinds from one call to the
    next, because many spawns share one and it takes long to describe."""
    kind = spawn.monster
    if kind not in known:
        parts = asdict(kind)
        for ability in parts["abilities"]:
            del ability["id"]  # changes on every publish
        del parts["loot"], parts["gold"]  # looked up when it dies
        known[kind] = repr(parts)
    return known[kind], spawn.x, spawn.y, spawn.radius, spawn.respawn
