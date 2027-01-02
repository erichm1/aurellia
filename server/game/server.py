"""Sockets, sessions and the fixed-rate loop around `World`."""

import asyncio
import gc
import logging
import math
import time
from collections import Counter, defaultdict
from http import HTTPStatus
from ipaddress import ip_address, ip_network

from django.conf import settings
from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed

from apps.world import looks

from . import achievements, anvil, arrange, autosell, bestiary, bosses, combat, cpu, forge, hunt, items, ordeals, outfit, packs, party, passives, pets, quests, rules, store, trade
from . import look as looking
from . import protocol as p
from .creatures import Book, Player, no_answer
from .desk import Desk
from .gear import Item
from .journal import Journal
from .persistence import CharacterData, Persistence, Snapshot, Standing
from .world import MODES, TICK_SECONDS, World

log = logging.getLogger("game")

HELLO_TIMEOUT = 5
MAX_UNSENT_BYTES = 256 * 1024  # a client this far behind is disconnected rather than buffered forever
STATS_SECONDS = 10
RATES_SECONDS = 5  # how often to look for changed rates
CONTENT_SECONDS = 2  # and for edited maps, monsters and classes
JOURNAL_SECONDS = 0.2  # items and gold are saved this soon after they change
IN_JAIL = (p.Move, p.Turn, p.Chat, p.Whisper, p.Ping, p.Target)  # all that somebody in jail can do
BUSY, CALM = 0.2, 0.6  # how much of a tick is left over when to save work, and when to stop saving it
RATE_NAMES = {"XP": "experience", "SKILL": "skills", "MAGIC": "magic", "LOOT": "loot"}


def shortened(text: str, size: int = 120) -> str:
    """For a closing message, which has room for only so many bytes."""
    raw = text.encode()
    return text if len(raw) <= size else f"{raw[: size - 3].decode(errors='ignore')}..."


def settle_memory() -> None:
    """Maps, monsters and items stay until the content changes. Without this, Python looks through
    all of them for garbage every now and then, and the game stands still meanwhile."""
    gc.unfreeze()
    gc.collect()
    gc.freeze()


def until_when(moment: float) -> str:
    return "for good" if moment == math.inf else f"until {time.strftime('%Y-%m-%d %H:%M', time.gmtime(moment))} UTC"


def household(socket: ServerConnection, forwarded: str | None) -> str | None:
    """Who a connection counts for: an address, or for IPv6 the network one customer gets. None for this computer itself."""
    address = ip_address(socket.remote_address[0])
    if address.is_loopback:  # then only the web server in front knows, and what it adds comes last
        if not forwarded:
            return None
        try:
            address = ip_address(forwarded.rpartition(",")[2].strip())
        except ValueError:
            return "unknown"
    return str(address if address.version == 4 else ip_network((address, 64), strict=False))


class RateLimit:
    """Token bucket."""

    def __init__(self, per_second: float, burst: int):
        self.per_second = per_second
        self.burst = burst
        self.tokens = float(burst)
        self.updated = time.monotonic()

    def allow(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.updated) * self.per_second)
        self.updated = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True


