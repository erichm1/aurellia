"""What a player's own client may know about the whole world: for its map, and for the helpers that walk, hunt and do quests.

Nothing here lets anybody do more than they could by hand. Helpers send the same
requests as a person at the keyboard, and the game checks every one of them.
"""

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.liveops.models import Upkeep
from game import rules

from .models import Chest, ContentRevision, GameMap, GameRules, MapLink, MonsterDef, MonsterSpawn, Npc, Quest, Town, Zone

ON_USE = ("LADDER", "ROPE")  # everything else takes you along when you step on it
_known: tuple[tuple, dict] = ((), {})


def _turning(slots: dict[int, int]) -> list[dict]:
    """Whoever waits for the tide gets from one of its maps to the other. The spot is one that both have."""
    keys, found = dict(GameMap.objects.values_list("key", "id")), []
    for row in GameRules.objects.filter(pk="tides"):
        for tide in row.data:
            low, high = keys.get(tide["low"]), keys.get(tide["high"])
            way = MapLink.objects.filter(to_map=low).exclude(map__in=(low, high)).first()
            if high and way:
                for here, there in ((low, high), (high, low)):
                    spot = {"x": way.to_x, "y": way.to_y}
                    found.append({"slot": slots[here]} | spot | {"to": {"slot": slots[there]} | spot, "use": False, "level": 1, "item": "", "quest": "", "tide": tide["seconds"]})
    return found


def _stair(slots: dict[int, int]) -> dict | None:
    """The rooms of the endurance mode."""
    row = GameRules.objects.filter(pk="endurance").first()
    where = row and dict(GameMap.objects.values_list("key", "id")).get(row.data["map"])
    return {"slot": slots[where], "rooms": row.data["rooms"]} if where else None


def guide(density: int) -> dict:
    slots = dict(GameMap.objects.values_list("id", "slot"))
    crowd = lambda row: rules.crowd(row.amount, density, row.monster.level, row.monster.is_boss, row.map.kind)  # noqa: E731
    at = lambda row: {"slot": slots[row.map_id], "x": row.x, "y": row.y}  # noqa: E731
    return {
        "maps": [
            {"slot": m.slot, "key": m.key, "name": m.name, "kind": m.kind, "level": (m.dungeon or {}).get("level", 1)}
            for m in GameMap.objects.order_by("slot")
        ],
        "links": [
            at(link) | {
                "to": {"slot": slots[link.to_map_id], "x": link.to_x, "y": link.to_y}, "use": link.kind in ON_USE, "level": link.level_required,
                "item": link.item_def.key if link.item_def else "", "quest": link.quest,
            }
            for link in MapLink.objects.select_related("item_def")
        ] + _turning(slots),
        "stair": _stair(slots),
        "people": [
            at(npc) | {
                "key": npc.key, "name": npc.name, "buys": npc.buys, "bank": npc.bank,
                "sells": [[row.item_def.key, row.price] for row in npc.sells.all()],
            }
            for npc in Npc.objects.prefetch_related("sells__item_def")
        ],
        "towns": [at(town) | {"name": town.name} for town in Town.objects.select_related("map")],
        "chests": [
            at(chest) | {"items": [row["item"] for row in chest.items], "level": chest.level_required, "quest": chest.quest}
            for chest in Chest.objects.filter(retired=False)
        ],
        "spawns": [
            at(row) | {"monster": row.monster.key, "radius": row.radius, "amount": crowd(row), "seconds": row.respawn_seconds}
            for row in MonsterSpawn.objects.filter(monster__is_dummy=False).select_related("monster", "map")
        ],
        "places": [
            {"slot": slots[zone.map_id], "key": zone.key, "x1": zone.x1, "y1": zone.y1, "x2": zone.x2, "y2": zone.y2}
            for zone in Zone.objects.filter(kind="QUEST")
        ],
        "monsters": {
            m.key: {"name": m.name, "level": m.level, "xp": m.xp_reward, "boss": m.is_boss, "loot": [row.item_def.key for row in m.loot.all()]}
            for m in MonsterDef.objects.prefetch_related("loot__item_def")
        },
        "quests": [
            {"key": q.key, "name": q.name}
            | {key: q.data[key] for key in ("level", "requires", "repeat", "giver", "receiver")}
            | {"stages": [[{k: o[k] for k in ("kind", "target", "npc", "amount")} for o in stage["objectives"]] for stage in q.data["stages"]]}
            for q in Quest.objects.filter(retired=False).order_by("id")
        ],
    }  # fmt: skip


class GuideView(APIView):
    def get(self, request):
        global _known
        version = ContentRevision.current(), Upkeep.current().monster_density
        if _known[0] != version:
            _known = version, guide(version[1])
        return Response(_known[1] | {"bots": settings.BOTS_ALLOWED})
