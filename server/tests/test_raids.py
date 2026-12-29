"""Raids: the calendar, warnings, waves, the end, and going on after a restart."""

import json
from datetime import datetime

import pytest

from apps.world import sync
from game import combat, raids
from game.content import RaidDef, WaveDef
from tests.helpers import make_player, make_world, kind, run

GOBLIN, CHIEF = kind(key="goblin", name="Goblin"), kind(key="chief", name="Chief", boss=True, hp=50, level=9)
NOON = datetime(2026, 7, 6, 12, 0).timestamp()  # a Monday


def raid(**extra) -> RaidDef:
    values = {
        "key": "march", "name": "The march", "warning": "Drums!", "text": "They are here!", "days": (), "times": ((12, 0), (20, 30)),
        "warn": (3, 10), "minutes": 30, "waves": (WaveDef(0, GOBLIN, (20, 20), 3, 4), WaveDef(60, CHIEF, (20, 20), 3, 1)),
    }  # fmt: skip
    return RaidDef(**values | extra)


class Clock:
    def __init__(self, world, at):
        self.world, self.offset = world, at - world.now

    def __call__(self):
        return self.world.now + self.offset


def raid_world(at, **extra):
    world = make_world(monsters=[GOBLIN, CHIEF])
    world.content.raids = {"march": raid(**extra)}
    world.raids.clock = Clock(world, at)
    world.raids.plan()
    return world


def test_the_calendar():
    at = lambda *when: datetime(*when).timestamp()  # noqa: E731
    daily = raid()
    assert raids.next_time(daily, NOON - 1) == NOON and raids.next_time(daily, NOON) == at(2026, 7, 6, 20, 30)
    assert raids.next_time(daily, at(2026, 7, 6, 21, 0)) == at(2026, 7, 7, 12, 0)
    weekly = raid(days=(0,), times=((12, 0),))
    assert raids.next_time(weekly, NOON) == at(2026, 7, 13, 12, 0)
    assert raids.next_time(raid(times=()), NOON) is None


def test_warnings_waves_and_victory():
    world, me = raid_world(NOON - 720), make_player(1, 40, 40)
    world.add(me)
    run(world, 100)
    assert not world.announcements
    run(world, 30)
    assert world.announcements == ["The march in 10 minutes: . Drums!"]
    run(world, 420)
    assert len(world.announcements) == 2 and "in 3 minutes" in world.announcements[1]
    run(world, 160)
    assert not world.monsters
    run(world, 12)
    assert world.announcements[-1] == "They are here!" and len(world.monsters) == 4 and "march" in world.raids.running
    run(world, 60)
    assert [m.name for m in world.monsters.values() if m.boss] == ["Chief"] and "Chief has appeared" in world.notices[-1]
    for monster in list(world.monsters.values()):
        combat.hurt_monster(world, monster, 10**6, "FIRE", me)
    run(world, 2)
    assert world.announcements[-1] == "The march was beaten back!" and not world.raids.running
    assert not world._respawns  # they do not come back
    batch = world.journal.take(0.0)
    assert dict(batch.timers)["raid:march"][1] is True and batch.kills[0]["raid"] == "march"
    assert world.raids.coming()["march"] == datetime(2026, 7, 6, 20, 30).timestamp()


def test_time_runs_out_but_not_in_the_middle_of_a_fight():
    world, me = raid_world(NOON - 5, minutes=2), make_player(1, 21, 21)
    run(world, 70)
    chief = next(m for m in world.monsters.values() if m.boss)
    chief.threat[1] = 5
    run(world, 70, each=lambda: chief.threat.update({1: 5}))
    assert "march" in world.raids.running
    chief.threat.clear()
    run(world, 3)
    assert not world.raids.running and not world.monsters
    assert world.announcements[-1] == "The march is over. Chief got away."


def test_staff_can_call_one_and_send_it_away():
    world = raid_world(NOON + 60)
    world.raids.call("march", 180)
    run(world, 2)
    assert "in 3 minutes" in world.announcements[-1] and world.raids.describe()[0]["at"] == pytest.approx(NOON + 240)
    run(world, 180)
    assert "march" in world.raids.running
    [row] = world.raids.describe()
    assert row["left"] == 5 and row["until"] and row["bosses"] == ["Chief"] and row["level"] == 9
    world.raids.stop("march", "Off.")
    assert not world.monsters and world.announcements[-1] == "Off."
    world.raids.call("march", 0)
    assert "march" in world.raids.running


