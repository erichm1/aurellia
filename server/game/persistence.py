"""Database access for the game loop.

All of it runs on one worker thread, so a slow disk never stalls a tick and
writes happen in the order they were requested.
"""

import asyncio
import hashlib
import math
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, connection, connections, transaction
from django.db.models import F, Max
from django.utils import timezone

from apps.accounts.models import Account
from apps.accounts.tokens import hash_token
from apps.characters.models import AccountAchievement, Character, CharacterAchievement, CharacterAttribute, CharacterChest, CharacterDeath, CharacterKill, CharacterPet, CharacterQuest, CharacterSkill, DailyProgress, DungeonLockout, Guild as GuildRow, GuildMember, Spell, Vocation
from apps.characters.services import computer_players
from apps.items.ledgers import settle
from apps.items.models import CrownLedger, GoldLedger, Item as ItemRow, ItemLedger, LedgerMark, MarketOffer, MarketParcel
from apps.liveops.cleanup import tidy
from apps.liveops.commands import LIFETIME
from apps.liveops.models import BossContribution, BossKill, ChatMessage, RateEvent, RateStage, ServerCommand, ServerStatus, Timer, Upkeep, WsTicket
from apps.staff import services
from apps.staff.models import AccountRole, Punishment
from apps.staff.roles import Staff, combine
from apps.world.models import (
    Chest, ContentRevision, GameMap, GameRules, ItemDef as ItemKind, MapLink, MonsterDef, MonsterSpawn, Npc, Quest, Town, Zone,
)  # fmt: skip
from apps.world.sync import map_checksum

from . import pvp
from .anvil import mended
from .content import (
    AbilityDef, AchievementDef, AffixDef, AscensionDef, BestiaryDef, BossRules, ChestDef, Content, DungeonDef, EchoGroup, EchoRules, EnchantDef, EnchantLevel, EnduranceDef, EvolutionDef, EvolveDef, ForgeDef, GemDef,
    GemsDef, GradeDef, ItemDef, LadderDef, LinkDef, LootDef, MapDef, MarkDef, MonsterDef as Kind, NodeDef, NpcDef, ObjectiveDef, OrdealDef, PetDef, PhaseDef, ProductDef, QuestDef,
    RaidDef, RankDef, RaritiesDef, RarityDef, Rates, RecipeDef, RefineDef, RefiningDef, SliceDef, SpawnDef, SpellDef, StageDef, StrainDef, TaintDef, TideDef, TierDef, TreeDef, VeinDef,
    VipDef, VocationDef, WaveDef, WheelDef, Workshop,
)  # fmt: skip
from .creatures import Pet, Progress
from .gear import PLAIN, good_at
from .guild import LEADER, Guild, Member
from .journal import Batch
from .market import Offer, Parcel
from .tilemap import Plane, TileMap, off_plane, on_plane

CRAFT = ("plus", "rarity", "stage", "affixes", "gems", "level")  # of an item, in the order of gear.PLAIN
RECENT_KILLS = 20  # of bosses, as many as world.py keeps
MARKET_DAYS = 30  # how far back the average prices look
# Whoever changes one of these makes the clients load what they know about items again.
ITEM_FILES = (
    "items.json", "forge.json", "enchants.json", "store.json", "wheel.json",
    "refining.json", "rarities.json", "gems.json", "recipes.json", "evolution.json", "pets.json", "tree.json",
)  # fmt: skip


@dataclass(slots=True, frozen=True)
class Standing:
    """What staff decided about an account: the roles it has and how it is being punished."""

    username: str = ""
    staff: Staff = Staff()
    punishments: dict[str, tuple[float, str]] = field(default_factory=dict)  # kind: until when (by the wall clock), reason


@dataclass(slots=True, frozen=True)
class CharacterData:
    id: int
    account_id: int
    name: str
    vocation: str
    x: int  # on the plane, see tilemap.py
    y: int
    town: tuple[int, int]
    town_id: int
    xp: int
    peak_level: int
    points: int
    hp: int
    mp: int
    attributes: dict[str, int]
    overrides: frozenset[str]
    skills: dict[str, tuple[int, int]]
    outfit: dict | None
    gold: int
    bank: int
    crowns: int  # of the account
    vip_points: int  # likewise
    achieved: dict[str, float]
    honors: dict[str, float]  # achievements of the account
    family: list[tuple[str, int]]  # class and level of the other characters of the account
    boosts: dict[str, tuple[int, float]]
    items: list[tuple]  # id, item key, quantity, place, slot, test, tier, enchantments, craft
    ascension: int
    passives: dict[int, int | None]
    augments: dict[int, str]
    pets: dict[str, Pet]
    has_kit: bool
    autosell: dict
    packs: list
    wheel: dict
    book: dict
    trials: dict
    endurance: int
    frags: int  # players they have killed
    unjust: list[float]  # when they did so without a reason, as long as it matters
    quests: dict[str, Progress]
    chests: dict[int, float]
    lockouts: dict[int, float]
    lease: uuid.UUID | None
    standing: Standing
    cpu: bool


@dataclass(slots=True, frozen=True)
class Published:
    """One consistent version of the game's content."""

    revision: str
    tiles: Plane
    content: Content
    items_checksum: str


@dataclass(slots=True, frozen=True)
class Snapshot:
    id: int
    lease: uuid.UUID | None  # None if the character is not in the game
    x: int  # on the plane
    y: int
    level: int
    peak_level: int
    xp: int
    points: int
    hp: int
    mp: int
    attributes: dict[str, int]  # only those changed since the last save
    skills: dict[str, tuple[int, int]]  # likewise
    overrides: frozenset[str] = frozenset()
    vocation: str | None = None  # only after a change of class


@dataclass(frozen=True, slots=True)
class Plan:
    """What the game does by itself. `days` and `times` as raids have them, for `raids.next_time`."""

    days: tuple[int, ...] = ()
    times: tuple[tuple[int, int], ...] = ()  # no times: no planned restarts
    message: str = ""
    backup_hours: int = 0
    cpu_players: bool = False
    auto_sell_percent: int = 80
    monster_density: int = 200
    pvp: str = "HARDCORE"
    pvp_level: int = 20


class Together:
    """Answers everybody who asks at the same time with a few queries for all of them, instead of a few for each.

    After a restart hundreds of players come back within seconds.
    """

    MOST = 40

    def __init__(self, run, function):
        self._run, self._function = run, function  # takes a list of questions and returns the answers in the same order
        self._waiting: list[tuple[object, asyncio.Future]] = []
        self._work: asyncio.Task | None = None

    async def ask(self, question):
        answer = asyncio.get_running_loop().create_future()
        self._waiting.append((question, answer))
        if self._work is None:
            self._work = asyncio.create_task(self._answer_all())
        return await answer

    async def _answer_all(self) -> None:
        try:
            while self._waiting:
                batch, self._waiting = self._waiting[: self.MOST], self._waiting[self.MOST :]
                try:
                    answers = await self._run(self._function, [question for question, _ in batch])
                except Exception as error:
                    for _, asked in batch:
                        if not asked.done():
                            asked.set_exception(error)
                    continue
                for (_, asked), answer in zip(batch, answers, strict=True):
                    if not asked.done():
                        asked.set_result(answer)
        finally:
            self._work = None


