"""Who may do what. The table lives in code, so nobody can widen it from the admin panel."""

from dataclasses import dataclass

PERMISSIONS = {
    "wiki.read": "Read the wiki",
    "server.view": "See how the server is doing",
    "server.manage": "Save everyone, restart the server, make backups",
    "announce": "Send a message to everyone",
    "rates.edit": "Change rates and run events",
    "players.view": "Look up players",
    "players.private": "See email addresses, IP addresses and logins",
    "players.punish": "Kick, mute, jail and ban",
    "players.move": "Move players",
    "players.edit": "Change characters, their items and their gold",
    "players.override_cap": "Raise attributes past the cap of 3000",
    "items.test": "Give out test items",
    "crowns.edit": "Give and take crowns, the currency of the store, and VIP points",
    "reports.handle": "Handle reports from players",
    "logs.view": "Read the staff, item, gold and chat logs",
    "roles.manage": "Give and take staff roles",
    "content.edit": "Edit the map, classes, monsters and items",
    "game.teleport": "Teleport in the game",
    "game.ghost": "Be invisible and walk through walls in the game",
    "game.god": "Be invulnerable, cast for free and kill at a stroke",
    "game.spawn": "Make monsters, bosses and raids appear",
}


@dataclass(frozen=True, slots=True)
class Role:
    name: str
    title: str  # shown next to their name in the game, "" for none
    rank: int  # staff cannot act on anyone of the same or a higher rank
    permissions: frozenset[str]


def _role(name: str, title: str, rank: int, *permissions: str) -> Role:
    return Role(name, title, rank, frozenset(permissions))


ROLES = {
    "EDITOR": _role("Content editor", "", 10, "wiki.read", "content.edit"),
    "TUTOR": _role("Tutor", "Tutor", 20, "wiki.read", "players.view", "reports.handle"),
    "CM": _role(
        "Community manager", "CM", 30, "wiki.read", "server.view", "announce", "rates.edit", "players.view", "reports.handle",
        "game.teleport", "game.spawn",
    ),
    "GM": _role(
        "Game master", "GM", 40, "wiki.read", "server.view", "announce", "players.view", "players.private", "players.punish",
        "players.move", "items.test", "reports.handle", "logs.view", "game.teleport", "game.ghost",
    ),
    "GOD": _role("God", "GOD", 100, *PERMISSIONS),
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Staff:
    """What somebody may do with all their roles together."""

    roles: tuple[str, ...] = ()
    rank: int = 0
    title: str = ""
    permissions: frozenset[str] = frozenset()

    def may(self, permission: str) -> bool:
        return permission in self.permissions

    def outranks(self, other: "Staff") -> bool:
        return self.rank > other.rank


def combine(keys) -> Staff:
    held = sorted((key for key in keys if key in ROLES), key=lambda key: -ROLES[key].rank)
    if not held:
        return Staff()
    return Staff(
        tuple(held),
        ROLES[held[0]].rank,
        next((ROLES[key].title for key in held if ROLES[key].title), ""),
        frozenset().union(*(ROLES[key].permissions for key in held)),
    )