class Session:
    """One character in the world, and the connection playing it, if there is one."""

    def __init__(
        self, socket: ServerConnection | None, account_id: int, lease, player: Player, attributes: dict, skills: dict, standing: Standing
    ):  # fmt: skip
        self.socket = socket
        self.standing = standing
        self.account_id = account_id
        self.lease = lease
        self.player = player
        self.stored_attributes = attributes  # as last saved, to write only what changed
        self.stored_skills = skills
        self.stored_vocation = player.vocation.key
        self.messages = RateLimit(per_second=40, burst=80)
        self.chat = RateLimit(per_second=1, burst=5)
        self.closing: asyncio.Task | None = None

    def send(self, *message) -> None:
        if self.socket:
            self.send_raw(p.encode(message))

    def send_raw(self, raw: bytes) -> None:
        # Writes straight to the socket. A task and queue per player cost more
        # than the whole simulation.
        if self.socket is None:
            return
        broadcast((self.socket,), raw)
        if self.socket.transport.get_write_buffer_size() > MAX_UNSENT_BYTES:
            self.close(p.CLOSE_TOO_FAST, "Your connection is too slow.")

    def close(self, code: int, reason: str) -> None:
        if self.closing is None and self.socket:
            self.closing = asyncio.create_task(self.socket.close(code, shortened(reason)))

    def remove(self, reason: str) -> None:
        """Staff send them out of the game, even from a fight."""
        self.player.combat_until = self.player.locked_until = 0.0
        self.close(p.CLOSE_REMOVED, reason)

    def muted(self, now: float) -> tuple[float, str] | None:
        """Until when and why, or None."""
        until, reason = self.standing.punishments.get("MUTE", (0.0, ""))
        return (until, reason) if now < until else None

    def snapshot(self) -> Snapshot:
        me = self.player
        skills = {key: (skill.level, skill.progress) for key, skill in me.skills.items()}
        return Snapshot(
            id=me.id, lease=self.lease, x=me.x, y=me.y, level=me.level, peak_level=me.peak_level, xp=me.xp,
            points=me.points, hp=me.hp, mp=me.mp,
            attributes={k: v for k, v in me.attributes.items() if self.stored_attributes.get(k) != v},
            skills={k: v for k, v in skills.items() if self.stored_skills.get(k) != v}, overrides=me.overrides,
            vocation=me.vocation.key if me.vocation.key != self.stored_vocation else None,
        )  # fmt: skip

    def saved(self, snapshot: Snapshot) -> None:
        """Called only once the snapshot is safely stored, so a failed save is retried in full."""
        self.stored_attributes |= snapshot.attributes
        self.stored_skills |= snapshot.skills
        self.stored_vocation = snapshot.vocation or self.stored_vocation