class Persistence:
    def __init__(self):
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="db")
        self._tickets = Together(self._run, self._redeem_tickets)
        self._logins = Together(self._run, self._acquire)

    async def _run(self, function, *args):
        return await asyncio.get_running_loop().run_in_executor(self._thread, function, *args)

    async def close(self) -> None:
        await self._run(connections.close_all)
        self._thread.shutdown()

    async def startup(self) -> Published:
        return await self._run(self._startup)

    async def published_since(self, revision: str) -> Published | None:
        """The current content if it is not `revision`."""
        return await self._run(self._published_since, revision)

    async def load_rates(self) -> Rates:
        return await self._run(self._load_rates)

    async def load_plan(self) -> Plan:
        return await self._run(self._load_plan)

    async def computer_players(self) -> list[tuple[int, int]]:
        """The account and the character of each. See characters/services.py."""
        return await self._run(computer_players)

    async def mend(self, content: Content) -> int:
        """Replaces bonuses that do nothing for whoever could use an item. Only before anybody plays. Returns how many items had some."""
        return await self._run(mend, content)

    async def tidy(self) -> int:
        return await self._run(tidy)

    async def settle(self) -> int:
        return await self._run(settle)

    async def redeem_ticket(self, raw: str) -> tuple[int, int] | None:
        return await self._tickets.ask(raw)

    async def acquire(self, character_id: int) -> CharacterData | None:
        return await self._logins.ask(character_id)

    async def save(self, snapshots: list[Snapshot], release: bool = False) -> None:
        if snapshots:
            await self._run(self._save, snapshots, release)

    async def next_item_id(self) -> int:
        return await self._run(self._next_item_id)

    async def read(self, character_id: int) -> CharacterData | None:
        """A character that is not in the game. Hold its account's lock for as long as you work on it."""
        return (await self._run(self._read, [character_id], None))[0]

    async def account_of(self, character_id: int) -> int | None:
        return await self._run(lambda: Character.objects.filter(pk=character_id).values_list("account_id", flat=True).first())

    async def standing(self, account_id: int) -> Standing:
        return (await self._run(self._standings, [account_id]))[account_id]

    async def rename(self, character_id: int, name: str) -> bool:
        return await self._run(self._rename, character_id, name)

    async def claim_commands(self) -> list[ServerCommand]:
        return await self._run(self._claim_commands)

    async def finish_command(self, command: ServerCommand, status: str, result, audit: dict | None) -> None:
        await self._run(self._finish_command, command, status, result, audit)

    async def record(self, audits: list[dict]) -> None:
        await self._run(self._record, audits)

    async def write_status(self, data: dict) -> None:
        await self._run(lambda: ServerStatus.objects.update_or_create(pk=1, defaults={"updated_at": timezone.now(), "data": data}))

    async def save_chat(self, lines: list[tuple]) -> None:
        await self._run(self._save_chat, lines)

    async def load_guilds(self) -> list[Guild]:
        return await self._run(self._load_guilds)

    async def load_bosses(self) -> tuple[dict[str, list], list[dict]]:
        return await self._run(self._load_bosses)

    async def load_market(self) -> tuple[list[Offer], list[Parcel], dict]:
        return await self._run(self._load_market)

    async def commit(self, batch: Batch) -> None:
        await self._run(self._commit, batch)

    @staticmethod
    def _next_item_id() -> int:
        """Never one that was used before, or the ledger would mix up two items."""
        rows = (ItemRow.objects.aggregate(last=Max("id")), ItemLedger.objects.aggregate(last=Max("item_id")), LedgerMark.objects.aggregate(last=Max("last_item")))
        return 1 + max(row["last"] or 0 for row in rows)

    @staticmethod
    def _commit(batch: Batch) -> None:
        with transaction.atomic():
            # Deleting first means that items can swap places without two of them ever sharing a slot.
            ItemRow.objects.filter(pk__in=[*batch.removed, *(row[0] for row in batch.items)]).delete()
            ItemRow.objects.bulk_create(
                ItemRow(id=id, item_def_id=kind, character_id=owner, quantity=quantity, place=place, slot=slot, is_test=test, tier=tier, enchants=enchants,
                    **dict(zip(CRAFT, craft or PLAIN, strict=True)))
                for id, kind, owner, quantity, place, slot, test, tier, enchants, craft in batch.items
            )
            for character_id, gold, bank in batch.purses:
                Character.objects.filter(pk=character_id).update(gold=gold, bank_gold=bank)
            Character.objects.filter(pk__in=batch.kits).update(has_kit=True)
            for character_id, key in batch.classes:
                Character.objects.filter(pk=character_id).update(vocation=Vocation.objects.get(key=key))
            for character_id, times, level, xp, points in batch.ascended:
                Character.objects.filter(pk=character_id).update(ascension=times, level=level, xp=xp, attribute_points=points)
            for character_id, learned in batch.passives:
                Character.objects.filter(pk=character_id).update(passives=learned)
            for character_id, wanted in batch.autosell:
                Character.objects.filter(pk=character_id).update(autosell=wanted)
            for character_id, look in batch.outfits:
                Character.objects.filter(pk=character_id).update(outfit=look)
            for character_id, spent in batch.destinies:
                Character.objects.filter(pk=character_id).update(wheel=spent)
            for character_id, arrangement in batch.arranged:
                Character.objects.filter(pk=character_id).update(packs=arrangement)
            for character_id, book in batch.books:
                Character.objects.filter(pk=character_id).update(book=book)
            for character_id, trials, endurance in batch.trials:
                Character.objects.filter(pk=character_id).update(trials=trials, endurance=endurance)
            CharacterPet.objects.bulk_create(
                (CharacterPet(character_id=c, key=key, stage=stage, level=level, xp=xp, active=active) for c, key, stage, level, xp, active in batch.pets),
                update_conflicts=True, unique_fields=["character", "key"], update_fields=["stage", "level", "xp", "active"],
            )
            Persistence._commit_progress(batch)
            Persistence._commit_market(batch)
            Persistence._commit_guilds(batch)
            Persistence._commit_bosses(batch)
            ItemLedger.objects.bulk_create(
                ItemLedger(
                    operation=operation, kind=kind, item_id=item_id, item_def_id=def_id, quantity_delta=delta,
                    from_character_id=giver, to_character_id=taker, detail=detail,
                )
                for operation, kind, item_id, def_id, delta, giver, taker, detail in batch.item_log
            )  # fmt: skip
            GoldLedger.objects.bulk_create(
                GoldLedger(operation=operation, character_id=character_id, purse=purse, delta=delta, balance=balance, reason=reason)
                for operation, character_id, purse, delta, balance, reason in batch.gold_log
            )

    @staticmethod
    def _commit_progress(batch: Batch) -> None:
        for character_id, day, *done in batch.progress:
            more = dict(zip(("xp", "levels", "lost_xp", "lost_levels"), done, strict=True))
            today = DailyProgress.objects.filter(character=character_id, day=day)
            if not today.update(**{key: F(key) + value for key, value in more.items()}):
                DailyProgress.objects.create(character_id=character_id, day=day, **more)
        for character_id, quest_id, state in batch.quests:
            if state is None:
                CharacterQuest.objects.filter(character=character_id, quest=quest_id).delete()
        CharacterQuest.objects.bulk_create(
            (
                CharacterQuest(
                    character_id=character_id, quest_id=quest_id, state=state[0], stage=state[1], counts=state[2],
                    times_completed=state[3], available_at=_moment(state[4]) if state[4] else None,
                )
                for character_id, quest_id, state in batch.quests if state
            ),
            update_conflicts=True, unique_fields=["character", "quest"],
            update_fields=["state", "stage", "counts", "times_completed", "available_at"],
        )  # fmt: skip
        CharacterChest.objects.bulk_create(
            (CharacterChest(character_id=c, chest_id=chest, opened_at=_moment(at)) for c, chest, at in batch.chests),
            update_conflicts=True, unique_fields=["character", "chest"], update_fields=["opened_at"],
        )  # fmt: skip
        maps = set(GameMap.objects.values_list("pk", flat=True)) if batch.lockouts else set()
        DungeonLockout.objects.bulk_create(
            (DungeonLockout(character_id=c, map_id=m, locked_until=_moment(at)) for c, m, at in batch.lockouts if m in maps),
            update_conflicts=True, unique_fields=["character", "map"], update_fields=["locked_until"],
        )  # fmt: skip

    @staticmethod
    def _commit_market(batch: Batch) -> None:
        if batch.offers or batch.parcels:
            kinds = dict(ItemKind.objects.values_list("key", "id"))
            MarketOffer.objects.filter(pk__in=[row[0] for row in batch.offers]).delete()
            MarketOffer.objects.bulk_create(
                MarketOffer(
                    id=id, character_id=owner, buying=buying, item_def_id=kinds[key], tier=tier, quantity=quantity, price=price,
                    expires_at=_moment(until),
                )
                for id, owner, buying, key, tier, quantity, price, until in batch.offers if quantity
            )  # fmt: skip
            MarketParcel.objects.filter(pk__in=[row[0] for row in batch.parcels]).delete()
            MarketParcel.objects.bulk_create(
                MarketParcel(id=id, character_id=owner, item_def_id=kinds[key] if key else None, tier=tier, quantity=quantity)
                for id, owner, key, tier, quantity in batch.parcels if quantity
            )  # fmt: skip
        accounts = dict(Character.objects.filter(pk__in=[row[1] for row in batch.crown_log]).values_list("pk", "account_id"))
        for character_id, crowns in batch.crowns:
            Account.objects.filter(pk=accounts[character_id]).update(crowns=crowns)
        CrownLedger.objects.bulk_create(
            CrownLedger(
                operation=operation, account_id=accounts[character_id], character_id=character_id, delta=delta, balance=balance,
                reason=reason, detail=detail,
            )
            for operation, character_id, delta, balance, reason, detail in batch.crown_log
        )  # fmt: skip
        if batch.vips or batch.achievements:
            owners = dict(Character.objects.filter(pk__in={row[0] for row in (*batch.vips, *batch.achievements)}).values_list("pk", "account_id"))
            for character_id, points in batch.vips:
                Account.objects.filter(pk=owners[character_id]).update(vip_points=points)
            CharacterAchievement.objects.bulk_create(
                [CharacterAchievement(character_id=pk, key=key, earned_at=_moment(at)) for pk, key, account, at in batch.achievements if not account], ignore_conflicts=True
            )
            AccountAchievement.objects.bulk_create(
                [AccountAchievement(account_id=owners[pk], character_id=pk, key=key, earned_at=_moment(at)) for pk, key, account, at in batch.achievements if account], ignore_conflicts=True
            )
        CharacterDeath.objects.bulk_create(
            CharacterDeath(character_id=pk, killer=killer[:80], map=place[:80], level=level, levels_lost=levels, xp_lost=xp, died_at=_moment(at))
            for pk, killer, place, level, levels, xp, at in batch.deaths
        )
        CharacterKill.objects.bulk_create(
            CharacterKill(character_id=pk, victim=victim[:80], level=level, map=place[:80], unjust=unjust, xp=xp, killed_at=_moment(at))
            for pk, victim, level, place, unjust, xp, at in batch.slain
        )
        for character_id, boosts in batch.boosts:
            Character.objects.filter(pk=character_id).update(boosts=boosts)

    @staticmethod
    def _commit_guilds(batch: Batch) -> None:
        # All members leave first, because somebody may have gone from one guild to another since the last time.
        GuildMember.objects.filter(guild__in=[row[0] for row in batch.guilds]).delete()
        GuildMember.objects.filter(character__in=[character for row in batch.guilds for character, _ in row[4]]).delete()
        GuildRow.objects.filter(pk__in=[row[0] for row in batch.guilds if not row[4]]).delete()
        for id, name, tag, notice, members in batch.guilds:
            if members:
                GuildRow.objects.update_or_create(pk=id, defaults={"name": name, "tag": tag, "notice": notice})
                GuildMember.objects.bulk_create(GuildMember(character_id=c, guild_id=id, rank=rank) for c, rank in members)

    @staticmethod
    def _commit_bosses(batch: Batch) -> None:
        Timer.objects.bulk_create((Timer(key=key, data=value) for key, value in batch.timers), update_conflicts=True, unique_fields=["key"], update_fields=["data"])
        for kill in batch.kills:
            row = BossKill.objects.create(
                boss=kill["boss"], name=kill["name"], level=kill["level"], raid=kill["raid"], map=kill["map"], x=kill["x"], y=kill["y"],
                appeared_at=_moment(kill["appeared_at"]), killed_at=_moment(kill["killed_at"]), seconds=kill["seconds"],
            )  # fmt: skip
            there = set(Character.objects.filter(pk__in=[fighter[0] for fighter in kill["fighters"]]).values_list("pk", flat=True))
            BossContribution.objects.bulk_create(
                BossContribution(kill=row, character_id=i, damage=damage, healing=healing, taken=taken, share_bp=share, rank=rank)
                for i, damage, healing, taken, share, rank in kill["fighters"] if i in there
            )  # fmt: skip

    @staticmethod
    def _load_bosses() -> tuple[dict[str, list], list[dict]]:
        """What to go on with after a restart, and the latest kills, the last one first."""
        kills = BossKill.objects.order_by("-id").prefetch_related("contributions__character")[:RECENT_KILLS]
        return dict(Timer.objects.values_list("key", "data")), [
            {
                "name": kill.name, "map": kill.map, "killed_at": kill.killed_at.timestamp(), "seconds": kill.seconds,
                "names": [row.character.name for row in kill.contributions.all()[:3]], "count": kill.contributions.count(),
            }
            for kill in kills
        ]  # fmt: skip

    @staticmethod
    def _load_guilds() -> list[Guild]:
        """Without characters that were deleted meanwhile. If the leader is gone, somebody else takes over."""
        guilds = []
        for row in GuildRow.objects.order_by("id"):
            guild = Guild(row.pk, row.name, row.tag, row.notice)
            for m in row.members.filter(character__deleted_at=None).select_related("character").order_by("-rank", "character_id"):
                guild.members[m.character_id] = Member(m.character_id, m.character.name, m.character.level, m.rank)
            if guild.members:
                if all(member.rank != LEADER for member in guild.members.values()):
                    next(iter(guild.members.values())).rank = LEADER
                guilds.append(guild)
            else:
                row.delete()  # it would keep its name from others
        return guilds

    @staticmethod
    def _load_market() -> tuple[list[Offer], list[Parcel], dict]:
        offers = [
            Offer(o.pk, o.character_id, o.buying, o.item_def.key, o.tier, o.quantity, o.price, o.expires_at.timestamp())
            for o in MarketOffer.objects.select_related("item_def").order_by("id")
        ]
        parcels = [
            Parcel(x.pk, x.character_id, x.item_def.key if x.item_def else "", x.tier, x.quantity)
            for x in MarketParcel.objects.select_related("item_def").order_by("id")
        ]
        keys, sold = dict(ItemKind.objects.values_list("id", "key")), {}
        lately = ItemLedger.objects.filter(kind="MARKETSALE", created_at__gt=timezone.now() - timedelta(days=MARKET_DAYS))
        for item, quantity, detail in lately.order_by("id").values_list("item_def_id", "quantity_delta", "detail"):
            entry = sold.setdefault((keys[item], detail["tier"]), [0, 0, 0])
            entry[:] = entry[0] + quantity, entry[1] + quantity * detail["price"], detail["price"]
        return offers, parcels, sold

    @staticmethod
    def _startup() -> Published:
        # The caller already holds the port, so no other game process is alive
        # and any lease still here was left by a crash.
        Character.objects.exclude(lease_token=None).update(lease_token=None)
        return Persistence._published_since(None)

    @staticmethod
    def _published_since(revision: str | None) -> Published | None:
        if revision is not None and ContentRevision.current() == revision:
            return None
        with transaction.atomic():  # an editor may be publishing right now
            maps = list(GameMap.objects.order_by("slot"))
            if any(map_checksum(game_map.file_path) != game_map.checksum for game_map in maps):
                raise RuntimeError("A map file changed without being published. Run sync_content.")
            return Published(
                ContentRevision.current(),
                Plane({game_map.slot: TileMap.load(settings.CONTENT_DIR / game_map.file_path) for game_map in maps}),
                _load_content(maps),
                hashlib.sha256(
                    b"".join((settings.CONTENT_DIR / name).read_bytes() for name in ITEM_FILES)
                ).hexdigest(),
            )  # fmt: skip

    @staticmethod
    def _load_rates() -> Rates:
        return Rates(
            tuple((s.kind, s.level_min, s.level_max, s.multiplier_bp / 10_000) for s in RateStage.objects.all()),
            tuple(
                (e.kind, e.starts_at.timestamp(), e.ends_at.timestamp(), e.multiplier_bp / 10_000, e.name)
                for e in RateEvent.objects.filter(ends_at__gt=timezone.now())
            ),
        )

    @staticmethod
    def _load_plan() -> Plan:
        row = Upkeep.current()
        times = tuple((int(time[:2]), int(time[3:])) for time in row.restart_times) if row.restarts else ()
        return Plan(tuple(row.restart_days), times, row.restart_message, row.backup_hours, row.cpu_players and settings.CPU_PLAYERS, row.auto_sell_percent, row.monster_density, row.pvp, row.pvp_level)

    @staticmethod
    def _redeem_tickets(raws: list[str]) -> list[tuple[int, int] | None]:
        now = timezone.now()
        hashes = [hash_token(raw) for raw in raws]
        with transaction.atomic():
            good = WsTicket.objects.filter(token_hash__in=hashes, account__is_active=True, used_at=None, expires_at__gt=now)
            found = {bytes(token): (account, character) for token, account, character in good.values_list("token_hash", "account_id", "character_id")}
            WsTicket.objects.filter(token_hash__in=list(found)).update(used_at=now)
        banned = set(Punishment.objects.active().filter(account__in=[account for account, _ in found.values()], kind="BAN").values_list("account_id", flat=True))
        fresh = (found.pop(token, None) for token in hashes)  # popped, so that it works once even within one batch
        return [None if who is None or who[0] in banned else who for who in fresh]

    @staticmethod
    def _acquire(character_ids: list[int]) -> list[CharacterData | None]:
        lease = uuid.uuid4()  # one for all of them is enough: it is only ever compared together with the character
        free = Character.objects.filter(pk__in=character_ids, deleted_at=None, lease_token=None)
        try:
            with transaction.atomic():
                taken = set(free.values_list("pk", flat=True))
                Character.objects.filter(pk__in=taken).update(lease_token=lease, last_seen_at=timezone.now())
        except IntegrityError:  # somebody's other character is still in the game
            if len(character_ids) == 1:
                return [None]
            return [Persistence._acquire([one])[0] for one in character_ids]
        found = dict(zip(taken, Persistence._read(list(taken), lease), strict=True))
        return [found.pop(one, None) for one in character_ids]

    @staticmethod
    def _standings(account_ids: list[int]) -> dict[int, Standing]:
        names = dict(Account.objects.filter(pk__in=account_ids).values_list("pk", "username"))
        roles, punishments = defaultdict(list), defaultdict(dict)
        for account, role in AccountRole.objects.filter(account__in=account_ids).values_list("account_id", "role"):
            roles[account].append(role)
        for account, kind, until, reason in Punishment.objects.active().filter(account__in=account_ids).values_list("account_id", "kind", "expires_at", "reason"):
            punishments[account][kind] = (until.timestamp() if until else math.inf, reason)
        return {account: Standing(name, combine(roles[account]), punishments[account]) for account, name in names.items()}

    @staticmethod
    def _rename(character_id: int, name: str) -> bool:
        try:
            return Character.objects.filter(pk=character_id).update(name=name) == 1
        except IntegrityError:
            return False

    @staticmethod
    def _claim_commands() -> list[ServerCommand]:
        """Takes on everything that is waiting. What has waited for too long is not carried out any more."""
        waiting = ServerCommand.objects.filter(status=ServerCommand.Status.PENDING)
        if not waiting.exists():
            return []
        with transaction.atomic():
            waiting.filter(created_at__lt=timezone.now() - LIFETIME).update(status=ServerCommand.Status.EXPIRED)
            taken = list(waiting.select_related("actor").order_by("id"))
            waiting.filter(pk__in=[command.pk for command in taken]).update(status=ServerCommand.Status.RUNNING)
        return taken

    @staticmethod
    def _finish_command(command: ServerCommand, status: str, result, audit: dict | None) -> None:
        with transaction.atomic():
            ServerCommand.objects.filter(pk=command.pk).update(status=status, result=result)
            if audit:
                services.record(command.actor, reason=command.reason, ip=command.ip, **audit)

    @staticmethod
    def _record(audits: list[dict]) -> None:
        with transaction.atomic():
            for audit in map(dict, audits):  # a copy, because these are tried again if storing them fails
                services.record(Account(pk=audit.pop("actor_id"), username=audit.pop("actor_name")), **audit)

    @staticmethod
    def _save_chat(lines: list[tuple]) -> None:
        ChatMessage.objects.filter(created_at__lt=timezone.now() - timedelta(days=settings.CHAT_LOG_DAYS)).delete()
        ChatMessage.objects.bulk_create(
            ChatMessage(character_id=character_id, channel=channel, text=text, created_at=datetime.fromtimestamp(at, UTC), to_name=to)
            for character_id, channel, text, at, to in lines
        )

    @staticmethod
    def _read(character_ids: list[int], lease: uuid.UUID | None) -> list[CharacterData | None]:
        """In the same order. None for those that do not exist or were deleted."""
        rows = Character.objects.select_related("vocation", "town__map", "map", "account").filter(pk__in=character_ids, deleted_at=None)
        rows = {row.pk: row for row in rows}

        def owned(model, *columns) -> defaultdict[int, list]:
            found = defaultdict(list)
            for character, *values in model.objects.filter(character__in=list(rows)).order_by("id").values_list("character_id", *columns):
                found[character].append(values)
            return found

        items = owned(ItemRow, "id", "item_def__key", "quantity", "place", "slot", "is_test", "tier", "enchants", *CRAFT)
        attributes = owned(CharacterAttribute, "key", "base_value", "cap_override")
        skills = owned(CharacterSkill, "skill", "level", "progress")
        pets = owned(CharacterPet, "key", "stage", "level", "xp", "active")
        done = owned(CharacterQuest, "quest__key", "quest_id", "state", "stage", "counts", "times_completed", "available_at")
        chests = owned(CharacterChest, "chest_id", "opened_at")
        lockouts = owned(DungeonLockout, "map_id", "locked_until")
        slain = owned(CharacterKill, "unjust", "killed_at")
        since = time.time() - pvp.REMEMBERED * pvp.DAY
        achieved = owned(CharacterAchievement, "key", "earned_at")
        accounts = {row.account_id for row in rows.values()}
        honors, family = defaultdict(dict), defaultdict(list)
        for account, key, at in AccountAchievement.objects.filter(account__in=accounts).values_list("account_id", "key", "earned_at"):
            honors[account][key] = at.timestamp()
        for account, pk, key, level in Character.objects.filter(account__in=accounts, deleted_at=None).values_list("account_id", "pk", "vocation__key", "level"):
            family[account].append((pk, key, level))
        standings = Persistence._standings([row.account_id for row in rows.values()])
        return [
            row and CharacterData(
                id=row.id, account_id=row.account_id, name=row.name, vocation=row.vocation.key,
                **dict(zip(("x", "y"), on_plane(row.map.slot, row.x, row.y), strict=True)),
                town=on_plane(row.town.map.slot, row.town.x, row.town.y), town_id=row.town_id, outfit=row.outfit, xp=row.xp, peak_level=row.peak_level,
                points=row.attribute_points, hp=row.hp, mp=row.mp, gold=row.gold, bank=row.bank_gold, crowns=row.account.crowns, vip_points=row.account.vip_points,
                achieved={key: at.timestamp() for key, at in achieved[row.id]}, honors=dict(honors[row.account_id]),
                family=[(key, level) for pk, key, level in family[row.account_id] if pk != row.id],
                boosts={kind: tuple(boost) for kind, boost in row.boosts.items()}, has_kit=row.has_kit, autosell=row.autosell, packs=row.packs, wheel=row.wheel, book=row.book, trials=row.trials, endurance=row.endurance,
                frags=len(slain[row.id]), unjust=[at.timestamp() for unjust, at in slain[row.id] if unjust and at.timestamp() > since],
                items=[(*values[:8], list(values[8:])) for values in items[row.id]],
                ascension=row.ascension,
                passives=dict(map(tuple, row.passives.get("nodes", ()))), augments=dict(map(tuple, row.passives.get("gems", ()))),
                pets={key: Pet(key, *values) for key, *values in pets[row.id]},
                attributes={key: value for key, value, _ in attributes[row.id]},
                overrides=frozenset(key for key, _, override in attributes[row.id] if override),
                skills={key: (level, progress) for key, level, progress in skills[row.id]},
                quests={
                    key: Progress(quest, state, stage, list(counts), times, again.timestamp() if again else 0.0)
                    for key, quest, state, stage, counts, times, again in done[row.id]
                },
                chests={chest: at.timestamp() for chest, at in chests[row.id]},
                lockouts={game_map: until.timestamp() for game_map, until in lockouts[row.id]},
                lease=lease, standing=standings[row.account_id], cpu=bool(row.account.cpu),
            )
            for row in map(rows.get, character_ids)
        ]  # fmt: skip

    @staticmethod
    def _save(snapshots: list[Snapshot], release: bool) -> None:
        with transaction.atomic():
            leases = dict(Character.objects.filter(pk__in=[s.id for s in snapshots]).values_list("pk", "lease_token"))
            snapshots = [s for s in snapshots if s.id in leases and leases[s.id] == s.lease]
            classes = dict(Vocation.objects.values_list("key", "id")) if any(s.vocation for s in snapshots) else {}
            maps = dict(GameMap.objects.values_list("slot", "id"))
            now = connection.ops.adapt_datetimefield_value(timezone.now())
            attributes, skills, rows = [], [], []
            for s in snapshots:
                slot, x, y, _ = off_plane(s.x, s.y)
                # If the map was deleted a moment ago, publishing has moved them to their town.
                place = (maps[slot], x, y) if slot in maps else (None, None, None)
                rows.append((s.level, s.peak_level, s.xp, s.points, s.hp, s.mp, now, classes[s.vocation] if s.vocation else None, *place, s.id))
                attributes += [
                    CharacterAttribute(character_id=s.id, key=k, base_value=v, cap_override=k in s.overrides)
                    for k, v in s.attributes.items()
                ]
                skills += [CharacterSkill(character_id=s.id, skill=k, level=v[0], progress=v[1]) for k, v in s.skills.items()]
            # Written by hand, because everybody online is saved every half a minute and building the same query for each takes far longer than running it.
            with connection.cursor() as cursor:
                cursor.executemany(
                    "UPDATE characters SET level = %s, peak_level = %s, xp = %s, attribute_points = %s, hp = %s, mp = %s, last_seen_at = %s,"
                    " vocation_id = COALESCE(%s, vocation_id), map_id = COALESCE(%s, map_id), x = COALESCE(%s, x), y = COALESCE(%s, y)"
                    f"{', lease_token = NULL' if release else ''} WHERE id = %s",
                    rows,
                )
            CharacterAttribute.objects.bulk_create(
                attributes, update_conflicts=True, unique_fields=["character", "key"], update_fields=["base_value", "cap_override"]
            )
            CharacterSkill.objects.bulk_create(
                skills, update_conflicts=True, unique_fields=["character", "skill"], update_fields=["level", "progress"]
            )


