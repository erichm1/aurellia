"""Achievements of characters and accounts, and the VIP levels they lead to."""

import copy
import json

import pytest
from asgiref.sync import sync_to_async
from django.conf import settings

from apps.accounts.models import Account
from apps.characters.models import AccountAchievement, CharacterAchievement
from apps.world import honors, sync
from game import achievements, combat, rules
from game import protocol as p
from game.content import AchievementDef, VipDef
from tests.helpers import add_monster, make_player, make_world
from tests.test_game_server import enter, let_go_of_the_database, running_server  # noqa: F401
from tests.test_staff_game import WHY, cast, panel, up  # noqa: F401

db = sync_to_async
FILES = {name: json.loads((settings.CONTENT_DIR / name).read_text("utf-8")) for name in honors.FILES}


def feat(key, measure, amount, account=False, points=5, level=0):
    return AchievementDef(key, key.title(), "", account, points, measure, amount, level)


VIP = (VipDef(), VipDef(10, 10, 20, 30, 50), VipDef(30, 20, 40, 60, 100))
FEATS = {it.key: it for it in (
    feat("grown", "LEVEL", 20), feat("rich", "WEALTH", 100), feat("two", "CHARACTERS", 2, True, level=20), feat("sum", "LEVELS", 50, True, 10),
)}  # fmt: skip


def one(**extra):
    world = make_world(achievements=FEATS, vip=VIP)
    me = make_player(1, 5, 5, **extra)
    world.add(me)
    return world, me


def notes(me):
    return [it[1] for it in me.events if it[0] == p.E_NOTE]


def look(world, me):
    me.events, me.next_honors_at = [], 0
    achievements.tick(world, me)


def test_what_is_earned():
    world, me = one(gold=99)
    look(world, me)
    assert not me.achieved and not me.vip_points
    assert achievements.progress(world, me) == {"grown": me.level, "rich": 99, "two": 0, "sum": me.level}
    me.gold, me.bank = 60, 40
    look(world, me)
    assert list(me.achieved) == ["rich"] and me.vip_points == 5 and "Rich" in notes(me)[0]
    me.gold = me.bank = 0  # what is earned stays, and brings points only once
    look(world, me)
    assert list(me.achieved) == ["rich"] and me.vip_points == 5 and not notes(me)

    # The account counts its other characters too
    me.level, me.family = 30, [("arcanist", 19)]
    look(world, me)
    assert set(me.achieved) == {"rich", "grown"} and not me.honors and me.vip == 1
    assert achievements.progress(world, me) == {"two": 1, "sum": 49}
    me.family = [("arcanist", 20)]
    look(world, me)
    assert set(me.honors) == {"two", "sum"} and me.vip_points == 25 and me.vip == 1
    assert not achievements.progress(world, me)


def test_every_character_but_only_one_account():
    world, first = one(xp=rules.xp_for_level(60))
    look(world, first)
    assert set(first.achieved) == {"grown"} and set(first.honors) == {"sum"}
    second = make_player(2, 8, 8, xp=rules.xp_for_level(60))
    second.honors, second.vip_points = dict(first.honors), first.vip_points
    world.add(second)
    look(world, second)
    assert set(second.achieved) == {"grown"} and second.honors == first.honors
    assert second.vip_points == first.vip_points + 5  # for "grown" once more, but not for the account's


def test_computer_players_earn_nothing():
    world, me = one(xp=rules.xp_for_level(60), gold=500)
    me.cpu = True
    look(world, me)
    achievements.add_points(world, me, 50)
    assert not me.achieved and not me.honors and not me.vip_points


def test_what_a_level_gives():
    world, me = one(xp=rules.xp_for_level(50))
    before = {kind: world.rate_for(me, kind) for kind in ("XP", "SKILL", "MAGIC", "LOOT")}
    lost = achievements.lost_to_death(world, me)
    assert lost == rules.xp_lost_on_death(me.xp, me.level, me.vocation.death_loss_bp) > 0
    achievements.add_points(world, me, 10)
    assert me.vip == 1 and "You are now VIP 1" in notes(me)[0]
    more = {kind: round(world.rate_for(me, kind) / before[kind], 3) for kind in before}
    assert more == {"XP": 1.1, "SKILL": 1.2, "MAGIC": 1.2, "LOOT": 1.3}
    assert achievements.lost_to_death(world, me) == pytest.approx(lost / 2, abs=1)
    achievements.add_points(world, me, 10**12)
    assert (me.vip, me.vip_points, achievements.lost_to_death(world, me)) == (2, achievements.MOST_POINTS, 0)
    me.events = []
    achievements.add_points(world, me, -achievements.MOST_POINTS * 2)
    assert (me.vip, me.vip_points) == (0, 0) and not notes(me)
    assert world.rate_for(me, "XP") == before["XP"]


