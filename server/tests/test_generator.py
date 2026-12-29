import pytest

from apps.world import sync
from apps.world.looks import clean_look
from apps.world.models import ItemDef, MonsterDef
from game import generator

HELPERS = [("meadow_larva", 1), ("goblin", 8), ("skeleton_knight", 18)]


def test_same_seed_same_monster():
    make = lambda seed: generator.generate(seed, 20, True, helpers=HELPERS)  # noqa: E731
    assert make(5) == make(5)
    assert len({make(seed)["name"] for seed in range(50)}) > 40


@pytest.mark.parametrize("theme", generator.THEMES)
@pytest.mark.parametrize("boss", [False, True])
def test_every_theme_can_be_published(content, theme, boss):
    """Whatever comes out must pass the same checks as hand-made content."""
    entries = []
    for i, level in enumerate((1, 2, 7, 15, 30, 60, 120, 500)):
        for role in (None, *generator.ROLES):
            draft = generator.generate(i, level, boss, theme, role, HELPERS)
            assert clean_look(draft["look"]) == draft["look"]
            assert bool(draft["phases"]) == boss
            entries.append(draft | {"key": f"m{len(entries)}"})
    helpers = [entry for entry in sync.read("monsters.json") if entry["key"] in dict(HELPERS)]
    sync._monsters(entries + helpers, {item.key: item for item in ItemDef.objects.all()})
    assert MonsterDef.objects.filter(key__startswith="m", is_boss=boss).count() >= len(entries)


def test_strength_fits_the_level():
    for level in (1, 5, 10, 20, 40, 80, 150):
        normal = [generator.estimate(generator.generate(s, level)) for s in range(200)]
        bosses = [generator.estimate(generator.generate(s, level, True)) for s in range(200)]
        for lone in normal:  # winnable alone, without being trivial to survive
            assert 2 <= lone["kill_seconds"] <= 60
            assert lone["survive_seconds"] > 20
        for boss in bosses:  # needs a group, except at the very start
            assert level == 1 or boss["kill_seconds"] > boss["survive_seconds"]
        middle = lambda rows: sorted(r["kill_seconds"] for r in rows)[100]  # noqa: E731
        assert middle(bosses) > 7 * middle(normal)


def test_higher_levels_are_stronger():
    average = lambda level, key: sum(generator.generate(s, level)[key] for s in range(200))  # noqa: E731
    for low, high in ((1, 5), (5, 20), (20, 60), (60, 150)):
        for key in ("hp_max", "xp_reward", "armor"):
            assert average(low, key) < average(high, key)


def test_bosses_know_every_trick():
    seen = set()
    for seed in range(60):
        boss = generator.generate(seed, 40, True, helpers=HELPERS)
        assert boss["enrage_seconds"] >= 60
        seen |= {ability.get("shape") for ability in boss["abilities"]} | {"linger" for ability in boss["abilities"] if ability.get("linger_ms")}
        guarded = [phase for phase in boss["phases"] if phase.get("guard")]
        assert all(phase["summon"] and phase["amount"] for phase in guarded)
        seen |= {"guard"} if guarded else set()
    assert seen >= {"EACH", "CROSS", "RING", "linger", "guard"}
