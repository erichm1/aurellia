"""Publishes the content folder: checks it and copies it into the database.

The files are the source of truth. The editors change the files and then call
this, so nothing can be saved that the game could not load.
"""

import hashlib
import json
import re
import sys

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.characters.models import Character, Spell, Vocation
from apps.liveops.models import RateStage
from game import rules
from game import wheel as destiny
from game.gear import ENCHANT_EFFECTS, LEECHES, MOST_PLUS, MOST_SOCKETS, PACK_ROOM, STAGES, TIER_SLOTS
from game.tilemap import MAX_SLOTS, MapError, TileMap

from . import drawings, endgame, endurance, honors, hunting, looks, ordeals, passive_tree, tides
from .models import (
    Chest, ContentRevision, GameMap, GameRules, ItemDef, MapLink, MonsterAbility, MonsterDef, MonsterLoot, MonsterSpawn, Npc, NpcShopItem,
    Quest, Town, Zone,
)  # fmt: skip

DEFAULT_RATES = {
    "XP": [(1, 50, 100_000), (51, 100, 50_000), (101, None, 20_000)],
    "SKILL": [(1, None, 50_000)],
    "MAGIC": [(1, None, 50_000)],
    "LOOT": [(1, None, 10_000)],
}
ELEMENTS = ("PHYSICAL", "FIRE", "ICE", "NATURE", "ARCANE", "HOLY")
# A boss phase: starts below `below` percent health; `power` and `speed` are
# percentages of normal; `summon` is a monster key, or "" for nobody.
PHASE = {"below": (1, 99), "power": (50, 500), "speed": (50, 300), "amount": (0, 8)}
MAX_PHASES = 5
# What using a potion or rune does. Healing and mana are for potions, the rest for runes.
MOST_CHARGES = 100_000  # of an exercise weapon
USE = {"effect", "target", "element", "power", "range_tiles", "size", "cooldown_ms", "magic_required"}
RUNE_TARGETS = ("SINGLE", "SPOT", "AROUND")
FILES = ("world.json", "items.json", "spells.json", "monsters.json", "quests.json", "tileset.json", "forge.json", "enchants.json", "store.json", "wheel.json", "strains.json", "raids.json", "tree.json", *endgame.FILES, *hunting.FILES, *ordeals.FILES, *endurance.FILES, *tides.FILES, *honors.FILES, drawings.FILE)
# What makes a map a dungeon that every group gets its own copy of.
DUNGEON = {"level": (1, 1000), "max_players": (1, 5), "minutes": (2, 240), "lockout_minutes": (0, 20_160)}
WEEKDAYS = 7
# A share of the work in a boss fight and what it earns: percentages, and further rolls for the rarity of equipment.
RANK = {"share": (0, 100), "loot": (0, 1000), "gold": (0, 1000), "rolls": (0, 20)}
WAVE = {"after": (0, 7200), "radius": (0, 20), "amount": (1, 50)}
REPEATS = ("NEVER", "DAILY", "WEEKLY", "ALWAYS")
OBJECTIVES = ("KILL", "DELIVER", "EXPLORE", "TALK")
MOST_GOLD = 10**9


class ContentError(ValueError):
    """Something in the content is wrong. The message is meant for whoever edited it."""


def read(name: str):
    return json.loads((settings.CONTENT_DIR / name).read_text("utf-8"))


def map_checksum(file: str) -> str:
    """Covers the tileset too, because it decides which tiles can be walked on."""
    digest = hashlib.sha256((settings.CONTENT_DIR / "tileset.json").read_bytes())
    digest.update((settings.CONTENT_DIR / file).read_bytes())
    return digest.hexdigest()


def _explain(name: str, error: ValidationError) -> ContentError:
    problems = getattr(error, "message_dict", None) or {"": error.messages}
    lines = [f"{field.replace('_', ' ')}: {' '.join(texts)}" if field.strip("_") != "all" and field else " ".join(texts)
             for field, texts in problems.items()]  # fmt: skip
    return ContentError(f"{name}: {' '.join(lines)}")


def _check(row, name: str, **options):
    try:
        row.full_clean(**options)
    except ValidationError as error:
        raise _explain(name, error) from error


def _look(value, name: str) -> dict:
    try:
        return looks.clean_look(value)
    except looks.LookError as error:
        raise ContentError(f"{name}: {error}") from error


def publish() -> None:
    try:
        with transaction.atomic():
            _publish()
    except (KeyError, TypeError, AttributeError) as error:  # hand-edited files
        raise ContentError(f"The content is incomplete or has an unknown field: {error}") from error
    except IntegrityError as error:
        raise ContentError(f"The content breaks a rule of the database: {error}") from error


def _publish() -> None:
    world, monsters = read("world.json"), read("monsters.json")
    _drawings()
    kept = [entry["key"] for entry in monsters]
    items = _items(read("items.json"), {entry["key"] for entry in world["vocations"]})
    _workshop(read("forge.json"), read("enchants.json"), items)
    endgame.publish(sys.modules[__name__], items)
    quests = read("quests.json")
    known_quests = {entry["key"] for entry in quests}
    _vocations(world["vocations"], items, known_quests)
    _store(read("store.json"), items)
    _spells(read("spells.json") + _wheel(read("wheel.json"), world["vocations"]))
    _monsters(monsters, items)
    _strains(read("strains.json"))
    hunting.publish(sys.modules[__name__], {strain["key"] for strain in read("strains.json")["strains"]})
    _rules("achievements", honors.check_achievements(sys.modules[__name__], read("achievements.json")))
    _rules("vip", honors.check_vip(sys.modules[__name__], read("vip.json")))
    _rules("tree", passive_tree.check(sys.modules[__name__], read("tree.json"), world["vocations"]))
    MonsterSpawn.objects.all().delete()
    Zone.objects.all().delete()
    Npc.objects.all().delete()
    MapLink.objects.all().delete()
    maps = _maps(world["maps"], items)
    _raids(read("raids.json"), maps)
    _rules("ordeals", ordeals.check(sys.modules[__name__], read("ordeals.json"), dict(MonsterDef.objects.values_list("key", "is_boss")), maps))
    _links(maps, items, known_quests)
    _rules("endurance", endurance.check(sys.modules[__name__], read("endurance.json"), maps))
    _rules("tides", tides.check(sys.modules[__name__], read("tides.json"), maps))
    _chests(maps, items, known_quests)
    MonsterDef.objects.exclude(key__in=kept).delete()
    _quests(quests, items)
    if not RateStage.objects.exists():  # later changes belong to the server's owner
        for kind, brackets in DEFAULT_RATES.items():
            RateStage.replace(kind, brackets)

    _tell()


def _drawings() -> None:
    drawings.check(sys.modules[__name__], read(drawings.FILE), {picture["group"] for picture in looks.built_in()["items"].values()})


def publish_drawings() -> None:
    """Enough when only sprites were drawn, and much faster. None that is in use may be gone."""
    _drawings()
    _tell()


def _tell() -> None:
    """Lets the game know that there is something new."""
    digest = hashlib.sha256()
    for name in (*FILES, *(entry["file"] for entry in read("world.json")["maps"])):
        digest.update((settings.CONTENT_DIR / name).read_bytes())
    if ContentRevision.current() != digest.hexdigest():
        ContentRevision.objects.update_or_create(pk=1, defaults={"checksum": digest.hexdigest()})


