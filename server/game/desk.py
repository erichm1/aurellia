"""The staff desk of the running game: carries out what comes from the admin panel, and commands typed into the chat.

Everything staff do ends up in the audit log. The panel's commands are logged
in the same transaction that marks them as done.
"""

import asyncio
import logging
import sys
import time
from collections import deque

import psutil
from django.conf import settings

from apps.liveops import backups

from . import bosses as fights
from . import protocol as p
from . import achievements, staff, store
from .persistence import Plan
from .raids import next_time
from .staff import Refused
from .tilemap import SPAN
from .world import MODES

log = logging.getLogger("game")

LOOK_SECONDS = 0.2  # how often to look for commands
WRITE_SECONDS = 1  # and to store what was said and done
STATUS_SECONDS = 2
WARNINGS = (600, 300, 120, 60, 30, 10, 5)  # seconds before a restart
PLAN_SECONDS = 5  # how often to look for changes to planned restarts and backups
SETTLING = 600  # a game that has just started neither restarts by plan nor makes a backup for this long
BACKUP_RETRY = 900
TIDY_SECONDS = 3600
SETTLE_SECONDS = 1  # between two steps through the old rows of the ledgers, so that nobody waits for it
HISTORY = 360  # one entry every ten seconds: an hour

SWITCH = "The computer plays that character. You can switch computer players off in the panel, under Maintenance."

# What can be typed into the chat: the permission it needs and how to use it.
TYPED = {
    "goto": ("game.teleport", "/goto NAME, /goto MAP or /goto X Y"),
    "bring": ("players.move", "/bring NAME"),
    "town": ("players.move", "/town NAME"),
    "kick": ("players.punish", "/kick NAME REASON"),
    "item": ("items.test", "/item NAME or /item NUMBER NAME"),
    "monster": ("game.spawn", "/monster NAME or /monster NUMBER NAME"),
    "echo": ("game.spawn", "/echo NAME"),
    "raid": ("game.spawn", "/raid NAME or /raid stop NAME"),
    "announce": ("announce", "/announce TEXT"),
    **{mode: (permission, f"/{mode}") for mode, permission in MODES.items()},
}


