from datetime import timedelta

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.tokens import new_token

from . import commands
from .models import RateEvent, WsTicket

CALENDAR_PAST = timedelta(days=45)  # so that the month before still shows what there was
CALENDAR_MOST = 500


class TicketRequestSerializer(serializers.Serializer):
    character = serializers.IntegerField()


class TicketView(APIView):
    def post(self, request):
        serializer = TicketRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        character = get_object_or_404(
            request.user.characters, pk=serializer.validated_data["character"], deleted_at=None
        )
        now = timezone.now()
        WsTicket.objects.filter(expires_at__lt=now).delete()
        raw, digest = new_token()
        WsTicket.objects.create(
            token_hash=digest, account=request.user, character=character, expires_at=now + settings.WS_TICKET_LIFETIME
        )
        return Response({"ticket": raw})


class CalendarView(APIView):
    """The events of the server for its players: what was lately, what is going on, and what is planned."""

    def get(self, request):
        found: dict[tuple, dict] = {}
        for e in RateEvent.objects.filter(ends_at__gt=timezone.now() - CALENDAR_PAST).order_by("starts_at", "id")[:CALENDAR_MOST]:
            event = found.setdefault(
                (e.name, e.starts_at, e.ends_at), {"name": e.name, "starts_at": e.starts_at, "ends_at": e.ends_at, "effects": []}
            )
            event["effects"].append({"kind": e.kind, "multiplier": e.multiplier_bp / 10_000})
        return Response(list(found.values()))


class OnlineView(APIView):
    """For the login page: how many people play, or null while the game does not run. Those that the computer plays do not count."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        live = commands.live_status()
        return Response({"players": live and sum(not player["cpu"] for player in live.data.get("players", ()))})


class HealthView(APIView):
    """For whatever watches the server: 200 while people can play."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        playing = commands.live_status() is not None
        return Response({"game": playing}, status=status.HTTP_200_OK if playing else status.HTTP_503_SERVICE_UNAVAILABLE)
