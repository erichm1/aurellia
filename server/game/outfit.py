"""Wearing better things without being told to.

Whatever comes into somebody's hands is compared with what they wear: how much
harder they would hit and how much more they would survive with it, by the same
sums as in a fight. If it is better it goes on, and the gems and enchantments
of the old one move over as far as they fit.

Each thing is looked at once, when it arrives or when they reach the level for
it. So whoever puts something else on by hand keeps it on. Weapons only make way
for others of the same sort, because that is what somebody has trained. What is
shot and backpacks are left alone, and so is what is locked.
"""

from math import log

from . import combat, forge, items, rules
from . import protocol as p
from .creatures import Player
from .gear import AMMO, BACKPACK, BAG, MAIN_HAND, OFF_HAND, SLOTS, WORN, Item, improved, refits, unusable

MAGIC = ("FIRE", "ICE", "NATURE", "ARCANE", "HOLY")
BLOWS = 0.6  # how much of what hurts somebody comes from weapons and claws
MARGIN = 0.002  # how much better something has to be
PAUSE = 2.0  # seconds between two looks through everything
# What a percent of these is worth, next to a percent more damage or health.
WORTH = {"SPEED": 0.5, "LIFE_LEECH": 2.0, "MANA_LEECH": 1.0, "CLARITY": 0.3, "COOLDOWN": 0.5, "HEALING": 0.2, "REGEN": 0.05}


def rating(player: Player) -> float:
    """How good somebody is at fighting, on a scale on which 0.01 is about one percent."""
    powers = player.powers
    part = lambda key: powers.get(key, 0) / 100  # noqa: E731
    critical = min(1, rules.crit_chance(player.attribute("LUCK")) + part("CRIT"))
    harm = combat.weapon_power(player) * max(0.1, 1 + part("POWER")) * max(0.5, 1 + part("SWIFT"))
    harm *= (1 + critical * (rules.CRIT_MULTIPLIER - 1)) * (1 + min(1, part("DEADLY")) * 0.6) * (1 + sum(player.added_damage.values()) / 100)
    armor = player.armor + player.gear_armor + (2 * player.skill("SHIELDING") if player.shield else 0)
    blows = rules.mitigate(1 - player.resist.get("PHYSICAL", 0) / 100, armor)
    magic = rules.mitigate(1 - sum(player.resist.get(element, 0) for element in MAGIC) / len(MAGIC) / 100, player.armor / 2)
    hurt = (BLOWS * blows + (1 - BLOWS) * magic) * max(0.1, 1 - part("GUARD")) * max(0.1, 1 - part("DODGE"))
    return (
        log(max(1, harm)) + log(player.max_hp / max(0.01, hurt)) + 0.1 * log(max(1, player.max_mp))
        + sum(part(key) * worth for key, worth in WORTH.items())
    )  # fmt: skip


def _suits(player: Player, item: Item) -> bool:
    """Whether it is something they could wear in place of what they have on."""
    kind, worn = item.kind, player.places[WORN]
    if not kind.slot or (slot := SLOTS.index(kind.slot)) in (AMMO, BACKPACK):
        return False
    if unusable(player.level, player.vocation, improved(item, player.workshop)):
        return False
    if slot in worn and items.is_locked(player, worn[slot]):
        return False
    main = worn.get(MAIN_HAND)
    if slot == OFF_HAND:
        return not (main and main.kind.two_handed)
    if slot != MAIN_HAND:
        return True
    if main and not unusable(player.level, player.vocation, improved(main, player.workshop)):
        return (kind.weapon_skill, kind.two_handed, kind.ammo) == (main.kind.weapon_skill, main.kind.two_handed, main.kind.ammo)
    shots = worn.get(AMMO)
    return not (kind.two_handed and OFF_HAND in worn) and (not kind.ammo or bool(shots) and shots.kind.ammo == kind.ammo)


# -------------------------------------------------------------- moving over


def _moving(player: Player, old: Item | None, new: Item) -> tuple[list[str], list[str], list[list], list[list]]:
    """The gems and enchantments of the new one and then of the old one, once everything that fits has moved. They keep the time they have left."""
    if old is None:
        return list(new.gems), [], [list(e) for e in new.enchants], []
    gems, stay = list(new.gems), list(old.gems)
    fresh, left = [list(e) for e in new.enchants], [list(e) for e in old.enchants]
    if old.test != new.test:  # nothing real may come out of a test item, or get lost in one
        return gems, stay, fresh, left
    kinds, enchants = player.workshop.gems.kinds, player.workshop.enchants
    for key in sorted((key for key in stay if key in kinds), key=lambda key: -kinds[key].gem.grade):
        if len(gems) < new.kind.sockets:
            stay.remove(key)
            gems.append(key)
    for entry in sorted(left, key=lambda entry: (-entry[1], -entry[2])):
        if entry[0] not in enchants or not forge.suits(enchants[entry[0]], new.kind):
            continue
        same = next((e for e in fresh if e[0] == entry[0]), None)
        if same and same[1:] < entry[1:]:
            fresh[fresh.index(same)], left[left.index(entry)] = entry, same
        elif not same and len(fresh) < new.kind.enchant_slots:
            left.remove(entry)
            fresh.append(entry)
    return gems, stay, fresh, left