def _whole(value, low: int, high: int, what: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ContentError(f"{what} must be a whole number from {low:,} to {high:,}.")
    return value


def _numbers(value, known, low: int, high: int, what: str) -> dict:
    """A few numbers by name, such as a bonus for each attribute."""
    if not isinstance(value, dict) or set(value) - set(known):
        raise ContentError(f"{what}: unknown entry.")
    return {key: _whole(number, low, high, what) for key, number in value.items() if number}


def _items(entries, classes: set[str]) -> dict[str, ItemDef]:
    """Returns the items that exist now, by key."""
    keys = [entry["key"] for entry in entries]
    if len(keys) != len(set(keys)):
        raise ContentError("Two items have the same key.")
    if "gold" in keys or "bag" in keys:
        raise ContentError("The keys gold and bag are taken.")
    known = {row.key: row for row in ItemDef.objects.all()}
    fields = [field for field in ItemDef._meta.concrete_fields if field.name not in ("id", "retired")]
    fresh, edited = {}, []
    sprites = looks.tileset()["items"]
    for entry in entries:
        name, given = entry["name"], dict(entry)
        row = known.get(entry["key"]) or ItemDef()
        before = (row.kind, row.slot) if row.pk else None
        stored = [row.retired, *(getattr(row, field.name) for field in fields)]
        for field in fields:
            setattr(row, field.name, given.pop(field.name, field.get_default()))
        if given:
            raise ContentError(f"{name}: unknown field {next(iter(given))}.")
        row.retired = False
        # The database checks its own rules when the row is written; asking it here as well would be slow.
        _check(row, name, exclude=["bonuses", "resist", "use", "vocations", "gem"], validate_unique=False, validate_constraints=False)
        if before and before != (row.kind, row.slot):  # players may be wearing one, or have a stack of them
            raise ContentError(f"{name}: an item keeps its kind and its slot. Make a new item instead.")
        if row.sprite not in sprites:
            raise ContentError(f"{name}: choose a picture.")
        if not isinstance(row.vocations, list) or not all(isinstance(key, str) for key in row.vocations) or set(row.vocations) - classes:
            raise ContentError(f"{name} names an unknown class.")
        if row.element not in ELEMENTS:
            raise ContentError(f"{name}: unknown element.")
        _whole(row.level_required, 1, 10_000, f"{name}: level")
        _whole(row.max_stack, 1, MOST_CHARGES if row.exercise else 1000, f"{name}: stack size")
        _whole(row.value, 0, 10**9, f"{name}: value")
        _whole(row.armor, 0, 10_000, f"{name}: armor")
        _whole(row.attack, 0, 10_000, f"{name}: attack")
        _whole(row.attack_range, 1, 9, f"{name}: range")
        _whole(row.room, 0, PACK_ROOM, f"{name}: slots")
        row.bonuses = _numbers(row.bonuses, (*rules.ATTRIBUTES, *LEECHES), -rules.ATTRIBUTE_CAP, rules.ATTRIBUTE_CAP, f"{name}: bonuses")
        for leech in LEECHES:
            _whole(row.bonuses.get(leech, 0), 0, ENCHANT_EFFECTS[leech], f"{name}: {leech.lower().replace('_', ' ')}")
        row.resist = _numbers(row.resist, ELEMENTS, -100, 75, f"{name}: resistances")
        _whole(row.tier_class, 0, 4, f"{name}: class")
        _whole(row.enchant_slots, 0, 3, f"{name}: enchantments")
        _whole(row.most_plus, 0, MOST_PLUS, f"{name}: refining")
        _whole(row.sockets, 0, MOST_SOCKETS, f"{name}: sockets")
        _whole(row.most_stage, 0, len(STAGES) - 1, f"{name}: evolution")
        row.gem = endgame.Checks(sys.modules[__name__], {}).gem(row)
        _item_kind(row, name)
        fresh[row.key] = row
        if row.pk and stored != [row.retired, *(getattr(row, field.name) for field in fields)]:
            edited.append(row)
    ItemDef.objects.bulk_create(row for row in fresh.values() if not row.pk)
    if edited:
        ItemDef.objects.bulk_update(edited, ["retired", *(field.name for field in fields)])
    ItemDef.objects.exclude(key__in=keys).update(retired=True)
    return fresh


def _item_kind(row: ItemDef, name: str) -> None:
    """Rules that depend on what sort of item it is."""
    if (row.kind == "EQUIPMENT") != bool(row.slot):
        raise ContentError(f"{name}: equipment, and nothing else, needs a place on the body.")
    if row.kind == "EQUIPMENT" and row.slot != "AMMO" and row.max_stack != 1:
        raise ContentError(f"{name}: of the things you wear, only ammunition can be stacked.")
    if row.slot == "MAIN_HAND":
        if row.weapon_skill not in rules.SKILLS or row.weapon_skill == "SHIELDING":
            raise ContentError(f"{name}: choose the skill this weapon uses.")
        if row.ammo and row.weapon_skill != "DISTANCE":
            raise ContentError(f"{name}: only distance weapons use ammunition.")
    elif row.weapon_skill or row.two_handed:
        raise ContentError(f"{name}: only weapons have a skill or take both hands.")
    if row.slot == "AMMO" and not row.ammo:
        raise ContentError(f"{name}: choose whether these are arrows or bolts.")
    if row.ammo and row.slot not in ("AMMO", "MAIN_HAND"):
        raise ContentError(f"{name}: only weapons and ammunition have a kind of ammunition.")
    if bool(row.room) is not (row.slot == "BACKPACK"):
        raise ContentError(f"{name}: backpacks and bags have slots, and nothing else does.")
    if (row.tier_class or row.enchant_slots) and row.slot not in TIER_SLOTS:
        raise ContentError(f"{name}: only weapons, shields, helmets, armor, leggings and boots can be improved.")
    if (row.most_plus or row.sockets or row.most_stage) and row.slot not in endgame.WEARABLE:
        raise ContentError(f"{name}: only things you wear, except ammunition and backpacks, can be refined, evolve or hold gems.")
    if row.exercise and (row.kind != "GOODS" or row.gem):
        raise ContentError(f"{name}: an exercise weapon is of the kind goods, and no gem.")
    if (row.use is not None) != (row.kind in ("POTION", "RUNE")):
        raise ContentError(f"{name}: potions and runes, and nothing else, do something when used.")
    if row.use is None:
        return
    use = row.use
    if not isinstance(use, dict) or set(use) - USE:
        raise ContentError(f"{name}: its effect is not valid.")
    if row.kind == "POTION" and use.get("effect") not in ("HEAL", "MANA"):
        raise ContentError(f"{name}: a potion restores health or mana.")
    if row.kind == "RUNE" and (use.get("effect") != "DAMAGE" or use.get("target") not in RUNE_TARGETS):
        raise ContentError(f"{name}: a rune does damage to one target, around a tile or around you.")
    if use.get("element", "PHYSICAL") not in ELEMENTS:
        raise ContentError(f"{name}: unknown element.")
    _whole(use.get("power"), 1, 10**6, f"{name}: power")
    _whole(use.get("range_tiles", 0), 0, 9, f"{name}: range")
    _whole(use.get("size", 0), 0, 8, f"{name}: size")
    _whole(use.get("cooldown_ms", 1000), 200, 600_000, f"{name}: cooldown")
    _whole(use.get("magic_required", 0), 0, 1000, f"{name}: magic level")


def _item(items: dict[str, ItemDef], key, where: str) -> ItemDef:
    row = items.get(key) if isinstance(key, str) else None
    if row is None:
        raise ContentError(f"{where} names an item that does not exist: {key}")
    return row


def _known_quest(key, known: set[str], where: str) -> str:
    if not isinstance(key, str) or key and key not in known:
        raise ContentError(f"{where} names a quest that does not exist: {key}")
    return key


def _promotion(entry, name: str, tiers: dict[str, int], quests: set[str]) -> Vocation | None:
    """Checks what it takes to become this class. Returns the class it is promoted from."""
    before = entry.pop("promotes_from", None)
    if (entry["tier"] == 1) != (before is None) or before is not None and tiers.get(before) != entry["tier"] - 1:
        raise ContentError(f"{name}: a class of tier 2 or 3 is promoted from one of the tier before.")
    _whole(entry.setdefault("required_level", 1), 1, 1000, f"{name}: level")
    _whole(entry.setdefault("promotion_gold", 0), 0, MOST_GOLD, f"{name}: price of the promotion")
    _known_quest(entry.setdefault("promotion_quest", ""), quests, name)
    entry["scaling"] = _numbers(entry.get("scaling", {}), rules.ATTRIBUTES, 50, 300, f"{name}: worth of attributes, in percent,")
    if entry["tier"] > 1:  # nobody starts as one
        entry["base_attributes"], entry["starting_items"] = dict.fromkeys(rules.ATTRIBUTES, 10), []
    return Vocation.objects.get(key=before) if before else None


def _vocations(entries, items: dict[str, ItemDef], quests: set[str]) -> None:
    tiers = {entry["key"]: entry["tier"] for entry in entries}
    for entry in sorted(entries, key=lambda entry: entry["tier"]):
        name = entry["name"]
        before = _promotion(entry, name, tiers, quests)
        entry["look"] = _look(entry["look"], name)
        if set(entry["base_attributes"]) != set(rules.ATTRIBUTES):
            raise ContentError(f"{name}: every attribute needs a starting value.")
        if not all(type(v) is int and 0 <= v <= rules.ATTRIBUTE_CAP for v in entry["base_attributes"].values()):
            raise ContentError(f"{name}: starting attributes must be from 0 to {rules.ATTRIBUTE_CAP}.")
        if set(entry["skill_factors"]) != set(rules.SKILLS):
            raise ContentError(f"{name}: every skill needs a factor.")
        if not all(isinstance(v, int | float) and 1.01 <= v <= 10 for v in entry["skill_factors"].values()):
            raise ContentError(f"{name}: skill factors must be from 1.01 to 10.")
        if not isinstance(entry["starting_items"], list) or len(entry["starting_items"]) > 30:
            raise ContentError(f"{name}: at most 30 starting items.")
        for start in entry["starting_items"]:
            item = _item(items, start["item"], f"{name}, starting items,")
            _whole(start["quantity"], 1, max(1, item.max_stack), f"{name}: how many {item.name} to start with")
        row = Vocation.objects.filter(key=entry["key"]).first() or Vocation()
        row.promotes_from = before
        for field, value in entry.items():
            setattr(row, field, value)
        _check(row, name, exclude=["promotes_from", "skill_factors", "base_attributes", "starting_items", "scaling"])
        if row.death_loss_bp > 10_000:
            raise ContentError(f"{name}: the death loss can be at most 100%.")
        row.save()


def _spells(entries) -> None:
    said = set()
    for entry in entries:
        words = entry["words"] = _text(entry.get("words", ""), 50, f"{entry['name']}: the words", empty=True)
        if words != " ".join(words.lower().split()) or words.startswith("/"):
            raise ContentError(f"{entry['name']}: write its words in small letters, with one space between them.")
        if words in said:
            raise ContentError(f"{entry['name']}: another spell has the same words.")
        said |= {words} - {""}
        vocations = entry.pop("vocations")
        spell, _ = Spell.objects.update_or_create(key=entry.pop("key"), defaults=entry)
        _check(spell, spell.name)
        found = Vocation.objects.filter(key__in=vocations)
        if len(found) != len(vocations):
            raise ContentError(f"{spell.name} names an unknown class.")
        spell.vocations.set(found)


def _phases(entries, name: str, keys: set[str]) -> list[dict]:
    if not isinstance(entries, list) or len(entries) > MAX_PHASES:
        raise ContentError(f"{name}: a boss has at most {MAX_PHASES} phases.")
    for phase in entries:
        if not isinstance(phase, dict) or set(phase) - {"guard"} != {*PHASE, "say", "summon"}:
            raise ContentError(f"{name}: a phase is incomplete.")
        if type(phase.setdefault("guard", False)) is not bool or phase["guard"] and not (phase["summon"] and phase["amount"]):
            raise ContentError(f"{name}: only helpers that it calls can protect a boss.")
        for field, (low, high) in PHASE.items():
            if type(phase[field]) is not int or not low <= phase[field] <= high:
                raise ContentError(f"{name}: phase {field} must be from {low} to {high}.")
        if not isinstance(phase["say"], str) or len(phase["say"]) > 80:
            raise ContentError(f"{name}: what a boss says can be at most 80 characters.")
        if phase["summon"] and phase["summon"] not in keys:
            raise ContentError(f"{name} summons a monster that does not exist: {phase['summon']}")
    below = [phase["below"] for phase in entries]
    if below != sorted(set(below), reverse=True):
        raise ContentError(f"{name}: each phase must start at less health than the one before.")
    return entries


def _monsters(entries, items: dict[str, ItemDef]) -> None:
    keys = [entry["key"] for entry in entries]
    if len(keys) != len(set(keys)):
        raise ContentError("Two monsters have the same key.")
    ordinary = {entry["key"] for entry in entries if not entry.get("is_boss") and not entry.get("is_dummy")}  # a boss may not summon bosses
    known, moves, goods = {row.key: row for row in MonsterDef.objects.all()}, [], []
    for entry in entries:
        name, abilities, loot = entry["name"], entry.pop("abilities"), entry.pop("loot", [])
        entry["look"] = _look(entry["look"], name)
        entry["phases"] = _phases(entry.get("phases", []), name, ordinary)
        if entry["phases"] and not entry.get("is_boss"):
            raise ContentError(f"{name}: only bosses have phases.")
        if entry.get("enrage_seconds") and not entry.get("is_boss"):
            raise ContentError(f"{name}: only bosses become enraged.")
        _whole(entry.get("enrage_seconds", 0), 0, 7200, f"{name}: seconds until it is enraged")
        if entry.get("is_dummy") and (entry.get("is_boss") or entry.get("xp_reward") or entry.get("gold_max") or loot):
            raise ContentError(f"{name}: a training dummy is no boss, and leaves neither experience, gold nor items.")
        if entry.get("is_exercise") and not entry.get("is_dummy"):
            raise ContentError(f"{name}: only a training dummy can be for exercise weapons.")
        resist = entry.get("resist", {})
        if not isinstance(resist, dict) or set(resist) - set(ELEMENTS) or not all(
            type(v) is int and -200 <= v <= 100 for v in resist.values()
        ):
            raise ContentError(f"{name}: resistances must be from -200 to 100 percent.")
        row = known.get(entry["key"]) or MonsterDef()
        for field in MonsterDef._meta.concrete_fields:  # a field left out of the file means its default
            if field.name != "id":
                setattr(row, field.attname, entry.pop(field.name, field.get_default()))
        if entry:
            raise ContentError(f"{name}: unknown field {next(iter(entry))}.")
        _check(row, name, exclude=["resist"])
        if row.hp_max > 10**9 or row.xp_reward > 10**9:
            raise ContentError(f"{name}: health and experience can be at most a billion.")
        if max(row.gold_min, row.gold_max) > 10**9:
            raise ContentError(f"{name}: gold can be at most a billion.")
        if row.step_ms > 5000:
            raise ContentError(f"{name}: a step can take at most 5000 ms.")
        if row.preferred_range > 9 or not row.aggro_range <= 14 or not 1 <= row.leash_range <= 60:
            raise ContentError(f"{name}: keep distance 1 to 9, notice range up to 14 and leash range 1 to 60.")
        row.save()
        moves += _abilities(row, abilities)
        goods += _loot(row, loot, items)
    # All at once: there are far too many for a query each.
    mine = [row.pk for row in MonsterDef.objects.filter(key__in=keys)]
    MonsterAbility.objects.filter(monster__in=mine).delete()
    MonsterLoot.objects.filter(monster__in=mine).delete()
    MonsterAbility.objects.bulk_create(moves)
    MonsterLoot.objects.bulk_create(goods)


def _loot(monster: MonsterDef, entries, items: dict[str, ItemDef]) -> list[MonsterLoot]:
    if not isinstance(entries, list) or len(entries) > 40:
        raise ContentError(f"{monster.name} can leave at most 40 kinds of items.")
    rows = []
    for entry in entries:
        row = MonsterLoot(monster=monster, item_def=_item(items, entry["item"], f"{monster.name}, loot,"))
        row.chance_ppm = _whole(entry["chance_ppm"], 1, 1_000_000, f"{monster.name}: the chance of {row.item_def.name}, in millionths,")
        row.quantity_min = _whole(entry.get("quantity_min", 1), 1, 1000, f"{monster.name}: how many {row.item_def.name}")
        row.quantity_max = _whole(entry.get("quantity_max", 1), row.quantity_min, 1000, f"{monster.name}: the most {row.item_def.name}")
        row.rank = _whole(entry.get("rank", 0), 0, 5 if monster.is_boss else 0, f"{monster.name}: the rank needed for {row.item_def.name}")
        rows.append(row)
    return rows


def _abilities(monster: MonsterDef, entries) -> list[MonsterAbility]:
    if not isinstance(entries, list) or not 1 <= len(entries) <= 12:
        raise ContentError(f"{monster.name} needs between 1 and 12 abilities.")
    rows = {}
    for entry in entries:
        row = MonsterAbility(monster=monster, **entry)
        name = f"{monster.name}, {row.key}"
        _check(row, name, exclude=["monster"], validate_unique=False, validate_constraints=False)
        if row.key in rows:
            raise ContentError(f"{name}: two abilities have the same key.")
        if row.power_min > row.power_max or row.cooldown_ms < 1 or row.chance_bp > 10_000:
            raise ContentError(f"{name}: the least power cannot be above the most, and the chance is at most 10000.")
        if row.element not in ELEMENTS:
            raise ContentError(f"{name}: unknown element.")
        if row.power_max > 10**8 or not 200 <= row.cooldown_ms <= 600_000 or row.telegraph_ms > 10_000:
            raise ContentError(f"{name}: power up to 100 million, cooldown 200 ms to 10 minutes, warning up to 10 s.")
        if not row.range_tiles <= 9 or row.radius > 8:
            raise ContentError(f"{name}: range is at most 9 and size at most 8.")
        if row.kind == "AOE" and row.shape not in ("CIRCLE", "EACH") and row.radius < 1:
            raise ContentError(f"{name}: this shape needs a size of at least 1.")
        if row.linger_ms and row.kind != "AOE" or row.linger_ms > 30_000:
            raise ContentError(f"{name}: only an area attack leaves burning ground, for at most 30 s.")
        if row.from_phase > len(monster.phases):
            raise ContentError(f"{name}: it waits for a phase that does not exist.")
        rows[row.key] = row
    return list(rows.values())


def _maps(entries, items: dict[str, ItemDef]) -> dict[str, tuple]:
    """Returns row, tiles and entry of each map, by key."""
    keys = [entry["key"] for entry in entries]
    if len(keys) != len(set(keys)) or len({entry["file"] for entry in entries}) != len(keys):
        raise ContentError("Two maps have the same key or the same file.")
    if len(keys) > MAX_SLOTS:
        raise ContentError(f"There can be at most {MAX_SLOTS} maps.")
    if not entries or not entries[0]["towns"]:
        raise ContentError("The first map needs a town, where new players begin.")
    _remove_maps(keys)
    return {entry["key"]: (*_map(entry, items), entry) for entry in entries}


def _remove_maps(keep: list[str]) -> None:
    """Characters on a map that is going away wake up in their town."""
    gone = GameMap.objects.exclude(key__in=keep)
    if not gone.exists():
        return
    if town := Town.objects.filter(map__in=gone).first():
        raise ContentError(f"The map {town.map.name} cannot be deleted, because characters live in {town.name}.")
    stranded = Character.objects.filter(map__in=gone).select_related("town")
    for character in stranded:
        Character.objects.filter(pk=character.pk).update(map=character.town.map_id, x=character.town.x, y=character.town.y)
    gone.delete()


def _dungeon(value, name: str) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != set(DUNGEON):
        raise ContentError(f"{name}: the rules of the dungeon are incomplete.")
    for field, (low, high) in DUNGEON.items():
        _whole(value[field], low, high, f"{name}: {field.replace('_', ' ')}")
    return value


def _veins(entries, tiles: TileMap, items: dict[str, ItemDef], name: str) -> list[dict]:
    found = []
    for vein in entries:
        where = f"The ore at {vein['x']},{vein['y']} on {name}"
        if set(vein) - {"x", "y", "item", "least", "most", "minutes", "level"}:
            raise ContentError(f"{where} has an unknown field.")
        x, y = _whole(vein["x"], 0, tiles.width - 1, where), _whole(vein["y"], 0, tiles.height - 1, where)
        if not any(tiles.walkable(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            raise ContentError(f"{where} cannot be reached.")
        least = _whole(vein.get("least", 1), 1, 100, f"{where}: how much")
        found.append(
            {
                "x": x, "y": y, "item": _item(items, vein["item"], where).key, "least": least,
                "most": _whole(vein.get("most", least), least, 100, f"{where}: how much at most"),
                "minutes": _whole(vein.get("minutes", 5), 1, 10_080, f"{where}: minutes"),
                "level": _whole(vein.get("level", 1), 1, 1000, f"{where}: level"),
            }
        )  # fmt: skip
    if len({(vein["x"], vein["y"]) for vein in found}) != len(found):
        raise ContentError(f"{name}: two veins of ore are on the same tile.")
    return found


def _map(entry, items: dict[str, ItemDef]) -> tuple[GameMap, TileMap]:
    try:
        tiles = TileMap.parse(read(entry["file"]), looks.tileset())
    except MapError as error:
        raise ContentError(f"{entry['name']}: {error}") from error
    row = GameMap.objects.filter(key=entry["key"]).first() or GameMap(key=entry["key"], slot=_free_slot())
    row.name, row.kind, row.file_path = entry["name"], entry["kind"], entry["file"]
    row.width, row.height, row.checksum = tiles.width, tiles.height, map_checksum(entry["file"])
    row.dungeon = _dungeon(entry.get("dungeon"), entry["name"])
    _check(row, entry["name"] or "The map")
    if row.dungeon and (row.kind != "DUNGEON" or entry["towns"] or entry["npcs"]):
        raise ContentError(f"{row.name}: groups can only get their own copy of a dungeon without towns and people.")
    row.veins = _veins(entry.get("veins", []), tiles, items, row.name)
    row.save()
    safe, jail = set(), set()
    for zone in entry["zones"]:
        area = Zone(map=row, **zone)
        _check(area, f"Zone {zone['key']}")
        if min(area.x1, area.y1) < 0 or area.x2 >= tiles.width or area.y2 >= tiles.height:
            raise ContentError("A zone reaches past the edge of the map.")
        area.save()
        if zone["kind"] == "QUEST":  # only marks a place
            continue
        inside = {(x, y) for x in range(zone["x1"], zone["x2"] + 1) for y in range(zone["y1"], zone["y2"] + 1)}
        safe |= inside
        if zone["kind"] == "JAIL":
            if not any(tiles.walkable(*tile) for tile in inside):
                raise ContentError("A jail needs at least one tile to stand on.")
            jail |= inside
    for town in entry["towns"]:
        if not tiles.walkable(town["x"], town["y"]):
            raise ContentError(f"{town['name']}: the tile where players return to life is blocked.")
        if (town["x"], town["y"]) not in safe:
            raise ContentError(f"{town['name']}: players must return to life inside a safe zone.")
        if (town["x"], town["y"]) in jail:
            raise ContentError(f"{town['name']}: players cannot return to life in jail.")
        Town.objects.update_or_create(name=town["name"], defaults={"map": row, "x": town["x"], "y": town["y"], "z": 0})
    for spawn in entry["spawns"]:
        spawn = dict(spawn)
        key = spawn.pop("monster")
        monster = MonsterDef.objects.filter(key=key).first()
        if monster is None:
            raise ContentError(f"A spawn at {spawn['x']},{spawn['y']} uses a monster that does not exist: {key}")
        point = MonsterSpawn(monster=monster, map=row, **spawn)
        where = f"{monster.name} at {point.x},{point.y}"
        _check(point, where)
        if not (0 <= point.radius <= 20 and 1 <= point.amount <= 50 and 1 <= point.respawn_seconds <= 604_800):
            raise ContentError(f"{where}: radius up to 20, amount 1 to 50, respawn from 1 second to a week.")
        _room(tiles, safe, point.x, point.y, point.radius, point.amount, where)
        point.save()
    taken = {(town["x"], town["y"]) for town in entry["towns"]}
    for npc in entry["npcs"]:
        _npc(row, npc, tiles, taken, items)
    return row, tiles


def _room(tiles, safe: set, x: int, y: int, radius: int, amount: int, where: str) -> None:
    reach = range(-radius, radius + 1)
    free = sum(tiles.walkable(*tile) for tile in {(x + dx, y + dy) for dx in reach for dy in reach} - safe)
    if free < (3 * amount if radius else 1):
        raise ContentError(f"{where} has room for too few: only {free} free tiles outside safe zones.")


def _free_slot() -> int:
    """A map keeps its slot, so that the running game never has to move anybody."""
    taken = set(GameMap.objects.values_list("slot", flat=True))
    return next(slot for slot in range(len(taken) + 1) if slot not in taken)


def _requirements(entry, quests: set[str], where: str) -> dict:
    return {
        "level_required": _whole(entry.pop("level", 1), 1, 10_000, f"{where}: level"),
        "quest": _known_quest(entry.pop("quest", ""), quests, where),
    }


def _links(maps: dict[str, tuple], items: dict[str, ItemDef], quests: set[str]) -> None:
    rows = []
    for row, tiles, entry in maps.values():
        for link in map(dict, entry.get("links", [])):
            where = f"The way at {link['x']},{link['y']} on {row.name}"
            if link["to_map"] not in maps:
                raise ContentError(f"{where} leads to a map that does not exist: {link['to_map']}")
            to_row, to_tiles, _ = maps[link.pop("to_map")]
            item, consumes = link.pop("item", ""), link.pop("consumes", False)
            made = MapLink(map=row, to_map=to_row, **_requirements(link, quests, where), **link)
            made.item_def = _item(items, item, where) if item else None
            made.consumes = bool(consumes and item)
            _check(made, where, validate_unique=False, validate_constraints=False)
            on_step = made.kind not in ("LADDER", "ROPE")
            if not tiles.inside(made.x, made.y) or on_step and not tiles.walkable(made.x, made.y):
                raise ContentError(f"{where} is on a blocked tile.")
            if not to_tiles.walkable(made.to_x, made.to_y):
                raise ContentError(f"{where} ends on a blocked tile: {made.to_x},{made.to_y} on {to_row.name}.")
            rows.append(made)
    taken = {(link.map_id, link.x, link.y): link for link in rows}
    if len(taken) != len(rows):
        raise ContentError("Two ways to other places are on the same tile.")
    for link in rows:
        end = taken.get((link.to_map_id, link.to_x, link.to_y))
        if end and end.kind not in ("LADDER", "ROPE"):
            raise ContentError(f"The way at {link.x},{link.y} on {link.map.name} ends on another one. Let it end next to it.")
    for row, *_ in maps.values():
        if row.dungeon and not any(link.to_map_id == row.pk != link.map_id for link in rows):
            raise ContentError(f"There is no way into {row.name}. Add one on another map first.")
    MapLink.objects.bulk_create(rows)


def _goods(entries, items: dict[str, ItemDef], where: str) -> list[dict]:
    if not isinstance(entries, list) or len(entries) > 8:
        raise ContentError(f"{where} can hold at most 8 kinds of items.")
    for entry in entries:
        item = _item(items, entry["item"], where)
        _whole(entry["quantity"], 1, max(1000, item.max_stack), f"{where}: how many {item.name}")
    return [{"item": entry["item"], "quantity": entry["quantity"]} for entry in entries]


def _chests(maps: dict[str, tuple], items: dict[str, ItemDef], quests: set[str]) -> None:
    keys = set()
    for row, tiles, entry in maps.values():
        for chest in map(dict, entry.get("chests", [])):
            where = f"The chest {chest['key']} on {row.name}"
            if chest["key"] in keys:
                raise ContentError(f"Two chests have the key {chest['key']}.")
            keys.add(chest["key"])
            made = Chest.objects.filter(key=chest["key"]).first() or Chest(key=chest["key"])
            made.map, made.retired, made.x, made.y = row, False, chest["x"], chest["y"]
            for field, value in _requirements(chest, quests, where).items():
                setattr(made, field, value)
            made.gold = _whole(chest.get("gold", 0), 0, MOST_GOLD, f"{where}: gold")
            made.items = _goods(chest.get("items", []), items, where)
            made.hours = _whole(chest.get("hours", 0), 0, 8760, f"{where}: hours")
            _check(made, where)
            if not made.gold and not made.items:
                raise ContentError(f"{where} is empty.")
            around = ((made.x + dx, made.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            if not tiles.inside(made.x, made.y) or not any(tiles.walkable(*tile) for tile in around):
                raise ContentError(f"Nobody can reach {where[0].lower()}{where[1:]}.")
            made.save()
    Chest.objects.exclude(key__in=keys).update(retired=True)


def _workshop(forge, enchants, items: dict[str, ItemDef]) -> None:
    """Tiers and enchantments."""
    forge = dict(forge)
    where = "The forge"
    checked = {key: _item(items, forge.pop(key), where).key for key in ("dust", "core")}
    if checked["dust"] == checked["core"]:
        raise ContentError("The forge needs two different materials.")
    for key in ("chance", "core_chance", "core_saves"):
        checked[key] = _whole(forge.pop(key), 0, 100, f"{where}: {key.replace('_', ' ')}")
    tiers = forge.pop("tiers")
    if not isinstance(tiers, list) or not 1 <= len(tiers) <= 15:
        raise ContentError("There can be 1 to 15 tiers.")
    checked["tiers"] = [
        {
            "gold": _whole(tier["gold"], 0, 10**8, f"Tier {n}: gold"), "dust": _whole(tier["dust"], 0, 1000, f"Tier {n}: material"),
            "power": _whole(tier["power"], 0, 1000, f"Tier {n}: power"),
            "effect_bp": _whole(tier["effect_bp"], 0, 5000, f"Tier {n}: effect, in hundredths of a percent,"),
        }
        for n, tier in enumerate(tiers, start=1)
    ]  # fmt: skip
    for key, low, high in (("most", 0, len(tiers)), ("cost", 1, 1000)):
        numbers = forge.pop(key)
        if not isinstance(numbers, list) or len(numbers) != 4:
            raise ContentError(f"{where} needs one number for each of the four classes.")
        checked[key] = [_whole(number, low, high, f"{where}: {key}, class {n}") for n, number in enumerate(numbers, start=1)]
    if forge:
        raise ContentError(f"{where}: unknown field {next(iter(forge))}.")
    keys = [entry["key"] for entry in enchants]
    if len(keys) != len(set(keys)):
        raise ContentError("Two enchantments have the same key.")
    rows = [_enchant(dict(entry), items) for entry in enchants]
    _rules("forge", checked)
    _rules("enchants", rows)


def _rules(key: str, data) -> None:
    GameRules.objects.update_or_create(pk=key, defaults={"data": data})


# What the target of an enchantment can be, for effects that need one.
TARGETS = {"DAMAGE": ELEMENTS, "RESIST": ELEMENTS, "SKILL": rules.SKILLS, "ATTRIBUTE": rules.ATTRIBUTES}


def _enchant(entry: dict, items: dict[str, ItemDef]) -> dict:
    name = _text(entry.pop("name"), 40, "An enchantment's name")
    key, slots, effect, target = entry.pop("key"), entry.pop("slots"), entry.pop("effect"), entry.pop("target", "")
    if not isinstance(slots, list) or not slots or set(slots) - set(TIER_SLOTS):
        raise ContentError(f"{name}: choose what it can be put on.")
    if effect not in ENCHANT_EFFECTS or target not in TARGETS.get(effect, ("",)):
        raise ContentError(f"{name}: choose what it does.")
    levels = entry.pop("levels")
    if not isinstance(levels, list) or not 1 <= len(levels) <= 3:
        raise ContentError(f"{name} needs 1 to 3 strengths.")
    most = rules.ATTRIBUTE_CAP if effect == "ATTRIBUTE" else 75 if effect == "RESIST" else ENCHANT_EFFECTS[effect] or 100
    made = {
        "key": key, "name": name, "sprite": entry.pop("sprite"), "slots": slots, "effect": effect, "target": target,
        "hours": _whole(entry.pop("hours"), 1, 1000, f"{name}: hours"),
        "levels": [
            {
                "value": _whole(step["value"], 1, most, f"{name}: strength {n}"),
                "gold": _whole(step["gold"], 0, MOST_GOLD, f"{name}: gold"),
                "items": _goods(step["items"], items, name),
            }
            for n, step in enumerate(levels, start=1)
        ],
    }  # fmt: skip
    if entry:
        raise ContentError(f"{name}: unknown field {next(iter(entry))}.")
    if made["sprite"] not in looks.tileset()["items"]:
        raise ContentError(f"{name}: choose a picture.")
    values = [step["value"] for step in made["levels"]]
    if values != sorted(set(values)):
        raise ContentError(f"{name}: every strength must do more than the one before.")
    if any(len({i["item"] for i in step["items"]}) != len(step["items"]) for step in made["levels"]):
        raise ContentError(f"{name} asks for the same item twice.")
    return made


def _store(entries, items: dict[str, ItemDef]) -> None:
    keys = [entry["key"] for entry in entries]
    if len(keys) != len(set(keys)):
        raise ContentError("Two products have the same key.")
    rows = []
    for entry in map(dict, entries):
        name = _text(entry.pop("name"), 50, "A product's name")
        made = {
            "key": entry.pop("key"), "name": name, "sprite": entry.pop("sprite"),
            "description": _text(entry.pop("description"), 200, f"{name}: the description"),
            "category": _text(entry.pop("category"), 30, f"{name}: the category"),
            "price": _whole(entry.pop("price"), 1, 10**6, f"{name}: price"),
            "items": _goods(entry.pop("items", []), items, name), "boost": entry.pop("boost", None),
        }  # fmt: skip
        if entry:
            raise ContentError(f"{name}: unknown field {next(iter(entry))}.")
        if made["sprite"] not in looks.tileset()["items"]:
            raise ContentError(f"{name}: choose a picture.")
        if boost := made["boost"]:
            if set(boost) != {"rate", "percent", "minutes"} or boost["rate"] not in DEFAULT_RATES:
                raise ContentError(f"{name}: choose what the boost makes faster.")
            _whole(boost["percent"], 1, 500, f"{name}: percent")
            _whole(boost["minutes"], 1, 43_200, f"{name}: minutes")
        if not made["items"] and not boost:
            raise ContentError(f"{name}: choose what they get.")
        rows.append(made)
    _rules("store", rows)


# An ultimate spell as wheel.json describes it: what may be in it, besides texts.
ULTIMATE = {
    "icon": (0, 255), "mana_cost": (0, 10**6), "cooldown_ms": (1000, 3_600_000), "range_tiles": (0, 9), "size": (0, 8), "duration_ms": (0, 600_000),
}  # fmt: skip


def _wheel(value, vocations) -> list[dict]:
    """Checks the wheel of destiny and returns its spells, in the form of those in spells.json."""
    value = dict(value)
    wheel = {"full": _whole(value.pop("full"), destiny.QUARTERS, rules.ATTRIBUTE_CAP, "Points to fill a slice"), "per_level": _whole(value.pop("per_level"), 1, 100, "Points for the wheel per level"), "bonuses": {}, "classes": {}}
    bonuses, classes = value.pop("bonuses"), value.pop("classes")
    if value:
        raise ContentError(f"The wheel: unknown field {next(iter(value))}.")
    if set(bonuses) != set(rules.ATTRIBUTES):
        raise ContentError("The wheel needs a bonus for every attribute.")
    for attribute, bonus in bonuses.items():
        if set(bonus) != {"effect", "percent"} or bonus["effect"] not in destiny.EFFECTS:
            raise ContentError(f"{attribute.title()}: choose a bonus.")
        _whole(bonus["percent"], 1, destiny.EFFECTS[bonus["effect"]], f"{attribute.title()}: percent")
        wheel["bonuses"][attribute] = dict(bonus)
    first = {entry["key"]: entry["name"] for entry in vocations if entry.get("tier", 1) == 1}
    if set(classes) != set(first):
        raise ContentError("The wheel needs a part for every class that characters can start with.")
    spells, keys = [], {entry["key"] for entry in read("spells.json")}
    for key, slices in classes.items():
        name = first[key]
        if not isinstance(slices, list) or len(slices) != 4 or len({part["attribute"] for part in slices}) != 4:
            raise ContentError(f"{name}: the wheel has four slices, each for another attribute.")
        wheel["classes"][key] = []
        for part in slices:
            attribute, spell = part["attribute"], dict(part["spell"])
            if attribute not in rules.ATTRIBUTES or set(part) != {"attribute", "spell"}:
                raise ContentError(f"{name}: unknown attribute {attribute}.")
            title = _text(spell["name"], 50, f"{name}: the name of a spell")
            _text(spell["description"], 200, f"{title}: the description")
            if spell["key"] in keys:
                raise ContentError(f"There already is a spell with the key {spell['key']}.")
            keys.add(spell["key"])
            for field, (low, high) in ULTIMATE.items():
                if field in spell:
                    _whole(spell[field], low, high, f"{title}: {field.replace('_', ' ')}")
            if type(spell["power"]) not in (int, float) or not 0 < spell["power"] <= 100_000:
                raise ContentError(f"{title}: choose how strong it is.")
            wheel["classes"][key].append({"attribute": attribute, "spell": dict(spell)})
            spells.append(spell | {"vocations": [key], "mastery": attribute})
    _rules("wheel", wheel)
    return spells


def _text(value, most: int, where: str, empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > most or not (empty or value.strip()):
        raise ContentError(f"{where} needs a text of at most {most} characters.")
    return value.strip()


def _topics(entries, name: str, depth: int = 0) -> list[dict]:
    if not isinstance(entries, list) or len(entries) > 8 or entries and depth == 5:
        raise ContentError(f"{name}: at most 8 things to talk about at a time, and 5 steps deep.")
    return [
        {
            "ask": _text(entry["ask"], 80, f"{name}: a question"), "say": _text(entry["say"], 500, f"{name}: an answer"),
            "topics": _topics(entry.get("topics", []), name, depth + 1),
        }
        for entry in entries
    ]  # fmt: skip


STRAIN = {
    "key", "name", "chance_bp", "from_level", "damage", "health", "xp", "gold", "loot", "rolls", "scale", "aura", "minutes", "announce", "item_levels",
}  # fmt: skip


def _strains(data) -> None:
    """Elites and worse: rare forms of ordinary monsters."""
    if set(data) != {"strains"} or not isinstance(data["strains"], list) or len(data["strains"]) > 6:
        raise ContentError("There can be up to 6 kinds of stronger monsters.")
    strains = []
    for entry in data["strains"]:
        name = _text(entry.get("name"), 20, "The name of a kind of stronger monsters")
        if set(entry) != STRAIN or not isinstance(entry["announce"], bool):
            raise ContentError(f"{name} is incomplete or has an unknown field.")
        times = {key: _whole(entry[key], 100, 10_000, f"{name}: {key}, in percent of the usual,") for key in ("damage", "health", "xp", "gold", "loot")}
        strains.append(
            {
                "key": _text(entry["key"], 20, f"{name}: key"), "name": name, "chance_bp": _whole(entry["chance_bp"], 0, 5000, f"{name}: chance"),
                "from_level": _whole(entry["from_level"], 1, 1000, f"{name}: level"), **times, "rolls": _whole(entry["rolls"], 1, 20, f"{name}: rolls"),
                "scale": _whole(entry["scale"], 100, 200, f"{name}: size"), "aura": _look({"sprite": "larva", "aura": entry["aura"]}, name)["aura"],
                "minutes": _whole(entry["minutes"], 0, 1440, f"{name}: minutes"), "announce": entry["announce"],
                "item_levels": _whole(entry["item_levels"], 0, 100, f"{name}: item levels"),
            }
        )  # fmt: skip
    if len({s["key"] for s in strains}) != len(strains) or len({s["name"].lower() for s in strains}) != len(strains):
        raise ContentError("Two kinds of stronger monsters have the same name.")
    if sum(s["chance_bp"] for s in strains) > 5000:
        raise ContentError("Together, stronger monsters can be at most half of all.")
    _rules("strains", {"strains": strains})


def _raids(data, maps: dict[str, tuple]) -> None:
    """What fighting bosses earns, and the raids."""
    if set(data) != {"healing", "taken", "ranks", "raids"} or not isinstance(data["ranks"], list) or not isinstance(data["raids"], list):
        raise ContentError("The rules for bosses are incomplete.")
    checked = {key: _whole(data[key], 0, 1000, f"What {key} counts, in percent,") for key in ("healing", "taken")}
    if not 1 <= len(data["ranks"]) <= 6:
        raise ContentError("There can be 1 to 6 ranks.")
    checked["ranks"] = []
    for entry in data["ranks"]:
        name = _text(entry.get("name"), 30, "The name of a rank")
        if set(entry) != {"name", *RANK}:
            raise ContentError(f"{name} is incomplete or has an unknown field.")
        checked["ranks"].append({"name": name} | {key: _whole(entry[key], *RANK[key], f"{name}: {key}") for key in RANK})
    needed = [rank["share"] for rank in checked["ranks"]]
    if needed != sorted(set(needed)) or len({rank["name"].lower() for rank in checked["ranks"]}) != len(needed):
        raise ContentError("Every rank needs its own name and a larger share than the one before.")
    if len(data["raids"]) > 40:
        raise ContentError("There can be at most 40 raids.")
    checked["raids"] = [_raid(dict(entry), maps) for entry in data["raids"]]
    if len({raid["key"] for raid in checked["raids"]}) != len(checked["raids"]):
        raise ContentError("Two raids have the same key.")
    for loot in MonsterLoot.objects.filter(rank__gte=len(needed)).select_related("monster", "item_def"):
        raise ContentError(f"{loot.monster.name}: {loot.item_def.name} needs a rank that does not exist.")
    _rules("raids", checked)


def _raid(entry: dict, maps: dict[str, tuple]) -> dict:
    name = _text(entry.get("name"), 50, "The name of a raid")
    if set(entry) != {"key", "name", "warning", "text", "days", "times", "warn", "minutes", "waves"}:
        raise ContentError(f"{name} is incomplete or has an unknown field.")
    raid = {"key": _text(entry["key"], 50, f"{name}: key"), "name": name, "minutes": _whole(entry["minutes"], 1, 1440, f"{name}: minutes")}
    raid |= {key: _text(entry[key], 200, f"{name}: what is announced", empty=True) for key in ("warning", "text")}
    for key, low, high, most in (("days", 0, WEEKDAYS - 1, WEEKDAYS), ("warn", 1, 1440, 6)):
        if not isinstance(entry[key], list) or len(entry[key]) > most:
            raise ContentError(f"{name}: too many {key}.")
        raid[key] = sorted({_whole(number, low, high, f"{name}: {key}") for number in entry[key]})
    if not isinstance(entry["times"], list) or len(entry["times"]) > 24:
        raise ContentError(f"{name}: at most 24 times a day.")
    for at in entry["times"]:
        if not isinstance(at, str) or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", at):
            raise ContentError(f"{name}: a time looks like 20:30.")
    raid["times"] = sorted(set(entry["times"]))
    if not isinstance(entry["waves"], list) or not 1 <= len(entry["waves"]) <= 30:
        raise ContentError(f"{name} needs 1 to 30 waves.")
    raid["waves"] = [_wave(wave, name, raid["minutes"], maps) for wave in entry["waves"]]
    return raid


def _wave(wave: dict, name: str, minutes: int, maps: dict[str, tuple]) -> dict:
    if set(wave) != {"monster", "map", "x", "y", *WAVE}:
        raise ContentError(f"{name}: a wave is incomplete or has an unknown field.")
    monster = MonsterDef.objects.filter(key=wave["monster"]).first()
    if monster is None:
        raise ContentError(f"{name} brings a monster that does not exist: {wave['monster']}")
    where = f"{name}, {monster.name}"
    for key, (low, high) in WAVE.items():
        _whole(wave[key], low, high, f"{where}: {key}")
    if wave["after"] >= minutes * 60:
        raise ContentError(f"{where} would come after the raid is over.")
    if wave["map"] not in maps:
        raise ContentError(f"{where} goes to a map that does not exist: {wave['map']}")
    row, tiles, entry = maps[wave["map"]]
    if row.dungeon:
        raise ContentError(f"{where}: raids cannot happen in a dungeon, because every group has its own copy.")
    x, y = (_whole(wave[key], 0, 1023, f"{where}: place") for key in ("x", "y"))
    safe = {
        (a, b) for zone in entry["zones"] if zone["kind"] != "QUEST"
        for a in range(zone["x1"], zone["x2"] + 1) for b in range(zone["y1"], zone["y2"] + 1)
    }  # fmt: skip
    _room(tiles, safe, x, y, wave["radius"], wave["amount"], where)
    return dict(wave)


def _objective(entry, items, monsters: dict[str, str], places: set[str], people: dict[str, str], where: str) -> dict:
    kind, target, npc = entry["kind"], entry.get("target", ""), entry.get("npc", "")
    amount = _whole(entry.get("amount", 1), 1, 10_000, f"{where}: how many")
    text, say = (_text(entry.get(field, ""), 500, where, empty=True) for field in ("text", "say"))
    if kind not in OBJECTIVES:
        raise ContentError(f"{where}: unknown kind of goal.")
    if kind in ("DELIVER", "TALK") and npc not in people:
        raise ContentError(f"{where} names somebody who does not exist: {npc}")
    if kind == "KILL":
        if target not in monsters:
            raise ContentError(f"{where} names a monster that does not exist: {target}")
        npc, text = "", text or f"Kill {monsters[target]}"
    elif kind == "DELIVER":
        text = text or f"Bring {_item(items, target, where).name} to {people[npc]}"
        _item(items, target, where)
    elif kind == "EXPLORE":
        if target not in places:
            raise ContentError(f"{where} names a place that does not exist: {target}. Add a zone of that kind to a map.")
        npc, amount, text = "", 1, text or "Find the place"
    else:
        target, amount, text = "", 1, text or f"Talk to {people[npc]}"
        _text(say, 500, f"{where}: what {people[npc]} says")
    return {"kind": kind, "target": target, "npc": npc, "amount": amount, "text": text, "say": say}


def _quests(entries, items: dict[str, ItemDef]) -> None:
    keys = [entry["key"] for entry in entries]
    if len(keys) != len(set(keys)):
        raise ContentError("Two quests have the same key.")
    people = dict(Npc.objects.values_list("key", "name"))
    monsters = dict(MonsterDef.objects.values_list("key", "name"))
    places = set(Zone.objects.filter(kind=Zone.Kind.QUEST).values_list("key", flat=True))
    before = {entry["key"]: entry.get("requires", "") for entry in entries}
    known = {row.key: row for row in Quest.objects.all()}
    for entry in entries:
        entry = dict(entry)
        key, name = entry.pop("key"), _text(entry.pop("name"), 60, "A quest's name")
        giver, stages = entry.pop("giver"), entry.pop("stages")
        data = {
            "level": _whole(entry.pop("level", 1), 1, 1000, f"{name}: level"),
            "requires": _known_quest(entry.pop("requires", ""), set(keys), name),
            "repeat": entry.pop("repeat", "NEVER"),
            "giver": giver, "receiver": entry.pop("receiver", "") or giver,
            "offer": _text(entry.pop("offer"), 600, f"{name}: the offer"),
            "done": _text(entry.pop("done"), 600, f"{name}: the thanks"),
            "xp": _whole(entry.pop("xp", 0), 0, MOST_GOLD, f"{name}: experience"),
            "gold": _whole(entry.pop("gold", 0), 0, MOST_GOLD, f"{name}: gold"),
            "items": _goods(entry.pop("items", []), items, name),
        }  # fmt: skip
        if entry:
            raise ContentError(f"{name}: unknown field {next(iter(entry))}.")
        if data["repeat"] not in REPEATS:
            raise ContentError(f"{name}: unknown way of repeating it.")
        for person in (giver, data["receiver"]):
            if person not in people:
                raise ContentError(f"{name} names somebody who does not exist: {person}")
        step, seen = key, set()
        while step := before.get(step, ""):
            if step in seen or step == key:
                raise ContentError(f"{name}: nobody could ever start it, because it waits for itself.")
            seen.add(step)
        if not isinstance(stages, list) or not 1 <= len(stages) <= 12:
            raise ContentError(f"{name} needs between 1 and 12 steps.")
        data["stages"] = []
        for number, stage in enumerate(stages, start=1):
            where = f"{name}, step {number}"
            if not isinstance(stage["objectives"], list) or not 1 <= len(stage["objectives"]) <= 8:
                raise ContentError(f"{where} needs between 1 and 8 goals.")
            goals = [_objective(goal, items, monsters, places, people, where) for goal in stage["objectives"]]
            data["stages"].append({"journal": _text(stage["journal"], 500, where), "objectives": goals})
        row = known.get(key) or Quest(key=key)
        if (row.name, row.data, row.retired) != (name, data, False) or not row.pk:
            row.name, row.data, row.retired = name, data, False
            _check(row, name)
            row.save()
    Quest.objects.exclude(key__in=keys).update(retired=True)


def _npc(game_map: GameMap, entry, tiles: TileMap, taken: set, items: dict[str, ItemDef]) -> None:
    entry = dict(entry)
    sells = entry.pop("sells")
    row = Npc(map=game_map, **entry)
    row.topics = _topics(entry.get("topics", []), row.name or "Somebody")
    row.look = _look(row.look, row.name or "Somebody")
    _check(row, row.name or "Somebody")
    if row.direction > 7:
        raise ContentError(f"{row.name}: unknown direction.")
    if not tiles.walkable(row.x, row.y):
        raise ContentError(f"{row.name} stands on a blocked tile.")
    if (row.x, row.y) in taken:
        raise ContentError(f"{row.name} stands where somebody else is, or where players return to life.")
    taken.add((row.x, row.y))
    row.save()
    if not isinstance(sells, list) or len(sells) > 60:
        raise ContentError(f"{row.name} can sell at most 60 kinds of items.")
    rows = []
    for sale in sells:
        item = _item(items, sale["item"], f"{row.name}'s shop")
        price = _whole(sale["price"], 1, 10**9, f"{row.name}: the price of {item.name}")
        if price < item.value:
            raise ContentError(f"{row.name} sells {item.name} for less than merchants pay for it, which would make free gold.")
        rows.append(NpcShopItem(npc=row, item_def=item, price=price))
    NpcShopItem.objects.bulk_create(rows)
