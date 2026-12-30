"""The API behind the studio: map, class, monster and boss editors. For editors only."""

import json
import random

from rest_framework import status
from rest_framework.response import Response

from apps.characters.models import Character
from apps.staff import services
from apps.staff.access import StaffView
from apps.world import sync
from game import generator

from . import store


class StudioView(StaffView):
    permission = "content.edit"

    def finalize_response(self, request, response, *args, **kwargs):
        if request.method in ("PUT", "DELETE") and response.status_code < 400:
            what = request.path.removeprefix("/api/studio/")
            services.record(
                **self.signature, action="content.edit", target_type="content", target_name=what,
                detail={"deleted": True} if request.method == "DELETE" else {},
            )  # fmt: skip
        return super().finalize_response(request, response, *args, **kwargs)

    def handle_exception(self, error):
        if isinstance(error, store.Conflict):
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        if isinstance(error, sync.ContentError):
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(error)

    def body(self, *fields) -> list:
        data = self.request.data
        if not isinstance(data, dict) or any(field not in data for field in fields):
            raise sync.ContentError("The request is incomplete.")
        return [data[field] for field in fields]


def with_version(entry: dict) -> dict:
    return {"value": entry, "version": store.version(entry)}


class OverviewView(StudioView):
    def get(self, request):
        world = sync.read("world.json")
        return Response(
            {
                "monsters": [with_version(entry) for entry in sync.read("monsters.json")],
                "items": [with_version(entry) for entry in sync.read("items.json")],
                "enchants": [with_version(entry) for entry in sync.read("enchants.json")],
                "tree": with_version(sync.read("tree.json")),
                "strains": with_version(sync.read("strains.json")),
                "raids": with_version(sync.read("raids.json")),
                "bestiary": with_version(sync.read("bestiary.json")),
                "echoes": with_version(sync.read("echoes.json")),
                "forge": with_version(sync.read("forge.json")),
                "refining": with_version(sync.read("refining.json")),
                "rarities": with_version(sync.read("rarities.json")),
                "gems": with_version(sync.read("gems.json")),
                "evolution": with_version(sync.read("evolution.json")),
                "recipes": [with_version(entry) for entry in sync.read("recipes.json")],
                "pets": [with_version(entry) for entry in sync.read("pets.json")],
                "store": [with_version(entry) for entry in sync.read("store.json")],
                "wheel": with_version(sync.read("wheel.json")),
                "drawn": [with_version(entry) for entry in sync.read("drawn.json")],
                "quests": [with_version(entry) for entry in sync.read("quests.json")],
                "classes": [with_version(entry) for entry in world["vocations"]],
                "maps": [map_summary(entry) for entry in world["maps"]],
                "themes": {key: theme.label for key, theme in generator.THEMES.items()},
                "roles": {key: role.label for key, role in generator.ROLES.items()},
            }
        )


def map_summary(entry: dict) -> dict:
    """What the other editors offer to choose from."""
    return {
        "key": entry["key"], "name": entry["name"], "kind": entry["kind"],
        "people": {npc["key"]: npc["name"] for npc in entry["npcs"]},
        "places": [zone["key"] for zone in entry["zones"] if zone["kind"] == "QUEST"],
    }  # fmt: skip


def monster_used_by(key: str) -> str | None:
    """Where a monster is still needed, in words."""
    for game_map in sync.read("world.json")["maps"]:
        if any(spawn["monster"] == key for spawn in game_map["spawns"]):
            return f"it still appears on the map {game_map['name']}"
    for monster in sync.read("monsters.json"):
        if any(phase["summon"] == key for phase in monster.get("phases", [])):
            return f"{monster['name']} summons it"
    for raid in sync.read("raids.json")["raids"]:
        if any(wave["monster"] == key for wave in raid["waves"]):
            return f"it comes with {raid['name']}"
    return wanted_by_quest("KILL", key)


def wanted_by_quest(kind: str, key: str) -> str | None:
    for quest in sync.read("quests.json"):
        for stage in quest["stages"]:
            if any(goal["kind"] == kind and goal.get("target") == key for goal in stage["objectives"]):
                return f"the quest {quest['name']} asks for it"
    return None