def _moment(at: float) -> datetime:
    return datetime.fromtimestamp(at, UTC)


@transaction.atomic
def mend(content: Content) -> int:
    kinds, rules, changed, log = {kind.id: kind for kind in content.items.values()}, content.workshop.rarity, [], []
    for row in ItemRow.objects.exclude(affixes=[]).order_by("id"):
        kind = kinds.get(row.item_def_id)
        fresh = kind and mended(rules, kind, row.rarity, max(row.level, kind.level), row.affixes)
        if kind and fresh != row.affixes:
            detail = {"before": row.affixes, "after": fresh, "why": "of no use to its class"}
            log.append(ItemLedger(operation=uuid.uuid4().hex, kind="REFORGE", item_id=row.pk, item_def_id=kind.id, quantity_delta=0, from_character_id=row.character_id, to_character_id=row.character_id, detail=detail))
            row.affixes = fresh
            changed.append(row)
    ItemRow.objects.bulk_update(changed, ["affixes"], batch_size=500)
    ItemLedger.objects.bulk_create(log, batch_size=500)
    return len(changed)


def _load_item(row: ItemKind, classes: dict[str, VocationDef]) -> ItemDef:
    made_for = tuple({good_at(it) for it in classes.values() if it.tier == 1 and (not row.vocations or it.key in row.vocations)}) if row.slot else ()
    use = None
    if row.use:
        potion = row.kind == "POTION"
        use = SpellDef(
            id=f"item:{row.key}", key=row.key, name=row.name, vocations=frozenset(), level=row.level_required, magic=row.use.get("magic_required", 0),
            mana=0, cooldown=row.use.get("cooldown_ms", 1000) / 1000, group="POTION" if potion else "ATTACK",
            range=row.use.get("range_tiles", 0), effect=row.use["effect"], target="SELF" if potion else row.use["target"],
            size=row.use.get("size", 0), scaling="FLAT" if potion else "MAGIC", power=row.use["power"],
            element=row.use.get("element", "HOLY" if potion else "PHYSICAL"), duration=0,
        )  # fmt: skip
    return ItemDef(
        id=row.pk, key=row.key, name=row.name, kind=row.kind, slot=row.slot, two_handed=row.two_handed, level=row.level_required,
        vocations=frozenset(row.vocations), stack=row.max_stack, value=row.value, armor=row.armor, attack=row.attack,
        attack_range=row.attack_range, weapon_skill=row.weapon_skill, element=row.element, ammo=row.ammo, bonuses=row.bonuses,
        resist=row.resist, room=row.room, use=use, tier_class=row.tier_class, enchant_slots=row.enchant_slots,
        most_plus=row.most_plus, sockets=row.sockets, most_stage=row.most_stage, made_for=made_for, sprite=row.sprite, exercise=row.exercise,
        gem=GemDef(row.gem["family"], row.gem["grade"], *(_effect(row.gem[where]) for where in ("weapon", "armor"))) if row.gem else None,
    )  # fmt: skip