def test_after_a_restart():
    def restarted(at, stored, **extra):
        world = raid_world(at, **extra)
        world.raids.load({"raid:march": stored} if stored else {})
        return world.raids.running.get("march")

    cut_off = restarted(NOON + 600, [NOON, False])
    assert cut_off.until == NOON + 1800 and restarted(NOON + 1900, [NOON, False]) is None
    assert restarted(NOON + 600, [NOON, True]) is None  # it was over already
    assert restarted(NOON + 60, [NOON - 86_400, True]) and restarted(NOON + 60, None)  # down when it should have begun
    assert restarted(NOON + 400, None) is None


def test_monsters_wait_for_room():
    world, me = raid_world(NOON - 2, waves=(WaveDef(0, CHIEF, (20, 20), 0, 1),)), make_player(1, 20, 20)
    world.add(me)
    run(world, 5)
    assert not world.monsters and "march" in world.raids.running
    world.teleport(me, 25, 25)
    run(world, 2)
    assert len(world.monsters) == 1


def test_an_edit_in_the_middle_of_a_raid():
    world = raid_world(NOON - 2)
    run(world, 5)
    world.content.raids = {}
    world.reload(world.tiles, world.content)
    assert len(world.monsters) == 4 and world.raids.running and not world.raids.coming()
    run(world, 1830)
    assert not world.raids.running and not world.monsters


@pytest.mark.django_db
def test_content_and_mistakes_in_it(own_content):
    file = own_content / "raids.json"
    data = json.loads(file.read_text("utf-8"))
    sync.publish()

    def refuse(change):
        broken = json.loads(json.dumps(data))
        change(broken)
        file.write_text(json.dumps(broken), "utf-8")
        with pytest.raises(sync.ContentError):
            sync.publish()

    first = lambda d: d["raids"][0]  # noqa: E731
    wave = lambda d: first(d)["waves"][0]  # noqa: E731
    refuse(lambda d: d.update(healing=-1))
    refuse(lambda d: d.update(ranks=[]))
    refuse(lambda d: d["ranks"][1].update(share=1))
    refuse(lambda d: d["ranks"].pop())  # some loot needs it
    refuse(lambda d: first(d).update(times=["24:00"]))
    refuse(lambda d: first(d).update(times=["8:00"]))
    refuse(lambda d: first(d).update(days=[7]))
    refuse(lambda d: first(d).update(key=d["raids"][1]["key"]))
    refuse(lambda d: first(d).update(waves=[]))
    refuse(lambda d: first(d).update(extra=1))
    refuse(lambda d: wave(d).update(monster="nobody"))
    refuse(lambda d: wave(d).update(map="crypt"))
    refuse(lambda d: wave(d).update(map="nowhere"))
    refuse(lambda d: wave(d).update(x=46, y=40, radius=2))  # in town
    refuse(lambda d: wave(d).update(after=1800))
    file.write_text(json.dumps(data), "utf-8")
    sync.publish()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "change",
    [
        lambda m: m["phases"][0].update(guard=True, summon="", amount=0), lambda m: m["phases"][0].update(guard="yes"),
        lambda m: m.update(enrage_seconds=-1), lambda m: m["loot"][0].update(rank=9), lambda m: m["loot"][0].update(rank=4),
        lambda m: m["abilities"][-1].update(linger_ms=1000), lambda m: m["abilities"][0].update(linger_ms=99_000),
        lambda m: m["abilities"][0].update(shape="RING", radius=0), lambda m: m["abilities"][0].update(shape="STAR"),
    ],
)  # fmt: skip
def test_mistakes_in_a_boss(own_content, change):
    file = own_content / "monsters.json"
    monsters = json.loads(file.read_text("utf-8"))
    change(next(m for m in monsters if m["key"] == "vorgath"))
    file.write_text(json.dumps(monsters), "utf-8")
    with pytest.raises(sync.ContentError):
        sync.publish()


@pytest.mark.django_db
def test_studio(own_content, make_account, api_for):
    from django.core.management import call_command

    account = make_account("editor")
    call_command("role", "Editor", "EDITOR", verbosity=0)
    studio = api_for(account)
    entry = studio.get("/api/studio").json()["raids"]
    entry["value"]["raids"][0]["times"] = ["07:15"]
    assert studio.put("/api/studio/raids", entry, format="json").status_code == 200
    assert json.loads((own_content / "raids.json").read_text("utf-8"))["raids"][0]["times"] == ["07:15"]
    refused = studio.delete("/api/studio/monsters/vorgath", {"version": "x"}, format="json")
    assert refused.status_code == 409 and "The siege" in refused.json()["detail"]
