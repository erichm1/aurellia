import time

import pytest

from game import combat, party, quests, rules
from game import protocol as p
from game.content import ObjectiveDef, QuestDef, StageDef
from tests.helpers import FIGHTER, GEM, SWORD, add_monster, events, kind, make_plane, make_player, npc_kind, run, spell

RAT = kind(key="rat", hp=1, xp=0)


def goal(kind, target="", amount=1, npc="", say=""):
    return ObjectiveDef(kind, target, npc, amount, f"{kind} {target or npc}", say)


def quest(key="hunt", *stages, id=1, **extra):
    values = {
        "name": key.title(), "level": 1, "requires": "", "repeat": "NEVER", "giver": "ann", "receiver": "ann", "offer": "Please?",
        "done": "Thanks.", "xp": 100, "gold": 30, "items": ((GEM, 2),),
    }  # fmt: skip
    return QuestDef(id=id, key=key, stages=tuple(StageDef(f"Step {n}", tuple(goals)) for n, goals in enumerate(stages, 1)), **values | extra)


def start(*known, player=None, npcs=(), **content):
    people = [npc_kind("ann", 10, 10), npc_kind("bob", 14, 10), *npcs]
    world = make_plane(None, quests={q.key: q for q in known}, npcs=people, monsters={"rat": RAT}, **content)
    me = player or make_player(1, 12, 10)
    world.add(me)
    return world, me, {npc.kind.key: npc for npc in world.npc_at.values()}


def kill(world, me, key="rat"):
    combat.hurt_monster(world, add_monster(world, me.x, me.y + 1, key=key, hp=1, xp=0), 1000, "PHYSICAL", me)


def choices(page):
    return [choice[0] for choice in page["choices"]]


def test_from_offer_to_reward():
    world, me, people = start(quest("hunt", [goal("KILL", "rat", 2)]))
    ann = people["ann"]
    kill(world, me)  # before the quest: does not count
    assert world.take_update(me)["n"] == [(ann.id, "!")]
    page = quests.talk(world, me, ann, "")
    assert page["choices"] == [("quest:hunt", "Hunt", "!")]
    page = quests.talk(world, me, ann, "quest:hunt")
    assert page["text"] == "Please?" and page["reward"] == {"xp": 100, "gold": 30, "items": [("gem", 2)]}
    assert "done that yet" in quests.finish(world, me, world.content.quests["hunt"])
    quests.talk(world, me, ann, "accept:hunt")
    update = world.take_update(me)
    assert update["q"] == [("hunt", {"name": "Hunt", "state": "ACTIVE", "repeat": "NEVER", "text": "Step 1", "stage": 0, "goals": [("KILL rat", 0, 2)], "again": 0})]
    kill(world, me)
    kill(world, me, "cat")
    assert me.quests["hunt"].counts == [1]
    assert "not done that yet" in quests.talk(world, me, ann, "finish:hunt")
    assert quests.talk(world, me, ann, "quest:hunt")["text"] == "Step 1"
    kill(world, me)
    assert me.quests["hunt"].state == "READY"
    run(world, 0.1)
    assert world.take_update(me)["n"] == [(ann.id, "?")]
    page = quests.talk(world, me, ann, "quest:hunt")
    assert page["text"] == "Thanks." and choices(page) == ["finish:hunt"]
    quests.talk(world, me, ann, "finish:hunt")
    assert (me.gold, me.xp, me.places[0][0].quantity, me.quests["hunt"].times) == (30, 100, 2, 1)
    assert quests.talk(world, me, ann, "")["choices"] == [] and isinstance(quests.talk(world, me, ann, "finish:hunt"), str)
    assert me.gold == 30
    batch = world.journal.take(0)
    assert batch.quests == [(1, 1, ("DONE", 0, [2], 1, 0.0))] and [row[5] for row in batch.gold_log] == ["QUEST"]


def test_steps_with_people_places_and_deliveries():
    adventure = quest(
        "trip", [goal("EXPLORE", "ruin")], [goal("TALK", npc="bob", say="Hm!"), goal("DELIVER", "gem", 3, "bob")], receiver="bob"
    )
    world, me, people = start(adventure, places=[("ruin", (20, 20, 22, 22))])
    quests.accept(world, me, adventure)
    assert quests.talk(world, me, people["bob"], "")["choices"] == []  # not his turn yet
    world.teleport(me, 21, 21)
    assert me.quests["trip"].stage == 1
    world.teleport(me, 12, 10)
    assert quests.talk(world, me, people["bob"], "quest:trip")["text"] == "Hm!"
    page = quests.talk(world, me, people["bob"], "quest:trip")
    assert "You have 0" in page["text"] and "give:trip" not in choices(page)
    assert "do not have" in quests.talk(world, me, people["bob"], "give:trip")
    from game import items

    items.reward(world, me, 0, ((GEM, 5),), "TEST")
    assert choices(quests.talk(world, me, people["bob"], "quest:trip"))[0] == "give:trip"
    page = quests.talk(world, me, people["bob"], "give:trip")
    assert page["text"] == "Thanks." and me.places[0][0].quantity == 2 and me.quests["trip"].state == "READY"
    assert "Go and get" in quests.talk(world, me, people["ann"], "quest:trip")["text"]


