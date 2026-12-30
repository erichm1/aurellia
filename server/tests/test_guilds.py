"""Guilds, groups with a leader, and the chat channels."""

import asyncio
from dataclasses import replace

import pytest
from asgiref.sync import sync_to_async

from apps.characters.models import Character, Guild, GuildMember
from apps.items.models import CrownLedger, MarketOffer, MarketParcel
from apps.liveops.models import ChatMessage
from apps.staff.models import AuditLog
from game import guild as guilds
from game import combat, items, party
from game import protocol as p
from game.content import LinkDef
from game.tilemap import SPAN
from tests.helpers import FIGHTER, add_monster, events, make_plane, make_player, make_world
from tests.test_game_server import enter, let_go_of_the_database, running_server  # noqa: F401
from tests.test_staff_game import WHY, cast, panel, up  # noqa: F401

db = sync_to_async


def people(*levels, gold=20_000):
    world = make_world()
    found = [make_player(n, 10 + n, 10, gold=gold) for n in range(1, len(levels) + 1)]
    for me, me.level in zip(found, levels):  # noqa: B020
        world.add(me)
    return world, *found


def test_a_guild():
    world, a, b, c, d = people(30, 5, 5, 5)
    act = world.guilds.act
    assert "level 20" in act(b, "found", "Iron Wolves", "IW") and "not in a guild" in act(a, "leave", 0, 0)
    for name, tag in (("ab", "AB"), ("Iron  Wolves!", "IW"), ("x" * 31, "IW"), ("Iron Wolves", "I"), ("Iron Wolves", "I W"), ("The Staff", "TS"), ("Iron", "GM")):
        assert act(a, "found", name, tag), (name, tag)
    assert a.gold == 20_000
    assert act(a, "found", " Iron  Wolves ", "iw") is None and a.gold == 10_000 and a.describe()["guild"] == "IW"
    assert "Leave your guild" in act(a, "found", "Other", "OT")
    guild = world.guilds.of[1]
    d.level = 30
    assert "with that name" in act(d, "found", "iron wolves", "XX") and "that tag" in act(d, "found", "Other", "IW")

    assert "Only officers" in act(b, "invite", "P3", 0) if b.id in world.guilds.of else "not in a guild" in act(b, "invite", "P3", 0)
    assert "not in the game" in act(a, "invite", "Nobody", 0)
    assert act(a, "invite", "p2", 0) is None and act(a, "invite", "P3", 0) is None and "already asked" in act(a, "invite", "P2", 0)
    assert world.guilds.describe(b)["invitations"] == [(guild.id, "Iron Wolves", "IW", "P1")]
    assert act(b, "accept", guild.id, 0) is None and "no longer open" in act(d, "accept", guild.id, 0)
    assert act(c, "decline", guild.id, 0) is None and "no longer open" in act(c, "accept", guild.id, 0)
    act(a, "invite", "P3", 0)
    act(c, "accept", guild.id, 0)

    assert "Only officers" in act(b, "notice", "hi", 0) and "cannot remove" in act(b, "kick", 3, 0) and "Only the leader" in act(b, "rank", 3, 1)
    assert act(a, "rank", 2, 1) is None and act(b, "notice", " Meet\nat noon ", 0) is None and guild.notice == "Meet at noon"
    assert "no such rank" in act(a, "rank", 2, 2) and "no such rank" in act(a, "rank", 2, True)
    assert "cannot remove" in act(b, "kick", 1, 0) and "not in your guild" in act(a, "kick", 99, 0) and "not in your guild" in act(a, "kick", 1, 0)
    world.remove(c)
    view = world.guilds.describe(b)["guild"]
    assert view["rank"] == 1 and view["members"] == [(1, "P1", 30, 2, True), (2, "P2", 5, 1, True), (3, "P3", 5, 0, False)]
    assert act(b, "kick", 3, 0) is None and 3 not in world.guilds.of  # also when they are away
    assert "another leader" in act(a, "leave", 0, 0) and act(a, "lead", 2, 0) is None and guild.leader.id == 2
    assert act(a, "leave", 0, 0) is None and "guild" not in a.describe()
    assert act(b, "leave", 0, 0) is None and not world.guilds.all and not world.guilds.of
    for strange in (("kick", "x", 0), ("found", 5, 5), ("nonsense", 1, 1), ("rank", 1, "x"), ("accept", "x", 0)):
        assert act(a, *strange)
    [row] = world.journal.take(0.0).guilds
    assert row[0] == guild.id and row[4] == []


