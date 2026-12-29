from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.tokens import new_token

from . import commands
from .models import WsTicket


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


class HealthView(APIView):
    """For whatever watches the server: 200 while people can play."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        playing = commands.live_status() is not None
        return Response({"game": playing}, status=status.HTTP_200_OK if playing else status.HTTP_503_SERVICE_UNAVAILABLE)
