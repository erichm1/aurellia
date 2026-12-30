"""What else a smith and an enchanter do: refining, rarities, melting, recipes, evolving and gems.

Refining takes equipment from +0 to +15. Every step has its own odds of working,
of doing nothing, of losing a step and of breaking the item. Rarity decides how
many bonuses an item has; reforging rolls them anew. Its item level, which comes
from the monster that left it, decides how strong they are. A refined item can evolve,
which makes it stronger for good but starts it again from +0. Gems go into
sockets and come out again.

As in forge.py, each function first checks everything, then changes everything
at once, and returns why it could not be done, or None.
"""

from collections import Counter

from . import forge, items
from .content import AffixDef, ItemDef
from .creatures import Player
from .gear import AMMO, BACKPACK, BAG, PLAIN, RARITIES, SLOTS, STAGES, WORN, Item, gem_effect, made_for, refits, serves, special

MOST_TIMES = 100  # of one recipe at once
CRAFTED_AHEAD = 10  # how far the level of whoever makes something can lift its item level
IN_BAG = "Put it into your backpack first."
NO_ROOM = "Make some room in your backpack first."


def can_be_rare(kind: ItemDef) -> bool:
    return bool(kind.slot) and SLOTS.index(kind.slot) not in (AMMO, BACKPACK)


# ----------------------------------------------------------------- rarities


def _fits(affix: AffixDef, kind: ItemDef, rarity: int) -> bool:
    return kind.slot in affix.slots and affix.rank <= rarity


def _classes(kind: ItemDef) -> list[frozenset[str]]:
    """What the classes it is meant for are good at: those that need all of what every one of its kind adds, if there are such."""
    own = {key for key, value in kind.bonuses.items() if value > 0 and special("ATTRIBUTE", key)}
    return [good for good in made_for(kind) if own <= good] or list(made_for(kind))


def _narrow(classes: list[frozenset[str]], affix: AffixDef) -> list[frozenset[str]]:
    """Which of these classes it is still good for with another bonus. None: it does not go with the others."""
    wanted = special(affix.effect, affix.target)
    return [good for good in classes if not wanted or wanted in good]


def _bonuses(world, kind: ItemDef, rarity: int, level: int) -> list[list]:
    """As many different bonuses as the rarity gives, with values that grow with the item level."""
    rules, rng = world.content.workshop.rarity, world.rng
    left, found, classes = [affix for affix in rules.affixes.values() if _fits(affix, kind, rarity)], [], _classes(kind)
    while (left := [affix for affix in left if _narrow(classes, affix)]) and len(found) < rules.ranks[rarity].affixes:
        [affix] = rng.choices(left, [affix.weight for affix in left])
        left.remove(affix)
        classes = _narrow(classes, affix)
        found.append([affix.key, _value(affix, level, rng.randint(affix.low, affix.high))])
    return found


def mended(rules, kind: ItemDef, rarity: int, level: int, bonuses: list[list]) -> list[list]:
    """The same bonuses, but for those that nobody who uses it needs: others that are as strong take their place.
    It always does the same, and nothing to what is already right."""
    classes, found = _classes(kind), []
    for key, value in bonuses:
        affix = rules.affixes.get(key)
        fits = _narrow(classes, affix) if affix else classes
        classes = fits or classes
        found.append([key, value] if fits else None)
    for n, (key, value) in enumerate(bonuses):
        if found[n]:
            continue
        old, used = rules.affixes[key], {entry[0] for entry in found if entry}
        choice = [affix for affix in rules.affixes.values() if affix.key not in used and _fits(affix, kind, rarity) and _narrow(classes, affix)]

        def order(affix):  # something of the same sort, best what all these classes are good at; else what is most common
            wanted = special(affix.effect, affix.target)
            return affix.effect != old.effect, bool(wanted) and len(_narrow(classes, affix)) < len(classes), not wanted, -affix.weight

        if choice:
            new = min(choice, key=order)
            classes = _narrow(classes, new)
            low, high, least, most = _value(old, level, old.low), _value(old, level, old.high), _value(new, level, new.low), _value(new, level, new.high)
            share = min(1, max(0, (value - low) / (high - low))) if high > low else 1
            found[n] = [new.key, round(least + share * (most - least))]
    return [entry for entry in found if entry]


