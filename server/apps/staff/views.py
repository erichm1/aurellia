"""The API behind the admin panel, and the one place where players can report somebody.

Characters, items and gold belong to the running game, so every change to them
is a command that the game carries out and logs.
"""

from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import BigIntegerField, Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import Account, LoginEvent
from apps.accounts.tokens import revoke_everything
from apps.characters.models import Character, CharacterDeath, CharacterKill, DailyProgress, Guild, GuildMember, Vocation
from apps.characters.serializers import CharacterNameField
from apps.items import checks
from apps.items.ledgers import first_since
from apps.items.models import GoldLedger, GoldTotal, Item, ItemLedger, ItemTotal, MarketOffer
from apps.liveops import backups, commands
from apps.liveops.models import BossKill, ChatMessage, RateEvent, RateKind, RateStage, ServerStatus, Upkeep
from apps.world.models import GameRules, ItemDef, Zone
from game import rules
from game.achievements import vip_level
from game.content import VipDef
from game.journal import SPAN

from . import serializers as inputs
from . import services
from .access import StaffView
from .models import AuditLog, Punishment, Report
from .roles import PERMISSIONS, ROLES

PAGE = 50


class PanelView(StaffView):
    def handle_exception(self, error):
        if isinstance(error, commands.CommandFailed):
            offline = isinstance(error, commands.GameOffline)
            return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE if offline else status.HTTP_409_CONFLICT)
        return super().handle_exception(error)

    def input(self, serializer_class) -> dict:
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def ask(self, kind: str, payload: dict, reason: str = ""):
        return commands.ask(kind, payload, reason=reason, **self.signature)


def number(request, name: str) -> int | None:
    """A number from the address, if it is one that an id could be."""
    value = request.query_params.get(name, "")
    return int(value) if value.isdecimal() and len(value) < 19 else None


def page_before(request, rows):
    """The newest rows, or those before `?before=ID`."""
    before = number(request, "before")
    return rows if before is None else rows.filter(pk__lt=before)


def names_of(model, ids, field: str = "name") -> dict[int, str]:
    return dict(model.objects.filter(pk__in={i for i in ids if i}).values_list("pk", field))


# ------------------------------------------------------------------ overview


class MatrixView(PanelView):
    """What each role allows, and the lists the panel's menus are made of."""

    permission = "players.view"

    def get(self, request):
        return Response(
            {
                "permissions": PERMISSIONS,
                "roles": {
                    key: {"name": role.name, "rank": role.rank, "permissions": sorted(role.permissions)} for key, role in ROLES.items()
                },
                "rank": self.staff.rank,
                "account": request.user.pk,
                "classes": dict(Vocation.objects.order_by("id").values_list("key", "name")),
                "attributes": rules.ATTRIBUTES,
                "skills": rules.SKILLS,
            }
        )


class StatusView(PanelView):
    permission = "server.view"

    def get(self, request):
        row = commands.live_status()
        if row is None:
            return Response({"running": False, "last_seen": ServerStatus.objects.values_list("updated_at", flat=True).first()})
        return Response(row.data | {"now": timezone.now().timestamp()})


class AnnounceView(PanelView):
    permission = "announce"

    def post(self, request):
        self.ask("ANNOUNCE", {"text": self.input(inputs.AnnounceSerializer)["text"]})
        return Response(status=status.HTTP_204_NO_CONTENT)


class ServerView(PanelView):
    permission = "server.manage"
    ACTIONS = {"save": "SAVE", "restart": "RESTART", "cancel-restart": "CANCEL_RESTART"}

    def post(self, request, action):
        kind = self.one_of(self.ACTIONS, action)
        data = self.input(inputs.RestartSerializer) if kind == "RESTART" else {"reason": ""}
        reason = data.pop("reason")
        return Response({"result": self.ask(kind, dict(data), reason)})


class UpkeepView(PanelView):
    """Planned restarts and backups."""

    permission = "server.manage"
    FIELDS = ("restarts", "restart_days", "restart_times", "restart_message", "backup_hours", "cpu_players", "auto_sell_percent", "monster_density", "pvp", "pvp_level")

    def get(self, request):
        plan, live = Upkeep.current(), commands.live_status()
        return Response(
            {
                "plan": {name: getattr(plan, name) for name in self.FIELDS},
                "clock": datetime.now().strftime("%H:%M"),  # what time it is for the server, which plans go by
                "next_restart": live and live.data.get("next_restart"),
                "backups": [backup.describe() for backup in backups.known()],
                "backup_problem": live.data.get("backup_problem", "") if live else "",
            }
        )

    def put(self, request):
        data = self.input(inputs.UpkeepSerializer)
        data["restart_days"], data["restart_times"] = sorted(set(data["restart_days"])), sorted(set(data["restart_times"]))
        with transaction.atomic():
            plan = Upkeep.current()
            changes = {name: [getattr(plan, name), data[name]] for name in self.FIELDS if getattr(plan, name) != data[name]}
            for name in self.FIELDS:
                setattr(plan, name, data[name])
            plan.save()
            if changes:
                services.record(**self.signature, action="server.manage", detail=changes)
        return self.get(request)