def test_dying_costs_less():
    lost = []
    for points in (0, 10):
        world, me = one(xp=rules.xp_for_level(50))
        me.vip_points, me.achieved, me.honors = points, dict.fromkeys(FEATS, 1), dict.fromkeys(FEATS, 1)
        achievements.welcome(world, me)
        before = me.xp
        combat.hurt_player(world, me, 10**9, "PHYSICAL", add_monster(world, 6, 5))
        lost.append(before - me.xp)
    assert lost[0] > 0 and lost[1] == pytest.approx(lost[0] / 2, abs=1)


def test_the_files_of_the_game():
    rows, levels = FILES["achievements.json"], FILES["vip.json"]
    assert honors.check_achievements(sync, rows) == rows and honors.check_vip(sync, levels) == levels
    assert len(levels) == 16 and {row["account"] for row in rows} == {True, False}
    # The highest level can be reached without paying: the account's own, and all of some characters
    mine, account = (sum(row["points"] for row in rows if row["account"] is kind) for kind in (False, True))
    assert account + 10 * mine >= levels[-1]["points"]


@pytest.mark.parametrize("change, problem", [
    (lambda a, v: a[0].update(key=a[1]["key"]), "no other achievement"),
    (lambda a, v: a[0].update(measure="VIP", account=False), "nobody counts"),
    (lambda a, v: a[0].update(amount=0), "the amount"),
    (lambda a, v: a[0].update(account=1), "for the account"),
    (lambda a, v: a[0].pop("level"), "needs exactly"),
    (lambda a, v: v.pop(), "16 VIP levels"),
    (lambda a, v: v[0].update(xp=1), "everybody starts"),
    (lambda a, v: v[3].update(points=v[2]["points"]), "more points"),
    (lambda a, v: v[3].update(loot=0), "give no less"),
    (lambda a, v: v[15].update(death=101), "death"),
])  # fmt: skip
def test_what_cannot_be_published(change, problem):
    rows, levels = copy.deepcopy(FILES["achievements.json"]), copy.deepcopy(FILES["vip.json"])
    change(rows, levels)
    with pytest.raises(sync.ContentError, match=problem):
        honors.check_achievements(sync, rows)
        honors.check_vip(sync, levels)


@pytest.mark.django_db(transaction=True)
async def test_it_is_kept(cast, panel, enter, unused_tcp_port):  # noqa: F811
    god, gm, player = await cast()
    async with running_server(unused_tcp_port) as server:
        await up(server)
        client = await enter(player)
        told = await client.until(p.S_HONORS)
        assert told[0] >= 0 and told[1] == 0 and "seasoned" in told[4]
        me = next(s.player for s in server.sessions.values() if s.player.id == player.pk)
        old = me.vip_points
        me.gold += 10**12
        await client.until(p.S_HONORS, lambda *_: me.achieved)
        assert me.achieved and me.vip_points > old
        await panel(gm, "post", f"characters/{player.pk}/vip", WHY | {"amount": 5}, 403)
        done = (await panel(god, "post", f"characters/{player.pk}/vip", WHY | {"amount": 5000}))["result"]
        assert done["vip"] == 15 and me.vip == 15
        await panel(god, "post", f"characters/{player.pk}/vip", WHY | {"amount": -900_000}, 409)
        earned, honored, points = set(me.achieved), set(me.honors), me.vip_points
    assert set(await db(lambda: list(CharacterAchievement.objects.filter(character=player.pk).values_list("key", flat=True)))()) == earned
    assert set(await db(lambda: list(AccountAchievement.objects.filter(account=player.account_id).values_list("key", flat=True)))()) == honored
    assert (await db(Account.objects.get)(pk=player.account_id)).vip_points == points

    async with running_server(unused_tcp_port) as server:  # and everything is there again
        await up(server)
        client = await enter(player)
        points_now, vip, mine, account, _ = await client.until(p.S_HONORS)
        assert points_now >= points and vip == 15 and earned <= set(mine) and honored <= set(account)
        assert (await panel(god, "get", f"characters/{player.pk}"))["vip"] == 15