def test_who_leads_a_group():
    world, a, b, c, d = people(10, 10, 10, 10)
    for other in (b, c):
        party.ask(world, a, other.id)
        party.ask(world, other, a.id)
    assert "Only the leader" in party.ask(world, b, d.id) and "Only the leader" in party.act(world, b, "kick", 3)
    assert "not in a group" in party.act(world, d, "share", 0) and "not in your group" in party.act(world, a, "kick", 4)
    assert "not in your group" in party.act(world, a, "kick", 1)
    assert party.act(world, a, "lead", 2) is None and [m.id for m in b.party.members] == [2, 1, 3]
    assert party.act(world, b, "kick", 3) is None and c.party is None and "removed" in str(c.events)
    assert party.act(world, b, "kick", 1) is None and a.party is b.party is None


def test_shared_experience():
    world, a, b, c = people(30, 30, 30)
    for other in (b, c):
        party.ask(world, a, other.id)
        party.ask(world, other, a.id)
    monster = add_monster(world, 15, 15, xp=300)
    monster.threat = {1: 100, 2: 300}
    split = lambda: {q.id: round(part, 4) for q, part in party.earnings(world, monster)}  # noqa: E731
    assert split() == {1: 0.25, 2: 0.75}
    a.combat_until = world.now + 5
    assert party.act(world, a, "share", 0) == "Not while you are fighting." and not a.party.shared
    a.combat_until = 0
    party.act(world, a, "share", 0)
    assert "Missing: P1, P2, P3" in events(b, p.E_NOTE)[-1][0] and split() == {1: 0.25, 2: 0.75}
    combat.hurt_monster(world, add_monster(world, 14, 14, hp=10_000), 5, "FIRE", a)
    combat.hurt_monster(world, add_monster(world, 14, 15, hp=10_000), 5, "FIRE", b)
    assert "Missing: P3" in a.party.sharing()
    c.hp -= 5
    combat.heal(world, c, 1, c)
    assert "Missing: P3" in a.party.sharing()  # healing yourself is not enough
    b.hp -= 5
    combat.heal(world, b, 5, c)
    party.act(world, a, "share", 0)
    a.combat_until = 0
    party.act(world, a, "share", 0)
    assert "shared now, with 20% more" in events(b, p.E_NOTE)[-1][0]
    assert split() == {1: 0.4, 2: 0.4, 3: 0.4}  # a third each, and a fifth more, also for who did not fight this one
    world.now += party.ACTIVE_SECONDS + 1
    assert "Missing" in a.party.sharing()
    for one in (a, b, c):
        one.active_at = world.now
    poor = add_monster(world, 16, 16, xp=19)
    poor.threat = {1: 5}
    assert {q.id: round(part, 4) for q, part in party.earnings(world, poor)} == {1: 0.3333, 2: 0.3333, 3: 0.3333}  # too little for a bonus
    c.x = a.x + 31
    assert "Too far away: P3" in a.party.sharing() and split() == {1: 0.25, 2: 0.75}  # then nobody shares
    c.x = a.x + 30
    assert not a.party.sharing()
    c.level = 10
    assert "level 20 or higher" in a.party.sharing() and split() == {1: 0.25, 2: 0.75}
    party.act(world, a, "share", 0)
    a.combat_until = 0
    party.act(world, a, "share", 0)
    assert "level 20" in events(b, p.E_NOTE)[-1][0]  # not that it is shared
    party.leave(c)
    d = make_player(9, 16, 15)
    world.add(d)
    monster.threat[9] = 400
    assert split() == {1: 0.3, 2: 0.3, 9: 0.5}  # strangers keep what they earned
    before = d.xp
    monster.hp = 1
    combat.hurt_monster(world, monster, 50, "FIRE", d)
    assert d.xp > before


