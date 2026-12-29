"""The book of what players have killed."""

import pytest

from game import bestiary, combat
from game.content import BestiaryDef, LadderDef, LootDef, MarkDef
from game.creatures import Book
from tests.helpers import GEM, add_monster, kind, make_player, make_world

WOLF = kind(key="wolf", name="Wolf", hp=10, xp=50, level=5, loot=(LootDef(GEM, 0.5, (1, 1)),))
BEAR = kind(key="bear", name="Bear", hp=10, xp=50, level=12)
OGRE = kind(key="ogre", name="Ogre", hp=10, xp=500, level=20, boss=True, loot=(LootDef(GEM, 0.5, (1, 1)),))
SHADE = kind(key="shade", name="Shade", hp=10, xp=0)
RULES = BestiaryDef(
    creatures=(LadderDef("Easy", 1, (1, 2, 4), (0, 0, 10)), LadderDef("Hard", 10, (2, 4, 8), (0, 0, 30))),
    bosses=(LadderDef("Boss", 1, (1, 2, 3), (5, 10, 15)),),
    marks={m.key: m for m in (MarkDef("eye", "Eye", "DAMAGE", 50, 10), MarkDef("skin", "Skin", "GUARD", 50, 10), MarkDef("luck", "Luck", "LOOT", 100, 5), MarkDef("wit", "Wit", "XP", 100, 5))},
    move_gold=2, loot=100, loot_per=5, loot_most=103, second=30,
)  # fmt: skip


@pytest.fixture
def world():
    return make_world(monsters=(WOLF, BEAR, OGRE, SHADE), bestiary=RULES)


def start(world, **kills):
    me = make_player(1, 5, 5)
    me.book = Book(kills=kills)
    world.add(me)
    world.tick(1.0)
    return me


def slay(world, me, what, times=1):
    for _ in range(times):
        monster = add_monster(world, 6, 5, **{f: getattr(what, f) for f in what.__dataclass_fields__})
        me.modes.add("slayer")
        combat.hurt_monster(world, monster, 10, "PHYSICAL", me)
        me.modes.discard("slayer")


def row(world, me, key):
    return next(r for r in bestiary.page(world, me)["rows"] if r["key"] == key)


def test_what_you_learn_step_by_step(world):
    me = start(world)
    assert "name" not in row(world, me, "wolf") and {r["key"] for r in bestiary.page(world, me)["rows"]} == {"wolf", "bear", "ogre"}
    slay(world, me, WOLF)
    first = row(world, me, "wolf")
    assert (first["name"], first["kills"], first["step"], first["hp"], "loot" in first) == ("Wolf", 1, 1, 10, False)
    slay(world, me, WOLF)
    assert row(world, me, "wolf")["loot"] == [("gem", "often")]
    slay(world, me, WOLF, 2)
    last = row(world, me, "wolf")
    assert last["step"] == 3 and last["loot"] == [("gem", 50.0)]
    assert bestiary.left(world, me) == 10 and bestiary.points(world, me, True) == 0
    slay(world, me, SHADE)
    assert "shade" not in me.book.kills  # not worth anything


def test_everybody_who_helped_learns(world):
    me, friend = start(world), make_player(2, 7, 5)
    world.add(friend)
    monster = add_monster(world, 6, 5, key="wolf", name="Wolf", hp=100, xp=50, level=5)
    combat.hurt_monster(world, monster, 1, "PHYSICAL", friend)
    me.modes.add("slayer")
    combat.hurt_monster(world, monster, 1, "PHYSICAL", me)
    assert me.book.kills == friend.book.kills == {"wolf": 1}


def test_the_computer_keeps_no_book(world):
    me = start(world)
    me.cpu = True
    slay(world, me, WOLF)
    assert not me.book.kills


def test_kills_are_written_down_now_and_then(world):
    me = start(world)
    world.journal.take(1.0)
    slay(world, me, WOLF, 2)
    [(who, book)] = world.journal.take(1.0).books  # a new step is worth keeping at once
    assert who == me.id and book["kills"] == {"wolf": 2} and Book.load(book) == me.book
    slay(world, me, WOLF)
    assert not world.journal.take(1.0).books and me.book_unsaved
    world.remove(me)
    [(_, book)] = world.journal.take(1.0).books
    assert book["kills"] == {"wolf": 3}


