"""Guilds: lasting groups with a name, a tag and ranks.

They are all in memory, with every member, whether in the game or not. A guild
that changed is stored as a whole through the journal, together with the gold
it was founded with.
"""

import re
from dataclasses import dataclass, field

from . import items
from . import protocol as p
from .creatures import Player, no_answer
from .words import coins

FOUNDING_LEVEL = 20
FOUNDING_PRICE = 10_000
MOST_MEMBERS = 100
MOST_INVITES = 50  # that wait for an answer, for one guild
MEMBER, OFFICER, LEADER = range(3)
RANKS = ("member", "officer", "leader")
NAME = re.compile(r"[A-Za-z]+(?: [A-Za-z]+){0,4}")
TAG = re.compile(r"[A-Z0-9]{2,4}")
# As for the names of characters, so that no guild looks official.
RESERVED = re.compile(r"\b(admin|god|gm|cm|gamemaster|moderator|tutor|system|server|support|staff)\b", re.IGNORECASE)


@dataclass(slots=True, eq=False)
class Member:
    id: int  # the character
    name: str
    level: int
    rank: int = MEMBER


@dataclass(slots=True, eq=False)
class Guild:
    id: int
    name: str
    tag: str
    notice: str = ""  # what every member reads first
    members: dict[int, Member] = field(default_factory=dict)
    invited: dict[int, str] = field(default_factory=dict)  # characters by id, until they answer or the server restarts

    @property
    def leader(self) -> Member:
        return next(member for member in self.members.values() if member.rank == LEADER)