def item_used_by(key: str) -> str | None:
    world = sync.read("world.json")
    for vocation in world["vocations"]:
        if any(start["item"] == key for start in vocation.get("starting_items", [])):
            return f"every new {vocation['name']} gets it"
    for monster in sync.read("monsters.json"):
        if any(loot["item"] == key for loot in monster.get("loot", [])):
            return f"{monster['name']} leaves it behind"
    for game_map in world["maps"]:
        for npc in game_map["npcs"]:
            if any(sale["item"] == key for sale in npc["sells"]):
                return f"{npc['name']} sells it"
        for link in game_map.get("links", []):
            if link.get("item") == key:
                return f"a way on the map {game_map['name']} needs it"
        for chest in game_map.get("chests", []):
            if any(thing["item"] == key for thing in chest.get("items", [])):
                return f"it is in a chest on the map {game_map['name']}"
        if any(vein["item"] == key for vein in game_map.get("veins", [])):
            return f"it can be dug up on the map {game_map['name']}"
    for quest in sync.read("quests.json"):
        if any(thing["item"] == key for thing in quest.get("items", [])):
            return f"it is a reward for the quest {quest['name']}"
    if key in (sync.read("forge.json")["dust"], sync.read("forge.json")["core"]):
        return "the forge needs it"
    for enchant in sync.read("enchants.json"):
        if any(thing["item"] == key for step in enchant["levels"] for thing in step["items"]):
            return f"the enchantment {enchant['name']} needs it"
    for product in sync.read("store.json"):
        if any(thing["item"] == key for thing in product.get("items", [])):
            return f"the store sells it as {product['name']}"
    for recipe in sync.read("recipes.json"):
        if key == recipe["item"] or any(thing["item"] == key for thing in recipe["items"]):
            return f"the recipe {recipe['key']} needs it"
    for pet in sync.read("pets.json"):
        if pet["item"] == key:
            return f"it wins over {pet['name']}"
    for file, what in (("refining.json", "refining"), ("rarities.json", "reforging or melting"), ("evolution.json", "evolving")):
        if f'"{key}"' in json.dumps(sync.read(file)):
            return f"{what} needs it"
    return wanted_by_quest("DELIVER", key)


def quest_used_by(key: str) -> str | None:
    world = sync.read("world.json")
    for quest in sync.read("quests.json"):
        if quest.get("requires") == key:
            return f"the quest {quest['name']} comes after it"
    for vocation in world["vocations"]:
        if vocation.get("promotion_quest") == key:
            return f"it takes this quest to become a {vocation['name']}"
    for game_map in world["maps"]:
        for thing in (*game_map.get("links", []), *game_map.get("chests", [])):
            if thing.get("quest") == key:
                return f"the way or chest at {thing['x']}, {thing['y']} on the map {game_map['name']} needs it"
    return None


def shown_by(key: str) -> str | None:
    """What still looks like a sprite that was drawn here."""
    for file, what in (("items.json", ""), ("store.json", ""), ("enchants.json", ""), ("pets.json", ""), ("monsters.json", ""), ("wheel.json", "the wheel"), ("world.json", "a class or somebody on a map")):
        data = sync.read(file)
        for entry in data if isinstance(data, list) else [data]:
            if f'"{key}"' in json.dumps(entry):
                return f"{what or entry['name']} looks like this"
    if worn := Character.objects.filter(outfit__sprite=key, deleted_at=None).first():
        return f"{worn.name} wears it"
    return None


class EntryView(StudioView):
    """PUT creates or replaces one entry of a content file. `version` is null for a new one."""

    file: str
    noun: str
    needs: dict[str, type]
    used_by = None
    publish = staticmethod(sync.publish)

    def put(self, request, key):
        entry, expected = self.body("value", "version")
        if not isinstance(entry, dict) or entry.get("key") != key or not generator.slug(key) == key:
            raise sync.ContentError("The key may only use lower case letters, digits and underscores.")
        if not all(isinstance(entry.get(field), kind) for field, kind in self.needs.items()):
            raise sync.ContentError(f"This {self.noun} needs {' and '.join(self.needs)}.")
        with store.editing(self.publish) as edit:
            entries = sync.read(self.file)
            index = next((i for i, other in enumerate(entries) if other["key"] == key), None)
            if index is None:
                if expected is not None:
                    raise store.Conflict(f"Somebody deleted this {self.noun} while you were editing it.")
                entries.append(entry)
            elif expected is None:
                raise store.Conflict(f"There already is a {self.noun} with the key {key}.")
            elif store.version(entries[index]) != expected:
                raise store.Conflict(f"Somebody else changed this {self.noun}. Reload the studio to see their version.")
            else:
                self.check_change(entries[index], entry)
                entries[index] = entry
            edit.write(self.file, entries)
        return Response(with_version(entry))

    def check_change(self, old: dict, new: dict) -> None:
        """Raises Conflict if this must not become that."""

    def delete(self, request, key):
        with store.editing(self.publish) as edit:
            if reason := type(self).used_by(key):
                raise store.Conflict(f"This {self.noun} cannot be deleted: {reason}.")
            edit.write(self.file, [entry for entry in sync.read(self.file) if entry["key"] != key])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MonsterView(EntryView):
    file, noun, needs = "monsters.json", "monster", {"name": str, "abilities": list}
    used_by = staticmethod(monster_used_by)


