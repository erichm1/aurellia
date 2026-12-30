"""Making equipment better: tiers and enchantments.

A tier is for good. Fusion turns two of the same item into one of the next tier
and may fail; a transfer moves a tier to another item and always works.
Enchantments always work too, but wear off while you fight in them.

Like everything players do with items, each function first checks everything,
then changes everything at once, and returns why it could not be done, or None.
"""

from . import items
from . import protocol as p
from .content import EnchantDef, ItemDef
from .creatures import Npc, Player
from .gear import BAG, WORN, Item, refits, serves
from .words import coins

TRANSFER_FROM = 2  # the lowest tier that can be moved; it arrives one lower
SAVE_SECONDS = 60  # how often the wear of enchantments is stored
STRENGTHS = ("Minor", "Greater", "Grand")


def workshop(world, player: Player, npc_id: int, service: str) -> Npc | str:
    npc = items.npc_nearby(world, player, npc_id)
    if isinstance(npc, str):
        return npc
    if not getattr(npc.kind, service):
        return f"{npc.name} cannot do that."
    if player.trade:
        return "Finish your trade first."
    return npc


def missing(player: Player, gold: int, wanted: list[tuple[ItemDef, int]]) -> str | None:
    if gold > player.gold:
        return f"That costs {coins(gold)}, and you carry {coins(player.gold)}."
    for kind, amount in wanted:
        if (have := items.spare(player, kind)) < amount:
            return f"You need {amount}x {kind.name}, and you carry {have}."
    return None


def pay(world, player: Player, gold: int, wanted: list[tuple[ItemDef, int]], reason: str, operation: str) -> None:
    items.change_gold(world, player, -gold, reason, operation)
    for kind, amount in wanted:
        items.spend(world, player, kind, amount, operation, reason)


# -------------------------------------------------------------------- tiers


def most(world, kind: ItemDef) -> int:
    """The highest tier an item can reach."""
    forge = world.content.workshop.forge
    return min(forge.most[kind.tier_class - 1], len(forge.tiers)) if kind.tier_class and forge.most else 0


def _price(world, kind: ItemDef, tier: int, cores: int) -> tuple[int, list[tuple[ItemDef, int]]]:
    """What reaching a tier costs: gold and materials."""
    forge = world.content.workshop.forge
    step = forge.tiers[tier - 1]
    wanted = [(forge.dust, step.dust), (forge.core, cores)]
    return step.gold * forge.cost[kind.tier_class - 1], [(kind, amount) for kind, amount in wanted if amount]


def _in_bag(player: Player, *ids: int) -> list[Item] | str:
    found = [items.find(player, item_id) for item_id in ids]
    if any(item is None or item.place != BAG for item in found):
        return "Put both items into your backpack."
    if len(set(ids)) != len(ids):
        return "Choose two different items."
    if len({item.test for item in found}) > 1:
        return "Test items only go together with test items."
    return found


def fuse(world, player: Player, npc_id: int, first: int, second: int, luck: bool, safety: bool) -> str | None:
    """`first` rises by one tier if it works. `luck` and `safety` each cost a core: a better chance, and less to lose."""
    npc = workshop(world, player, npc_id, "smith")
    if isinstance(npc, str):
        return npc
    found = _in_bag(player, first, second)
    if isinstance(found, str):
        return found
    item, other = found
    if item.kind is not other.kind or item.tier != other.tier:
        return "Fusion needs two of the same item, of the same tier."
    if items.is_locked(player, other):
        return f"{other.name} is locked, and the second one may be lost. Unlock it first."
    if other.gems:
        return "Take the gems out of the second one first."
    tier = item.tier + 1
    if tier > most(world, item.kind):
        return f"{item.kind.name} cannot reach a higher tier."
    gold, wanted = _price(world, item.kind, tier, luck + safety)
    if problem := missing(player, gold, wanted):
        return problem

    forge, journal, operation = world.content.workshop.forge, world.journal, world.journal.operation()
    pay(world, player, gold, wanted, "FORGE", operation)
    chance = forge.chance + (forge.core_chance if luck else 0)
    if world.rng.random() * 100 < chance:
        journal.log_item(operation, "FORGE", other.id, other.kind, -1, giver=player.id, into=item.id)
        items.destroy(world, player, other)
        _set_tier(world, player, item, tier, operation)
        tell(player, True, f"It worked! You now have {item.name}.")
    elif safety and world.rng.random() * 100 < forge.core_saves:
        tell(player, False, "It failed, but the core kept both items whole.")
    elif other.tier:
        _set_tier(world, player, other, other.tier - 1, operation)
        tell(player, False, "It failed. One of the two lost a tier.")
    else:
        journal.log_item(operation, "FORGE", other.id, other.kind, -1, giver=player.id, failed=True)
        items.destroy(world, player, other)
        tell(player, False, "It failed. One of the two broke.")
    return None