def _value(affix: AffixDef, level: int, rolled: int) -> int:
    return rolled * (100 + affix.growth * level) // 100


def roll(world, kind: ItemDef, rolls: int = 1, source: int = 0) -> list | None:
    """How something newly found or made turns out, for `Item(craft=...)`. The best of several rolls counts.

    `source` is the level of what it comes from.
    """
    ranks = world.content.workshop.rarity.ranks
    if not ranks or not can_be_rare(kind):
        return None
    level = max(source, kind.level)
    rarity = max(world.rng.choices(range(len(ranks)), [rank.weight * (rank.from_level <= level) for rank in ranks], k=rolls))
    level += ranks[rarity].levels
    return [0, rarity, 0, _bonuses(world, kind, rarity, level), [], level] if rarity else None


# ------------------------------------------------------------------- shared


def _mine(player: Player, item_id: int) -> Item | str:
    item = items.find(player, item_id)
    if item is None:
        return items.GONE
    return item if item.place == BAG else IN_BAG


def _changed(world, player: Player, item: Item, reason: str, operation: str, **detail) -> None:
    world.journal.log_item(operation, reason, item.id, item.kind, 0, giver=player.id, taker=player.id, **detail)
    player.gear_changed |= item.place == WORN
    items.changed(world, player, item)


def _create(world, player: Player, kind: ItemDef, amount: int, reason: str, operation: str, test: bool = False, **detail) -> None:
    """Puts something new into the backpack. Check that there is room before."""
    for item_id, went in items.receive(world, player, Item(0, kind, amount, test=test)):
        world.journal.log_item(operation, reason, item_id, kind, went, taker=player.id, **detail)


# ------------------------------------------------------------------- anvil


def refine(world, player: Player, item_id: int, ward: bool) -> str | None:
    """One step towards +15. A ward keeps the item from harm if it fails."""
    item = _mine(player, item_id)
    if isinstance(item, str):
        return item
    rules = world.content.workshop.refining
    if item.plus >= min(item.kind.most_plus, len(rules.levels)):
        return f"{item.name} cannot be refined any further." if item.kind.most_plus else f"{item.kind.name} cannot be refined."
    step = rules.levels[item.plus]
    wanted = list(step.items) + ([(rules.ward, 1)] if ward else [])
    gold = step.gold * item.kind.level
    if problem := forge.missing(player, gold, _summed(wanted)):
        return problem
    operation, name, old = world.journal.operation(), item.name, item.plus
    forge.pay(world, player, gold, _summed(wanted), "REFINE", operation)
    rolled = world.rng.random() * 100
    if rolled < step.success:
        item.plus += 1
        text = f"It worked! You now have {item.name}."
    elif rolled < step.success + step.fail or ward:
        forge.tell(player, False, f"It failed, but {name} is unharmed.")
        return None
    elif rolled < step.success + step.fail + step.downgrade:
        item.plus -= 1 if item.plus else 0
        text = f"It failed. {name} is now +{item.plus}."
    else:
        world.journal.log_item(operation, "REFINE", item.id, item.kind, -1, giver=player.id, broke=name)
        items.destroy(world, player, item)
        forge.tell(player, False, f"{name} broke.")
        return None
    _changed(world, player, item, "REFINE", operation, plus=[old, item.plus])
    forge.tell(player, item.plus > old, text)
    return None


def _summed(wanted: list[tuple[ItemDef, int]]) -> list[tuple[ItemDef, int]]:
    """The same material asked for twice is asked for once, in the full amount."""
    total: Counter[ItemDef] = Counter()
    for kind, amount in wanted:
        total[kind] += amount
    return list(total.items())