def _effect(entry: dict) -> tuple:
    return entry["effect"], entry["target"], entry["value"]


def _load_workshop(items: dict[str, ItemDef]) -> Workshop:
    rules = dict(GameRules.objects.values_list("key", "data"))
    if "forge" not in rules:
        return Workshop()
    forge = dict(rules["forge"])
    return Workshop(
        ForgeDef(
            dust=items[forge.pop("dust")], core=items[forge.pop("core")], most=tuple(forge.pop("most")), cost=tuple(forge.pop("cost")),
            tiers=tuple(TierDef(t["gold"], t["dust"], t["power"], t["effect_bp"] / 100) for t in forge.pop("tiers")), **forge,
        ),
        {
            e["key"]: EnchantDef(
                key=e["key"], name=e["name"], slots=frozenset(e["slots"]), effect=e["effect"], target=e["target"], hours=e["hours"],
                levels=tuple(
                    EnchantLevel(step["value"], step["gold"], tuple((items[i["item"]], i["quantity"]) for i in step["items"]))
                    for step in e["levels"]
                ),
            )
            for e in rules["enchants"]
        },
        **_load_endgame(rules, items),
    )  # fmt: skip


def _load_endgame(rules: dict, items: dict[str, ItemDef]) -> dict:
    """Refining, rarities, gems, recipes, evolution and pets."""
    if "refining" not in rules:
        return {}

    def goods(entries):
        return tuple((items[i["item"]], i["quantity"]) for i in entries)

    def steps(entries):
        return tuple(EvolveDef(e["gold"], goods(e["items"]), e["power"], e.get("plus", 0)) for e in entries)

    refining, rarity, gems, evolution = rules["refining"], rules["rarities"], rules["gems"], rules["evolution"]
    return {
        "refining": RefiningDef(
            items[refining["ward"]],
            tuple(
                RefineDef(
                    x["gold"], goods(x["items"]), x["success_bp"] / 100, x["fail_bp"] / 100, x["downgrade_bp"] / 100, x["break_bp"] / 100, x["power"]
                )
                for x in refining["levels"]
            ),
        ),
        "rarity": RaritiesDef(
            ranks=tuple(
                RarityDef(r["affixes"], r["weight"], r["power"], r["essence"], r["gold"], goods(r["items"]), r["rise"], r["levels"], r["from_level"]) for r in rarity["ranks"]
            ),
            affixes={
                a["key"]: AffixDef(
                    a["key"], a["name"], a["effect"], a["target"], frozenset(a["slots"]), a["rank"], a["low"], a["high"], a["growth"], a["weight"]
                )
                for a in rarity["affixes"]
            },
            boss_rolls=rarity["boss_rolls"], scrap=items[rarity["scrap"]], scrap_levels=rarity["scrap_levels"], essence=items[rarity["essence"]],
            boss_levels=rarity["boss_levels"], level_power=rarity["level_power"], ahead=rarity["ahead"],
        ),
        "gems": GemsDef(
            gems["combine"], tuple(GradeDef(g["gold"], g["chance"], g["shatter"], g["safe_gold"]) for g in gems["grades"]),
            {key: kind for key, kind in items.items() if kind.gem},
        ),
        "recipes": {
            r["key"]: RecipeDef(r["key"], items[r["item"]], r["quantity"], r["level"], r["gold"], goods(r["items"]), r["chance"])
            for r in rules["recipes"]
        },
        "evolution": EvolutionDef(
            steps(evolution["stages"]), steps(evolution["pets"]),
            tuple(
                AscensionDef(a["level"], a["back_to"], a["gold"], goods(a["items"]), a["points"], tuple((x["effect"], x["percent"]) for x in a["powers"]))
                for a in evolution["ascensions"]
            ),
        ),
        "pets": {
            x["key"]: PetDef(x["key"], x["name"], x["look"], items[x["item"]], x["mount"], x["most_level"], tuple(_effect(b) for b in x["bonuses"]))
            for x in rules["pets"]
        },
    }  # fmt: skip


