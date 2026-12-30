"""Items as things: a stack with an owner and a place, and what may be worn."""

import functools
from dataclasses import replace

from . import rules
from .content import SLOTS, ItemDef, VocationDef, Workshop

BAG, WORN, DEPOT, PACKS = range(4)  # PACKS: the backpacks and bags somebody carries besides the one they wear, see packs.py
MAIN_HAND, OFF_HAND, AMMO, BACKPACK = (SLOTS.index(slot) for slot in ("MAIN_HAND", "OFF_HAND", "AMMO", "BACKPACK"))

ATTRIBUTE_FOR = dict.fromkeys(rules.SKILLS, "STRENGTH") | {"DISTANCE": "DEXTERITY", "MAGIC": "INTELLIGENCE"}
# The attributes that go with each kind of weapon. Those, and the skills, are of no use to anybody else: see serves.
MAIN = {"SWORD": {"STRENGTH"}, "AXE": {"STRENGTH"}, "CLUB": {"STRENGTH"}, "MELEE": {"STRENGTH", "DEXTERITY"}, "DISTANCE": {"DEXTERITY"}, "MAGIC": {"INTELLIGENCE"}}
SPECIAL = frozenset({"STRENGTH", "DEXTERITY", "INTELLIGENCE", *rules.SKILLS})
UNARMED = ItemDef(0, "", "Fists", "EQUIPMENT", "MAIN_HAND", attack=5, weapon_skill="MELEE")
MAX_RESIST = 75  # percent
LEECHES = ("LIFE_LEECH", "MANA_LEECH")  # percent of your damage that comes back; items can have them among their own bonuses
# What the tier of something you wear can do, besides more attack or armor.
TIER_EFFECTS = {"MAIN_HAND": "DEADLY", "CHEST": "DODGE", "HEAD": "CLARITY"}
PACK_ROOM = 20  # the most slots of a backpack
TIER_SLOTS = ("MAIN_HAND", "OFF_HAND", "HEAD", "CHEST", "LEGS", "FEET")  # what can have tiers and enchantments
DEADLY = 1.6  # times the damage
# What enchantments, gems and the bonuses of rare items can do, and the most of it that counts on one player. 0: no limit of its own.
ENCHANT_EFFECTS = {
    "LIFE_LEECH": 30, "MANA_LEECH": 20, "CRIT": 25, "SPEED": 30, "DAMAGE": 60, "RESIST": 0, "SKILL": 0, "ATTRIBUTE": 0,
    "HEALTH": 40, "MANA": 40, "GUARD": 20,
}  # fmt: skip
RARITIES = ("Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic")
STAGES = ("I", "II", "III", "Awakened")  # of evolution
MOST_PLUS = 15
MOST_SOCKETS = 4
PLAIN = [0, 0, 0, [], [], 0]


class Item:
    """One stack, in exactly one slot of one player. Off a player it is only a value being handed over."""

    __slots__ = (
        "id", "kind", "quantity", "owner", "place", "slot", "test", "tier", "enchants", "plus", "rarity", "stage", "affixes", "gems", "level",
    )  # fmt: skip

    def __init__(
        self, id: int, kind: ItemDef, quantity: int, place: int = BAG, slot: int = 0, test: bool = False,
        tier: int = 0, enchants: list[list] | None = None, craft: list | None = None,
    ):  # fmt: skip
        self.id = id  # 0 until somebody owns it
        self.kind = kind
        self.quantity = quantity
        self.owner = 0
        self.place = place
        self.slot = slot
        self.test = test  # given out by staff: it works, but it can never reach another player
        self.tier = tier
        self.enchants = enchants or []  # [key, level, seconds of fighting left]
        # How far it is refined, how rare it is, how often it has evolved, what its rarity adds as [key, value], the gems in it by key,
        # and its item level, which only rare things have: the level of what it came from, and more for its rarity.
        self.plus, self.rarity, self.stage, affixes, gems, self.level = craft or PLAIN
        self.affixes = [list(entry) for entry in affixes]
        self.gems = list(gems)

    @property
    def name(self) -> str:
        words = [RARITIES[self.rarity]] if self.rarity else []
        words += ["Awakened", self.kind.name] if self.stage == 3 else [self.kind.name, STAGES[self.stage]] if self.stage else [self.kind.name]
        words += [f"+{self.plus}"] if self.plus else []
        words += [f"(tier {self.tier})"] if self.tier else []
        return " ".join(words)

    @property
    def craft(self) -> list | None:
        """What makes this one different from others of its kind, besides tier and enchantments. None if nothing does."""
        if not (self.plus or self.rarity or self.stage or self.affixes or self.gems):
            return None
        return [self.plus, self.rarity, self.stage, [list(entry) for entry in self.affixes], list(self.gems), self.level]

    @property
    def item_level(self) -> int:
        """That of common things, and of rare ones from before there were item levels, is the usual one of their kind."""
        return max(self.level, self.kind.level)

    @property
    def unique(self) -> bool:
        """Whether it differs from others of its kind by more than its tier."""
        return bool(self.enchants or self.craft)

    @property
    def improved(self) -> bool:
        return bool(self.tier or self.unique)

    @property
    def quality(self) -> tuple:
        """The better one of two comes later in order."""
        return self.tier, self.stage, self.plus, self.rarity, self.level

    def part(self, id: int, quantity: int) -> "Item":
        """Some of this stack, as a stack of its own."""
        return Item(id, self.kind, quantity, test=self.test, tier=self.tier, enchants=[list(e) for e in self.enchants], craft=self.craft)

    def describe(self) -> tuple:
        return self.id, self.kind.key, self.quantity, self.place, self.slot, self.test, self.tier, self.enchants, self.craft

    def stacks_with(self, other: "Item") -> bool:
        return self.kind is other.kind and self.test == other.test and not (self.improved or other.improved)


