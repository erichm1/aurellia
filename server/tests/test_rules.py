import pytest

from game import rules
from game.combat import circle, cone, gain_xp, train
from game.content import Rates
from tests.helpers import make_player, make_world


def test_xp_curve_and_its_inverse():
    assert [rules.xp_for_level(n) for n in (1, 2, 3, 8)] == [0, 100, 200, 4200]
    for level in (1, 2, 3, 50, 999):
        start = rules.xp_for_level(level)
        assert rules.level_for_xp(start) == level
        assert level == 1 or rules.level_for_xp(start - 1) == level - 1


def test_attributes_have_diminishing_returns_and_a_cap():
    assert [rules.effective(v) for v in (0, 1000, 2000, 3000)] == [0, 1000, 1500, 1750]
    assert rules.total_attribute(2900, 500) == 3000
    assert rules.total_attribute(2900, 500, cap_override=True) == 3400


def test_spending_points():
    world, p = make_world(), make_player(points=200, attributes=dict.fromkeys(rules.ATTRIBUTES, 10) | {"STRENGTH": 2800})
    world.add(p)
    before = p.max_hp
    assert world._sheet(p)["points"] == 150  # no more than there is room for
    assert world.spend_points(p, "VITALITY", 50) == 50
    assert (p.points, p.max_hp) == (150, before + 100)
    assert world.spend_points(p, "STRENGTH", 9999) == 100  # all of them together stop at the cap, and the rest is kept
    assert (sum(p.attributes.values()), p.points, world._sheet(p)["points"]) == (rules.ATTRIBUTE_CAP, 50, 0)
    assert not any(world.spend_points(p, key, 1) for key in rules.ATTRIBUTES)


def test_staff_override_is_not_reduced_or_raised_by_spending():
    world, p = make_world(), make_player(points=10, attributes={"LUCK": 5000}, overrides=frozenset({"LUCK"}))
    assert world.spend_points(p, "LUCK", 10) == 0
    assert (p.attribute("LUCK"), p.points) == (5000, 10)
    assert world.spend_points(p, "VITALITY", 10) == 10  # and leaves the others their room


def test_levels_grant_points_once():
    world, p = make_world(), make_player()
    world.add(p)
    gain_xp(world, p, rules.xp_for_level(5))
    assert (p.level, p.points, p.hp) == (5, 20, p.max_hp)
    p.xp, p.level = 0, 1  # lost by dying
    gain_xp(world, p, rules.xp_for_level(5))
    assert (p.level, p.points) == (5, 20)
    gain_xp(world, p, rules.xp_for_level(6) - p.xp)
    assert p.points == 25


def test_skill_progress_carries_over_and_respects_rates():
    world, p = make_world(), make_player()
    world.add(p)
    world.rates = Rates((("SKILL", 1, None, 0.5),))
    train(world, p, "SWORD", 1)
    assert p.skills["SWORD"].progress == 50  # half a try is kept, not rounded away
    train(world, p, "SWORD", 220)  # 50 tries, then 55
    assert (p.skills["SWORD"].level, p.skills["SWORD"].progress) == (12, 550)


def test_skill_cost_never_overflows_the_database():
    assert rules.progress_needed("MAGIC", 5000, 3.0) == rules.MAX_PROGRESS


def test_rate_brackets_and_events():
    rates = Rates((("XP", 1, 50, 10), ("XP", 51, None, 5)), (("XP", 100.0, 200.0, 2, "Weekend"),))
    assert [rates.get("XP", level, 0) for level in (1, 50, 51, 900)] == [10, 10, 5, 5]
    assert [rates.get("XP", 1, t) for t in (99, 100, 199, 200)] == [10, 20, 20, 10]
    assert rates.get("LOOT", 1, 150) == 1
    assert Rates(events=(("RESPAWN", 100.0, 200.0, 3, "Rush"),)).get("RESPAWN", 1, 150) == 3


@pytest.mark.parametrize("direction", range(8))
def test_cones_point_away_and_never_include_the_caster(direction):
    tiles = cone(10, 10, direction, 3)
    assert (10, 10) not in tiles and len(tiles) == len(set(tiles)) and len(tiles) in (9, 7)


def test_circles():
    assert len(circle(0, 0, 0)) == 1
    assert len(circle(0, 0, 1)) == 9
    assert (2, 2) not in circle(0, 0, 2)
