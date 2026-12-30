"""Everything the wiki in the staff panel is written from: the content itself, so it is never out of date."""

from rest_framework.response import Response

from apps.liveops.models import Upkeep
from apps.world import sync
from game import rules

from .access import StaffView

FILES = (
    "monsters", "items", "spells", "quests", "recipes", "enchants", "pets", "store", "wheel", "achievements", "vip", "forge", "refining", "rarities", "gems",
    "evolution", "bestiary", "raids", "strains", "echoes", "endurance", "ordeals", "tides",
)  # fmt: skip
TOLD = ("NOTABLE", "KEYSTONE")  # of the two thousand nodes of the passive tree, those with a name of their own


def crowded(game_map: dict, density: int, monsters: dict[str, dict]) -> list[dict]:
    """The spawns of a map with as many monsters as there really are."""
    amount = lambda spawn, kind: rules.crowd(spawn["amount"], density, kind["level"], kind.get("is_boss", False), game_map["kind"])  # noqa: E731
    return [spawn | {"amount": amount(spawn, monsters[spawn["monster"]])} for spawn in game_map["spawns"]]


def book() -> dict:
    found = {name: sync.read(f"{name}.json") for name in FILES}
    world, tree = sync.read("world.json"), sync.read("tree.json")
    monsters, density = {monster["key"]: monster for monster in found["monsters"]}, Upkeep.current().monster_density
    nodes = tree.pop("nodes")
    del tree["links"]
    return found | {
        "maps": [game_map | {"spawns": crowded(game_map, density, monsters)} for game_map in world["maps"]],
        "classes": world["vocations"],
        "tree": tree | {
            "size": len(nodes),
            "nodes": [{key: node[key] for key in ("id", "kind", "name", "effects")} for node in nodes if node["kind"] in TOLD],
        },
        "density": density,
    }  # fmt: skip


class WikiView(StaffView):
    permission = "wiki.read"

    def get(self, request):
        return Response(book())