def test_test_items_cannot_be_delivered():
    world, me, people = start(
        quest("bring", [goal("DELIVER", "gem", 1, "ann")]), player=make_player(1, 12, 10, bag=[(GEM, 1, True)])
    )
    quests.talk(world, me, people["ann"], "accept:bring")
    assert "do not have" in quests.talk(world, me, people["ann"], "give:bring") and me.places[0]


def test_accepting_in_the_right_place():
    world, me, _ = start(quest("look", [goal("EXPLORE", "here")]), places=[("here", (12, 10, 12, 10))])
    quests.accept(world, me, world.content.quests["look"])
    assert me.quests["look"].state == "READY"


def test_who_can_start_what():
    first, second = quest("first", [goal("KILL", "rat")]), quest("second", [goal("KILL", "rat")], id=2, requires="first", level=3)
    world, me, people = start(first, second)
    assert choices(quests.talk(world, me, people["ann"], "")) == ["quest:first"]
    assert "level 3" in quests.accept(world, me, second)
    me.level = 3
    assert "something else" in quests.accept(world, me, second)
    for choice in ("accept:second", "accept:nope", "finish:second", "x", "t:9", "t:-1.x", "promote:titan"):
        reply = quests.talk(world, me, people["ann"], choice)
        assert isinstance(reply, str) or reply["text"] == "Hello.", choice
    assert not me.quests
    quests.accept(world, me, first)
    assert "already doing" in quests.accept(world, me, first)
    assert quests.talk(world, me, people["bob"], "accept:first") and me.quests["first"].times == 0


@pytest.mark.parametrize(("repeat", "wait"), [("DAILY", 86400), ("WEEKLY", 7 * 86400), ("ALWAYS", 0)])
def test_quests_that_come_back(repeat, wait, monkeypatch):
    daily = quest("daily", [goal("KILL", "rat")], repeat=repeat)
    world, me, _ = start(daily)
    now = 1_767_571_200.0 + 3600  # Monday, 5 January 2026, one in the morning
    monkeypatch.setattr(time, "time", lambda: now)
    for _ in range(2):
        assert quests.accept(world, me, daily) is None
        kill(world, me)
        assert quests.finish(world, me, daily) is None
        if wait:
            assert "later" in quests.accept(world, me, daily)
            now += wait - 3601 if now % 86400 else wait - 1
            assert "later" in quests.accept(world, me, daily)
            now += 1
    assert me.quests["daily"].times == 2 and me.gold == 60


def test_giving_up():
    world, me, _ = start(quest("hunt", [goal("KILL", "rat")], repeat="ALWAYS"))
    hunt = world.content.quests["hunt"]
    quests.accept(world, me, hunt)
    assert quests.abandon(world, me, "hunt") is None and not me.quests
    assert world.journal.take(0).quests == [(1, 1, None)]
    assert quests.abandon(world, me, "hunt") and quests.abandon(world, me, "nope")
    quests.accept(world, me, hunt)
    kill(world, me)
    quests.finish(world, me, hunt)
    quests.accept(world, me, hunt)
    quests.abandon(world, me, "hunt")
    assert quests.finished(me, "hunt")  # what is done stays done


def test_a_full_backpack_keeps_the_reward_waiting():
    world, me, people = start(quest("hunt", [goal("KILL", "rat")]), player=make_player(1, 12, 10, bag=[(SWORD, 1)] * 8))
    quests.accept(world, me, world.content.quests["hunt"])
    kill(world, me)
    assert "room" in quests.talk(world, me, people["ann"], "finish:hunt")
    assert me.gold == 0 and me.quests["hunt"].state == "READY"


def test_groups_share_the_credit_but_not_from_afar():
    world, me, _ = start(quest("hunt", [goal("KILL", "rat", 5)]))
    near, far, stranger = make_player(2, 13, 12), make_player(3, 13, 13), make_player(4, 11, 12)
    for other in (near, far, stranger):
        world.add(other)
    for other in (near, far):
        party.ask(world, me, other.id)
        party.ask(world, other, me.id)
    world.teleport(far, 39, 39)
    for player in (me, near, far, stranger):
        quests.accept(world, player, world.content.quests["hunt"])
    kill(world, me)
    assert [player.quests["hunt"].counts for player in (me, near, far, stranger)] == [[1], [1], [0], [0]]