def _load_store(items: dict[str, ItemDef]) -> dict[str, ProductDef]:
    row = GameRules.objects.filter(pk="store").first()
    return {
        x["key"]: ProductDef(
            x["key"], x["name"], x["price"], tuple((items[i["item"]], i["quantity"]) for i in x["items"]),
            (x["boost"]["rate"], x["boost"]["percent"], x["boost"]["minutes"] * 60) if x["boost"] else None,
        )
        for x in (row.data if row else ())
    }  # fmt: skip


def _load_achievements() -> dict:
    achievements, vip = (GameRules.objects.filter(pk=key).first() for key in ("achievements", "vip"))
    return {
        "achievements": {x["key"]: AchievementDef(**x) for x in (achievements.data if achievements else ())},
        "vip": tuple(VipDef(**x) for x in (vip.data if vip else ())),
    }


def _load_wheel() -> WheelDef:
    row = GameRules.objects.filter(pk="wheel").first()
    if row is None:
        return WheelDef()
    return WheelDef(
        row.data["full"],
        {attribute: (bonus["effect"], bonus["percent"]) for attribute, bonus in row.data["bonuses"].items()},
        {key: tuple(SliceDef(s["attribute"], s["spell"]["key"]) for s in slices) for key, slices in row.data["classes"].items()},
        row.data["per_level"],
    )