def reforge(world, player: Player, item_id: int) -> str | None:
    """Rolls the bonuses of an item anew. With some luck it becomes one step rarer."""
    item = _mine(player, item_id)
    if isinstance(item, str):
        return item
    ranks = world.content.workshop.rarity.ranks
    if not ranks or not can_be_rare(item.kind):
        return f"{item.kind.name} cannot have bonuses."
    rank = ranks[item.rarity]
    if not rank.affixes and not rank.rise:
        return f"There is nothing to reforge on {item.kind.name}."
    gold = rank.gold * item.item_level
    if problem := forge.missing(player, gold, list(rank.items)):
        return problem
    operation, old = world.journal.operation(), (item.rarity, item.affixes)
    forge.pay(world, player, gold, list(rank.items), "REFORGE", operation)
    rises = item.rarity + 1 < len(ranks) and world.rng.random() * 100 < rank.rise
    if not rises and not rank.affixes:
        forge.tell(player, False, f"{item.name} stays as it is.")
        return None
    if rises:
        item.level = item.item_level + ranks[item.rarity + 1].levels - rank.levels
        item.rarity += 1
    item.affixes = _bonuses(world, item.kind, item.rarity, item.item_level)
    _changed(world, player, item, "REFORGE", operation, rarity=[old[0], item.rarity], before=old[1], after=[list(a) for a in item.affixes])
    forge.tell(player, True, f"It became rarer! You now have {item.name}." if rises else f"{item.name} has new bonuses.")
    return None