def _rated(player: Player, slot: int, item: Item | None) -> float:
    """The rating with something else in a slot. The caller works out the real numbers again afterwards."""
    worn, old = player.places[WORN], player.places[WORN].get(slot)
    if item and item is not old:
        tried = item.part(0, item.quantity)
        tried.gems, _, tried.enchants, _ = _moving(player, old, item)
        worn[slot] = tried
    try:
        player.recompute()
        return rating(player)
    finally:
        if old:
            worn[slot] = old
        else:
            worn.pop(slot, None)


def _best(player: Player, slot: int, things: list[Item]) -> Item | None:
    """The best of these for a slot, if it is better than what is in it. Changes nothing."""
    before = player.hp, player.mp, player.sheet_changed
    now = _rated(player, slot, None)
    rated = [(_rated(player, slot, item), -n) for n, item in enumerate(things)]
    player.recompute()
    player.hp, player.mp, player.sheet_changed = before
    value, n = max(rated)
    return things[-n] if value > now + MARGIN else None


def improves(player: Player, item: Item) -> bool:
    """Whether they would put it on by themselves."""
    return player.autosell.wear and not player.cpu and _suits(player, item) and _best(player, SLOTS.index(item.kind.slot), [item]) is item


@refits
def _change(world, player: Player, item: Item) -> None:
    slot = SLOTS.index(item.kind.slot)
    old = player.places[WORN].get(slot)
    if items.equip(world, player, item):
        return
    moved = ""
    if old:
        gems, stay, fresh, left = _moving(player, old, item)
        over = len(old.gems) - len(stay), sum(e not in item.enchants for e in fresh)
        if any(over):
            operation = world.journal.operation()
            for thing, now_gems, now_enchants in ((old, stay, left), (item, gems, fresh)):
                detail = {"gems": now_gems, "enchantments": [e[0] for e in now_enchants], "with": item.id if thing is old else old.id}
                world.journal.log_item(operation, "GEM" if over[0] else "ENCHANT", thing.id, thing.kind, 0, giver=player.id, taker=player.id, **detail)
                thing.gems, thing.enchants = now_gems, now_enchants
                items.changed(world, player, thing)
            names = [f"{n} {word}{'s' if n > 1 else ''}" for n, word in zip(over, ("gem", "enchantment"), strict=True) if n]
            moved = f" {' and '.join(names)} moved over."
            player.gear_changed = True
    player.events.append((p.E_NOTE, f"You now wear {item.name}{f' instead of {old.name}' if old else ''}.{moved}"))


def look(world, player: Player, things: list[Item]) -> int:
    """Puts on what is better among these. Returns how many things were changed."""
    by_slot: dict[int, list[Item]] = {}
    for item in things:
        if item.place == BAG and _suits(player, item):
            by_slot.setdefault(SLOTS.index(item.kind.slot), []).append(item)
    changed = 0
    for slot, found in sorted(by_slot.items()):
        found = [item for item in found if _suits(player, item)]  # a weapon that went on may leave no hand free
        if found and (best := _best(player, slot, found)):
            _change(world, player, best)
            changed += 1
    return changed


def tick(world, player: Player) -> None:
    """Call once a second."""
    grown, level = player.level > player.dressed_at, player.dressed_at
    if not (player.unseen or grown) or player.trade:
        return
    unseen, player.unseen, player.dressed_at = player.unseen, set(), player.level
    if player.cpu or not player.autosell.wear:
        return
    fits_now = lambda item: grown and item.kind.slot and level < improved(item, player.workshop).level  # noqa: E731
    things = [item for item in player.carried() if item.id in unseen or fits_now(item)]
    if things:
        look(world, player, things)


def change(world, player: Player, action: str) -> str | None:
    """Switches it on or off, or looks through everything they carry right now."""
    if action == "best":
        if player.trade:
            return "Finish your trade first."
        if world.now < player.next_look_at:
            return None
        player.next_look_at = world.now + PAUSE
        return None if look(world, player, player.carried()) else "You already wear the best you have."
    player.autosell.wear = action == "on"
    player.autosell_changed = True
    world.journal.autosell(player)
    return None