def test_marks(world):
    me = start(world, wolf=4, bear=3)
    change = lambda *what: bestiary.change(world, me, *what)  # noqa: E731
    assert change("mark", "eye", "wolf") == "You do not have that mark."
    assert change("buy", "eye", "") is None and bestiary.left(world, me) == 0
    assert change("buy", "eye", "") == "You have that mark already."
    assert change("buy", "wit", "") == "Wit costs 5 points."
    assert change("mark", "eye", "bear") == "You have to know everything about a creature first."
    assert change("mark", "eye", "nonsense") == "You have to know everything about a creature first."
    assert change("mark", "eye", "wolf") is None and row(world, me, "wolf")["mark"] == "eye"
    assert bestiary.bonus(world, me, WOLF, "DAMAGE") == 1.5 and bestiary.bonus(world, me, BEAR, "DAMAGE") == 1
    assert bestiary.bonus(world, me, WOLF, "GUARD") == 1
    slay(world, me, BEAR, 5)
    assert change("buy", "skin", "") is None
    assert change("mark", "skin", "wolf") == "Wolf has a mark already."
    assert change("mark", "eye", "bear") == "Changing that costs 10 gold."
    me.gold = 25
    assert change("mark", "eye", "bear") is None and me.gold == 15 and bestiary.bonus(world, me, WOLF, "DAMAGE") == 1
    assert change("mark", "skin", "wolf") is None and me.gold == 15  # the first time is free
    assert bestiary.bonus(world, me, WOLF, "GUARD") == 0.5
    log = world.journal.take(world.now, True)
    assert [entry for entry in log.gold_log if "BESTIARY" in entry]


def test_marks_work(world):
    me = start(world, wolf=4)
    for mark in ("eye", "skin", "luck", "wit"):
        me.book.marks = {mark: "wolf"}
        me.xp = 0
        monster = add_monster(world, 6, 5, key="wolf", hp=1000, xp=50, level=5, loot=WOLF.loot)
        hurt = {}
        for name, book in (("with", me.book), ("without", Book())):
            keep, me.book = me.book, book
            world.rng.seed(5)
            before = monster.hp
            combat.hurt_monster(world, monster, 100, "PHYSICAL", me)
            life = me.hp = me.max_hp
            combat.hurt_player(world, me, 40, "PHYSICAL", monster)
            hurt[name] = before - monster.hp, life - me.hp
            me.book = keep
        assert (hurt["with"][0] > hurt["without"][0]) == (mark == "eye") and (hurt["with"][1] < hurt["without"][1]) == (mark == "skin")
        me.modes.add("slayer")
        combat.hurt_monster(world, monster, 1, "PHYSICAL", me)
        me.modes.discard("slayer")
        assert me.xp == (100 if mark == "wit" else 50)
        assert mark != "luck" or me.carried()  # 50% doubled is certain


def test_favorite_bosses(world):
    me = start(world, ogre=1, wolf=4)
    me.gold = 100
    change = lambda *what: bestiary.change(world, me, *what)  # noqa: E731
    assert change("favor", "wolf", "") == "You have not defeated that boss yet."
    assert change("favor", "ogre", "") is None and bestiary.boss_loot(world, me) == 101  # 5 points
    assert bestiary.bonus(world, me, OGRE, "LOOT") == pytest.approx(2.01)
    me.book.kills["ogre"] = 3
    assert bestiary.boss_loot(world, me) == 103 and bestiary.favorites(world, me) == 2
    assert change("favor", "ogre", "") is None and me.gold == 60 and not me.book.favorites


def test_the_tracker(world):
    me = start(world, wolf=1)
    me.track_changed = False
    assert bestiary.change(world, me, "track", "wolf", "1") is None and me.track_changed
    assert bestiary.change(world, me, "track", "shade", "1") == "There is no such creature."
    bestiary.change(world, me, "track", "bear", "1")
    rows, echo = bestiary.tracker(world, me)
    assert rows == [("wolf", "Wolf", 1, 1, (1, 2, 4), False), ("bear", "", 0, 0, (2, 4, 8), False)] and echo is None
    me.track_changed = False
    slay(world, me, WOLF)
    assert me.track_changed
    bestiary.change(world, me, "track", "wolf", "")
    assert me.book.tracked == ["bear"]


def test_editing_the_rules_leaves_nobody_with_wrong_numbers(world):
    me = start(world, wolf=4, gone=50)
    bestiary.change(world, me, "buy", "eye", "")
    world.content.bestiary = BestiaryDef(creatures=(LadderDef("Easy", 1, (5, 6, 7), (0, 0, 10)),), marks={})
    assert bestiary.left(world, me) == 0 and row(world, me, "wolf")["step"] == 0
    assert bestiary.bonus(world, me, WOLF, "DAMAGE") == 1 and bestiary.page(world, me)["marks"] == []