class ItemView(EntryView):
    """Deleting an item only stops new ones from appearing. Players keep those they own."""

    file, noun, needs = "items.json", "item", {"name": str, "kind": str, "sprite": str}
    used_by = staticmethod(item_used_by)


class EnchantView(EntryView):
    """Once an enchantment is deleted, it does nothing on items that still have it."""

    file, noun, needs = "enchants.json", "enchantment", {"name": str, "levels": list, "slots": list}
    used_by = staticmethod(lambda key: None)


class ProductView(EntryView):
    file, noun, needs = "store.json", "product", {"name": str, "price": int}
    used_by = staticmethod(lambda key: None)


class DrawingView(EntryView):
    """A sprite of our own, see apps/world/drawings.py."""

    file, noun, needs = "drawn.json", "sprite", {"name": str, "kind": str, "picture": str}
    used_by = staticmethod(shown_by)
    publish = staticmethod(sync.publish_drawings)

    def check_change(self, old, new):
        if new.get("kind") != old["kind"] and (reason := shown_by(old["key"])):
            raise store.Conflict(f"This has to stay what it is: {reason}.")


class RecipeView(EntryView):
    file, noun, needs = "recipes.json", "recipe", {"item": str, "items": list}
    used_by = staticmethod(lambda key: None)


class PetView(EntryView):
    """Once a pet is deleted, those who have one do not see it any more."""

    file, noun, needs = "pets.json", "pet", {"name": str, "look": dict, "bonuses": list}
    used_by = staticmethod(lambda key: None)


class RulesView(StudioView):
    """A file that is edited as a whole."""

    file: str
    noun: str

    def put(self, request):
        value, expected = self.body("value", "version")
        if not isinstance(value, dict):
            raise sync.ContentError("The request is incomplete.")
        with store.editing() as edit:
            if store.version(sync.read(self.file)) != expected:
                raise store.Conflict(f"Somebody else changed {self.noun}. Reload the studio to see their version.")
            edit.write(self.file, value)
        return Response(with_version(value))


class ForgeView(RulesView):
    file, noun = "forge.json", "the tiers"


class RefiningView(RulesView):
    file, noun = "refining.json", "refining"


class RaritiesView(RulesView):
    file, noun = "rarities.json", "the rarities"


class GemsView(RulesView):
    file, noun = "gems.json", "the gems"


class EvolutionView(RulesView):
    file, noun = "evolution.json", "evolution"


class TreeView(RulesView):
    file, noun = "tree.json", "the passive tree"


class StrainsView(RulesView):
    file, noun = "strains.json", "the strains"


class RaidsView(RulesView):
    file, noun = "raids.json", "raids and rewards"


class BestiaryView(RulesView):
    file, noun = "bestiary.json", "the bestiary"


class EchoesView(RulesView):
    file, noun = "echoes.json", "echo raids"


class WheelView(RulesView):
    file, noun = "wheel.json", "the wheel"


class ClassView(StudioView):
    def put(self, request, key):
        entry, expected = self.body("value", "version")
        with store.editing() as edit:
            world = sync.read("world.json")
            index = next((i for i, vocation in enumerate(world["vocations"]) if vocation["key"] == key), None)
            if index is None or not isinstance(entry, dict) or set(entry) != set(world["vocations"][index]):
                raise sync.ContentError("That class does not exist or is incomplete.")
            if any(entry[field] != world["vocations"][index][field] for field in ("key", "tier")):
                raise sync.ContentError("A class keeps its key and tier.")
            if store.version(world["vocations"][index]) != expected:
                raise store.Conflict("Somebody else changed this class. Reload the studio to see their version.")
            world["vocations"][index] = entry
            edit.write("world.json", world)
        return Response(with_version(entry))


class QuestView(EntryView):
    """Deleting a quest takes it out of the game. What players already did stays on record."""

    file, noun, needs = "quests.json", "quest", {"name": str, "stages": list}
    used_by = staticmethod(quest_used_by)


MAP_FIELDS = {
    "name": "", "kind": "CAVE", "dungeon": None, "towns": [], "zones": [], "spawns": [], "npcs": [], "links": [], "chests": [], "veins": [],
}  # fmt: skip