def transfer(world, player: Player, npc_id: int, source: int, target: int) -> str | None:
    """Moves a tier to another item of the same class. It arrives one lower, and the source is gone."""
    npc = workshop(world, player, npc_id, "smith")
    if isinstance(npc, str):
        return npc
    found = _in_bag(player, source, target)
    if isinstance(found, str):
        return found
    old, new = found
    if not new.kind.tier_class or old.kind.tier_class != new.kind.tier_class:
        return "Both items must be of the same class."
    if old.tier < TRANSFER_FROM:
        return f"Only items of tier {TRANSFER_FROM} or higher can give their tier away."
    if new.tier:
        return f"{new.kind.name} already has a tier."
    if items.is_locked(player, old):
        return items.LOCKED
    if old.gems:
        return f"Take the gems out of {old.name} first."
    tier = old.tier - 1
    if tier > most(world, new.kind):
        return f"{new.kind.name} cannot reach tier {tier}."
    gold, wanted = _price(world, new.kind, tier, 1)
    if problem := missing(player, gold, wanted):
        return problem
    operation = world.journal.operation()
    pay(world, player, gold, wanted, "FORGE", operation)
    world.journal.log_item(operation, "FORGE", old.id, old.kind, -1, giver=player.id, into=new.id, tier=old.tier)
    items.destroy(world, player, old)
    _set_tier(world, player, new, tier, operation)
    tell(player, True, f"You now have {new.name}.")
    return None


def _set_tier(world, player: Player, item: Item, tier: int, operation: str) -> None:
    world.journal.log_item(operation, "FORGE", item.id, item.kind, 0, giver=player.id, taker=player.id, tier=[item.tier, tier])
    item.tier = tier
    items.changed(world, player, item)


def tell(player: Player, worked: bool, text: str) -> None:
    player.events.append((p.E_FORGED, worked, text))
    player.events.append((p.E_NOTE, text))


# ------------------------------------------------------------- enchantments


def suits(enchant: EnchantDef, kind: ItemDef) -> bool:
    return kind.slot in enchant.slots and kind.enchant_slots > 0 and serves(kind, enchant.effect, enchant.target)


@refits
def enchant(world, player: Player, npc_id: int, item_id: int, key: str, level: int) -> str | None:
    """Puts an enchantment on an item, or renews it. Level 0 takes it off."""
    npc = workshop(world, player, npc_id, "enchanter")
    if isinstance(npc, str):
        return npc
    item = items.find(player, item_id)
    if item is None or item.place not in (BAG, WORN):
        return items.GONE
    old = next((e for e in item.enchants if e[0] == key), None)
    if level == 0:
        if old is None:
            return "It does not have that enchantment."
        text = f"The enchantment on {item.name} is gone."
        _replace(world, player, item, key, None)
        tell(player, True, text)
        return None
    kind = world.content.workshop.enchants.get(key)
    if kind is None or level > len(kind.levels):
        return "There is no such enchantment."
    if not suits(kind, item.kind):
        return f"{kind.name} does not work on {item.kind.name}."
    if old is None and len(item.enchants) >= item.kind.enchant_slots:
        return f"{item.kind.name} cannot hold more enchantments. Take one off first."
    if old and old[1] > level:
        return "A stronger one is already on it."
    step = kind.levels[level - 1]
    if problem := missing(player, step.gold, list(step.items)):
        return problem
    operation = world.journal.operation()
    pay(world, player, step.gold, list(step.items), "ENCHANT", operation)
    _replace(world, player, item, key, [key, level, kind.hours * 3600])
    world.journal.log_item(
        operation, "ENCHANT", item.id, item.kind, 0, giver=player.id, taker=player.id, enchantment=f"{STRENGTHS[level - 1]} {kind.name}"
    )
    tell(player, True, f"{item.name} now has {STRENGTHS[level - 1]} {kind.name}.")
    return None


def _replace(world, player: Player, item: Item, key: str, fresh: list | None) -> None:
    item.enchants = [*(e for e in item.enchants if e[0] != key), *([fresh] if fresh else [])]
    player.gear_changed |= item.place == WORN
    items.changed(world, player, item)


@refits
def wear(world, player: Player) -> None:
    """Call once a second while they fight: enchantments last for a time of fighting, not of standing around."""
    for item in player.enchanted:
        spent = False
        for entry in item.enchants:
            entry[2] -= 1
            spent |= entry[2] <= 0
        if spent:
            names = world.content.workshop.enchants
            for key, _, left in item.enchants:
                if left <= 0 and key in names:
                    player.events.append((p.E_NOTE, f"{names[key].name} on your {item.kind.name} has worn off."))
            item.enchants = [entry for entry in item.enchants if entry[2] > 0]
            player.gear_changed = True
        if spent or any(entry[2] % SAVE_SECONDS == 0 for entry in item.enchants):
            items.changed(world, player, item)


def remember_wear(world, player: Player) -> None:
    """Call when they leave the game, so that the last minute counts too."""
    for item in player.enchanted:
        world.journal.item(item)
