"""What each character earns on a day, and the ranking in the panel."""

from datetime import date, timedelta

import pytest

from apps.characters.models import DailyProgress
from game import combat, rules
from game.journal import Batch
from game.persistence import Persistence
from tests.helpers import add_monster, make_player, make_world
from tests.test_staff_api import staff  # noqa: F401

TODAY = date.today()
A_DAY = timedelta(days=1)


def test_experience_and_level_ups_are_counted_until_they_are_saved():
    world = make_world()
    world.add(player := make_player())
    world.journal.take(world.now, True)
    start = player.level
    combat.gain_xp(world, player, rules.xp_for_level(start + 3) - player.xp)
    combat.gain_xp(world, player, 1)
    earned = rules.xp_for_level(start + 3) - rules.xp_for_level(start) + 1
    assert world.journal.pending
    batch = world.journal.take(world.now)
    assert batch.progress == [(player.id, TODAY, earned, 3, 0, 0)]
    assert world.journal.take(world.now).progress == []
    combat.gain_xp(world, player, 9)
    world.journal.restore(batch)  # it could not be stored
    assert world.journal.take(world.now).progress == [(player.id, TODAY, earned + 9, 3, 0, 0)]


def test_what_dying_costs_is_counted_apart():
    world = make_world()
    world.add(player := make_player())
    combat.gain_xp(world, player, rules.xp_for_level(player.level + 20))
    before = world.journal.take(world.now).progress
    level = player.level
    combat._player_dies(world, player, add_monster(world, 5, 5))
    cost = before[0][2] + rules.xp_for_level(1) - player.xp
    assert cost > 0 and world.journal.take(world.now, True).progress == [(player.id, TODAY, 0, 0, cost, level - player.level)]


def test_every_death_is_written_down(make_account, make_character, api_for, staff):  # noqa: F811
    account = make_account()
    character = make_character(account)
    world = make_world()
    world.add(player := make_player(character.pk))
    combat.gain_xp(world, player, rules.xp_for_level(30))
    level, xp = player.level, player.xp
    combat._player_dies(world, player, add_monster(world, 5, 5))
    batch = world.journal.take(world.now, True)
    world.journal.restore(batch)  # it could not be stored
    [(_, killer, _, before, levels, lost, at)] = batch.deaths
    assert (killer, before, levels, lost) == ("Dummy", level, level - player.level, xp - player.xp) and lost > 0
    assert world.journal.take(world.now, True).deaths == batch.deaths and not world.journal.pending
    player.cpu = True
    combat._player_dies(world, player, add_monster(world, 6, 6))
    assert not world.journal.take(world.now, True).deaths

    Persistence._commit(Batch(deaths=[*batch.deaths, (character.pk, "Dragon", "The Pit", 9, 0, 0, at + 60)]))
    told = api_for(account).get(f"/api/characters/{character.pk}/deaths").json()
    assert told["count"] == 2 and [(it["killer"], it["map"], it["level"]) for it in told["latest"]] == [("Dragon", "The Pit", 9), ("Dummy", batch.deaths[0][2], level)]
    assert api_for(make_account("other")).get(f"/api/characters/{character.pk}/deaths").status_code == 404
    assert staff("GOD").get(f"/api/staff/characters/{character.pk}").json()["deaths"]["count"] == 2


def test_days_add_up(db, make_account, make_character):
    character = make_character(make_account())
    yesterday = TODAY - A_DAY
    Persistence._commit_progress(Batch(progress=[(character.pk, yesterday, 50, 1, 0, 0), (character.pk, TODAY, 100, 2, 30, 1)]))
    Persistence._commit_progress(Batch(progress=[(character.pk, TODAY, 11, 0, 5, 0)]))
    assert list(DailyProgress.objects.order_by("day").values_list("day", "xp", "levels", "lost_xp", "lost_levels")) == [(yesterday, 50, 1, 0, 0), (TODAY, 111, 2, 35, 1)]


def test_the_ranking(staff, make_account, make_character):  # noqa: F811
    god = staff("GOD")
    robot = make_account("robot")
    robot.cpu = "knight"
    robot.save()
    a, b, c = make_character(make_account("anna"), "Anna"), make_character(make_account("bert"), "Bert"), make_character(robot, "Cora")
    for character, level in ((a, 30), (b, 20), (c, 10)):
        character.level = level
        character.save()
    week_ago = TODAY - 7 * A_DAY
    DailyProgress.objects.bulk_create(
        DailyProgress(character=who, day=day, xp=xp, levels=levels)
        for who, day, xp, levels in [(a, TODAY, 5, 4), (b, TODAY, 70, 1), (b, TODAY - A_DAY, 10, 1), (c, TODAY - A_DAY, 40, 9), (a, week_ago, 999, 3)]
    )

    def ranking(**asked):
        response = god.get("/api/staff/ranking", asked)
        assert response.status_code == 200
        return response.json()

    def names(**asked):
        return [row["name"] for row in ranking(**asked)["rows"]]

    page = ranking()
    assert [row["name"] for row in page["rows"]] == ["Anna", "Bert", "Cora"]
    assert page["days"][0] == page["today"] == TODAY.isoformat() and len(page["days"]) == 7
    assert page["totals"][:3] == [[75, 5, 0, 0], [50, 10, 0, 0], [0, 0, 0, 0]]
    assert page["rows"][1]["days"][:3] == [[70, 1, 0, 0], [10, 1, 0, 0], [0, 0, 0, 0]] and page["rows"][2]["cpu"]
    assert names(sort="week") == ["Bert", "Cora", "Anna"]
    assert names(sort="week", by="levels") == ["Cora", "Anna", "Bert"]
    assert names(sort=TODAY.isoformat()) == ["Bert", "Anna", "Cora"]
    assert names(sort=(TODAY - A_DAY).isoformat()) == ["Cora", "Bert", "Anna"]
    assert names(sort="week", until=week_ago.isoformat()) == ["Anna", "Bert", "Cora"]
    without = ranking(cpu="0")
    assert without["players"] == 2 and without["totals"][1] == [10, 1, 0, 0]
    assert names(sort="nonsense", by="password", until="never") == ["Bert", "Cora", "Anna"]
    DailyProgress.objects.filter(character=b, day=TODAY).update(lost_xp=90, lost_levels=2)  # they died
    assert names(sort=TODAY.isoformat()) == ["Anna", "Cora", "Bert"] and ranking(sort="week", by="levels")["rows"][2]["days"][0] == [70, 1, 90, 2]
    days = god.get(f"/api/staff/characters/{b.pk}").json()["days"]
    assert days[:3] == [[TODAY.isoformat(), 70, 1], [(TODAY - A_DAY).isoformat(), 10, 1], [(TODAY - 2 * A_DAY).isoformat(), 0, 0]] and len(days) == 14