def map_document(entry: dict) -> dict:
    fields = {field: entry.get(field, default) for field, default in MAP_FIELDS.items()}
    return with_version({"map": sync.read(entry["file"]), **fields})


class MapView(StudioView):
    """One map: tiles, towns, zones, monster spawns, townspeople, ways and chests, saved together."""

    def get(self, request, key):
        entry = next((entry for entry in sync.read("world.json")["maps"] if entry["key"] == key), None)
        if entry is None:
            return Response({"detail": "There is no such map."}, status=status.HTTP_404_NOT_FOUND)
        return Response(map_document(entry))

    def put(self, request, key):
        document, expected = self.body("value", "version")
        if not isinstance(document, dict) or set(document) != {"map", *MAP_FIELDS}:
            raise sync.ContentError("The map is incomplete.")
        if not key or generator.slug(key) != key:
            raise sync.ContentError("The key may only use lower case letters, digits and underscores.")
        with store.editing() as edit:
            world = sync.read("world.json")
            entry = next((entry for entry in world["maps"] if entry["key"] == key), None)
            if entry is None:
                if expected is not None:
                    raise store.Conflict("Somebody deleted this map while you were editing it.")
                entry = {"key": key, "file": f"maps/{key}.json", "towns": []}
                world["maps"].append(entry)
            elif expected is None:
                raise store.Conflict(f"There already is a map with the key {key}.")
            elif map_document(entry)["version"] != expected:
                raise store.Conflict("Somebody else changed the map. Reload the studio to see their version.")
            towns = [town["name"] for town in entry["towns"]]
            if not isinstance(document["towns"], list) or [dict(town).get("name") for town in document["towns"] if isinstance(town, dict)] != towns:
                raise sync.ContentError("Towns can be moved but not added, renamed or removed, because characters live there.")
            edit.write(entry["file"], document["map"], compact=True)
            entry.update({field: document[field] for field in MAP_FIELDS})
            edit.write("world.json", world)
        return Response(map_document(entry))

    def delete(self, request, key):
        with store.editing() as edit:
            world = sync.read("world.json")
            entry = next((entry for entry in world["maps"] if entry["key"] == key), None)
            if entry is None:
                raise store.Conflict("Somebody has already deleted this map.")
            if entry["towns"]:
                raise store.Conflict("This map cannot be deleted, because characters live there.")
            for other in world["maps"]:
                if other is not entry and any(link["to_map"] == key for link in other.get("links", [])):
                    raise store.Conflict(f"This map cannot be deleted: a way on the map {other['name']} leads there.")
            world["maps"].remove(entry)
            edit.write("world.json", world)
            edit.delete(entry["file"])
        return Response(status=status.HTTP_204_NO_CONTENT)


def whole(value, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise sync.ContentError(f"{name} must be a whole number from {low} to {high}.")
    return value


class GenerateView(StudioView):
    """Several drafts to choose from. Nothing is saved."""

    def post(self, request):
        level, boss = self.body("level", "boss")
        level = whole(level, 1, generator.MAX_LEVEL, "The level")
        seed = request.data.get("seed")
        seed = random.randrange(10**6) if seed is None else whole(seed, 0, 10**9, "The seed")
        count = whole(request.data.get("count", 6), 1, 12, "The number of drafts")
        theme, role = request.data.get("theme") or None, request.data.get("role") or None
        if theme is not None and theme not in generator.THEMES or role is not None and role not in generator.ROLES:
            raise sync.ContentError("Unknown theme or role.")
        monsters = sync.read("monsters.json")
        goods = [(i["key"], i.get("value", 0), i["kind"], i.get("level_required", 1)) for i in sync.read("items.json") if not i.get("exercise")]
        helpers = [(m["key"], m["level"]) for m in monsters if not m.get("is_boss") and not m.get("is_dummy")]
        taken = {monster["key"] for monster in monsters}
        drafts = []
        for offset in range(count):
            draft = generator.generate(seed + offset, level, bool(boss), theme, role, helpers, goods)
            key, number = draft["key"], 2
            while draft["key"] in taken:
                draft["key"], number = f"{key[:46]}_{number}", number + 1
            taken.add(draft["key"])
            drafts.append({"seed": seed + offset, "value": draft, "estimate": generator.estimate(draft)})
        return Response(drafts)


class EstimateView(StudioView):
    def post(self, request):
        [entry] = self.body("value")
        try:
            return Response(generator.estimate(entry))
        except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError) as error:
            raise sync.ContentError("Fill in every number to see an estimate.") from error