def test_the_bonus_for_different_classes():
    line = lambda *keys: replace(FIGHTER, key=keys[-1], line=frozenset(keys))  # noqa: E731
    knight, paladin, archer, mage, monk = line("vanguard", "knight"), line("vanguard", "paladin"), line("ranger"), line("arcanist"), line("monk")
    for classes, percent in (((knight, knight), 20), ((knight, paladin), 20), ((knight, archer), 35), ((knight, archer, mage), 70), ((knight, archer, mage, paladin), 70), ((knight, archer, mage, monk), 100), ((knight, archer, mage, monk, line("warden")), 100)):
        world, *members = people(*[30] * len(classes))
        group = party.Party(world, members[0])
        for member in members[1:]:
            party.join(group, member)
        for member, member.vocation in zip(members, classes, strict=True):
            member.active_at = world.now
        group.shared = True
        monster = add_monster(world, 15, 15, xp=300)
        monster.threat = {1: 100}
        assert group.summary()["bonus"] == percent and not group.sharing()
        assert sum(part for _, part in party.earnings(world, monster)) == pytest.approx(1 + percent / 100)


def test_one_floor_up_or_down_counts_as_close():
    stairs = LinkDef("STAIRS", (10, 10), (SPAN + 20, 20))
    portal = LinkDef("PORTAL", (12, 10), (2 * SPAN + 5, 5))
    world = make_plane(None, None, None, links=[stairs, portal])
    a, b = make_player(1, 5, 10), make_player(2, SPAN + 20, 30)
    assert party.gap(world, a, b) == party.gap(world, b, a) == 5 + 10
    b.x, b.y = 2 * SPAN + 5, 6
    assert party.gap(world, a, b) == float("inf")  # that is somewhere else



@pytest.mark.django_db(transaction=True)
async def test_channels(make_account, make_character, enter, unused_tcp_port):  # noqa: F811
    a, b, c = [await db(make_character)(await db(make_account)(name.lower()), name, x=48 + n) for n, name in enumerate(("Aldric", "Brina", "Corin"))]
    async with running_server(unused_tcp_port) as server:
        one, two, three = await enter(a), await enter(b), await enter(c)
        world = server.world
        first, second = world.players[a.pk], world.players[b.pk]
        await one.send(p.C_CHAT, p.CHAT_PARTY, "hello?")
        assert await one.until(p.S_NOTICE, lambda text: "appeared" not in text) == ["You are not in a group."]
        await one.send(p.C_CHAT, p.CHAT_GUILD, "hello?")
        assert await one.until(p.S_NOTICE, lambda text: "appeared" not in text) == ["You are not in a guild."]
        party.ask(world, first, b.pk)
        party.ask(world, second, a.pk)
        first.level = 20
        items.change_gold(world, first, 10_000, "LOOT", "op")
        await one.send(p.C_GUILD, "found", "Iron Wolves", "IW")
        await one.until(p.S_STATE, lambda s: (s.get("u") or {}).get("guild"))
        await one.send(p.C_GUILD, "invite", "Brina", 0)
        [state] = await two.until(p.S_STATE, lambda s: s.get("u"))
        await two.send(p.C_GUILD, "accept", state["u"]["invitations"][0][0], 0)
        await one.until(p.S_STATE, lambda s: len(((s.get("u") or {}).get("guild") or {}).get("members", ())) == 2)

        await one.send(p.C_CHAT, p.CHAT_PARTY, "to the group")
        assert await two.until(p.S_CHAT) == [p.CHAT_PARTY, a.pk, "Aldric", "to the group", "", ""]
        await two.send(p.C_CHAT, p.CHAT_GUILD, "to the guild")
        assert await one.until(p.S_CHAT, lambda *line: line[1] == b.pk) == [p.CHAT_GUILD, b.pk, "Brina", "to the guild", "", ""]
        await two.send(p.C_WHISPER, "aldric", "only  you")
        expected = [p.CHAT_PRIVATE, b.pk, "Brina", "only you", "", "Aldric"]
        assert await one.until(p.S_CHAT) == expected
        assert await two.until(p.S_CHAT, lambda *line: line[0] == p.CHAT_PRIVATE) == expected
        await two.send(p.C_WHISPER, "Nobody", "hi")
        assert await two.until(p.S_NOTICE) == ["They are not in the game."]
        await one.send(p.C_CHAT, p.CHAT_TRADE, "selling gems")
        assert await three.until(p.S_CHAT) == [p.CHAT_TRADE, a.pk, "Aldric", "selling gems", "", ""]  # the first thing they hear
        first.modes.add("ghost")
        await three.send(p.C_WHISPER, "Aldric", "are you there")
        assert await three.until(p.S_NOTICE) == ["They are not in the game."]
    said = await db(lambda: list(ChatMessage.objects.order_by("id").values_list("channel", "to_name")))()
    assert said == [(p.CHAT_PARTY, ""), (p.CHAT_GUILD, ""), (p.CHAT_PRIVATE, "Aldric"), (p.CHAT_TRADE, "")]


