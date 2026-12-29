"""Small hand-made worlds for testing the simulation without a database."""

import random

from game.content import (
    SLOTS, AbilityDef, Content, DungeonDef, ItemDef, MapDef, MonsterDef, NpcDef, SpawnDef, SpellDef, VocationDef,
)  # fmt: skip
from game.creatures import Monster, Player
from game.gear import WORN, Item
from game.journal import Journal
from game.tilemap import Plane, TileMap
from game.world import TICK_SECONDS, World

FIGHTER = VocationDef("vanguard", 15, 5, 12, 8, 1000, {"SWORD": 1.1, "MAGIC": 3.0})
ARCHER = VocationDef("ranger", 10, 15, 10, 11, 1000, {"DISTANCE": 1.1})
MAGE = VocationDef("arcanist", 5, 30, 7, 20, 1000, {"MAGIC": 1.1})


def item_kind(key, slot="", **extra) -> ItemDef:
    values = {"id": sum(map(ord, key)), "name": key.replace("_", " ").title(), "kind": "EQUIPMENT" if slot else "GOODS"}
    return ItemDef(key=key, slot=slot, **values | extra)


SWORD = item_kind("sword", "MAIN_HAND", attack=15, weapon_skill="SWORD", value=10)
BOW = item_kind("bow", "MAIN_HAND", attack=8, weapon_skill="DISTANCE", attack_range=6, ammo="ARROW", two_handed=True)
WAND = item_kind("wand", "MAIN_HAND", attack=8, weapon_skill="MAGIC", attack_range=5, element="ARCANE")
ARROW = item_kind("arrow", "AMMO", attack=4, ammo="ARROW", stack=100, value=1)
SHIELD = item_kind("shield", "OFF_HAND", armor=5)
PACK = item_kind("pack", "BACKPACK", room=12)
GEM = item_kind("gem", stack=10, value=5)
ITEMS = (SWORD, BOW, WAND, ARROW, SHIELD, PACK, GEM)
GEAR = {"vanguard": (SWORD,), "ranger": (BOW, ARROW), "arcanist": (WAND,)}


def make_player(id=1, x=0, y=0, vocation=FIGHTER, wearing=None, bag=(), **extra) -> Player:
    """Armed like their class unless told otherwise. `bag` is a list of (item, quantity), or (item, quantity, True) for a test item."""
    wearing = GEAR[vocation.key] if wearing is None else wearing
    own = [Item(id * 1000 + n, kind, kind.stack, WORN, SLOTS.index(kind.slot)) for n, kind in enumerate(wearing)]
    own += [Item(id * 1000 + 100 + slot, kind, quantity, slot=slot, test=bool(test)) for slot, (kind, quantity, *test) in enumerate(bag)]
    return Player(id, f"P{id}", vocation, x, y, 0, items=own, **extra)


def ability(id=1, kind="MELEE", power=(5, 5), range=1, **extra) -> AbilityDef:
    values = {"element": "PHYSICAL", "radius": 0, "telegraph": 0.0, "cooldown": 2.0, "chance": 1.0} | extra
    return AbilityDef(id=id, kind=kind, power=power, range=range, **values)


def kind(**extra) -> MonsterDef:
    values = {
        "key": "dummy", "name": "Dummy", "look": {"sprite": "larva"}, "level": 1, "hp": 100, "xp": 50, "step_ms": 300, "armor": 0,
        "resist": {}, "aggro_range": 6, "leash_range": 15, "preferred_range": 1, "flee_below": 0.0, "retarget": 4.0,
        "retarget_rule": "HIGHEST_THREAT", "abilities": (ability(),),
    }  # fmt: skip
    return MonsterDef(**values | extra)


def spell(id=1, **extra) -> SpellDef:
    values = {
        "key": f"s{id}", "name": f"Spell {id}", "vocations": frozenset({"vanguard", "ranger", "arcanist"}), "level": 1,
        "magic": 0, "mana": 10, "cooldown": 4.0, "group": "ATTACK", "range": 5, "effect": "DAMAGE", "target": "SINGLE",
        "size": 0, "scaling": "MAGIC", "power": 20.0, "element": "FIRE", "duration": 0.0,
    }  # fmt: skip
    return SpellDef(id=id, **values | extra)


def make_world(*rows, spells=(), safe=(), monsters=(), items=ITEMS, npcs=(), depots=(), seed=1, **more) -> World:
    """`#` is a wall, `~` is water: it blocks walking but not sight."""
    rows = rows or ["." * 60] * 60
    flat = "".join(rows)
    tiles = TileMap(len(rows[0]), len(rows), bytearray(c in "#~" for c in flat), bytearray(c == "#" for c in flat), depots)
    content = Content(
        spells={s.id: s for s in spells}, safe_zones=list(safe), monsters={m.key: m for m in monsters},
        items={i.key: i for i in items}, npcs=list(npcs), **more,
    )  # fmt: skip
    return World(tiles, content, random.Random(seed), Journal(100_000))


def make_plane(*maps, seed=1, **content) -> World:
    """Several maps of 40 x 40 open tiles. A map is None, or the rules of a dungeon."""
    tiles = Plane({slot: TileMap(40, 40, bytearray(1600)) for slot in range(len(maps))})
    known = {
        slot: MapDef(slot + 1, slot, f"map_{slot}", f"Map {slot}", "DUNGEON" if rules else "CAVE", "", "", rules)
        for slot, rules in enumerate(maps)
    }
    content = {"items": {i.key: i for i in ITEMS}, "towns": {1: (5, 5)}} | content
    return World(tiles, Content(maps=known, **content), random.Random(seed), Journal(100_000))


DUNGEON = DungeonDef(level=1, max_players=2, minutes=30, lockout_minutes=60)


def npc_kind(key, x, y, **extra) -> NpcDef:
    values = {"look": {"sprite": "farmer"}, "direction": 4, "greeting": "Hello.", "bank": False, "buys": False, "sells": ()} | extra
    return NpcDef(key=key, name=key.title(), x=x, y=y, **values)


def add_monster(world, x, y, radius=0, respawn=10.0, **extra) -> Monster:
    definition = kind(**extra)
    world._last_monster_id -= 1
    monster = Monster(world._last_monster_id, definition, SpawnDef(definition, x, y, radius, 1, respawn), x, y, 0)
    world.add(monster)
    return monster


def run(world, seconds, start=None, each=None):
    now = world.now if start is None else start
    for _ in range(round(seconds / TICK_SECONDS)):
        now += TICK_SECONDS
        world.tick(now)
        if each:
            each()


def events(player, kind):
    return [event[1:] for event in player.events if event[0] == kind]
