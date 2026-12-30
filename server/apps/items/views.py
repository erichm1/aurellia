"""What the client needs to know about every kind of item. The game itself only sends keys and quantities."""

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.world.models import GameRules, ItemDef
from game.tree import EFFECTS

FIELDS = (
    "key", "name", "description", "sprite", "kind", "slot", "two_handed", "level_required", "vocations", "max_stack", "value",
    "armor", "attack", "attack_range", "weapon_skill", "element", "ammo", "bonuses", "resist", "room", "use",
    "tier_class", "enchant_slots", "most_plus", "sockets", "most_stage", "gem", "exercise",
)  # fmt: skip


class ItemListView(APIView):
    def get(self, request):
        return Response(list(ItemDef.objects.order_by("id").values(*FIELDS)))


class WorkshopView(APIView):
    """What everything a smith, an enchanter or a pet can do for you costs and does."""

    RULES = ("forge", "enchants", "refining", "rarities", "gems", "recipes", "evolution", "pets")

    def get(self, request):
        return Response({key: GameRules.of(key) for key in self.RULES})


class StoreView(APIView):
    def get(self, request):
        return Response(GameRules.of("store"))


class WheelView(APIView):
    """What mastering attributes is worth."""

    def get(self, request):
        return Response(GameRules.of("wheel"))


class AchievementsView(APIView):
    """What there is to achieve, and what every VIP level takes and gives."""

    def get(self, request):
        return Response({"achievements": GameRules.of("achievements"), "vip": GameRules.of("vip")})


class TreeView(APIView):
    def get(self, request):
        return Response(GameRules.of("tree") | {"caps": EFFECTS})