class BackupsView(PanelView):
    permission = "server.manage"

    def post(self, request):
        try:
            backup = backups.make("hand")
        except backups.BackupFailed as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        services.record(**self.signature, action="server.manage", detail={"backup": backup.path.name})
        return Response(backup.describe(), status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------- players


class AccountListView(PanelView):
    permission = "players.view"

    def get(self, request):
        accounts = Account.objects.all()
        if text := request.query_params.get("q", "").strip():
            match = Q(username__icontains=text) | Q(characters__name__icontains=text)
            if self.staff.may("players.private"):
                match |= Q(email__icontains=text)
            accounts = accounts.filter(match)
        now = timezone.now()
        match request.query_params.get("only"):
            case "online":
                accounts = accounts.filter(characters__lease_token__isnull=False)
            case "staff":
                accounts = accounts.filter(roles__isnull=False)
            case "punished":
                in_force = Q(punishments__expires_at=None) | Q(punishments__expires_at__gt=now)
                accounts = accounts.filter(in_force, punishments__isnull=False, punishments__lifted_at=None)
        found = list(
            accounts.distinct().order_by(F("last_login").desc(nulls_last=True), "-id").prefetch_related("roles", "characters__vocation")[:PAGE]
        )
        punished = {}
        for account_id, kind in Punishment.objects.active().filter(account__in=found).values_list("account_id", "kind"):
            punished.setdefault(account_id, []).append(kind)
        return Response(
            [
                {
                    "id": account.pk, "username": account.username, "last_login": account.last_login,
                    "roles": [held.role for held in account.roles.all()], "punished": sorted(punished.get(account.pk, [])),
                    "characters": [brief(character) for character in account.characters.all() if not character.deleted_at],
                }
                for account in found
            ]
        )  # fmt: skip


def brief(character: Character) -> dict:
    return {
        "id": character.pk, "name": character.name, "level": character.level, "class": character.vocation.key,
        "online": character.lease_token is not None, "deleted": character.deleted_at is not None,
    }  # fmt: skip


class AccountView(PanelView):
    permission = "players.view"

    def get(self, request, pk):
        account = get_object_or_404(Account, pk=pk)
        held = services.staff_of(account.pk)
        punishments = account.punishments.select_related("issued_by", "lifted_by").order_by("-id")[:PAGE]
        now = timezone.now()
        data = {
            "id": account.pk, "username": account.username, "created_at": account.created_at, "last_login": account.last_login,
            "verified": account.email_verified_at is not None, "roles": held.roles, "rank": held.rank,
            "characters": [brief(c) for c in account.characters.select_related("vocation").order_by("id")],
            "punishments": [
                {
                    "id": p.pk, "kind": p.kind, "reason": p.reason, "created_at": p.created_at, "expires_at": p.expires_at,
                    "by": p.issued_by and p.issued_by.username, "lifted_at": p.lifted_at,
                    "lifted_by": p.lifted_by and p.lifted_by.username,
                    "active": p.lifted_at is None and (p.expires_at is None or p.expires_at > now),
                }
                for p in punishments
            ],
        }  # fmt: skip
        if self.staff.may("players.private") and (self.staff.rank > held.rank or account == request.user):
            logins = LoginEvent.objects.filter(account=account).order_by("-id")[:20]
            data["email"] = account.email
            data["logins"] = [{"at": e.created_at, "ip": e.ip, "succeeded": e.succeeded} for e in logins]
            addresses = {e.ip for e in logins if e.ip and e.succeeded}
            shared = Account.objects.filter(loginevent__ip__in=addresses, loginevent__succeeded=True).exclude(pk=account.pk)
            data["same_address"] = [{"id": a.pk, "username": a.username} for a in shared.distinct()[:20]]
        return Response(data)


class RolesView(PanelView):
    permission = "roles.manage"

    def put(self, request, pk):
        account = get_object_or_404(Account, pk=pk)
        self.require_rank(account.pk)
        data = self.input(inputs.RolesSerializer)
        if any(ROLES[role].rank >= self.staff.rank for role in data["roles"]):
            raise PermissionDenied("You can only give roles below your own. GOD is given on the server with: manage.py role NAME GOD")
        services.set_roles(request.user, account, set(data["roles"]), data["reason"], self.signature["ip"])
        commands.tell("REFRESH_ACCOUNT", {"account": account.pk})
        return Response({"roles": services.staff_of(account.pk).roles})


class PunishView(PanelView):
    permission = "players.punish"

    def post(self, request, pk):
        account = get_object_or_404(Account, pk=pk)
        self.require_rank(account.pk)
        if account.cpu:
            raise ValidationError({"detail": "The computer plays this account. You can switch computer players off under Maintenance."})
        data = self.input(inputs.PunishSerializer)
        kind, minutes = data["kind"], data["minutes"]
        if kind == "JAIL" and not Zone.objects.filter(kind=Zone.Kind.JAIL).exists():
            raise ValidationError({"detail": "The map has no jail. Draw one in the map editor first."})
        with transaction.atomic():
            if Punishment.objects.active().filter(account=account, kind=kind).exists():
                raise ValidationError({"detail": "That is already in force. End it first to change it."})
            expires_at = timezone.now() + timedelta(minutes=minutes) if minutes else None
            Punishment.objects.create(kind=kind, account=account, reason=data["reason"], issued_by=request.user, expires_at=expires_at)
            services.record(
                request.user, "players.punish", "account", account.pk, account.username,
                detail={"kind": kind, "minutes": minutes}, reason=data["reason"], ip=self.signature["ip"],
            )  # fmt: skip
            if kind == "BAN":
                revoke_everything(account)
        commands.tell("REFRESH_ACCOUNT", {"account": account.pk})
        return Response(status=status.HTTP_201_CREATED)


class LiftView(PanelView):
    permission = "players.punish"

    def post(self, request, pk):
        punishment = get_object_or_404(Punishment.objects.active().select_related("account"), pk=pk)
        self.require_rank(punishment.account_id)
        services.lift(request.user, punishment, self.input(inputs.ReasonSerializer)["reason"], self.signature["ip"])
        commands.tell("REFRESH_ACCOUNT", {"account": punishment.account_id})
        return Response(status=status.HTTP_204_NO_CONTENT)


def _passives(learned: dict) -> dict:
    """How much of the passive tree somebody knows, and the parts that matter."""
    nodes = {node["id"]: node for node in GameRules.of("tree").get("nodes", ())}
    mine = [nodes[id] for id, _ in learned.get("nodes", ()) if id in nodes]
    return {"learned": len(mine), "notable": sorted(n["name"] for n in mine if n["kind"] in ("NOTABLE", "KEYSTONE")), "gems": [key for _, key in learned.get("gems", ())]}


class CharacterView(PanelView):
    permission = {"GET": "players.view", "PATCH": "players.edit"}

    def get(self, request, pk):
        if Character.objects.filter(pk=pk, lease_token__isnull=False).exists():
            try:
                commands.ask("FLUSH", {"character": pk})  # so that these are the numbers of this moment
            except commands.CommandFailed:
                pass  # those of the last save will do
        row = get_object_or_404(Character.objects.select_related("vocation", "account", "map"), pk=pk)
        attributes = {a.key: a.base_value for a in row.attributes.all()}
        days = _days(date.today(), 14)
        done = {p.day: (p.xp, p.levels) for p in row.days.filter(day__in=days)}
        skills = {s.skill: s.level for s in row.skills.all()}
        return Response(
            brief(row)
            | {
                "account": row.account_id, "username": row.account.username, "xp": row.xp, "points": row.attribute_points,
                "hp": row.hp, "mp": row.mp, "gold": row.gold, "bank": row.bank_gold, "crowns": row.account.crowns,
                "vip_points": row.account.vip_points, "vip": vip_level(tuple(VipDef(**x) for x in GameRules.of("vip")), row.account.vip_points),
                "achievements": {"character": row.achievements.count(), "account": row.account.achievements.count()}, "ascension": row.ascension, "map": row.map.name, "x": row.x, "y": row.y,
                "created_at": row.created_at, "last_seen_at": row.last_seen_at,
                "days": [[day, *done.get(day, (0, 0))] for day in days],
                "deaths": CharacterDeath.told(row, 50),
                "kills": CharacterKill.told(row, 50),
                "attributes": {key: attributes.get(key, 10) for key in rules.ATTRIBUTES},
                "skills": {key: skills.get(key, start) for key, start in rules.SKILL_START.items()},
                "quests": [
                    {
                        "name": q.quest.name, "state": q.state, "stage": q.stage + 1, "times": q.times_completed,
                        "again": q.available_at,
                    }
                    for q in row.quests.filter(quest__retired=False).select_related("quest").order_by("quest_id")
                ],
                "lockouts": [
                    {"name": lock.map.name, "until": lock.locked_until}
                    for lock in row.lockouts.filter(locked_until__gt=timezone.now()).select_related("map")
                ],
                "passives": _passives(row.passives),
                "pets": list(row.pets.order_by("id").values("key", "stage", "level", "active")),
                "items": [
                    {
                        "id": i.pk, "key": i.item_def.key, "name": i.item_def.name, "sprite": i.item_def.sprite,
                        "quantity": i.quantity, "place": i.place, "slot": i.slot, "test": i.is_test,
                        "tier": i.tier, "enchants": i.enchants, "tier_class": i.item_def.tier_class,
                        "enchant_slots": i.item_def.enchant_slots, "worn_on": i.item_def.slot,
                        "plus": i.plus, "rarity": i.rarity, "stage": i.stage, "affixes": i.affixes, "gems": i.gems, "level": i.level,
                        "most_plus": i.item_def.most_plus, "sockets": i.item_def.sockets, "most_stage": i.item_def.most_stage,
                    }
                    for i in row.items.select_related("item_def").order_by("-place", "slot")
                ],
            }
        )  # fmt: skip

    def patch(self, request, pk):
        character = get_object_or_404(Character, pk=pk, deleted_at=None)
        self.require_rank(character.account_id, or_self=True)
        data = self.input(inputs.EditSerializer)
        changes = data["changes"]
        wanted = changes.get("attributes", {})
        after = {a.key: a.base_value for a in character.attributes.filter(cap_override=False)} | wanted
        if wanted and sum(after.values()) > rules.ATTRIBUTE_CAP:
            self.require("players.override_cap")
        return Response({"changed": self.ask("EDIT", {"character": pk, "changes": changes}, data["reason"])})


class CharacterActionView(PanelView):
    """Everything that is done to one character: /api/staff/characters/ID/ACTION."""

    ACTIONS = {
        "kick": "players.punish", "move": "players.move", "rename": "players.edit", "give": "items.test", "take": "players.edit",
        "improve": "players.edit", "crowns": "crowns.edit", "vip": "crowns.edit",
    }  # fmt: skip

    @property
    def permission(self):
        return self.one_of(self.ACTIONS, self.kwargs["action"])

    def post(self, request, pk, action):
        character = get_object_or_404(Character, pk=pk, deleted_at=None)
        self.require_rank(character.account_id, or_self=action != "kick")
        return Response({"result": getattr(self, action)({"character": pk})})

    def kick(self, target):
        return self.ask("KICK", target, self.input(inputs.ReasonSerializer)["reason"])

    def move(self, target):
        data = self.input(inputs.MoveSerializer)
        return self.ask("MOVE", target | {"to": data["to"], "map": data["map"]}, data["reason"])

    def rename(self, target):
        reason = self.input(inputs.ReasonSerializer)["reason"]
        name = CharacterNameField(except_for=target["character"]).run_validation(self.request.data.get("name"))
        return self.ask("RENAME", target | {"name": name}, reason)

    def give(self, target):
        data = self.input(inputs.GiveSerializer)
        if not data["test"]:
            self.require("players.edit")
        return self.ask("GIVE", target | {key: data[key] for key in ("item", "quantity", "test", "tier")}, data["reason"])

    def crowns(self, target):
        data = self.input(inputs.CrownsSerializer)
        return self.ask("CROWNS", target | {"amount": data["amount"]}, data["reason"])

    def vip(self, target):
        data = self.input(inputs.CrownsSerializer)
        return self.ask("VIP", target | {"amount": data["amount"]}, data["reason"])

    def improve(self, target):
        data = self.input(inputs.ImproveSerializer)
        chosen = [[entry["key"], entry["level"]] for entry in data["enchants"]]
        payload = {"item_id": data["item_id"], "tier": data["tier"], "enchants": chosen, "craft": data.get("craft")}
        return self.ask("IMPROVE", target | payload, data["reason"])

    def take(self, target):
        data = self.input(inputs.TakeSerializer)
        return self.ask("TAKE", target | {"item_id": data["item_id"], "quantity": data["quantity"]}, data["reason"])


class MarketView(PanelView):
    """Offers on the market, the newest first."""

    permission = "logs.view"

    def get(self, request):
        rows = MarketOffer.objects.select_related("character", "item_def").order_by("-id")
        if word := request.query_params.get("item", "").strip():
            rows = rows.filter(item_def__name__icontains=word)
        if character := number(request, "character"):
            rows = rows.filter(character=character)
        return Response(
            [
                {
                    "id": o.pk, "character": o.character_id, "name": o.character.name, "buying": o.buying, "item": o.item_def.name,
                    "sprite": o.item_def.sprite, "tier": o.tier, "quantity": o.quantity, "price": o.price, "expires_at": o.expires_at,
                }
                for o in page_before(request, rows)[:PAGE]
            ]
        )  # fmt: skip


class BossesView(PanelView):
    """Every victory over a boss and what each fighter did. POST brings back a boss that is away."""

    @property
    def permission(self):
        return "server.view" if self.request.method == "GET" else "game.spawn"

    def get(self, request):
        rows = BossKill.objects.order_by("-id").prefetch_related("contributions__character")
        if boss := request.query_params.get("boss"):
            rows = rows.filter(Q(name__icontains=boss[:50]))
        if character := number(request, "character"):
            rows = rows.filter(contributions__character=character)
        return Response(
            [
                {
                    "id": kill.pk, "name": kill.name, "level": kill.level, "raid": kill.raid, "map": kill.map, "x": kill.x, "y": kill.y,
                    "appeared_at": kill.appeared_at, "killed_at": kill.killed_at, "seconds": kill.seconds,
                    "fighters": [
                        {
                            "id": row.character_id, "name": row.character.name, "damage": row.damage, "healing": row.healing,
                            "taken": row.taken, "share": row.share_bp / 100, "rank": row.rank,
                        }
                        for row in kill.contributions.all()
                    ],
                }
                for kill in page_before(request, rows)[:PAGE]
            ]
        )  # fmt: skip

    def post(self, request):
        return Response({"result": self.ask("BOSS_BACK", self.input(inputs.SpotSerializer))})


class RaidView(PanelView):
    permission = "game.spawn"

    def post(self, request, key):
        return Response({"result": self.ask("RAID", {"raid": key, **self.input(inputs.RaidSerializer)})})


class GuildsView(PanelView):
    permission = "players.view"

    def get(self, request):
        rows = Guild.objects.annotate(size=Count("members")).order_by("-size", "id")
        leaders = {m.guild_id: m.character for m in GuildMember.objects.filter(rank=2).select_related("character")}
        return Response(
            [
                {
                    "id": g.pk, "name": g.name, "tag": g.tag, "notice": g.notice, "members": g.size, "created_at": g.created_at,
                    "leader": leaders[g.pk].name if g.pk in leaders else "", "character": leaders[g.pk].pk if g.pk in leaders else None,
                }
                for g in rows[:500]
            ]
        )  # fmt: skip


class GuildView(PanelView):
    """DELETE disbands a guild, for example because of its name."""

    permission = "players.punish"

    def delete(self, request, pk):
        leader = get_object_or_404(GuildMember.objects.select_related("character"), guild=pk, rank=2)
        self.require_rank(leader.character.account_id, or_self=True)
        return Response({"result": self.ask("END_GUILD", {"guild": pk}, self.input(inputs.ReasonSerializer)["reason"])})


class MarketOfferView(PanelView):
    """DELETE ends an offer. What is left of it goes back to its owner."""

    permission = "players.edit"

    def delete(self, request, pk):
        offer = get_object_or_404(MarketOffer.objects.select_related("character"), pk=pk)
        self.require_rank(offer.character.account_id, or_self=True)
        return Response({"result": self.ask("END_OFFER", {"offer": pk, "name": offer.character.name}, self.input(inputs.ReasonSerializer)["reason"])})


# --------------------------------------------------------------------- rates


class RatesView(PanelView):
    permission = {"GET": "server.view", "PUT": "rates.edit"}

    @staticmethod
    def stages() -> dict[str, list]:
        found = {kind: [] for kind in RateKind.values}
        for s in RateStage.objects.all():
            found[s.kind].append({"level_min": s.level_min, "level_max": s.level_max, "multiplier": s.multiplier_bp / 10_000})
        return found

    def get(self, request):
        events = RateEvent.objects.filter(ends_at__gt=timezone.now()).order_by("starts_at", "id")
        return Response(
            {
                "stages": self.stages(),
                "events": [
                    {
                        "id": e.pk, "name": e.name, "kind": e.kind, "multiplier": e.multiplier_bp / 10_000,
                        "starts_at": e.starts_at, "ends_at": e.ends_at,
                    }
                    for e in events
                ],
            }
        )  # fmt: skip

    def put(self, request):
        data = self.input(inputs.StagesSerializer)
        kind, brackets = data["kind"], data["brackets"]
        with transaction.atomic():
            before = self.stages()[kind]
            try:
                RateStage.replace(kind, [(b["level_min"], b["level_max"], round(b["multiplier"] * 10_000)) for b in brackets])
            except ValueError as error:
                raise ValidationError({"detail": str(error)}) from error
            services.record(**self.signature, action="rates.edit", detail={kind: [before, self.stages()[kind]]})
        return self.get(request)


class EventsView(PanelView):
    permission = "rates.edit"

    def post(self, request):
        data = self.input(inputs.EventSerializer)
        starts_at = max(data["starts_at"] or timezone.now(), timezone.now())
        ends_at = starts_at + timedelta(hours=data["hours"])
        with transaction.atomic():
            RateEvent.objects.bulk_create(
                RateEvent(name=data["name"], kind=kind, multiplier_bp=round(data["multiplier"] * 10_000), starts_at=starts_at, ends_at=ends_at)
                for kind in sorted(data["kinds"])
            )
            detail = {
                "event": data["name"], "kinds": sorted(data["kinds"]), "multiplier": data["multiplier"],
                "starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat(),
            }  # fmt: skip
            services.record(**self.signature, action="rates.edit", detail=detail)
        return Response(status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        event = get_object_or_404(RateEvent, pk=pk, ends_at__gt=timezone.now())
        with transaction.atomic():
            services.record(**self.signature, action="rates.edit", detail={"ended event": event.name, "kind": event.kind})
            event.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------- reports


class FileReportView(APIView):
    """For players."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "report"

    def post(self, request):
        serializer = inputs.FileReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        reporter = get_object_or_404(request.user.characters, pk=data["character"], deleted_at=None)
        target = Character.objects.filter(name__iexact=data["name"].strip(), deleted_at=None).first()
        if target is None:
            raise ValidationError({"name": ["There is nobody with that name."]})
        if target.account_id == request.user.pk:
            raise ValidationError({"name": ["That is you."]})
        Report.objects.create(reporter=reporter, target=target, body=data["body"])
        return Response({"detail": "Thank you. A member of staff will look into it."}, status=status.HTTP_201_CREATED)


class ReportsView(PanelView):
    permission = "reports.handle"

    def get(self, request):
        rows = Report.objects.select_related("reporter", "target", "handled_by").order_by("-id")
        closed = request.query_params.get("closed") == "1"
        rows = rows.filter(status="CLOSED") if closed else rows.exclude(status="CLOSED")
        return Response(
            {
                "open": Report.objects.exclude(status="CLOSED").count(),
                "reports": [
                    {
                        "id": r.pk, "body": r.body, "status": r.status, "answer": r.answer, "created_at": r.created_at,
                        "reporter": {"id": r.reporter_id, "name": r.reporter.name, "account": r.reporter.account_id},
                        "target": {"id": r.target_id, "name": r.target.name, "account": r.target.account_id},
                        "handled_by": r.handled_by and r.handled_by.username,
                    }
                    for r in page_before(request, rows)[:PAGE]
                ],
            }
        )  # fmt: skip


class ReportView(PanelView):
    permission = "reports.handle"

    def get(self, request, pk):
        """What both of them said around that time."""
        report = get_object_or_404(Report, pk=pk)
        lines = ChatMessage.objects.filter(
            character__in=(report.reporter_id, report.target_id),
            created_at__gt=report.created_at - timedelta(minutes=30), created_at__lt=report.created_at + timedelta(minutes=5),
        ).select_related("character").order_by("-id")[:100]  # fmt: skip
        return Response([chat_line(line) for line in reversed(lines)])

    def patch(self, request, pk):
        report = get_object_or_404(Report.objects.select_related("target"), pk=pk)
        data = self.input(inputs.HandleReportSerializer)
        with transaction.atomic():
            services.record(
                **self.signature, action="reports.handle", target_type="character", target_id=report.target_id,
                target_name=report.target.name, detail={"report": pk, "status": [report.status, data["status"]]}, reason=data["answer"],
            )  # fmt: skip
            report.status, report.answer = data["status"], data["answer"]
            report.handled_by, report.handled_at = request.user, timezone.now()
            report.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


def chat_line(line: ChatMessage) -> dict:
    return {
        "id": line.pk, "at": line.created_at, "character": line.character_id, "name": line.character.name, "channel": line.channel,
        "to": line.to_name, "text": line.text,
    }  # fmt: skip


# ---------------------------------------------------------------------- logs


class LogsView(PanelView):
    """?character= and ?account= narrow it down, ?before= goes further back."""

    permission = "logs.view"
    KINDS = {"staff": "staff_log", "items": "item_log", "gold": "gold_log", "itemdays": "item_days", "golddays": "gold_days", "chat": "chat_log"}

    def get(self, request, kind):
        rows = getattr(self, self.one_of(self.KINDS, kind))()
        return Response({"rows": rows, "more": len(rows) == PAGE})

    def staff_log(self):
        rows = AuditLog.objects.order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(target_type="character", target_id=character)
        if account := number(self.request, "account"):
            mine = list(Character.objects.filter(account=account).values_list("pk", flat=True))
            rows = rows.filter(
                Q(actor_id=account) | Q(target_type="account", target_id=account) | Q(target_type="character", target_id__in=mine)
            )
        if action := self.request.query_params.get("action"):
            rows = rows.filter(action=action)
        fields = ["id", "actor_id", "actor_name", "action", "target_type", "target_id", "target_name", "detail", "reason", "created_at"]
        if self.staff.may("roles.manage"):  # these are addresses of staff
            fields.append("ip")
        return list(page_before(self.request, rows).values(*fields)[:PAGE])

    def item_log(self):
        rows = ItemLedger.objects.order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(Q(from_character_id=character) | Q(to_character_id=character))
        if item := number(self.request, "item"):
            near = ItemLedger.objects.filter(item_id__gte=item, item_id__lt=item + SPAN).values_list("pk", "item_id", "detail")
            rows = rows.filter(pk__in=[pk for pk, last, detail in near if item in detail.get("ids", (last,))])  # several can be in one row
        if operation := self.request.query_params.get("operation"):
            rows = rows.filter(operation=operation)
        rows = list(page_before(self.request, rows)[:PAGE])
        people = names_of(Character, [i for r in rows for i in (r.from_character_id, r.to_character_id)])
        kinds = names_of(ItemDef, [r.item_def_id for r in rows])
        return [
            {
                "id": r.pk, "at": r.created_at, "kind": r.kind, "item": r.item_id, "name": kinds.get(r.item_def_id, "?"),
                "quantity": r.quantity_delta, "operation": r.operation, "detail": r.detail,
                "from": r.from_character_id, "from_name": people.get(r.from_character_id),
                "to": r.to_character_id, "to_name": people.get(r.to_character_id),
            }
            for r in rows
        ]  # fmt: skip

    def gold_log(self):
        rows = GoldLedger.objects.order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(character_id=character)
        if operation := self.request.query_params.get("operation"):
            rows = rows.filter(operation=operation)
        rows = list(page_before(self.request, rows)[:PAGE])
        people = names_of(Character, [r.character_id for r in rows])
        return [
            {
                "id": r.pk, "at": r.created_at, "character": r.character_id, "name": people.get(r.character_id), "purse": r.purse,
                "delta": r.delta, "balance": r.balance, "reason": r.reason, "operation": r.operation,
            }
            for r in rows
        ]  # fmt: skip

    def item_days(self):
        """What is left of the older rows, see items/ledgers.py."""
        rows = ItemTotal.objects.order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(Q(from_character_id=character) | Q(to_character_id=character))
        rows = list(page_before(self.request, rows)[:PAGE])
        people = names_of(Character, [i for r in rows for i in (r.from_character_id, r.to_character_id)])
        kinds = names_of(ItemDef, [r.item_def_id for r in rows])
        return [
            {
                "id": r.pk, "day": r.day, "kind": r.kind, "name": kinds.get(r.item_def_id, "?"), "quantity": r.quantity,
                "character": (who := r.to_character_id or r.from_character_id), "character_name": people.get(who),
            }
            for r in rows
        ]  # fmt: skip

    def gold_days(self):
        rows = GoldTotal.objects.order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(character_id=character)
        rows = list(page_before(self.request, rows)[:PAGE])
        people = names_of(Character, [r.character_id for r in rows])
        return [
            {"id": r.pk, "day": r.day, "character": r.character_id, "character_name": people.get(r.character_id), "reason": r.reason, "gained": r.gained, "paid": r.paid}
            for r in rows
        ]

    def chat_log(self):
        rows = ChatMessage.objects.select_related("character").order_by("-id")
        if character := number(self.request, "character"):
            rows = rows.filter(character=character)
        if text := self.request.query_params.get("q", "").strip():
            rows = rows.filter(text__icontains=text)
        return [chat_line(line) for line in page_before(self.request, rows)[:PAGE]]


class RankingView(PanelView):
    """The best players, and what they have achieved on each day of a week.

    `sort` is "level", "week" or one of the days, `by` what counts on those days, less what deaths took of it, and `until` the last day of the week.
    """

    permission = "players.view"
    MOST = 100
    KINDS = ("xp", "levels")
    COUNTS = ("xp", "levels", "lost_xp", "lost_levels")

    def get(self, request):
        asked = request.query_params
        today, by = date.today(), asked.get("by", "xp")
        until, sort = _day(asked.get("until")) or today, asked.get("sort", "level")
        if by not in self.KINDS:
            by = "xp"
        days = _days(until, 7)
        people = Character.objects.filter(deleted_at=None)
        if asked.get("cpu") == "0":
            people = people.filter(account__cpu="")
        ranked = people.select_related("vocation", "account")
        if sort == "level":
            ranked = ranked.order_by("-level", "-xp", "id")
        else:
            wanted = [_day(sort)] if _day(sort) in days else days
            ranked = ranked.annotate(done=Coalesce(Sum(F(f"days__{by}") - F(f"days__lost_{by}"), filter=Q(days__day__in=wanted), output_field=BigIntegerField()), 0)).order_by("-done", "-level", "-xp", "id")
        rows = list(ranked[: self.MOST])
        progress = DailyProgress.objects.filter(day__in=days)
        done = {(p.character_id, p.day): [getattr(p, key) for key in self.COUNTS] for p in progress.filter(character__in=rows)}
        totals = {row["day"]: [row[key] for key in self.COUNTS] for row in progress.filter(character__in=people).values("day").annotate(**{key: Sum(key) for key in self.COUNTS})}
        nothing = [0] * len(self.COUNTS)
        return Response(
            {
                "today": today, "days": days, "players": people.count(),
                "totals": [totals.get(day, nothing) for day in days],
                "rows": [
                    brief(c) | {"xp": c.xp, "ascension": c.ascension, "cpu": bool(c.account.cpu), "days": [done.get((c.pk, day), nothing) for day in days]}
                    for c in rows
                ],
            }
        )  # fmt: skip


def _days(until: date, count: int) -> list[date]:
    """The last days, newest first."""
    return [until - timedelta(days=n) for n in range(count)]


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


class EconomyView(PanelView):
    """Where gold comes from and goes to, and whether everything adds up."""

    permission = "logs.view"

    def get(self, request):
        day = GoldLedger.objects.filter(pk__gte=first_since(GoldLedger, timezone.now() - timedelta(days=1))).exclude(reason="BANK")
        flows, earned = {}, {}  # by reason: received and paid; by character: what is left of it and how many changes
        # One pass over the whole day for both, because a day can have a million rows.
        for row in day.values("reason", "character_id").annotate(got=Sum("delta", filter=Q(delta__gt=0)), paid=Sum("delta", filter=Q(delta__lt=0)), times=Count("id")):
            got, paid = row["got"] or 0, -(row["paid"] or 0)
            for table, key, more in ((flows, row["reason"], (got, paid)), (earned, row["character_id"], (got - paid, row["times"]))):
                table[key] = [a + b for a, b in zip(table.get(key, (0, 0)), more, strict=True)]
        earners = sorted(((gained, times, pk) for pk, (gained, times) in earned.items() if gained > 0), reverse=True)[:10]
        names = names_of(Character, [pk for *_, pk in earners])
        richest = Character.objects.select_related("account").annotate(total=F("gold") + F("bank_gold")).filter(total__gt=0).order_by("-total")[:10]
        people = Q(account__cpu="")
        totals = Character.objects.aggregate(carried=Sum("gold", filter=people), bank=Sum("bank_gold", filter=people), cpu=Sum(F("gold") + F("bank_gold"), filter=~people))
        return Response(
            {
                "gold": totals["carried"] or 0, "bank": totals["bank"] or 0, "cpu_gold": totals["cpu"] or 0, "items": Item.objects.count(), "flows": flows,
                "earners": [{"character": pk, "name": names.get(pk), "gained": gained, "times": times} for gained, times, pk in earners],
                "richest": [{"character": c.pk, "name": c.name, "total": c.total, "cpu": bool(c.account.cpu)} for c in richest],
                "problems": checks.find_problems(),
            }
        )  # fmt: skip