class Guilds:
    def __init__(self, world):
        self.world = world
        self.all: dict[int, Guild] = {}
        self.of: dict[int, Guild] = {}  # by character
        self._next_id = 1

    def load(self, guilds: list[Guild]) -> None:
        self.all = {guild.id: guild for guild in guilds}
        self.of = {member: guild for guild in guilds for member in guild.members}
        self._next_id = 1 + max(self.all, default=0)

    # ------------------------------------------------------------- bookkeeping

    def online(self, guild: Guild) -> list[Player]:
        return [self.world.players[i] for i in guild.members if i in self.world.players]

    def _changed(self, guild: Guild, store: bool = True) -> None:
        if store:
            self.world.journal.guild(guild)
        for player in self.online(guild):
            player.guild_changed = True

    def _tell(self, guild: Guild, text: str) -> None:
        for player in self.online(guild):
            player.events.append((p.E_NOTE, text))

    def _set_tag(self, character: int, tag: str) -> None:
        if player := self.world.players.get(character):
            player.guild_tag, player.guild_changed = tag, True
            self.world.redraw(player)

    def arrived(self, player: Player) -> None:
        """Call before they are shown to anybody."""
        guild = self.of.get(player.id)
        player.guild_tag = guild.tag if guild else ""
        player.guild_changed = guild is not None or any(player.id in other.invited for other in self.all.values())
        if guild:
            me = guild.members[player.id]
            me.name, me.level = player.name, player.level
            self._changed(guild, store=False)

    def left(self, player: Player) -> None:
        if guild := self.of.get(player.id):
            guild.members[player.id].level = player.level
            self._changed(guild, store=False)

    # ----------------------------------------------------------- what players do

    def act(self, me: Player, action: str, a, b) -> str | None:
        """One request from the guild window. `a` and `b` depend on the action, and may be anything."""
        guild = self.of.get(me.id)
        match action, a, b:
            case "found", str(), str():
                return self._found(me, a, b)
            case "accept", int(), _:
                return self._accept(me, a)
            case "decline", int(), _:
                if invitation := self.all.get(a):
                    invitation.invited.pop(me.id, None)
                me.guild_changed = True
                return None
        if guild is None:
            return "You are not in a guild."
        mine = guild.members[me.id]
        match action, a, b:
            case "leave", _, _:
                return self._leave(me, guild, mine)
            case "invite", str(), _:
                return self._invite(me, guild, mine, a)
            case "notice", str(), _:
                if mine.rank < OFFICER:
                    return "Only officers can do that."
                guild.notice = " ".join("".join(c if c.isprintable() else " " for c in a).split())[:300]
                self._changed(guild)
                return None
            case "kick" | "rank" | "lead", int(), _:
                other = guild.members.get(a)
                if other is None or other is mine:
                    return "They are not in your guild."
                if action == "kick":
                    return self._kick(guild, mine, other)
                if mine.rank < LEADER:
                    return "Only the leader can do that."
                if action == "lead":
                    mine.rank, other.rank = OFFICER, LEADER
                    self._tell(guild, f"{other.name} leads {guild.name} now.")
                elif b in (MEMBER, OFFICER) and b is not True and b is not False:
                    other.rank = b
                    self._tell(guild, f"{other.name} is {'an officer' if b else 'a member'} of {guild.name} now.")
                else:
                    return "There is no such rank."
                self._changed(guild)
                return None
        return "That is not possible."

    def _found(self, me: Player, name: str, tag: str) -> str | None:
        name, tag = " ".join(name.split()), tag.strip().upper()
        if me.id in self.of:
            return "Leave your guild first."
        if me.level < FOUNDING_LEVEL:
            return f"You need level {FOUNDING_LEVEL} to found a guild."
        if not 3 <= len(name) <= 30 or not NAME.fullmatch(name):
            return "A guild's name has 3 to 30 letters, with single spaces."
        if not TAG.fullmatch(tag):
            return "A tag has 2 to 4 letters or digits."
        if RESERVED.search(name) or RESERVED.search(tag):
            return "That name is reserved."
        for other in self.all.values():
            if other.name.lower() == name.lower():
                return "There already is a guild with that name."
            if other.tag == tag:
                return "Another guild has that tag."
        if me.trade:
            return "Finish your trade first."
        if me.gold < FOUNDING_PRICE:
            return f"Founding a guild costs {coins(FOUNDING_PRICE)}, and you carry {coins(me.gold)}."
        items.change_gold(self.world, me, -FOUNDING_PRICE, "GUILD", self.world.journal.operation())
        guild = Guild(self._next_id, name, tag, members={me.id: Member(me.id, me.name, me.level, LEADER)})
        self._next_id += 1
        self.all[guild.id] = self.of[me.id] = guild
        self._forget_invitations(me.id)
        self._set_tag(me.id, tag)
        self._changed(guild)
        self._tell(guild, f"You founded {name}.")
        return None

    def _forget_invitations(self, character: int) -> None:
        for guild in self.all.values():
            guild.invited.pop(character, None)

    def _invite(self, me: Player, guild: Guild, mine: Member, name: str) -> str | None:
        if mine.rank < OFFICER:
            return "Only officers can do that."
        other = next((q for q in self.world.players.values() if q.name.lower() == name.strip().lower() and not q.invisible), None)
        if other is None:
            return "They are not in the game."
        if other.cpu:
            return no_answer(other)
        if other.id in self.of:
            return f"{other.name} is already in a guild."
        if other.id in guild.invited:
            return f"You have already asked {other.name}."
        if len(guild.members) >= MOST_MEMBERS or len(guild.invited) >= MOST_INVITES:
            return "Your guild is full."
        guild.invited[other.id] = me.name
        other.guild_changed = True
        other.events.append((p.E_NOTE, f"{me.name} invites you to join the guild {guild.name}. Open the guild window to answer."))
        me.events.append((p.E_NOTE, f"You asked {other.name} to join {guild.name}."))
        return None

    def _accept(self, me: Player, guild_id: int) -> str | None:
        guild = self.all.get(guild_id)
        if me.id in self.of:
            return "Leave your guild first."
        if guild is None or me.id not in guild.invited:
            return "That invitation is no longer open."
        if len(guild.members) >= MOST_MEMBERS:
            return "That guild is full."
        self._forget_invitations(me.id)
        guild.members[me.id] = Member(me.id, me.name, me.level)
        self.of[me.id] = guild
        self._set_tag(me.id, guild.tag)
        self._changed(guild)
        self._tell(guild, f"{me.name} joined {guild.name}.")
        return None

    def _leave(self, me: Player, guild: Guild, mine: Member) -> str | None:
        if mine.rank == LEADER and len(guild.members) > 1:
            return "Choose another leader first."
        self._tell(guild, f"{me.name} left {guild.name}.")
        self._drop(guild, mine)
        return None

    def _kick(self, guild: Guild, mine: Member, other: Member) -> str | None:
        if mine.rank < OFFICER or mine.rank <= other.rank:
            return "You cannot remove them."
        self._tell(guild, f"{other.name} was removed from {guild.name}.")
        self._drop(guild, other)
        return None

    def _drop(self, guild: Guild, member: Member) -> None:
        del guild.members[member.id], self.of[member.id]
        if not guild.members:
            del self.all[guild.id]
            for character in guild.invited:
                if player := self.world.players.get(character):
                    player.guild_changed = True
        self._set_tag(member.id, "")
        self._changed(guild)

    def disband(self, guild: Guild) -> None:
        self._tell(guild, f"{guild.name} was disbanded by staff.")
        for member in sorted(guild.members.values(), key=lambda member: member.rank):
            self._drop(guild, member)

    # ------------------------------------------------------------------- output

    def describe(self, me: Player) -> dict:
        guild = self.of.get(me.id)
        found = {"guild": None, "invitations": [(g.id, g.name, g.tag, g.invited[me.id]) for g in self.all.values() if me.id in g.invited]}
        if guild:
            here = {player.id: player for player in self.online(guild) if not player.invisible or player is me}
            found["guild"] = {
                "id": guild.id, "name": guild.name, "tag": guild.tag, "notice": guild.notice, "rank": guild.members[me.id].rank,
                "members": [
                    (m.id, m.name, here[m.id].level if m.id in here else m.level, m.rank, m.id in here)
                    for m in sorted(guild.members.values(), key=lambda m: (-m.rank, m.name))
                ],
            }  # fmt: skip
        return found