def refits(action):
    """Works out a player's numbers again once a change of equipment is complete, never in the middle of one."""

    @functools.wraps(action)
    def wrapped(world, player, *args):
        result = action(world, player, *args)
        if player.gear_changed:
            player.recompute()
        return result

    return wrapped


def unusable(level: int, vocation: VocationDef, kind: ItemDef) -> str | None:
    """Why somebody cannot use an item, or None."""
    if level < kind.level:
        return f"{kind.name} needs level {kind.level}."
    if kind.vocations and not vocation.is_a(kind.vocations):
        return f"Your class cannot use {kind.name}."
    return None


def weapon_skills(vocation: VocationDef) -> set[str]:
    """What a class is best with. Bare hands only count if there is nothing else, which makes a monk."""
    skills = {skill: vocation.skill_factors.get(skill, 9.0) for skill in MAIN}
    best = {skill for skill, factor in skills.items() if factor == min(skills.values())}
    return best - {"MELEE"} or best


def good_at(vocation: VocationDef) -> frozenset[str]:
    """The skills and attributes that are a class's own. Vitality, defense and luck are everybody's."""
    skills, factors = weapon_skills(vocation), vocation.skill_factors
    shield = {"SHIELDING"} if factors.get("SHIELDING", 9.0) <= min(factors.values(), default=0) else set()
    return frozenset(skills.union(shield, *(MAIN[skill] for skill in skills)))


def made_for(kind: ItemDef) -> tuple[frozenset[str], ...]:
    """What it may help with, as one set for each class that could use it. A weapon helps with itself and nothing else."""
    if kind.slot == "MAIN_HAND" and kind.weapon_skill in MAIN:
        return (frozenset({kind.weapon_skill, *MAIN[kind.weapon_skill]}),)
    return kind.made_for or (SPECIAL,)


def special(effect: str, target: str) -> str:
    """The attribute or skill that something adds to, if that is only of use to some classes."""
    return target if effect in ("ATTRIBUTE", "SKILL") and target in SPECIAL else ""


def serves(kind: ItemDef, effect: str, target: str) -> bool:
    """Whether a bonus, a gem or an enchantment does anything for somebody who would use this: no axe skill on a sword."""
    wanted = special(effect, target)
    return not wanted or any(wanted in own for own in made_for(kind))


def gem_effect(gem: ItemDef, kind: ItemDef) -> tuple[str, str, int]:
    """What a gem does in some item, as (effect, target, value)."""
    return gem.gem.weapon if kind.slot == "MAIN_HAND" else gem.gem.armor


def improved(item: Item, workshop: Workshop) -> ItemDef:
    """What an item is worth to whoever wears it, and the level that takes, once its tier and everything done to it are counted."""
    kind, tiers = item.kind, workshop.forge.tiers[: item.tier]  # there may be fewer than when it was made
    more = _step(workshop.refining.levels, item.plus) + _step(workshop.evolution.stages, item.stage)
    more += workshop.rarity.ranks[item.rarity].power if item.rarity and workshop.rarity.ranks else 0
    more += workshop.rarity.level_power * (item.item_level - kind.level)
    level = max(kind.level, item.item_level - workshop.rarity.ahead)
    tier = tiers[-1].power if tiers else 0
    if not more and level == kind.level and not (tier and (kind.attack or kind.armor)):
        return kind
    grow = lambda value, percent: -(-value * (100 + percent) // 100)  # noqa: E731 - rounded up, so that every step counts
    bonuses = {key: grow(value, more) if value > 0 and key not in LEECHES else value for key, value in kind.bonuses.items()}
    return replace(kind, level=level, attack=grow(kind.attack, tier + more), armor=grow(kind.armor, tier + more), bonuses=bonuses)


def _step(steps: tuple, reached: int) -> int:
    """The power of the last step reached, in percent."""
    return steps[: min(reached, len(steps))][-1].power if reached and steps else 0


def effects(item: Item, workshop: Workshop):
    """Everything an item does beyond attack, armor and the attributes it adds, as (effect, target, value)."""
    yield from ((leech, "", item.kind.bonuses[leech]) for leech in LEECHES if leech in item.kind.bonuses)
    for key, level, _ in item.enchants:
        enchant = workshop.enchants.get(key)
        if enchant and level <= len(enchant.levels):  # else it was taken out of the game
            yield enchant.effect, enchant.target, enchant.levels[level - 1].value
    for key, value in item.affixes:
        if affix := workshop.rarity.affixes.get(key):
            yield affix.effect, affix.target, value
    for key in item.gems:
        if gem := workshop.gems.kinds.get(key):
            yield gem.gem.weapon if item.kind.slot == "MAIN_HAND" else gem.gem.armor