def melted(world, item: Item) -> list[tuple[ItemDef, int]]:
    """What is left of a piece of equipment after melting it."""
    rules = world.content.workshop.rarity
    if not rules.scrap or not can_be_rare(item.kind):
        return []
    parts = [(rules.scrap, 1 + item.kind.level // rules.scrap_levels), (rules.essence, rules.ranks[item.rarity].essence)]
    return [(kind, amount) for kind, amount in parts if amount]


def melt(world, player: Player, item_id: int) -> str | None:
    item = _mine(player, item_id)
    if isinstance(item, str):
        return item
    parts = melted(world, item)
    if not parts:
        return f"{item.kind.name} cannot be melted."
    if item.test:
        return "Test items cannot be melted."
    if items.is_locked(player, item):
        return items.LOCKED
    if item.gems:
        return f"Take the gems out of {item.name} first."
    if not items.fits(player, parts, {item.id: 1}):
        return NO_ROOM
    operation = world.journal.operation()
    world.journal.log_item(operation, "MELT", item.id, item.kind, -1, giver=player.id, name=item.name)
    items.destroy(world, player, item)
    for kind, amount in parts:
        _create(world, player, kind, amount, "MELT", operation)
    forge.tell(player, True, f"{item.name} is now {', '.join(f'{amount}x {kind.name}' for kind, amount in parts)}.")
    return None


def make(world, player: Player, key: str, times: int) -> str | None:
    """Follows a recipe, maybe several times."""
    recipe = world.content.workshop.recipes.get(key)
    if recipe is None:
        return "There is no such recipe."
    if player.level < recipe.level:
        return f"You need level {recipe.level} for that."
    times = max(1, min(times, MOST_TIMES))
    wanted = [(kind, amount * times) for kind, amount in recipe.items]
    if problem := forge.missing(player, recipe.gold * times, wanted):
        return problem
    if not items.fits(player, [(recipe.item, recipe.quantity * times)]):
        return NO_ROOM
    operation = world.journal.operation()
    forge.pay(world, player, recipe.gold * times, wanted, "CRAFT", operation)
    worked = sum(world.rng.random() * 100 < recipe.chance for _ in range(times))
    if not worked:
        forge.tell(player, False, "It failed, and the materials are gone.")
        return None
    best = None
    if can_be_rare(recipe.item):
        for _ in range(worked * recipe.quantity):
            made = Item(0, recipe.item, 1, craft=roll(world, recipe.item, source=min(player.level, recipe.item.level + CRAFTED_AHEAD)))
            for item_id, _ in items.receive(world, player, made):
                world.journal.log_item(operation, "CRAFT", item_id, recipe.item, 1, taker=player.id, recipe=key, rarity=made.rarity)
            best = max(best or made, made, key=lambda item: item.rarity)
    else:
        _create(world, player, recipe.item, worked * recipe.quantity, "CRAFT", operation, recipe=key)
    name = best.name if best else recipe.item.name
    amount = worked * recipe.quantity
    lost = f" {times - worked} of {times} failed." if worked < times else ""
    forge.tell(player, True, f"You made {f'{amount}x ' if amount > 1 else ''}{name}.{lost}")
    return None


def evolve(world, player: Player, item_id: int) -> str | None:
    """The next stage of an item: stronger for good, and again from +0."""
    item = _mine(player, item_id)
    if isinstance(item, str):
        return item
    stages = world.content.workshop.evolution.stages
    if item.stage >= min(item.kind.most_stage, len(stages)):
        return f"{item.name} cannot evolve any further." if item.kind.most_stage else f"{item.kind.name} cannot evolve."
    step = stages[item.stage]
    if item.plus < step.plus:
        return f"It has to be refined to +{step.plus} first."
    if problem := forge.missing(player, step.gold, list(step.items)):
        return problem
    operation, name, plus = world.journal.operation(), item.name, item.plus
    forge.pay(world, player, step.gold, list(step.items), "EVOLVE", operation)
    item.stage, item.plus = item.stage + 1, 0
    _changed(world, player, item, "EVOLVE", operation, stage=[item.stage - 1, item.stage], plus=plus)
    forge.tell(player, True, f"{name} has evolved into {item.name}.")
    if item.stage == len(STAGES) - 1:
        world.notices.append(f"{player.name} has awakened {item.kind.name}.")
    return None


# --------------------------------------------------------------------- gems


def set_gem(world, player: Player, item_id: int, key: str) -> str | None:
    """Puts a gem into a free socket, also of something you wear."""
    item, gem = items.find(player, item_id), world.content.workshop.gems.kinds.get(key)
    if item is None or item.place not in (BAG, WORN):
        return items.GONE
    if gem is None:
        return "That is not a gem."
    if len(item.gems) >= item.kind.sockets:
        return f"{item.name} has no free socket." if item.kind.sockets else f"{item.kind.name} has no sockets."
    effect, target, _ = gem_effect(gem, item.kind)
    if not serves(item.kind, effect, target):
        return f"{gem.name} adds {target.lower()} here, and nobody who uses {item.kind.name} needs that."
    if problem := forge.missing(player, 0, [(gem, 1)]):
        return problem
    operation = world.journal.operation()
    items.spend(world, player, gem, 1, operation, "GEM", into=item.id)
    item.gems.append(key)
    _changed(world, player, item, "GEM", operation, gems=list(item.gems))
    forge.tell(player, True, f"{gem.name} is now in {item.name}.")
    return None


def take_gem(world, player: Player, item_id: int, index: int, safe: bool) -> str | None:
    """Takes a gem out: for gold without any risk, or for nothing and it may shatter."""
    item, rules = items.find(player, item_id), world.content.workshop.gems
    if item is None or item.place not in (BAG, WORN) or not 0 <= index < len(item.gems):
        return items.GONE
    key = item.gems[index]
    gem = rules.kinds.get(key)
    grade = rules.grades[gem.gem.grade - 1] if gem else None
    gold = grade.safe_gold if grade and safe else 0
    if problem := forge.missing(player, gold, []):
        return problem
    if gem and not items.fits(player, [(gem, 1)]):
        return NO_ROOM
    operation = world.journal.operation()
    items.change_gold(world, player, -gold, "GEM", operation)
    del item.gems[index]
    whole = gem and (safe or world.rng.random() * 100 >= grade.shatter)
    _changed(world, player, item, "GEM", operation, gems=list(item.gems), **({} if whole else {"lost": key}))
    if whole:  # what comes out of a test item can never be real
        _create(world, player, gem, 1, "GEM", operation, item.test, source=item.id)
    forge.tell(player, bool(whole), f"You took {gem.name} out of {item.name}." if whole else f"{gem.name if gem else 'The gem'} shattered.")
    return None


def combine(world, player: Player, key: str, times: int) -> str | None:
    """Several gems of one kind become one of the next grade."""
    rules = world.content.workshop.gems
    gem = rules.kinds.get(key)
    if gem is None:
        return "That is not a gem."
    better = next((k for k in rules.kinds.values() if (k.gem.family, k.gem.grade) == (gem.gem.family, gem.gem.grade + 1)), None)
    if better is None:
        return f"There is nothing better than {gem.name}."
    times, grade = max(1, min(times, MOST_TIMES)), rules.grades[gem.gem.grade - 1]
    wanted = [(gem, rules.combine * times)]
    if problem := forge.missing(player, grade.gold * times, wanted):
        return problem
    if not items.fits(player, [(better, times)]):
        return NO_ROOM
    operation = world.journal.operation()
    forge.pay(world, player, grade.gold * times, wanted, "GEM", operation)
    worked = sum(world.rng.random() * 100 < grade.chance for _ in range(times))
    if worked:
        _create(world, player, better, worked, "GEM", operation, combined=key)
    lost = f" {times - worked} of {times} failed." if worked < times and times > 1 else ""
    forge.tell(player, worked > 0, f"You now have {worked}x {better.name}.{lost}" if worked else "It failed, and the gems are gone.")
    return None


# ------------------------------------------------------------------ actions

SMITH = {"refine", "reforge", "melt", "make", "evolve"}
ENCHANTER = {"set", "take", "combine"}


@refits
def act(world, player: Player, npc_id: int, action: str, a: int | str, b: int | str) -> str | None:
    """Everything players ask for at the workshop. What `a` and `b` are depends on the action."""
    npc = forge.workshop(world, player, npc_id, "smith" if action in SMITH else "enchanter")
    if isinstance(npc, str):
        return npc
    match action, a, b:
        case "refine", int(), int():
            return refine(world, player, a, bool(b))
        case "reforge", int(), _:
            return reforge(world, player, a)
        case "melt", int(), _:
            return melt(world, player, a)
        case "make", str(), int():
            return make(world, player, a, b)
        case "evolve", int(), _:
            return evolve(world, player, a)
        case "set", int(), str():
            return set_gem(world, player, a, b)
        case "take", int(), int():  # the socket, plus 10 to pay for it
            return take_gem(world, player, a, b % 10, b >= 10)
        case "combine", str(), int():
            return combine(world, player, a, b)
    return "That cannot be done."


# -------------------------------------------------------------------- staff


@refits
def adjust(world, player: Player, item: Item, tier: int, enchants: list[tuple[str, int]], craft: dict | None, actor: str) -> dict:
    """Staff set what has been done to an item, for nothing. Returns what changed. A new rarity or item level comes with new bonuses."""
    known = world.content.workshop.enchants
    before = _summary(world, item)
    left = {key: seconds for key, _, seconds in item.enchants}
    old = [e[:2] for e in item.enchants]
    item.tier = tier
    item.enchants = [
        [key, level, left[key] if [key, level] in old else known[key].hours * 3600] for key, level in enchants
    ]  # fmt: skip
    if craft is not None:
        item.plus, item.stage, item.gems = craft["plus"], craft["stage"], list(craft["gems"])
        level = max(craft.get("level") or item.item_level, item.kind.level) if craft["rarity"] else 0
        if craft["rarity"] != item.rarity or level and level != item.item_level:
            item.rarity, item.level = craft["rarity"], level
            item.affixes = _bonuses(world, item.kind, item.rarity, level) if item.rarity else []
    after = _summary(world, item)
    done = {key: [before[key], after[key]] for key in before if before[key] != after[key]}
    if done:
        _changed(world, player, item, "STAFF", world.journal.operation(), by=actor, **done)
    return done


def _summary(world, item: Item) -> dict:
    shop = world.content.workshop
    plus, rarity, stage, _, gems, level = item.craft or PLAIN
    enchants = (f"{forge.STRENGTHS[level - 1]} {shop.enchants[key].name if key in shop.enchants else key}" for key, level, _ in item.enchants)
    return {
        "tier": item.tier, "enchantments": ", ".join(enchants) or "none", "refined": plus, "rarity": RARITIES[rarity], "item level": level, "stage": STAGES[stage],
        "gems": ", ".join(shop.gems.kinds[key].name if key in shop.gems.kinds else key for key in gems) or "none",
    }  # fmt: skip