class GameServer:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.db = Persistence()
        self.sessions: dict[int, Session] = {}  # by account: one online character each
        self.ready = asyncio.Event()
        self.stopping = False
        self.restarting = False  # set by the staff desk: stop, and ask to be started again
        self.desk = Desk(self)
        self._saving_journal = asyncio.Lock()
        self.locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.connections: Counter[str | None] = Counter()  # by household
        self._entering = 0  # logins under way
        self._spare = 1.0  # how much of a tick was left over lately, 0 to 1
        self._saving_work = False
        self._ticks = 0
        self._tick_times: list[float] = []
        self._cpu_mark = time.process_time()

    # ------------------------------------------------------------- lifecycle

    async def run(self) -> bool:
        """Returns True if somebody should start the game again."""
        # Bind first: owning the port proves this is the only game process.
        listener = await serve(
            self._handle, self.host, self.port, max_size=p.MAX_MESSAGE_BYTES, compression=None, close_timeout=2,
            process_request=self._too_many,
        )  # fmt: skip
        background, desk = [], None
        try:
            published = await self.db.startup()
            self.revision = published.revision
            self.maps = [game_map.describe() for game_map in published.content.maps.values()]
            self.items_checksum = published.items_checksum
            self.world = World(published.tiles, published.content, journal=Journal(await self.db.next_item_id()))
            if mended := await self.db.mend(published.content):
                log.info("%d items had bonuses that are of no use to their class, and have others now", mended)
            self.world.rates = await self.db.load_rates()
            self.world.resume(*await self.db.load_bosses(), asyncio.get_running_loop().time())
            self.world.market.load(*await self.db.load_market())
            self.world.guilds.load(await self.db.load_guilds())
            desk = asyncio.create_task(self.desk.run())
            background = [
                asyncio.create_task(task)
                for task in (self._autosave_forever(), self._rates_forever(), self._content_forever(), self._journal_forever())
            ]
            settle_memory()
            self.ready.set()
            log.info("game server listening on %s:%s", self.host, self.port)
            await self._loop_forever()
        finally:
            self.stopping = True
            for task in background:
                task.cancel()
            self.desk.closing = True
            if desk:
                await desk  # finishes what it is doing, so that nothing is done without being logged
            sessions, self.sessions = list(self.sessions.values()), {}
            for session in sessions:
                self.world.remove(session.player)  # also ends any open trade
            await self._save_journal(everything=True)
            await self.db.save([s.snapshot() for s in sessions], release=True)
            await self.desk.close()
            log.info("saved %s online characters", len(sessions))
            for session in sessions:
                session.close(p.CLOSE_RESTARTING, "The server is restarting.")
            listener.close()
            await listener.wait_closed()
            await self.db.close()
        return self.restarting

    async def _loop_forever(self) -> None:
        clock = asyncio.get_running_loop().time
        due = clock()
        stats_at = due + STATS_SECONDS
        while not self.restarting:
            started = clock()
            try:
                self.world.tick(started)
                self._flush()
            except Exception:
                log.exception("tick failed")
            finished = clock()
            self._tick_times.append(finished - started)
            if finished >= stats_at:
                self._log_stats(finished - stats_at + STATS_SECONDS)
                stats_at = finished + STATS_SECONDS
            due += TICK_SECONDS
            self._pace((due - finished) / TICK_SECONDS)
            if due < finished - 1:  # fell over a second behind: skip ahead instead of racing to catch up
                log.warning("loop is %.1f s behind", finished - due)
                due = finished
            await asyncio.sleep(max(0, due - finished))

    def _pace(self, spare: float) -> None:
        """With too much to do, everybody hears from the game every other tick. The world itself never slows down for that."""
        self._ticks += 1
        self._spare += (max(0.0, min(1.0, spare)) - self._spare) / 20
        if self._spare < BUSY and not self._saving_work or self._spare > CALM and self._saving_work:
            self._saving_work = not self._saving_work
            log.info("sending updates %s", "every other tick" if self._saving_work else "every tick")

    def people(self) -> list[Session]:
        """Without those that the computer plays."""
        return [session for session in self.sessions.values() if not session.player.cpu]

    def _flush(self) -> None:
        for notice in self.world.notices:
            self._broadcast(p.S_NOTICE, notice)
        self.world.notices.clear()
        for text in self.world.announcements:
            self.announce(text)
        self.world.announcements.clear()
        for session in self.sessions.values():
            if self._saving_work and (session.account_id + self._ticks) % 2:
                continue  # what changed is kept until their turn
            update = self.world.take_update(session.player)
            if update:
                session.send(p.S_STATE, update)
            if session.player.trade_changed:
                session.player.trade_changed = False
                deal = session.player.trade
                session.send(p.S_TRADE, deal.describe(session.player) if deal else None)
            if session.player.autosell_changed:
                session.player.autosell_changed, mine = False, session.player.autosell
                session.send(p.S_AUTOSELL, mine.mode, mine.common, sorted(mine.keys), self.world.auto_sell_percent, mine.wear, sorted(mine.locked), mine.full, mine.show)
            if session.player.honors_changed:
                session.player.honors_changed = False
                session.send(p.S_HONORS, *achievements.describe(self.world, session.player))
            if session.player.arrangement_changed:
                session.player.arrangement_changed = False
                session.send(p.S_PACKS, arrange.describe(session.player))
            if session.player.track_changed:
                session.player.track_changed = False
                session.send(p.S_TRACK, *bestiary.tracker(self.world, session.player))
            if summary := hunt.news(self.world, session.player):
                session.send(*summary)
            if session.player.market_changed:
                session.player.market_changed = False
                if session.player.market is not None:
                    session.send(p.S_MARKET, self.world.market.describe(session.player))

    def _log_stats(self, elapsed: float) -> None:
        times = sorted(self._tick_times)
        numbers = (
            len(self.people()), len(times) / elapsed, (time.process_time() - self._cpu_mark) / elapsed * 100,
            times[len(times) // 2] * 1000, times[int(len(times) * 0.95)] * 1000, times[-1] * 1000,
        )  # fmt: skip
        self.desk.measured(*numbers)
        if self.sessions:
            log.info("stats players=%d tps=%.1f cpu=%.0f%% tick_p50_ms=%.2f tick_p95_ms=%.2f tick_max_ms=%.2f", *numbers)
        self._tick_times.clear()
        self._cpu_mark = time.process_time()

    async def _autosave_forever(self) -> None:
        while True:
            await asyncio.sleep(settings.AUTOSAVE_SECONDS)
            try:
                await self.save_everyone()
            except Exception:
                log.exception("autosave failed; retrying at the next interval")

    async def save_everyone(self) -> int:
        """Returns how many characters are in the game."""
        batch = [(session, session.snapshot()) for session in self.sessions.values()]
        await self.db.save([snapshot for _, snapshot in batch])
        for session, snapshot in batch:
            session.saved(snapshot)
        return len(batch)

    async def save_items_of(self, player: Player) -> None:
        """Keeps trying until the player's items are stored: letting go of a character before that could undo a trade."""
        while True:
            try:
                await self._save_journal()
                return
            except Exception:
                log.exception("could not save the items of %s; trying again", player.name)
                await asyncio.sleep(1)

    async def _journal_forever(self) -> None:
        while True:
            await asyncio.sleep(JOURNAL_SECONDS)
            try:
                await self._save_journal()
            except Exception:
                log.exception("could not save items and gold; trying again")
                await asyncio.sleep(1)

    async def _save_journal(self, everything: bool = False) -> None:
        """Returns once every change to items and gold made before the call is stored."""
        async with self._saving_journal:
            journal = self.world.journal
            if not journal.pending and not everything:
                return
            batch = journal.take(self.world.now, everything)
            saving = asyncio.ensure_future(self.db.commit(batch))
            try:
                await asyncio.shield(saving)
            except BaseException:
                # Being cancelled does not stop the database. Saving again what it stores after all would log everything twice.
                await asyncio.wait([saving])
                if saving.exception():
                    journal.restore(batch)
                raise
            for character_id, key in batch.classes:  # now the API knows about it too
                for session in self.sessions.values():
                    if session.player.id == character_id:
                        session.stored_vocation = key
                        session.send(p.S_CLASS, key)

    async def _rates_forever(self) -> None:
        running = self.world.rates.running(time.time())
        while True:
            await asyncio.sleep(RATES_SECONDS)
            try:
                rates = await self.db.load_rates()
            except Exception:
                log.exception("could not read the rates; keeping the current ones")
                continue
            before, running = running, rates.running(time.time())
            for name in running.keys() - before.keys():
                effects = ", ".join(
                    f"monsters come back {times:g}× as fast" if kind == "RESPAWN" else f"{RATE_NAMES[kind]} ×{times:g}"
                    for kind, times in running[name].items()
                )
                self.announce(f"{name} has begun: {effects}.")
            for name in before.keys() - running.keys():
                self.announce(f"{name} is over.")
            if (rates.stages, rates.events) != (self.world.rates.stages, self.world.rates.events) or running != before:
                self.world.rates = rates
                self.world.hurry_respawns()
                for player in self.world.players.values():
                    player.sheet_changed = True
                log.info("rates changed")

    async def _content_forever(self) -> None:
        while True:
            await asyncio.sleep(CONTENT_SECONDS)
            try:
                published = await self.db.published_since(self.revision)
                if published is None:
                    continue
                self.world.reload(published.tiles, published.content)
                settle_memory()
            except Exception:
                log.exception("could not load the edited content; keeping the current version")
                continue
            self.revision = published.revision
            maps = [game_map.describe() for game_map in published.content.maps.values()]
            if maps != self.maps:
                self.maps = maps
                self._broadcast(p.S_MAP, maps)
            if published.items_checksum != self.items_checksum:
                self.items_checksum = published.items_checksum
                self._broadcast(p.S_ITEMS)
            log.info("content reloaded")

    # -------------------------------------------------------------- sessions

    def _too_many(self, socket: ServerConnection, request):
        """Turns a connection away before it costs anything."""
        who = household(socket, request.headers.get("X-Forwarded-For"))
        if who and self.connections[who] >= settings.CONNECTIONS_PER_ADDRESS:
            return socket.respond(HTTPStatus.TOO_MANY_REQUESTS, "Too many connections.\n")

    async def _handle(self, socket: ServerConnection) -> None:
        who = household(socket, socket.request.headers.get("X-Forwarded-For"))
        self.connections[who] += 1
        try:
            await self._serve(socket)
        finally:
            self.connections[who] -= 1
            if not self.connections[who]:
                del self.connections[who]

    async def _serve(self, socket: ServerConnection) -> None:
        await self.ready.wait()
        try:
            session = await self._join(socket)
        except (ConnectionClosed, TimeoutError):
            return
        except p.ProtocolError:
            await socket.close(p.CLOSE_BAD_REQUEST, "Bad request.")
            return
        if session is None:
            return
        try:
            async for raw in socket:
                if not session.messages.allow():
                    session.close(p.CLOSE_TOO_FAST, "Too many messages.")
                    break
                self._receive(session, p.decode(raw))
        except p.ProtocolError:
            session.close(p.CLOSE_BAD_REQUEST, "Bad request.")
        except ConnectionClosed:
            pass
        finally:
            await self._disconnected(session)

    async def _join(self, socket: ServerConnection) -> Session | None:
        async with asyncio.timeout(HELLO_TIMEOUT):
            hello = p.decode(await socket.recv())
        if not isinstance(hello, p.Hello):
            raise p.ProtocolError("expected hello")
        if hello.version != p.PROTOCOL_VERSION:
            await socket.close(p.CLOSE_OUTDATED, "The game was updated. Reload the page.")
            return None
        redeemed = await self.db.redeem_ticket(hello.ticket)
        if redeemed is None:
            await socket.close(p.CLOSE_BAD_TICKET, "That login has expired. Try again.")
            return None
        account_id, character_id = redeemed

        async with self.locks[account_id]:
            old = self.sessions.get(account_id)
            if old and old.player.id == character_id and not self.stopping:
                return self._take_over(old, socket)
            if old:
                if self._in_combat(old.player):
                    await socket.close(p.CLOSE_BAD_TICKET, f"{old.player.name} is still in a fight. Try again shortly.")
                    return None
                # The newest login wins. The old character is saved and released first.
                old.close(p.CLOSE_REPLACED, "You logged in from somewhere else.")
                await self._leave(old)
            if len(self.people()) + self._entering >= settings.MAX_ONLINE and not (await self.db.standing(account_id)).staff.permissions:
                await socket.close(p.CLOSE_FULL, "The server is full. Try again in a few minutes.")
                return None
            self._entering += 1
            try:
                data = None if self.stopping else await self.db.acquire(character_id)
            finally:
                self._entering -= 1
            if data is None:
                await socket.close(p.CLOSE_BAD_TICKET, "That character is not available.")
                return None
            session = self.new_session(socket, data)
            player = session.player
            if self.stopping:
                await self.db.save([session.snapshot()], release=True)
                return None
            self._enter(session, data)
            self._welcome(session)
        log.info("%s joined (%d online)", player.name, len(self.people()))
        return session

    def _enter(self, session: Session, data: CharacterData) -> None:
        player = session.player
        self.sessions[session.account_id] = session
        self.world.add(player)
        if not data.has_kit:
            items.give_kit(self.world, player)
        passives.tidy(self.world, player)
        packs.tidy(self.world, player)
        self.apply_standing(session, data.standing)
        self.world.market.greet(player)

    async def play(self, wanted: bool) -> None:
        """Sends one computer player of each class into the game, or all of them home."""
        playing = [session for session in self.sessions.values() if session.player.cpu]
        if not wanted:
            for session in playing:
                async with self.locks[session.account_id]:
                    await self._leave(session)
            return
        if len(playing) >= sum(vocation.tier == 1 for vocation in self.world.content.vocations.values()):
            return
        for account_id, character_id in await self.db.computer_players():
            async with self.locks[account_id]:
                if account_id not in self.sessions and not self.stopping and (data := await self.db.acquire(character_id)):
                    self._enter(self.new_session(None, data), data)
                    log.info("the computer plays %s", data.name)

    def new_session(self, socket: ServerConnection | None, data: CharacterData) -> Session:
        kinds = self.world.content.items
        player = Player(
            data.id, data.name, self.world.content.vocations[data.vocation], data.x, data.y, 0,
            town=data.town, xp=data.xp, peak_level=data.peak_level, points=data.points, attributes=data.attributes,
            overrides=data.overrides, skills=data.skills, hp=data.hp, mp=data.mp, outfit=data.outfit,
            town_id=data.town_id, gold=data.gold, bank=data.bank, title=cpu.TITLE if data.cpu else data.standing.staff.title,
            quests=data.quests, chests=data.chests, lockouts=data.lockouts,
            workshop=self.world.content.workshop, wheel=self.world.content.wheel, destiny=data.wheel, tree=self.world.content.tree,
            passives=data.passives, augments=data.augments, crowns=data.crowns, boosts=data.boosts, ascension=data.ascension, pets=data.pets,
            items=[Item(id, kinds[key], *others) for id, key, *others in data.items],
        )  # fmt: skip
        player.cpu, player.autosell = data.cpu, autosell.load(data.autosell)
        player.arrangement = arrange.load(data.packs)
        player.book, player.trials = Book.load(data.book), ordeals.load(data.trials)
        player.endurance = data.endurance
        player.frags, player.unjust = data.frags, list(data.unjust)
        player.vip_points, player.achieved, player.honors, player.family = data.vip_points, data.achieved, data.honors, data.family
        achievements.welcome(self.world, player)
        return Session(socket, data.account_id, data.lease, player, dict(data.attributes), dict(data.skills), data.standing)

    def apply_standing(self, session: Session, standing: Standing) -> None:
        """Puts into effect what staff decided about an account. Call it again whenever that changes."""
        before, session.standing = session.standing.punishments, standing
        player, now = session.player, time.time()
        may = standing.staff.may
        player.may = tuple(sorted(standing.staff.permissions))
        player.modes_changed |= bool(player.may) or bool(player.modes)
        for mode in list(player.modes):
            if not may(MODES[mode]):
                self.world.set_mode(player, mode, False)
        title = cpu.TITLE if player.cpu else standing.staff.title
        if player.title != title:
            player.title = title
            self.world.redraw(player)

        until, reason = standing.punishments.get("BAN", (0.0, ""))
        if now < until:
            session.remove(f"You are banned {until_when(until)}: {reason}")
            return
        until, reason = standing.punishments.get("JAIL", (0.0, ""))
        if now < until:
            self.world.lock_up(player, until)
            player.events.append((p.E_NOTE, f"You are in jail {until_when(until)}: {reason}"))
        elif player.jailed:
            self.world.release(player)
            player.events.append((p.E_NOTE, "You are free again."))
        if standing.punishments.get("MUTE") != before.get("MUTE"):
            muted = session.muted(now)
            player.events.append((p.E_NOTE, f"You are muted {until_when(muted[0])}: {muted[1]}" if muted else "You can talk again."))

    def announce(self, text: str) -> None:
        self._broadcast(p.S_ANNOUNCE, text)

    def _take_over(self, old: Session, socket: ServerConnection) -> Session:
        """Hand a character that is still in the world to a new connection, exactly as it stands."""
        old.close(p.CLOSE_REPLACED, "You logged in from somewhere else.")
        session = Session(
            socket, old.account_id, old.lease, old.player, old.stored_attributes, old.stored_skills, old.standing
        )
        session.stored_vocation = old.stored_vocation
        self.sessions[old.account_id] = session
        self.world.halt(session.player)
        session.player.market = None
        session.player.resend_view()
        self._welcome(session)
        log.info("%s reconnected", session.player.name)
        return session

    def _welcome(self, session: Session) -> None:
        session.send(p.S_WELCOME, {"you": session.player.describe(), "maps": self.maps})

    def _in_combat(self, player: Player) -> bool:
        return max(player.combat_until, player.locked_until) > self.world.now  # whoever has attacked a player cannot leave either

    async def _disconnected(self, session: Session) -> None:
        # Pulling the plug is no way out of a fight: the character stays until
        # combat ends, it dies, or its owner comes back.
        if self.sessions.get(session.account_id) is session:  # not already taken over by a new connection
            self.world.halt(session.player)
        if session.closing:
            await session.closing
        session.socket = None
        while self.sessions.get(session.account_id) is session and self._in_combat(session.player):
            await asyncio.sleep(0.5)
        async with self.locks[session.account_id]:
            await self._leave(session)

    async def _leave(self, session: Session) -> None:
        """Remove and save a character. The caller holds the account lock."""
        if self.sessions.get(session.account_id) is not session:
            return
        del self.sessions[session.account_id]
        self.world.remove(session.player)
        await self.save_items_of(session.player)
        await self.db.save([session.snapshot()], release=True)
        log.info("%s left (%d online)", session.player.name, len(self.people()))

    # -------------------------------------------------------------- messages

    def _receive(self, session: Session, message) -> None:
        if self.sessions.get(session.account_id) is not session:
            return  # replaced; the socket is about to close
        if session.player.jailed and not isinstance(message, IN_JAIL):
            self._hint(session, "Not in jail.")
            return
        match message:
            case p.Move(seq, direction):
                self.world.queue_move(session.player, seq, direction)
            case p.Cast(spell_id, spot):
                self._hint(session, self.world.cast(session.player, spell_id, spot))
            case p.Target(creature_id):
                self.world.set_target(session.player, creature_id)
            case p.Secure(on):
                session.player.secure, session.player.pvp_changed = on, True
            case p.Turn(direction):
                self.world.turn(session.player, direction)
            case p.Spend(attribute, points):
                self.world.spend_points(session.player, rules.ATTRIBUTES[attribute], points)
            case p.Chat(channel, text):
                self._chat(session, channel, text)
            case p.Whisper(name, text):
                self._whisper(session, name, text)
            case p.Ping(client_time):
                session.send(p.S_PONG, client_time)
            case p.Hello():
                raise p.ProtocolError("unexpected message")
            case _:
                self._hint(session, self._handle_things(session, message))

    def _hint(self, session: Session, problem: str | None) -> None:
        if problem:
            session.send(p.S_HINT, problem)

    def _handle_things(self, session: Session, message) -> str | None:
        """Everything to do with items, gold and trading. Returns what to tell the player if it cannot be done."""
        world, me = self.world, session.player
        match message:
            case p.MoveItem(item_id, place, slot, quantity):
                return items.move(world, me, item_id, place, slot, quantity)
            case p.Use(key, spot):
                return items.use(world, me, key, spot)
            case p.Drop(item_id, quantity):
                return world.ground.drop(me, item_id, quantity)
            case p.See(creature, x, y):
                return looking.creature(world, me, creature) if creature else looking.pile(world, me, x, y)
            case p.Look(x, y):
                return world.ground.look(me, x, y)
            case p.Take(x, y, stack_id):
                return world.ground.take(me, x, y, stack_id)
            case p.Gather():
                return world.ground.gather(me)
            case p.AskBosses():
                session.send(p.S_BOSSES, bosses.board(world, me))
            case p.Book(action, key, value):
                if action and (problem := bestiary.change(world, me, action, key, value)):
                    return problem
                session.send(p.S_BOOK, bestiary.page(world, me))
            case p.AutoSell(mode, common, key, on, full):
                problem = autosell.change(world, me, mode, common, key, on, full)
                autosell.make_room(world, me)
                return problem
            case p.Arrange(action, id, value, before):
                return arrange.change(world, me, action, id, value, before)
            case p.Outfit("wear", look):
                try:
                    return outfit.put_on(world, me, look and looks.clean_outfit(look))
                except looks.LookError as error:
                    return str(error)
            case p.Outfit(action):
                return outfit.change(world, me, action)
            case p.Wheel(attribute, points):
                return world.fill_slice(me, rules.ATTRIBUTES[attribute], points) if points else world.empty_wheel(me)
            case p.Talk(npc_id):
                return self._talk(session, npc_id, "")
            case p.Answer(npc_id, choice):
                return self._talk(session, npc_id, choice)
            case p.Abandon(quest):
                return quests.abandon(world, me, quest)
            case p.Touch(x, y):
                return world.travel.use(me, x, y)
            case p.AskParty(0):
                party.leave(me)
            case p.AskParty(player_id):
                return party.ask(world, me, player_id)
            case p.AskHonors():
                me.honors_changed = True
            case p.ClearHunt(whose):
                return hunt.clear(world, me, whose)
            case p.LeadParty(action, player_id):
                return party.act(world, me, action, player_id)
            case p.GuildAct(action, a, b):
                return world.guilds.act(me, action, a, b)
            case p.Buy(npc_id, key, quantity):
                return items.buy(world, me, npc_id, key, quantity)
            case p.Sell(npc_id, item_id, quantity):
                return items.sell(world, me, npc_id, item_id, quantity)
            case p.Lock(ids, on):
                return items.lock(world, me, ids, on)
            case p.SellMany(npc_id, ids, everything):
                return autosell.batch(world, me, npc_id, ids, everything)
            case p.Trips(on, keeps):
                me.hauls, me.keeps = on, keeps
                autosell.make_room(world, me)
            case p.Bank(npc_id, amount):
                return items.bank(world, me, npc_id, amount)
            case p.Fuse(npc_id, first, second, luck, safety):
                return forge.fuse(world, me, npc_id, first, second, luck, safety)
            case p.Transfer(npc_id, source, target):
                return forge.transfer(world, me, npc_id, source, target)
            case p.Enchant(npc_id, item_id, key, level):
                return forge.enchant(world, me, npc_id, item_id, key, level)
            case p.Workshop(npc_id, action, a, b):
                return anvil.act(world, me, npc_id, action, a, b)
            case p.PetAct(action, key):
                return pets.act(world, me, action, key)
            case p.Passive(action, value, key):
                return passives.act(world, me, action, value, key)
            case p.OpenMarket(key, tier):
                return world.market.look(me, key, tier)
            case p.CloseMarket():
                me.market = None
            case p.MakeOffer(buying, key, tier, quantity, price):
                return world.market.offer(me, buying, key, tier, quantity, price)
            case p.TakeOffer(offer_id, quantity):
                return world.market.take(me, offer_id, quantity)
            case p.CancelOffer(offer_id):
                return world.market.cancel(me, offer_id)
            case p.Collect():
                return world.market.collect(me)
            case p.BuyProduct(key, price):
                return store.buy(world, me, key, price)
            case p.AskTrade(0):
                if me.trade:
                    me.trade.end("The trade with {} was called off.")
            case p.AskTrade(player_id):
                return trade.ask(world, me, player_id)
            case p.Offer(gold, offered):
                return me.trade.offer(me, gold, offered) if me.trade else "The trade is over."
            case p.Accept(version):
                return me.trade.accept(me, version) if me.trade else "The trade is over."

    def _talk(self, session: Session, npc_id: int, choice: str) -> str | None:
        npc = items.npc_nearby(self.world, session.player, npc_id)
        if isinstance(npc, str):
            return npc
        if not choice:
            autosell.visit(self.world, session.player, npc)
        page = quests.talk(self.world, session.player, npc, choice)
        if isinstance(page, str):
            return page
        session.send(p.S_NPC, items.describe_npc(npc) | page)

    def _chat(self, session: Session, channel: int, text: str) -> None:
        text = " ".join("".join(c if c.isprintable() else " " for c in text).split())[: p.MAX_CHAT_LENGTH]
        if not text:
            return
        if text.startswith("/"):
            session.player.events.append((p.E_NOTE, self.desk.typed(session, text)))
            return
        player = session.player
        if channel == p.CHAT_LOCAL and not player.jailed and (spell := combat.spoken(self.world, player, text)):
            problem = self.world.cast(player, spell.id, None)
            if problem is None:
                self.world.show(player.x, player.y, p.E_TEXT, player.x, player.y, spell.words)
            self._hint(session, problem)
            return
        hears = None  # everybody
        if channel == p.CHAT_LOCAL:
            hears = {player.id} | {other.id for other in player.known}
        elif channel == p.CHAT_PARTY:
            if not player.party:
                session.send(p.S_NOTICE, "You are not in a group.")
                return
            hears = {member.id for member in player.party.members}
        elif channel == p.CHAT_GUILD:
            guild = self.world.guilds.of.get(player.id)
            if not guild:
                session.send(p.S_NOTICE, "You are not in a guild.")
                return
            hears = guild.members.keys()
        if not self._may_talk(session, channel):
            return
        self.desk.said(player, channel, text)
        raw = p.encode((p.S_CHAT, channel, player.id, player.name, text, player.title, ""))
        for other in self.sessions.values():
            if hears is None or other.player.id in hears:
                other.send_raw(raw)

    def _whisper(self, session: Session, name: str, text: str) -> None:
        text = " ".join("".join(c if c.isprintable() else " " for c in text).split())[: p.MAX_CHAT_LENGTH]
        player = session.player
        other = next((s for s in self.sessions.values() if s.player.name.lower() == name.strip().lower()), None)
        if not text:
            return
        if other is None or (other.player.invisible and other is not session):
            session.send(p.S_NOTICE, "They are not in the game.")
        elif other.player.cpu:
            session.send(p.S_NOTICE, no_answer(other.player))
        elif other is session:
            session.send(p.S_NOTICE, "You talk to yourself. It helps, a little.")
        elif self._may_talk(session, p.CHAT_PRIVATE):
            self.desk.said(player, p.CHAT_PRIVATE, text, other.player.name)
            raw = p.encode((p.S_CHAT, p.CHAT_PRIVATE, player.id, player.name, text, player.title, other.player.name))
            session.send_raw(raw)
            other.send_raw(raw)

    def _may_talk(self, session: Session, channel: int) -> bool:
        """Tells them why if they may not. Call it last, because it counts as having spoken."""
        if muted := session.muted(time.time()):
            session.send(p.S_NOTICE, f"You are muted {until_when(muted[0])}: {muted[1]}")
        elif session.player.jailed and channel != p.CHAT_LOCAL:
            session.send(p.S_NOTICE, "Only those nearby can hear you in jail.")
        elif not session.chat.allow():
            session.send(p.S_NOTICE, "You are talking too fast.")
        else:
            return True
        return False

    def _broadcast(self, *message) -> None:
        raw = p.encode(message)
        for session in self.sessions.values():
            session.send_raw(raw)
