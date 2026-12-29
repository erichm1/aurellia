"""What staff can do to characters and the world. Plain synchronous code, like the rest of the simulation."""

from . import anvil, forge, items, packs, rules
from .content import ItemDef, MonsterDef
from .creatures import Player
from .gear import BAG, PACKS, WORN

MOST_MONSTERS = 20  # at once


class Refused(Exception):
    """`str()` says why, for whoever asked."""


def values(player: Player) -> dict:
    """Everything about a character that staff can change."""
    return {
        "class": player.vocation.key, "level": player.level, "points": player.points, "gold": player.gold, "bank": player.bank,
        "ascension": player.ascension,
        **{key.lower(): value for key, value in player.attributes.items()},
        **{f"{key.lower()} skill": skill.level for key, skill in player.skills.items()},
    }  # fmt: skip


def edit(world, player: Player, changes: dict) -> dict[str, list]:
    """`changes` has already been checked by the API. Returns {"field": [before, after]} for what really changed."""
    before = values(player)
    if "class" in changes:
        vocation = world.content.vocations.get(changes["class"])
        if vocation is None:
            raise Refused("There is no such class.")
        player.vocation = vocation
        world.set_look(player, player.outfit or vocation.look)
    level = changes.get("level", player.level)
    if level != player.level:
        player.level, player.xp = level, rules.xp_for_level(level)
        player.points += max(0, level - player.peak_level) * rules.POINTS_PER_LEVEL
        player.peak_level = max(player.peak_level, level)
    player.points = changes.get("points", player.points)
    if (ascension := changes.get("ascension", player.ascension)) != player.ascension:
        if ascension > (most := len(world.content.workshop.evolution.ascensions)):
            raise Refused(f"Nobody can ascend more than {most} times.")
        player.ascension = ascension
        world.journal.ascended(player)
        world.redraw(player)
    for key, value in changes.get("attributes", {}).items():
        player.attributes[key] = value
        over = {key} if value > rules.ATTRIBUTE_CAP else set()
        player.overrides = player.overrides - {key} | over
    for key, value in changes.get("skills", {}).items():
        if value != player.skills[key].level:
            player.skills[key].level, player.skills[key].progress = value, 0
    operation = world.journal.operation()
    items.change_gold(world, player, changes.get("gold", player.gold) - player.gold, "STAFF", operation)
    items.change_gold(world, player, changes.get("bank", player.bank) - player.bank, "STAFF", operation, "BANK")
    player.recompute()
    after = values(player)
    if before["level"] != after["level"]:
        player.hp, player.mp = player.max_hp, player.max_mp
        world.redraw(player)
    world.health_changed(player)
    return {key: [old, after[key]] for key, old in before.items() if after[key] != old}


def move(world, player: Player, x: int, y: int) -> list[int]:
    """To the free tile closest to a spot on the plane, unless walls do not matter to them. Returns [map, x, y]."""
    if player.jailed:
        raise Refused(f"{player.name} is in jail. End that first.")
    if not world.tiles.inside(x, y):
        raise Refused("That is outside the map.")
    spot = (x, y) if world.noclip(player) else world.open_tile(x, y)
    if spot is None:
        raise Refused("There is nowhere to stand near there.")
    if player.id in world.players:
        world.teleport(player, *spot)
    else:
        player.x, player.y = spot
    return world.where(*spot)


def give(world, player: Player, key: str, quantity: int, test: bool, actor: str, tier: int = 0) -> dict:
    kind = find(world.content.items, key)
    _check_tier(world, kind, tier)
    given = items.grant(world, player, kind, quantity, test, actor, tier)
    if not given:
        raise Refused(f"{player.name} has no room for that, not even in the depot.")
    return {"item": kind.name, "quantity": given, "test": test} | ({"tier": tier} if tier else {})


def _check_tier(world, kind: ItemDef, tier: int) -> None:
    if tier > (most := forge.most(world, kind)):
        raise Refused(f"{kind.name} can reach tier {most} at most." if most else f"{kind.name} cannot have a tier.")


def improve(world, player: Player, item_id: int, tier: int, enchants: list[tuple[str, int]], actor: str, craft: dict | None = None) -> dict:
    """Sets what has been done to something they own. `craft` has plus, rarity, stage and gems; without it they stay."""
    item = items.find(player, item_id)
    if item is None:
        raise Refused(f"{player.name} no longer has that.")
    if player.trade:
        raise Refused(f"{player.name} is in the middle of a trade.")
    _check_tier(world, item.kind, tier)
    known = world.content.workshop.enchants
    if len(enchants) > item.kind.enchant_slots or len({key for key, _ in enchants}) != len(enchants):
        raise Refused(f"{item.kind.name} can hold {item.kind.enchant_slots} different enchantments.")
    for key, level in enchants:
        if key not in known or level > len(known[key].levels) or not forge.suits(known[key], item.kind):
            raise Refused(f"{known[key].name if key in known else key} does not work on {item.kind.name}.")
    if craft:
        _check_craft(world, item.kind, craft)
    return {"item": item.kind.name, "changed": anvil.adjust(world, player, item, tier, enchants, craft, actor)}


def _check_craft(world, kind: ItemDef, craft: dict) -> None:
    shop = world.content.workshop
    if craft["plus"] > min(kind.most_plus, len(shop.refining.levels)):
        raise Refused(f"{kind.name} can be refined to +{kind.most_plus} at most.")
    if craft["stage"] > min(kind.most_stage, len(shop.evolution.stages)):
        raise Refused(f"{kind.name} can evolve {kind.most_stage} times at most.")
    if craft["rarity"] and (not anvil.can_be_rare(kind) or craft["rarity"] >= len(shop.rarity.ranks)):
        raise Refused(f"{kind.name} cannot be rare.")
    if len(craft["gems"]) > kind.sockets:
        raise Refused(f"{kind.name} has {kind.sockets} sockets.")
    if unknown := set(craft["gems"]) - set(shop.gems.kinds):
        raise Refused(f"There is no gem called {unknown.pop()}.")


def take(world, player: Player, item_id: int, quantity: int, actor: str) -> dict:
    item = items.find(player, item_id)
    if item is None:
        raise Refused(f"{player.name} no longer has that.")
    if packs.is_pack(item.kind) and item.place in (WORN, PACKS) and packs.inside(player, item.slot if item.place == PACKS else 0):
        raise Refused("There is something in it. Take that first.")
    name = item.kind.name
    return {"item": name, "quantity": items.confiscate(world, player, item, quantity, actor)}


def find(known: dict[str, ItemDef] | dict[str, MonsterDef], text: str):
    """By key or by name; the start of a name, or else any part of it, is enough if it can only mean one thing."""
    text = text.strip().lower()
    if text.replace(" ", "_") in known:
        return known[text.replace(" ", "_")]
    fits = (str.__eq__, str.startswith, str.__contains__)
    found = next((some for fit in fits if text and (some := [kind for kind in known.values() if fit(kind.name.lower(), text)])), [])
    if len(found) != 1:
        some = ", ".join(sorted(kind.name for kind in found)[:5])
        raise Refused(f"Which one: {some}?" if found else f"There is nothing called {text or 'that'}.")
    return found[0]


def leading_name(text: str, names) -> tuple[str, str]:
    """Splits "Sir Bob for swearing" into a name that exists and the rest. Names can have spaces, so the longest one wins."""
    lowered = text.lower()
    for name in sorted(names, key=len, reverse=True):
        if lowered == name.lower() or lowered.startswith(f"{name.lower()} "):
            return name, text[len(name) :].strip()
    raise Refused(f"Nobody called {text} is in the game." if text else "Say who.")