def _load_quest(row: Quest, items: dict[str, ItemDef]) -> QuestDef:
    data = row.data
    return QuestDef(
        id=row.pk, key=row.key, name=row.name, level=data["level"], requires=data["requires"], repeat=data["repeat"],
        giver=data["giver"], receiver=data["receiver"], offer=data["offer"], done=data["done"],
        stages=tuple(
            StageDef(stage["journal"], tuple(ObjectiveDef(**objective) for objective in stage["objectives"]))
            for stage in data["stages"]
        ),
        xp=data["xp"], gold=data["gold"], items=tuple((items[r["item"]], r["quantity"]) for r in data["items"]),
    )  # fmt: skip


def _load_tree() -> TreeDef:
    row = GameRules.objects.filter(pk="tree").first()
    if row is None:
        return TreeDef()
    data = row.data
    links = {node["id"]: set() for node in data["nodes"]}
    for a, b in data["links"]:
        links[a].add(b)
        links[b].add(a)
    return TreeDef(
        nodes={n["id"]: NodeDef(n["kind"], n["name"], tuple(_effect(e) for e in n["effects"])) for n in data["nodes"]},
        links={id: frozenset(near) for id, near in links.items()},
        starts={n["class"]: n["id"] for n in data["nodes"] if n["kind"] == "START"},
        per_level=data["per_level"], most=data["most"], per_ascension=data["per_ascension"], attribute=data["attribute"],
        socket=data["socket"] / 100, refund=data["refund"], free_until=data["free_until"],
    )  # fmt: skip