def test_an_edited_quest_does_not_break_progress():
    world, me, people = start(quest("hunt", [goal("KILL", "rat")], [goal("KILL", "rat", 2), goal("KILL", "cat", 2)]))
    quests.accept(world, me, world.content.quests["hunt"])
    kill(world, me)
    kill(world, me)
    assert (me.quests["hunt"].stage, me.quests["hunt"].counts) == (1, [1, 0])
    world.content.quests["hunt"] = quest("hunt", [goal("KILL", "rat", 9)])
    world.reload(world.tiles, world.content)
    assert quests.describe(world, me, "hunt")["goals"] == [("KILL rat", 1, 9)]
    del world.content.quests["hunt"]
    world.reload(world.tiles, world.content)
    assert world.take_update(me)["q"] == [("hunt", None)]
    kill(world, me)


def test_topics():
    topics = ({"ask": "News?", "say": "None.", "topics": ({"ask": "Sure?", "say": "Yes.", "topics": ()},)},)
    world, me, people = start(npcs=[npc_kind("cid", 12, 12, topics=topics)])
    assert quests.talk(world, me, people["cid"], "")["choices"] == [("t:0", "News?", "")]
    assert choices(quests.talk(world, me, people["cid"], "t:0")) == ["t:0.0", ""]
    assert quests.talk(world, me, people["cid"], "t:0.0")["text"] == "Yes."


# ---------------------------------------------------------------- promotion

LORD = type(FIGHTER)(
    "warlord", 30, 10, 20, 12, 500, FIGHTER.skill_factors, name="Warlord", tier=2, line=frozenset({"warlord", "vanguard"}),
    promotes_from="vanguard", level=20, gold=1000, quest="trial", scaling={"STRENGTH": 1.5},
)  # fmt: skip


def test_promotion():
    trial = quest("trial", [goal("KILL", "rat")], gold=0, items=())
    old, new = spell(1, vocations=frozenset({"vanguard"})), spell(2, vocations=frozenset({"warlord"}))
    world, me, people = start(
        trial, npcs=[npc_kind("orin", 12, 12, trainer=True)], vocations={"vanguard": FIGHTER, "warlord": LORD}, spells={1: old, 2: new}
    )
    orin = people["orin"]
    assert choices(quests.talk(world, me, orin, "")) == ["promote:warlord"]
    assert choices(quests.talk(world, me, people["ann"], "")) == ["quest:trial"]
    yes = lambda: quests.talk(world, me, orin, "promote:warlord:yes")  # noqa: E731
    assert "level 20" in yes()
    me.level, me.xp = 20, rules.xp_for_level(20)
    assert "Trial" in yes()
    quests.accept(world, me, trial)
    kill(world, me)
    quests.finish(world, me, trial)
    assert "10 platinum" in yes()
    me.gold = 1500
    page = quests.talk(world, me, orin, "promote:warlord")
    assert "+50%" in page["text"] and "Spell 2" in page["text"] and choices(page)[0] == "promote:warlord:yes"
    before = me.max_hp
    me.events.clear()
    assert "Warlord" in yes()["text"]
    assert events(me, p.E_NOTE) == [("You have learned Spell 2.",)]
    assert me.vocation is LORD and me.gold == 500 and me.max_hp > before and me.hp == me.max_hp and me.scale("STRENGTH") == 1.5
    assert combat.knows(me, old) and combat.knows(me, new)
    assert world.take_update(me)["c"]["class"] == "Warlord"
    batch = world.journal.take(0)
    assert batch.classes == [(1, "warlord")] and ("PROMOTION", -1000) in [(row[5], row[3]) for row in batch.gold_log]
    assert isinstance(yes(), str) and me.gold == 500
    assert choices(quests.talk(world, me, orin, "")) == []


def test_people_only_talk_to_those_close_by():
    from game import items

    world, me, people = start()
    world.teleport(me, 18, 10)
    assert "Come closer" in items.npc_nearby(world, me, people["ann"].id)


def test_a_failed_save_loses_no_progress():
    world, me, _ = start(quest("hunt", [goal("KILL", "rat")]))
    quests.accept(world, me, world.content.quests["hunt"])
    world.journal.chest(me, 5, 1.0)
    world.journal.lockout(me, 6, 2.0)
    first = world.journal.take(0)
    kill(world, me)  # meanwhile
    world.journal.restore(first)
    again = world.journal.take(0)
    assert again.quests[0][2][0] == "READY" and again.chests == [(1, 5, 1.0)] and again.lockouts == [(1, 6, 2.0)]


def test_events_say_what_happened():
    world, me, _ = start(quest("hunt", [goal("KILL", "rat")], [goal("KILL", "cat")]))
    quests.accept(world, me, world.content.quests["hunt"])
    kill(world, me)
    kill(world, me, "cat")
    assert [text for [text] in events(me, p.E_HINT)] == ["Hunt: Step 2", "Hunt is complete. Go back for your reward."]
