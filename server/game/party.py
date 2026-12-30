"""Groups of players who enter a dungeon together and share the credit for what they kill.

Usually everybody earns experience for the damage they deal. If the leader
turns on sharing, all earn the same instead, and more of it the more different
classes they are. That needs levels that are not too far apart, everybody close
to the leader, and nobody who only watches.
"""

from . import bosses
from . import protocol as p
from .creatures import VIEW_X, VIEW_Y, Monster, Player, no_answer
from .tilemap import SPAN

MOST_MEMBERS = 6  # one of every class
INVITE_SECONDS = 30
SHARE_RANGE = 30  # tiles from the leader, also on the floor above or below
ACTIVE_SECONDS = 120  # for so long somebody counts as taking part after a blow or after healing another member
BONUS = {1: 20, 2: 35, 3: 70}  # percent more experience for all who share it, by how many classes they are
MOST_BONUS = 100  # with four or more
LEAST_XP = 20  # what a monster has to be worth for that
FLOORS = ("STAIRS", "HOLE", "LADDER", "ROPE")


def gap(world, a: Player, b: Player) -> float:
    """Tiles between two players. From one floor to the next that is the way over the stairs; further away it has no end."""
    if (a.x // SPAN, a.y // SPAN) == (b.x // SPAN, b.y // SPAN):
        return max(abs(a.x - b.x), abs(a.y - b.y))
    here, there = (a.x, a.y % SPAN), (b.x, b.y % SPAN)
    best = float("inf")
    for link in world.content.links:
        if link.kind in FLOORS:
            for one, other in ((link.at, link.to), (link.to, link.at)):
                if one[0] // SPAN == here[0] // SPAN and other[0] // SPAN == there[0] // SPAN != here[0] // SPAN:
                    best = min(best, max(abs(one[0] - here[0]), abs(one[1] - here[1])) + max(abs(other[0] - there[0]), abs(other[1] - there[1])))
    return best


class Party:
    def __init__(self, world, first: Player):
        self.world = world
        self.members: list[Player] = [first]  # the first one leads
        first.party = self
        self.sent: dict = {}
        self.shared = False
        self.hunts: dict = {}  # hunt.Tally by player id, also of those who have left
        self.since = 0.0  # when the first of them began

    def describe(self) -> list[tuple]:
        """Id, name, level and health in thousandths, the leader first."""
        return [(m.id, m.name, m.level, m.health_permille()) for m in self.members]

    def sharing(self) -> str:
        """Why experience is not shared, "" if it is."""
        if not self.shared:
            return "Everybody earns experience for the damage they deal."
        levels = [member.level for member in self.members]
        if min(levels) * 3 < max(levels) * 2:
            return f"Sharing needs level {-(-max(levels) * 2 // 3)} or higher, because {max(self.members, key=lambda m: m.level).name} is level {max(levels)}."
        leader = self.members[0]
        if lost := [member.name for member in self.members if gap(self.world, leader, member) > SHARE_RANGE]:
            return f"Sharing needs everybody within {SHARE_RANGE} tiles of {leader.name}. Too far away: {', '.join(lost)}."
        if idle := [member.name for member in self.members if self.world.now - member.active_at > ACTIVE_SECONDS]:
            return f"Sharing waits until everybody has hit a monster or healed another member. Missing: {', '.join(idle)}."
        return ""

    def bonus(self) -> int:
        """Percent more experience while it is shared. Higher classes count as the one they come from."""
        lines: list[frozenset] = []
        for member in self.members:
            line = member.vocation.line | {member.vocation.key}
            if not any(line & other for other in lines):
                lines.append(line)
        return BONUS.get(len(lines), MOST_BONUS)

    def summary(self) -> dict:
        return {"members": self.describe(), "shared": self.shared, "problem": self.sharing(), "bonus": self.bonus()}

    def tell(self, text: str) -> None:
        for member in self.members:
            member.events.append((p.E_NOTE, text))

    def changed(self) -> None:
        self.sent = self.summary()
        for member in self.members:
            member.party_changed = member.hunt_changed = True

    def refresh(self) -> None:
        """Call now and then: tells everybody how the others are doing."""
        if self.summary() != self.sent:
            self.changed()


def ask(world, me: Player, player_id: int) -> str | None:
    """Invite somebody, or join them if they have invited you."""
    other = world.players.get(player_id)
    if other is None or other is me or other.invisible:
        return "They are not in the game."
    if other.cpu:
        return no_answer(other)
    if me.party and other in me.party.members:
        return f"{other.name} is already in your group."
    if world.now < me.invited.pop(other.id, 0.0):
        if me.party:
            return "Leave your group first."
        group = other.party or Party(world, other)
        if len(group.members) >= MOST_MEMBERS:
            return "That group is full."
        join(group, me)
        return None
    if other not in me.known:
        return "They are too far away."
    if me.party and len(me.party.members) >= MOST_MEMBERS:
        return "Your group is full."
    if me.party and me.party.members[0] is not me:
        return "Only the leader can invite others."
    if other.party:
        return f"{other.name} is in another group."
    if world.now < other.invited.get(me.id, 0.0):
        return f"You have already asked {other.name}."
    other.invited[me.id] = world.now + INVITE_SECONDS
    other.events.append((p.E_INVITED, me.id, me.name))
    me.events.append((p.E_NOTE, f"You asked {other.name} to join your group."))
    return None


def join(group: Party, me: Player) -> None:
    group.members.append(me)
    me.party = group
    group.tell(f"{me.name} joined the group.")
    group.changed()


def act(world, me: Player, action: str, player_id: int) -> str | None:
    """What only the leader can do."""
    group = me.party
    if group is None:
        return "You are not in a group."
    if group.members[0] is not me:
        return "Only the leader can do that."
    if action == "share":
        if not group.shared and world.now < me.combat_until:
            return "Not while you are fighting."
        group.shared = not group.shared
        group.tell((group.sharing() or f"Experience is shared now, with {group.bonus()}% more for everybody.") if group.shared else "Everybody earns their own experience now.")
        group.changed()
        return None
    other = next((member for member in group.members if member.id == player_id), None)
    if other is None or other is me:
        return "They are not in your group."
    if action == "lead":
        group.members.remove(other)
        group.members.insert(0, other)
        group.tell(f"{other.name} leads the group now.")
        group.changed()
    elif action == "kick":
        other.events.append((p.E_NOTE, "You were removed from the group."))
        leave(other)
    return None


def leave(me: Player) -> None:
    group = me.party
    if group is None:
        return
    group.members.remove(me)
    me.party, me.party_changed, me.hunt_changed = None, True, True
    if len(group.members) == 1:
        last = group.members.pop()
        last.party, last.party_changed, last.hunt_changed = None, True, True
        last.events.append((p.E_NOTE, f"{me.name} left. The group is no more."))
    else:
        group.tell(f"{me.name} left the group.")
        group.changed()


def earnings(world, monster: Monster) -> list[tuple[Player, float]]:
    """How a monster's experience is split between everybody who fought it, as (player, part of it)."""
    worked = monster.threat
    if monster.boss:  # healing and holding out count there as well
        worked = {player_id: share for player_id, _, share in bosses.shares(world, monster)}
    total = sum(worked.values())
    parts: dict[Player, float] = {}
    pots: dict[Party, float] = {}
    sharing: dict[Party, bool] = {}
    for player_id, damage in worked.items():
        if player := world.players.get(player_id):
            group = player.party
            if group and group not in sharing:
                sharing[group] = not group.sharing()
            if group and sharing[group]:
                pots[group] = pots.get(group, 0) + damage / total
            else:
                parts[player] = parts.get(player, 0) + damage / total
    for group, share in pots.items():
        more = 1 + group.bonus() / 100 if monster.kind.xp >= LEAST_XP else 1
        for member in group.members:
            parts[member] = parts.get(member, 0) + share * more / len(group.members)
    return list(parts.items())


def helpers(world, monster: Monster) -> set[Player]:
    """Everybody who fought a monster, and the members of their groups who are close by."""
    fighters = {world.players[i] for i in (monster.merits if monster.boss else monster.threat) if i in world.players}
    near = {
        member for fighter in fighters if fighter.party for member in fighter.party.members
        if abs(member.x - monster.x) <= VIEW_X and abs(member.y - monster.y) <= VIEW_Y
    }  # fmt: skip
    return fighters | near