def _load_strains() -> tuple[StrainDef, ...]:
    row = GameRules.objects.filter(pk="strains").first()
    return tuple(
        StrainDef(
            s["key"], s["name"], s["chance_bp"] / 10_000, s["from_level"], s["damage"] / 100, s["health"] / 100, s["xp"] / 100,
            s["gold"] / 100, s["loot"] / 100, s["rolls"], s["scale"], s["aura"], s["minutes"] * 60.0, s["announce"], s["item_levels"],
        )
        for s in (row.data["strains"] if row else ())
    )  # fmt: skip


def _load_bestiary() -> BestiaryDef:
    row = GameRules.objects.filter(pk="bestiary").first()
    if row is None:
        return BestiaryDef()
    data = row.data
    creatures, bosses = (
        tuple(LadderDef(r["name"], r["from_level"], tuple(r["kills"]), tuple(r["points"])) for r in data[kind]) for kind in ("creatures", "bosses")
    )
    return BestiaryDef(
        creatures, bosses, {m["key"]: MarkDef(**m) for m in data["marks"]}, data["move_gold"], data["loot"], data["loot_per"], data["loot_most"], data["second"]
    )


def _load_echoes() -> EchoRules:
    row = GameRules.objects.filter(pk="echoes").first()
    if row is None:
        return EchoRules()
    data, w = row.data, row.data["warden"]
    return EchoRules(
        chance=data["chance_bp"] / 10_000, from_level=data["from_level"], seconds=float(data["seconds"]), minutes=float(data["minutes"]),
        radius=data["radius"], counts=data["counts"], reward=float(data["reward"]),
        groups=tuple(EchoGroup(g["name"], g["weight"], g["strain"], tuple((float(v["after"]), v["amount"]) for v in g["waves"])) for g in data["groups"]),
        warden=StrainDef(
            "warden", w["name"], 0.0, 1, w["damage"] / 100, w["health"] / 100, w["xp"] / 100, w["gold"] / 100, w["loot"] / 100, w["rolls"], w["scale"],
            w["aura"], 0.0, False, w["item_levels"],
        ),
        chance_warden=w["chance"] / 100, chance_known=w["chance_known"] / 100, stronger=1 + w["stronger"] / 100, reach=w["reach"], points=w["points"],
    )  # fmt: skip


def _load_raids(monsters: dict[str, Kind], slots: dict[str, int]) -> dict:
    row = GameRules.objects.filter(pk="raids").first()
    if row is None:
        return {}
    data = row.data
    return {
        "bosses": BossRules(
            data["healing"] / 100, data["taken"] / 100,
            tuple(RankDef(r["name"], r["share"] / 100, r["loot"] / 100, r["gold"] / 100, r["rolls"]) for r in data["ranks"]),
        ),
        "raids": {
            r["key"]: RaidDef(
                key=r["key"], name=r["name"], warning=r["warning"], text=r["text"], days=tuple(r["days"]),
                times=tuple((int(at[:2]), int(at[3:])) for at in r["times"]), warn=tuple(r["warn"]), minutes=r["minutes"],
                waves=tuple(
                    WaveDef(w["after"], monsters[w["monster"]], on_plane(slots[w["map"]], w["x"], w["y"]), w["radius"], w["amount"])
                    for w in r["waves"]
                ),
            )
            for r in data["raids"]
        },
    }  # fmt: skip


def _load_ordeals(slots: dict[str, int]) -> dict[str, OrdealDef]:
    row = GameRules.objects.filter(pk="ordeals").first()
    return {
        o["key"]: OrdealDef(
            **{key: o[key] for key in ("key", "name", "text", "opened", "level", "days", "keeps", "loot", "final", "stalker")},
            maps=frozenset(slots[key] for key in o["maps"]), throne=slots[o["throne"]], bosses=tuple(o["bosses"]),
            taints=tuple(TaintDef(**taint) for taint in o["taints"]),
        )
        for o in (row.data if row else ())
    }  # fmt: skip


def _load_endurance(slots: dict[str, int]) -> EnduranceDef | None:
    row = GameRules.objects.filter(pk="endurance").first()
    if row is None or row.data["map"] not in slots:
        return None
    slot = slots[row.data["map"]]
    rooms = tuple((*on_plane(slot, x, y), radius) for x, y, radius in row.data["rooms"])
    return EnduranceDef(**row.data | {"map": slot, "rooms": rooms})


def _load_tides(slots: dict[str, int]) -> tuple[TideDef, ...]:
    row = GameRules.objects.filter(pk="tides").first()
    known = [tide for tide in (row.data if row else ()) if tide["low"] in slots and tide["high"] in slots]
    return tuple(TideDef(**tide | {"low": slots[tide["low"]], "high": slots[tide["high"]]}) for tide in known)