def seconds_in_words(seconds: int) -> str:
    count, unit = (seconds // 60, "minute") if seconds >= 60 and (seconds % 60 == 0 or seconds > 300) else (seconds, "second")
    return f"{count} {unit}{'' if count == 1 else 's'}"


class Desk:
    def __init__(self, server):
        self.server = server
        self.closing = False
        self.restart_at: float | None = None  # by the clock on the wall
        self.restart_reason = ""
        self.started_at = time.time()
        self.stats: dict = {}
        self.history: deque[tuple] = deque(maxlen=HISTORY)
        self._warned_at = 0.0  # how many seconds were left at the last warning
        self.plan = Plan()
        self._by_plan = False  # whether the restart that is coming was planned, and not asked for by somebody
        self._not_before = self.started_at + SETTLING  # planned restarts up to then are left out
        self._backup_at = self.started_at + SETTLING  # when to see next whether one is due
        self._backup: asyncio.Task | None = None
        self._backup_process = None
        self.backup_problem = ""
        self._audits: list[dict] = []
        self._chat: list[tuple] = []
        self._process = psutil.Process()
        self._kinds = {
            "FLUSH": self._flush, "REFRESH_ACCOUNT": self._refresh_account, "ANNOUNCE": self._announce, "SAVE": self._save,
            "RESTART": self._restart, "CANCEL_RESTART": self._cancel_restart, "KICK": self._kick, "MOVE": self._move,
            "EDIT": self._edit, "RENAME": self._rename, "GIVE": self._give, "TAKE": self._take, "IMPROVE": self._improve,
            "CROWNS": self._crowns, "VIP": self._vip, "END_OFFER": self._end_offer, "END_GUILD": self._end_guild,
            "RAID": self._raid, "BOSS_BACK": self._boss_back,
        }  # fmt: skip

    # ------------------------------------------------------------------ loop

    async def run(self) -> None:
        write_at = status_at = plan_at = 0.0
        tidy_at, settle_at, settled = time.monotonic() + SETTLING, 0.0, None  # rows of the ledgers looked at so far, while there are more
        while not self.closing:
            try:
                for command in await self.server.db.claim_commands():
                    await self._carry_out(command)
                now = time.monotonic()
                if now >= plan_at:
                    plan_at = now + PLAN_SECONDS
                    self._follow(await self.server.db.load_plan())
                    self._back_up_if_due()
                    await self.server.play(self.plan.cpu_players)
                    self.server.world.pay_for_auto_sell(self.plan.auto_sell_percent)
                    self.server.world.crowd(self.plan.monster_density)
                    self.server.world.set_pvp(self.plan.pvp, self.plan.pvp_level)
                self._count_down()
                if now >= tidy_at:
                    tidy_at = now + TIDY_SECONDS
                    log.info("threw away %d old rows", await self.server.db.tidy())
                    settled = 0
                if settled is not None and now >= settle_at:
                    settle_at = now + SETTLE_SECONDS
                    before, settled = settled, None  # if it fails, it goes on in an hour
                    if done := await self.server.db.settle():
                        settled = before + done
                    elif before:
                        log.info("added %d old rows of the ledgers to the totals", before)
                if now >= write_at:
                    write_at = now + WRITE_SECONDS
                    await self.write()
                if now >= status_at:
                    status_at = now + STATUS_SECONDS
                    await self.server.db.write_status(self.status())
            except Exception:
                log.exception("the staff desk had a problem; carrying on")
                await asyncio.sleep(1)
            await asyncio.sleep(LOOK_SECONDS)

    async def close(self) -> None:
        """Call once `run` has returned."""
        if self._backup:
            await asyncio.wait([self._backup], timeout=30)
            if self._backup and self._backup_process:  # nobody should have to wait longer to play again
                self._backup_process.kill()
                await self._backup
        await self.write()
        await self.server.db.write_status({"running": False})

    async def write(self) -> None:
        for waiting, store in ((self._audits, self.server.db.record), (self._chat, self.server.db.save_chat)):
            if batch := waiting[:]:
                await store(batch)
                del waiting[: len(batch)]  # only now that it is stored

    def said(self, player, channel: int, text: str, to: str = "") -> None:
        self._chat.append((player.id, channel, text, time.time(), to))

    def status(self) -> dict:
        world, sessions = self.server.world, self.server.sessions
        now = time.time()

        def at(x: int, y: int) -> dict:
            return dict(zip(("map", "x", "y"), world.where(x, y), strict=True))

        bosses = [
            {"name": m.name, **at(m.x, m.y), "health": m.health_permille(), "fighters": len(m.merits), "seconds": 0, "raid": m.raid}
            for m in world.monsters.values() if m.boss and m.summoner is None
        ] + [
            {"name": spawn.monster.name, **at(spawn.x, spawn.y), "seconds": max(1, round(due - world.now)), "spot": fights.spot_key(world, spawn)}
            for due, spawn in world.waiting_spawns() if spawn.monster.boss
        ]  # fmt: skip
        return {
            "running": True, "started_at": self.started_at, "restart_at": self.restart_at, "next_restart": self.next_restart(), "backup_problem": self.backup_problem, "stats": self.stats,
            "history": list(self.history), "bosses": bosses, "raids": world.raids.describe(), "monsters": len(world.monsters), "piles": len(world.ground.piles),
            "has_jail": bool(world.jail), "maps": [{"key": m.key, "name": m.name} for m in world.content.maps.values()],
            "dungeons": [
                {"name": c.map.name, "players": len(world.travel.inside(c)), "seconds": round(c.closes_at - world.now)}
                for c in world.travel.copies
            ],
            "players": [
                {
                    "id": s.player.id, "account": s.account_id, "name": s.player.name, "level": s.player.level,
                    "class": s.player.vocation.key, **at(s.player.x, s.player.y), "title": s.player.title,
                    "modes": sorted(s.player.modes), "jailed": bool(s.player.jailed), "muted": s.muted(now) is not None,
                    "connected": s.socket is not None or s.player.cpu, "cpu": s.player.cpu,
                }
                for s in sessions.values()
            ],
        }  # fmt: skip

    def measured(self, players: int, tps: float, cpu: float, p50: float, p95: float, worst: float) -> None:
        memory = round(self._process.memory_info().rss / 2**20)
        self.stats = {
            "tps": round(tps, 1), "cpu": round(cpu), "memory_mb": memory,
            "tick_ms": [round(p50, 1), round(p95, 1), round(worst, 1)],
        }  # fmt: skip
        self.history.append((round(time.time()), players, round(tps, 1), round(cpu)))

    # --------------------------------------------------------------- restart

    def next_restart(self) -> float | None:
        """By plan."""
        return next_time(self.plan, max(time.time(), self._not_before))

    def _follow(self, plan: Plan) -> None:
        """Announces a planned restart once it is close enough."""
        if plan != self.plan:
            self.plan = plan
            if self._by_plan and self.restart_at and next_time(plan, self.restart_at - 1) != self.restart_at:
                self._call_off()
        if self.restart_at is None and (at := self.next_restart()) and (left := at - time.time()) <= WARNINGS[0]:
            self.restart_at, self.restart_reason, self._by_plan = at, plan.message, True
            self._warn(60 * round(left / 60) if left > 90 else left)

    def _call_off(self) -> None:
        if self._by_plan:
            self._not_before = max(self._not_before, self.restart_at)  # the next one is still on
        self.restart_at, self._by_plan = None, False
        self.server.announce("The restart was called off.")

    def _count_down(self) -> None:
        if self.restart_at is None:
            return
        left = self.restart_at - time.time()
        if left <= 0:
            self.server.restarting = True
        elif self._warned_at > (due := min((seconds for seconds in WARNINGS if left <= seconds), default=self._warned_at)):
            self._warn(due)

    def _warn(self, left: float) -> None:
        self._warned_at = left
        self.server.announce(f"The server restarts in {seconds_in_words(max(1, round(left)))}. {self.restart_reason}".strip())

    # --------------------------------------------------------------- backups

    def _back_up_if_due(self) -> None:
        now = time.time()
        if self._backup or not self.plan.backup_hours or now < self._backup_at:
            return
        newest = next(iter(backups.known()), None)
        due = newest.made_at.timestamp() + self.plan.backup_hours * 3600 if newest else now
        if now < due:
            self._backup_at = min(due, now + 60)  # somebody may change the hours, or delete one
            return
        self._backup = asyncio.create_task(self._back_up())

    async def _back_up(self) -> None:
        """In a program of its own, so that the game does not feel it."""
        try:
            process = self._backup_process = await asyncio.create_subprocess_exec(
                sys.executable, str(settings.SERVER_DIR / "manage.py"), "backup", "--reason", "plan",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            )  # fmt: skip
            output, _ = await process.communicate()
            said = output.decode(errors="replace").strip()
            self.backup_problem = "" if process.returncode == 0 else said.splitlines()[-1] if said else "The backup failed."
        except Exception as error:
            self.backup_problem = f"The backup could not start: {error}"
        if self.backup_problem:
            log.error("no backup was made: %s", self.backup_problem)
            self._backup_at = time.time() + BACKUP_RETRY
        else:
            log.info("made a backup: %s", said)
        self._backup = self._backup_process = None

    # --------------------------------------------------- from the admin panel

    async def _carry_out(self, command) -> None:
        audit = None
        try:
            handler = self._kinds.get(command.kind)
            if handler is None:
                raise Refused("This version of the game does not know how to do that.")
            status, (result, audit) = "DONE", await handler(command.payload, command)
        except Refused as refusal:
            status, result = "REFUSED", str(refusal)
        except Exception:
            log.exception("command %s failed", command.kind)
            status, result = "REFUSED", "Something went wrong. The server's log has the details."
        await self.server.db.finish_command(command, status, result, audit)

    async def _with_character(self, character_id: int, change):
        """Applies a change to a character, in the game or not, and stores it. Returns (result, player, session or None)."""
        server = self.server
        account_id = await server.db.account_of(character_id)
        if account_id is None:
            raise Refused("There is no such character.")
        async with server.locks[account_id]:  # it can neither join nor leave meanwhile
            session = server.sessions.get(account_id)
            online = session is not None and session.player.id == character_id
            if not online:
                data = await server.db.read(character_id)
                if data is None:
                    raise Refused("That character was deleted.")
                session = server.new_session(None, data)
            result = change(session.player)
            await server.save_items_of(session.player)
            snapshot = session.snapshot()
            await server.db.save([snapshot])
            session.saved(snapshot)
        return result, session.player, session if online else None

    @staticmethod
    def _about(player, action: str, detail: dict) -> dict:
        return {"action": action, "target_type": "character", "target_id": player.id, "target_name": player.name, "detail": detail}

    @staticmethod
    def _note(session, text: str) -> None:
        if session:
            session.player.events.append((p.E_NOTE, text))

    async def _flush(self, payload, command):
        """Stores somebody's latest numbers, so that the panel shows what is true now."""
        for session in self.server.sessions.values():
            if session.player.id == payload["character"]:
                await self.server.save_items_of(session.player)
                snapshot = session.snapshot()
                await self.server.db.save([snapshot])
                session.saved(snapshot)
                break
        return None, None

    async def _refresh_account(self, payload, command):
        account_id = payload["account"]
        async with self.server.locks[account_id]:
            standing = await self.server.db.standing(account_id)
            if session := self.server.sessions.get(account_id):
                self.server.apply_standing(session, standing)
        return None, None

    async def _announce(self, payload, command):
        self.server.announce(payload["text"])
        return None, {"action": "announce", "detail": {"text": payload["text"]}}

    async def _save(self, payload, command):
        saved = await self.server.save_everyone()
        return saved, {"action": "server.manage", "detail": {"saved": saved}}

    async def _restart(self, payload, command):
        self.restart_at = time.time() + payload["seconds"]
        self.restart_reason, self._by_plan = command.reason, False
        if payload["seconds"]:
            self._warn(payload["seconds"])
        return self.restart_at, {"action": "server.manage", "detail": {"restart in seconds": payload["seconds"]}}

    async def _cancel_restart(self, payload, command):
        if self.restart_at is None:
            raise Refused("No restart is planned.")
        self._call_off()
        return None, {"action": "server.manage", "detail": {"restart": "called off"}}

    def _run_raid(self, key: str, action: str, seconds: int) -> str:
        """Returns what happened, in words."""
        raids = self.server.world.raids
        raid = raids.known.get(key)
        if action == "stop":
            if key in raids.running:
                raids.stop(key, f"{raids.running[key].raid.name} was called off.")
                return "ended"
            if raids.called.pop(key, None):
                return "called off"
            raise Refused("It is not going on.")
        if raid is None:
            raise Refused("There is no such raid.")
        if key in raids.running:
            raise Refused(f"{raid.name} is going on already.")
        raids.call(key, seconds)
        return "started" if not seconds else f"begins in {seconds_in_words(seconds)}"

    async def _raid(self, payload, command):
        done = self._run_raid(payload["raid"], payload["action"], payload.get("seconds", 0))
        return done, {"action": "game.spawn", "detail": {"raid": payload["raid"], "result": done}}

    async def _boss_back(self, payload, command):
        name = self.server.world.bring_back(payload["spot"])
        if name is None:
            raise Refused("That boss is not away.")
        return name, {"action": "game.spawn", "detail": {"boss brought back": name}}

    async def _kick(self, payload, command):
        session = next((s for s in self.server.sessions.values() if s.player.id == payload["character"]), None)
        if session is None:
            raise Refused("They are not in the game.")
        if session.player.cpu:
            raise Refused(SWITCH)
        session.remove(f"You were removed from the game: {command.reason}")
        return None, self._about(session.player, "players.punish", {"kicked": True})

    async def _move(self, payload, command):
        def change(player):
            world, spot = self.server.world, player.town
            before = world.where(player.x, player.y)
            if payload.get("to"):
                x, y = payload["to"]
                slot = next((slot for slot, m in world.content.maps.items() if m.key == payload.get("map")), None)
                if slot is None:  # the map they are on
                    spot = player.x // SPAN * SPAN + x, player.y // SPAN * SPAN + y
                elif slot in world.travel.dungeons:
                    raise Refused("Every group has its own copy of a dungeon. Bring them to somebody who is inside instead.")
                else:
                    spot = slot * SPAN + x, y
                if x >= SPAN or y >= SPAN:
                    raise Refused("That is outside the map.")
            return before, staff.move(world, player, *spot)

        (before, after), player, session = await self._with_character(payload["character"], change)
        self._note(session, "A member of staff moved you.")
        return after, self._about(player, "players.move", {"position": [before, after]})

    async def _edit(self, payload, command):
        done, player, session = await self._with_character(
            payload["character"], lambda player: staff.edit(self.server.world, player, payload["changes"])
        )
        if not done:
            return {}, None
        if session and "class" in done:  # spells and hotkeys are loaded when they join
            session.remove(f"A member of staff changed your class to {player.vocation.name}. Join again to continue.")
        self._note(session, f"A member of staff changed your {', '.join(done)}.")
        return done, self._about(player, "players.edit", done)

    async def _rename(self, payload, command):
        before = ""

        def change(player):
            nonlocal before
            before, player.name = player.name, payload["name"]
            self.server.world.redraw(player)

        if not await self.server.db.rename(payload["character"], payload["name"]):
            raise Refused("That name is taken.")
        _, player, session = await self._with_character(payload["character"], change)
        if session:
            session.remove(f"A member of staff changed your name to {player.name}. Join again to continue.")
        return player.name, self._about(player, "players.edit", {"name": [before, player.name]})

    async def _give(self, payload, command):
        actor = command.actor.username if command.actor else "server"
        given, player, session = await self._with_character(
            payload["character"],
            lambda player: staff.give(self.server.world, player, payload["item"], payload["quantity"], payload["test"], actor, payload.get("tier", 0)),
        )
        self._note(session, f"A member of staff gave you {given['quantity']}x {given['item']}.")
        return given, self._about(player, "items.test" if payload["test"] else "players.edit", {"gave": given})

    async def _crowns(self, payload, command):
        def change(world, player, amount):
            if not 0 <= player.crowns + amount <= store.MOST_CROWNS:
                raise Refused(f"They have {player.crowns:,} crowns.")
            store.change_crowns(world, player, amount, "STAFF", world.journal.operation(), by=command.actor.username if command.actor else "server")
            return {"crowns": player.crowns}

        return await self._for_account(payload, change, "crowns", "crowns.edit")

    async def _vip(self, payload, command):
        def change(world, player, amount):
            if not 0 <= player.vip_points + amount <= achievements.MOST_POINTS:
                raise Refused(f"They have {player.vip_points:,} VIP points.")
            achievements.add_points(world, player, amount)
            return {"vip_points": player.vip_points, "vip": player.vip}

        return await self._for_account(payload, change, "VIP points", "vip.edit")

    async def _for_account(self, payload, change, what: str, action: str):
        """For what belongs to the account and goes through whichever of its characters is in the game."""
        server, amount = self.server, payload["amount"]
        account_id = await server.db.account_of(payload["character"])
        async with server.locks[account_id]:
            session = server.sessions.get(account_id)
            data = None if session else await server.db.read(payload["character"])
            if session is None and data is None:
                raise Refused("That character was deleted.")
            online, session = session, session or server.new_session(None, data)
            player = session.player
            done = {"amount": amount} | change(server.world, player, amount)
            await server.save_items_of(player)
        self._note(online, f"A member of staff {'gave you' if amount > 0 else 'took from you'} {abs(amount):,} {what}.")
        return done, self._about(player, action, done)

    async def _end_offer(self, payload, command):
        market = self.server.world.market
        offer = market.offers.get(payload["offer"])
        if offer is None:
            raise Refused("That offer is gone.")
        detail = {"offer": offer.id, "item": offer.key, "quantity": offer.quantity, "price": offer.price}
        market.withdraw(offer)
        audit = {"action": "market.end", "target_type": "character", "target_id": offer.owner, "target_name": payload["name"], "detail": detail}
        return detail, audit

    async def _end_guild(self, payload, command):
        guild = self.server.world.guilds.all.get(payload["guild"])
        if guild is None:
            raise Refused("That guild is gone.")
        detail = {"guild": guild.name, "members": len(guild.members)}
        leader = guild.leader
        self.server.world.guilds.disband(guild)
        audit = {"action": "guild.end", "target_type": "character", "target_id": leader.id, "target_name": leader.name, "detail": detail}
        return detail, audit

    async def _improve(self, payload, command):
        actor = command.actor.username if command.actor else "server"
        done, player, session = await self._with_character(
            payload["character"],
            lambda player: staff.improve(
                self.server.world, player, payload["item_id"], payload["tier"], [tuple(e) for e in payload["enchants"]], actor,
                payload.get("craft"),
            ),
        )
        if not done["changed"]:
            return done, None
        self._note(session, f"A member of staff changed your {done['item']}.")
        return done, self._about(player, "players.edit", {"improved": done["item"], **done["changed"]})

    async def _take(self, payload, command):
        actor = command.actor.username if command.actor else "server"
        taken, player, session = await self._with_character(
            payload["character"], lambda player: staff.take(self.server.world, player, payload["item_id"], payload["quantity"], actor)
        )
        self._note(session, f"A member of staff took {taken['quantity']}x {taken['item']} from you.")
        return taken, self._about(player, "players.edit", {"took": taken})

    # ----------------------------------------------------- typed in the chat

    def typed(self, session, text: str) -> str:
        """Carries out a line that starts with a slash. Returns what to tell whoever typed it."""
        word, _, rest = text[1:].partition(" ")
        may = session.standing.staff.may
        allowed = {name: usage for name, (permission, usage) in TYPED.items() if may(permission)}
        name = word.lower()
        if not allowed:
            return "There are no commands. What you say does not need a slash."
        if name not in allowed:
            return f"You can use: {', '.join(allowed.values())}."
        try:
            return self._do(session, name, rest.strip())
        except Refused as refusal:
            return str(refusal)

    def _log(self, session, action: str, player=None, detail: dict | None = None, reason: str = "") -> None:
        about = self._about(player, action, detail or {}) if player else {"action": action, "detail": detail or {}}
        address = session.socket.remote_address if session.socket else None
        self._audits.append(
            {"actor_id": session.account_id, "actor_name": session.standing.username, "reason": reason, "ip": address and address[0], **about}
        )

    def _someone(self, session, text: str, lower_rank: bool = True):
        """A player in the game that this member of staff may act on, and what was typed after the name."""
        seen = {s.player.name: s for s in self.server.sessions.values() if not s.player.invisible or s is session}
        name, rest = staff.leading_name(text, seen)
        found = seen[name]
        if lower_rank and not session.standing.staff.outranks(found.standing.staff):
            raise Refused(f"You cannot do that to {name}, whose rank is not below yours.")
        return found, rest

    def _do(self, session, name: str, rest: str) -> str:
        world, me = self.server.world, session.player
        if name in MODES:
            on = name not in me.modes if rest.lower() not in ("on", "off") else rest.lower() == "on"
            if me.jailed:
                raise Refused("Not in jail.")
            world.set_mode(me, name, on)
            self._log(session, MODES[name], me, {name: on})
            return f"{name.capitalize()} is {'on' if on else 'off'}."

        if name == "goto":
            numbers = rest.replace(",", " ").split()
            if len(numbers) == 2 and all(n.isdecimal() and len(n) < 9 for n in numbers):
                x, y = map(int, numbers)
                if x >= SPAN or y >= SPAN:
                    raise Refused("That is outside the map.")
                x, y = me.x // SPAN * SPAN + x, me.y // SPAN * SPAN + y  # on the map they are on
            else:
                ways = {m.name: world.travel.way_into(slot) for slot, m in world.content.maps.items()}
                places = {name: way for name, way in ways.items() if way}
                places |= {c.name: (c.x, c.y) for c in (*world.npc_at.values(), *(m for m in world.monsters.values() if m.boss))}
                places |= {s.player.name: (s.player.x, s.player.y) for s in self.server.sessions.values() if not s.player.invisible}
                x, y = places[staff.leading_name(rest, places)[0]]
            spot = staff.move(world, me, x, y)
            self._log(session, "game.teleport", me, {"to": spot})
            return f"You are at {spot[1]}, {spot[2]}{spot[0] and f' on {spot[0]}'}."

        if name in ("bring", "town"):
            other, _ = self._someone(session, rest)
            before = world.where(other.player.x, other.player.y)
            spot = staff.move(world, other.player, *((me.x, me.y) if name == "bring" else other.player.town))
            self._note(other, "A member of staff moved you.")
            self._log(session, "players.move", other.player, {"position": [before, spot]})
            return f"{other.player.name} is at {spot[1]}, {spot[2]}{spot[0] and f' on {spot[0]}'}."

        if name == "kick":
            other, reason = self._someone(session, rest)
            if len(reason) < 3:
                raise Refused("Say why: /kick NAME REASON")
            if other.player.cpu:
                raise Refused(SWITCH)
            other.remove(f"You were removed from the game: {reason}")
            self._log(session, "players.punish", other.player, {"kicked": True}, reason)
            return f"{other.player.name} was kicked."

        if name == "announce":
            if not rest:
                raise Refused("Say what to announce.")
            self.server.announce(rest)
            self._log(session, "announce", detail={"text": rest})
            return "Everybody can read it now."

        if name == "raid":
            stop = rest.lower().startswith("stop ")
            raid = staff.find(world.raids.known, rest[5:] if stop else rest)
            done = self._run_raid(raid.key, "stop" if stop else "start", 0)
            self._log(session, "game.spawn", detail={"raid": raid.key, "result": done})
            return f"{raid.name}: {done}."

        if name == "echo":
            kind = staff.find(world.content.monsters, rest)
            if kind.boss:
                raise Refused("Bosses leave no echo.")
            if not world.echoes.leave(kind, me.x, me.y):
                raise Refused("There is an echo too close already.")
            self._log(session, "game.spawn", detail={"echo": kind.name, "at": world.where(me.x, me.y)})
            return f"An echo of {kind.name} appeared. Step off it and on again to wake it."

        first, _, others = rest.partition(" ")
        quantity, wanted = (int(first), others) if first.isdecimal() and len(first) <= 6 and others else (1, rest)
        if name == "item":
            given = staff.give(world, me, wanted, max(1, quantity), True, session.standing.username)
            self._log(session, "items.test", me, {"gave": given})
            return f"You got {given['quantity']}x {given['item']} to test with."
        strain = next((s for s in world.content.strains if wanted.lower().startswith(f"{s.name.lower()} ")), None)
        kind = staff.find(world.content.monsters, wanted[len(strain.name) :] if strain else wanted)
        if strain and kind.boss:
            raise Refused(f"A boss cannot be {strain.name.lower()}.")
        amount = world.conjure(kind, me.x, me.y, min(max(1, quantity), staff.MOST_MONSTERS), strain)
        shown = f"{strain.name} {kind.name}" if strain else kind.name
        if not amount:
            raise Refused("There is no room here. Monsters cannot appear in a safe zone.")
        self._log(session, "game.spawn", detail={"monster": shown, "amount": amount, "at": world.where(me.x, me.y)})
        return f"{amount}x {shown} appeared."
