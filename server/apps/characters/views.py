from django.db import IntegrityError, transaction
from django.db.models import Count, Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.serializers import CharField, ListField
from rest_framework.views import APIView

from apps.items.models import MarketOffer

from . import hotkeys, services
from .models import CharacterDeath, CharacterKill, GuildMember, Vocation
from .serializers import CharacterSerializer, CreateCharacterSerializer, OutfitField, SpellSerializer, VocationSerializer


class VocationListView(APIView):
    def get(self, request):
        return Response(VocationSerializer(Vocation.objects.filter(tier=1).order_by("id"), many=True).data)


class CharacterListView(APIView):
    def get(self, request):
        mine = request.user.characters.filter(deleted_at=None).select_related("vocation").order_by("id")
        return Response(CharacterSerializer(mine, many=True).data)

    def post(self, request):
        serializer = CreateCharacterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                if request.user.characters.filter(deleted_at=None).count() >= request.user.max_characters:
                    raise ValidationError({"detail": "Your account has no free character slots."})
                character = services.create(request.user, **serializer.validated_data)
        except IntegrityError as error:  # someone took the name in the meantime
            raise ValidationError({"name": ["That name is taken."]}) from error
        return Response(CharacterSerializer(character).data, status=status.HTTP_201_CREATED)


class CharacterDetailView(APIView):
    def delete(self, request, pk):
        if GuildMember.objects.filter(character=pk, character__account=request.user).exists():
            return Response({"detail": "Leave your guild first."}, status=status.HTTP_409_CONFLICT)
        if MarketOffer.objects.filter(character=pk, character__account=request.user).exists():
            return Response({"detail": "Take back your offers on the market first."}, status=status.HTTP_409_CONFLICT)
        deleted = request.user.characters.filter(pk=pk, deleted_at=None, lease_token=None).update(
            deleted_at=timezone.now()
        )
        if not deleted:
            return Response(
                {"detail": "That character is online or does not exist."}, status=status.HTTP_409_CONFLICT
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OutfitView(APIView):
    def put(self, request, pk):
        outfit = OutfitField(allow_null=True).run_validation(request.data.get("outfit"))
        # The game server owns a character that is online.
        if not request.user.characters.filter(pk=pk, deleted_at=None, lease_token=None).update(outfit=outfit):
            return Response({"detail": "Leave the game first, then change your outfit."}, status=status.HTTP_409_CONFLICT)
        character = request.user.characters.select_related("vocation").get(pk=pk)
        return Response(CharacterSerializer(character).data)


class HotkeyView(APIView):
    """
    The character's spells and the keys they are on. PUT replaces every hotkey; an empty list restores defaults.
    POST puts spells that were just learned onto free buttons. The client says which, because only the game knows
    the level right now, and it does no harm: the game checks the level of whoever casts a spell.
    """

    def respond(self, character, spells):
        return Response(
            {
                "spells": SpellSerializer(spells.values(), many=True).data,
                "hotkeys": hotkeys.load(character, spells),
                "learned": character.learned,
            }
        )

    def character(self, request, pk):
        return get_object_or_404(request.user.characters, pk=pk, deleted_at=None)

    def get(self, request, pk):
        character = self.character(request, pk)
        return self.respond(character, hotkeys.class_spells(character))

    def put(self, request, pk):
        character = self.character(request, pk)
        spells = hotkeys.class_spells(character)
        hotkeys.save(character, request.data, spells)
        return self.respond(character, spells)

    def post(self, request, pk):
        character = self.character(request, pk)
        spells = hotkeys.class_spells(character)
        keys = ListField(child=CharField(max_length=50), max_length=200).run_validation(request.data)
        hotkeys.learn(character, keys, spells)
        character.refresh_from_db(fields=["learned"])
        return self.respond(character, spells)


class DeathsView(APIView):
    """How often a character died, and the latest times: by whom, where and what it cost. Likewise the players it has killed."""

    def get(self, request, pk):
        character = get_object_or_404(request.user.characters, pk=pk, deleted_at=None)
        return Response(CharacterDeath.told(character, 20) | {"kills": CharacterKill.told(character, 20)})


class BossesView(APIView):
    """What a character has done against bosses so far."""

    def get(self, request, pk):
        character = get_object_or_404(request.user.characters, pk=pk, deleted_at=None)
        rows = (
            character.boss_fights.values("kill__name")
            .annotate(times=Count("id"), best=Max("share_bp"), last=Max("kill__killed_at"))
            .order_by("-times", "kill__name")
        )
        return Response([{"name": r["kill__name"], "times": r["times"], "best": r["best"] / 100, "last": r["last"]} for r in rows])