def _load_classes() -> dict[str, VocationDef]:
    rows = {row.pk: row for row in Vocation.objects.all()}

    def line(row):
        return [row.key, *(line(rows[row.promotes_from_id]) if row.promotes_from_id else [])]

    return {
        v.key: VocationDef(
            key=v.key, hp_per_level=v.hp_per_level, mp_per_level=v.mp_per_level, hp_regen=v.hp_regen_per_10s,
            mp_regen=v.mp_regen_per_10s, death_loss_bp=v.death_loss_bp, skill_factors=v.skill_factors, look=v.look,
            starting_items=tuple((start["item"], start["quantity"]) for start in v.starting_items), name=v.name, tier=v.tier,
            line=frozenset(line(v)), promotes_from=rows[v.promotes_from_id].key if v.promotes_from_id else "",
            level=v.required_level, gold=v.promotion_gold, quest=v.promotion_quest,
            scaling={key: percent / 100 for key, percent in v.scaling.items()},
        )
        for v in rows.values()
    }  # fmt: skip


def _load_content(maps: list[GameMap]) -> Content:
    slot = {game_map.pk: game_map.slot for game_map in maps}

    def area(zone):
        return *on_plane(slot[zone.map_id], zone.x1, zone.y1), *on_plane(slot[zone.map_id], zone.x2, zone.y2)

    classes = _load_classes()
    items = {row.pk: _load_item(row, classes) for row in ItemKind.objects.all()}
    by_key = {kind.key: kind for kind in items.values()}
    kinds = {
        m.pk: Kind(
            key=m.key, name=m.name, look=m.look, level=m.level, hp=m.hp_max, xp=m.xp_reward, step_ms=m.step_ms,
            armor=m.armor, resist=m.resist, aggro_range=m.aggro_range, leash_range=m.leash_range,
            preferred_range=m.preferred_range, flee_below=m.flee_hp_bp / 10_000, retarget=m.retarget_ms / 1000,
            retarget_rule=m.retarget_rule, boss=m.is_boss, gold=(m.gold_min, m.gold_max),
            loot=tuple(LootDef(items[i.item_def_id], i.chance_ppm / 1e6, (i.quantity_min, i.quantity_max), i.rank) for i in m.loot.all()),
            enrage=float(m.enrage_seconds), dummy=m.is_dummy, exercise=m.is_exercise,
            phases=tuple(
                PhaseDef(
                    below=f["below"] / 100, power=f["power"] / 100, speed=f["speed"] / 100, say=f["say"],
                    summon=f["summon"] or None, amount=f["amount"], guard=f.get("guard", False),
                )
                for f in m.phases
            ),
            abilities=tuple(
                AbilityDef(
                    id=a.pk, kind=a.kind, element=a.element, power=(a.power_min, a.power_max), range=a.range_tiles,
                    radius=a.radius, telegraph=a.telegraph_ms / 1000, cooldown=a.cooldown_ms / 1000,
                    chance=a.chance_bp / 10_000, shape=a.shape, from_phase=a.from_phase, linger=a.linger_ms / 1000, key=a.key,
                )
                for a in m.abilities.all()
            ),
        )
        for m in MonsterDef.objects.prefetch_related("abilities", "loot")
    }  # fmt: skip
    monsters = {kind.key: kind for kind in kinds.values()}
    return Content(
        **_load_raids(monsters, {game_map.key: game_map.slot for game_map in maps}),
        ordeals=_load_ordeals({game_map.key: game_map.slot for game_map in maps}),
        endurance=_load_endurance({game_map.key: game_map.slot for game_map in maps}),
        tides=_load_tides({game_map.key: game_map.slot for game_map in maps}),
        vocations=classes,
        spells={
            s.pk: SpellDef(
                id=s.pk, key=s.key, name=s.name, vocations=frozenset(v.key for v in s.vocations.all()),
                level=s.level_required, magic=s.magic_required, mana=s.mana_cost, cooldown=s.cooldown_ms / 1000,
                group=s.group, range=s.range_tiles, effect=s.effect, target=s.target, size=s.size, scaling=s.scaling,
                power=s.power, element=s.element, duration=s.duration_ms / 1000, mastery=s.mastery,
                words=s.words, raises=s.raises,
            )
            for s in Spell.objects.prefetch_related("vocations")
        },
        items=by_key,
        strains=_load_strains(),
        bestiary=_load_bestiary(),
        echoes=_load_echoes(),
        workshop=_load_workshop(by_key),
        store=_load_store(by_key),
        wheel=_load_wheel(),
        **_load_achievements(),
        tree=_load_tree(),
        npcs=[
            NpcDef(
                key=n.key, name=n.name, look=n.look, x=on_plane(slot[n.map_id], n.x, 0)[0], y=n.y, direction=n.direction,
                greeting=n.greeting, bank=n.bank, topics=tuple(n.topics), trainer=n.trainer, smith=n.smith, enchanter=n.enchanter,
                buys=n.buys, sells=tuple((items[sale.item_def_id], sale.price) for sale in n.sells.all()),
            )
            for n in Npc.objects.order_by("id").prefetch_related("sells")
        ],
        monsters=monsters,
        towns={town.pk: on_plane(slot[town.map_id], town.x, town.y) for town in Town.objects.all()},
        spawns=[
            SpawnDef(kinds[s.monster_id], *on_plane(slot[s.map_id], s.x, s.y), s.radius, s.amount, s.respawn_seconds)
            for s in MonsterSpawn.objects.all()
        ],
        safe_zones=[area(zone) for zone in Zone.objects.filter(kind=Zone.Kind.SAFE)],
        jails=[area(zone) for zone in Zone.objects.filter(kind=Zone.Kind.JAIL)],
        places=[(zone.key, area(zone)) for zone in Zone.objects.filter(kind=Zone.Kind.QUEST)],
        maps={
            m.slot: MapDef(
                id=m.pk, slot=m.slot, key=m.key, name=m.name, kind=m.kind, file=m.file_path, checksum=m.checksum,
                dungeon=DungeonDef(**m.dungeon) if m.dungeon else None,
            )
            for m in maps
        },
        links=[
            LinkDef(
                kind=link.kind, at=on_plane(slot[link.map_id], link.x, link.y), to=on_plane(slot[link.to_map_id], link.to_x, link.to_y),
                item=items.get(link.item_def_id), consumes=link.consumes, level=link.level_required, quest=link.quest,
            )
            for link in MapLink.objects.order_by("id")
        ],
        chests=[
            ChestDef(
                id=c.pk, key=c.key, at=on_plane(slot[c.map_id], c.x, c.y), gold=c.gold,
                items=tuple((by_key[row["item"]], row["quantity"]) for row in c.items), level=c.level_required, quest=c.quest,
                hours=c.hours,
            )
            for c in Chest.objects.filter(retired=False)
        ],
        veins=[
            VeinDef(on_plane(slot[m.pk], v["x"], v["y"]), by_key[v["item"]], (v["least"], v["most"]), v["minutes"], v["level"])
            for m in maps for v in m.veins
        ],
        quests={q.key: _load_quest(q, by_key) for q in Quest.objects.filter(retired=False).order_by("id")},
    )  # fmt: skip