@pytest.mark.django_db(transaction=True)
async def test_guilds_and_offers_outlive_the_server(cast, panel, api_for, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        client = await enter(player)
        world = server.world
        me = world.players[player.pk]
        me.level = 25
        items.change_gold(world, me, 30_000, "LOOT", "op")
        await client.send(p.C_GUILD, "found", "Iron Wolves", "IW")
        await client.until(p.S_STATE, lambda s: (s.get("u") or {}).get("guild"))
        me.x, me.y = next(iter(world.tiles.depots))
        assert world.market.offer(me, True, "diamond", 0, 2, 500) is None
        assert world.market.offer(me, False, "small_health_potion", 0, 4, 5) is None
        world.market.withdraw(next(o for o in world.market.offers.values() if o.buying))
    assert await db(GuildMember.objects.filter(character=player.pk, rank=guilds.LEADER).count)() == 1
    assert await db(lambda: [(o.quantity, o.buying) for o in MarketOffer.objects.all()])() == [(4, False)]
    assert await db(MarketParcel.objects.count)() == 1
    gold = (await db(Character.objects.get)(pk=player.pk)).gold

    async with running_server(unused_tcp_port) as server:
        await up(server)
        world = server.world
        assert world.guilds.of[player.pk].tag == "IW" and len(world.market.offers) == len(world.market.parcels) == 1
        remove = await db(lambda: api_for(player.account).delete(f"/api/characters/{player.pk}"))()
        assert remove.status_code == 409
        # Staff: crowns also for somebody who is away, offers and guilds
        await panel(gm, "post", f"characters/{player.pk}/crowns", WHY | {"amount": 5}, 403)
        assert (await panel(god, "post", f"characters/{player.pk}/crowns", WHY | {"amount": 500}))["result"]["crowns"] == 500
        await panel(god, "post", f"characters/{player.pk}/crowns", WHY | {"amount": -501}, 409)
        assert (await panel(god, "get", f"characters/{player.pk}"))["crowns"] == 500
        [offer] = await panel(gm, "get", "market")
        await panel(god, "delete", f"market/{offer['id']}", WHY)
        await asyncio.sleep(0.6)
        await panel(god, "delete", f"market/{offer['id']}", WHY, 404)
        [found] = await panel(gm, "get", "guilds")
        assert (found["name"], found["members"], found["leader"]) == ("Iron Wolves", 1, "Aldric")
        assert (await panel(gm, "delete", f"guilds/{found['id']}", WHY))["result"]["members"] == 1
        assert not world.guilds.all and not world.market.offers
        client = await enter(player)
        await client.until(p.S_STATE, lambda s: s.get("w") == [gold, 0, 500])
        await asyncio.sleep(0.5)
    assert not await db(Guild.objects.exists)() and not await db(MarketOffer.objects.exists)()
    assert await db(lambda: [(row.delta, row.balance) for row in CrownLedger.objects.all()])() == [(500, 500)]
    actions = await db(lambda: list(AuditLog.objects.order_by("id").values_list("action", "target_name")))()
    assert actions == [("crowns.edit", "Aldric"), ("market.end", "Aldric"), ("guild.end", "Aldric")]
