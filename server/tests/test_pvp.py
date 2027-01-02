import time
from datetime import UTC, datetime, timedelta

import pytest

from game import protocol as p
from game import pvp, rules
from game.journal import Batch
from game.persistence import Persistence
from tests.helpers import ARCHER, MAGE, add_monster, events, make_player, make_world, run, spell
from tests.test_staff_api import staff  # noqa: F401

HIGH = rules.xp_for_level(100)


def arena(kind="HARDCORE", *players, **extra):
    """Two fighters of level 100 side by side, far from the town at 1, 1."""
    world = make_world(safe=[(0, 0, 9, 59)], **extra)
    world.set_pvp(kind, 20)
    players = players or (fighter(1, 20, 20), fighter(2, 21, 20))
    for player in players:
        world.add(player)
    world.tick(0.05)
    return world, *players


def fighter(id, x, y, level=100, secure=False, **extra):
    player = make_player(id, x, y, town=(1, 1), xp=rules.xp_for_level(level), **extra)
    player.secure = secure
    return player


def kill(world, me, other):
    other.hp, other.next_regen_at = 1, world.now + 99
    world.set_target(me, other.id)
    for _ in range(40):
        run(world, 0.5)
        if events(other, p.E_DIED):
            break
        other.hp = min(other.hp, 1)
    assert events(other, p.E_DIED)[-1][0] == me.name


def test_blows_hurt_players_and_both_stay_outside():
    world, a, b = arena()
    world.set_target(a, b.id)
    run(world, 3)
    assert b.hp < b.max_hp and a.hp == a.max_hp
    assert world.take_update(a)["x"][3] > 50_000
    a.target = None
    a.x = 10  # at the edge of the safe zone
    world.queue_move(a, 1, 6)
    run(world, 1)
    assert a.x == 10 and "safe zone for" in events(a, p.E_HINT)[-1][0]
    run(world, 61)
    world.queue_move(a, 2, 6)
    run(world, 1)
    assert a.x == 9


@pytest.mark.parametrize(
    ("prepare", "problem"),
    [
        (lambda w, a, b: w.set_pvp("OFF", 20), "in this world"),
        (lambda w, a, b: setattr(a, "secure", True), "Secure mode"),
        (lambda w, a, b: w.set_pvp("HARDCORE", 101), "protected until level 101"),
        (lambda w, a, b: b.modes.add("god"), "Nothing"),
        (lambda w, a, b: w._safe.add((b.x, b.y)), "safe zone"),
        (lambda w, a, b: w._safe.add((a.x, a.y)), "safe zone"),
    ],
)
def test_who_cannot_be_attacked(prepare, problem):
    world, a, b = arena(spells=[spell(), spell(2, target="AROUND", size=3)])
    prepare(world, a, b)
    a.mp = 999
    world.set_target(a, b.id)
    assert problem in pvp.forbids(world, a, b)
    assert world.cast(a, 1, None) is not None
    world.cast(a, 2, None)
    run(world, 5)
    assert b.hp == b.max_hp and not b.attackers


def test_a_group_never_hurts_itself():
    from game.party import Party, join

    world, a, b = arena(spells=[spell(target="AROUND", size=3)])
    join(Party(world, a), b)
    world.set_target(a, b.id)
    assert world.cast(a, 1, None) is None
    run(world, 5)
    assert b.hp == b.max_hp


def test_secure_mode_still_lets_you_hit_back_and_friends_may_help():
    from game.party import Party, join

    world, a, b, c = arena("HARDCORE", fighter(1, 20, 20), fighter(2, 21, 20, secure=True), fighter(3, 22, 20, secure=True))
    join(Party(world, b), c)
    assert pvp.forbids(world, b, a) and pvp.forbids(world, c, a)
    world.set_target(a, b.id)
    run(world, 0.2)
    assert pvp.forbids(world, b, a) is None and pvp.forbids(world, c, a) is None
    assert pvp.attackers(world, b) == [a] == pvp.attackers(world, c)
    a.target = None
    run(world, 62)
    assert pvp.forbids(world, b, a) and not b.attackers


def test_spells_on_players():
    spells = [spell(1), spell(2, target="AROUND", size=2, group="SUPPORT"), spell(3, target="SPOT", size=1, group="HEALING")]
    world, a, b = arena("OPEN", fighter(1, 20, 20, vocation=MAGE), fighter(2, 22, 20), spells=spells)
    bystander = fighter(3, 20, 24)
    world.add(bystander)
    a.mp, hits = 999, []
    for number, spot in ((1, None), (1, (22, 20)), (2, None), (3, (23, 20))):
        world.set_target(a, b.id if spot is None else 0)
        a.spell_ready.clear(), a.group_ready.clear()
        before = b.hp
        assert world.cast(a, number, spot) is None
        hits.append(before - b.hp)
    assert all(hits) and bystander.hp == bystander.max_hp


def test_hardcore_kills_give_experience_to_everybody_who_took_part():
    strong, weak, victim = fighter(1, 20, 20, 80), fighter(2, 22, 20, 80), fighter(3, 21, 20, 100)
    world, *_ = arena("HARDCORE", strong, weak, victim)
    before, lost = victim.xp, rules.xp_lost_on_death(victim.xp, 100, victim.vocation.death_loss_bp)
    had = strong.xp
    pvp.struck(world, strong, victim), pvp.struck(world, weak, victim)
    pvp.wounded(world, victim, strong.id, 300), pvp.wounded(world, victim, weak.id, 99)
    victim.hp = 1
    world.set_target(strong, victim.id)
    run(world, 30, each=lambda: setattr(victim, "hp", min(victim.hp, 1)))
    assert victim.xp == before - lost and (victim.x, victim.y) == (1, 1)
    whole = rules.xp_for_kill(80, 100, before)
    assert strong.xp - had == int(min(lost, whole) * 300 / 400) or abs(strong.xp - had - whole * 0.75) < whole * 0.01
    assert weak.xp > rules.xp_for_level(80) and strong.xp - had > 2 * (weak.xp - rules.xp_for_level(80))
    assert strong.xp + weak.xp - 2 * rules.xp_for_level(80) <= lost  # nothing comes out of nowhere
    assert strong.frags == 1 and weak.frags == 0 and not strong.skull and not strong.unjust
    assert "was killed by P1, P2" in world.notices[-1]
    world.rates  # boosts do not count: gained as it was, whatever the rates are
    assert world.journal.take(0, True).slain[0][:3] == (1, "P3", 100)


def test_experience_for_a_kill():
    assert rules.xp_for_kill(100, 100, 1_000_000) == pytest.approx(5_000)
    assert rules.xp_for_kill(50, 100, 1_000_000) == pytest.approx(27_500)
    assert rules.xp_for_kill(112, 100, 1_000_000) == 0  # somebody much weaker is worth nothing


def test_open_worlds_have_skulls():
    world, a, b = arena("OPEN")
    world.set_target(a, b.id)
    run(world, 0.2)
    assert a.skull == "white" and not b.skull and a.describe()["skull"] == "white"
    world.take_update(b)
    kill(world, a, b)
    assert a.frags == 1 and len(a.unjust) == 1 and a.xp == HIGH  # and no experience
    assert "not justified" in events(a, p.E_NOTE)[-1][0]
    run(world, 120)
    assert a.skull == "white"  # a quarter of an hour
    # Somebody with a skull can be killed without getting one.
    c = fighter(4, 20, 21, secure=True)
    world.add(c)
    kill(world, c, a)
    assert c.frags == 1 and not c.unjust and not c.skull


def test_hitting_back_gives_no_skull():
    world, a, b = arena("OPEN")
    world.set_target(a, b.id)
    run(world, 0.2)
    world.set_target(a, 0)
    kill(world, b, a)
    assert not b.skull and not b.unjust and b.frags == 1


def test_many_unjustified_kills():
    now, day = 1e9, 86_400
    assert pvp.skull_for([now, now - 5], now) == ""
    assert pvp.skull_for([now - 5, now - 50, now - 500], now) == "red"
    assert pvp.skull_for([now - i * day for i in range(5)], now) == "red"
    assert pvp.skull_for([now - i * 2 * day for i in range(5)], now) == ""
    assert pvp.skull_for([now - 29 * day - i for i in range(3)], now) == "red"
    assert pvp.skull_for([now - 31 * day - i for i in range(3)], now) == ""
    assert pvp.skull_for([now - 31 * day - i for i in range(6)], now) == "black"
    assert pvp.skull_for([now - 46 * day - i for i in range(6)], now) == ""


def test_a_black_skull():
    world, a, b = arena("OPEN")
    a.unjust = [time.time() - i for i in range(1, 8)]
    pvp.settle(world, a)
    assert a.skull == "black" and "black skull" in pvp.forbids(world, a, b)
    assert pvp.eased(a, 100) == 20 and pvp.eased(b, 100) == 10
    assert pvp.eased(a, 1e9) == round(a.max_hp / 3)  # nobody dies from one blow
    kill(world, b, a)
    assert a.hp < 60 and a.mp < 20  # wakes up with next to nothing


def test_looking_shows_it():
    from game import look

    world, a, b = arena("OPEN")
    b.frags, b.skull = 3, "red"
    look.creature(world, a, b.id)
    assert "They wear a red skull. They have killed 3 players." in events(a, p.E_SEEN)[-1][0]


def test_portals_into_safe_zones_are_shut_as_well():
    world, a, b = arena()
    a.locked_until = world.now + 30
    assert "0:30" in pvp.locked(world, a, 5, 5) and pvp.locked(world, a, 30, 30) is None
    world.set_pvp("OPEN", 20)
    assert pvp.locked(world, a, 5, 5) is None  # a new kind of world begins afresh


def test_monsters_take_their_part_of_the_kill():
    world, a, b = arena("HARDCORE", fighter(1, 20, 20, 80), fighter(2, 30, 30))
    pvp.wounded(world, b, a.id, 500)
    wolf = add_monster(world, 31, 30)
    b.hp = 1
    run(world, 10, each=lambda: setattr(b, "hp", min(b.hp, 1)))
    assert events(b, p.E_DIED)[-1][0] == wolf.name
    assert a.frags == 1 and a.xp > rules.xp_for_level(80)


def test_archers_shoot_players_but_not_through_walls():
    rows = ["." * 60] * 60
    rows[20] = "." * 23 + "#" + "." * 36
    world = make_world(*rows)
    world.set_pvp("HARDCORE", 20)
    a, b = fighter(1, 20, 20, vocation=ARCHER), fighter(2, 25, 20)
    world.add(a), world.add(b)
    world.set_target(a, b.id)
    run(world, 3)
    assert b.hp == b.max_hp
    world.teleport(b, 20, 24)
    world.take_update(a)
    world.set_target(a, b.id)
    run(world, 3)
    assert events(b, p.E_HIT) and events(b, p.E_PROJECTILE)


def test_a_computer_player_never_starts_but_hits_back_or_runs():
    world = make_world(safe=[(0, 0, 9, 9)])
    world.set_pvp("HARDCORE", 20)
    other, me = fighter(1, 30, 30), fighter(2, 31, 30)
    me.cpu, me.secure = True, True
    world.add(other), world.add(me)
    run(world, 5)
    assert other.hp == other.max_hp and me.target is None
    other.secure = False
    world.set_target(other, me.id)
    run(world, 3)
    assert me.target is other and events(other, p.E_HIT)
    giant = fighter(3, me.x, me.y + 1, level=400)
    world.add(giant)
    world.set_target(giant, me.id)
    run(world, 2)
    assert world.minds[me.id].resting


def test_a_servant_fights_along():
    world, a, b = arena()
    bones = world.legion
    assert b not in (getattr(bones, "servants", None) or {})
    a.target = b
    from types import SimpleNamespace

    assert bones._foe(SimpleNamespace(owner=a, x=a.x, y=a.y)) is b
    a.secure = True
    assert bones._foe(SimpleNamespace(owner=a, x=a.x, y=a.y)) is None


def test_kills_are_written_down(make_account, make_character, api_for, staff):  # noqa: F811
    account = make_account()
    character = make_character(account)
    world, a, b = arena("OPEN", fighter(character.pk, 20, 20), fighter(character.pk + 1, 21, 20))
    kill(world, a, b)
    batch = world.journal.take(world.now, True)
    world.journal.restore(batch)  # it could not be stored
    assert world.journal.take(world.now, True).slain == batch.slain and len(batch.slain) == 1
    Persistence._commit(Batch(slain=batch.slain))
    told = api_for(account).get(f"/api/characters/{character.pk}/deaths").json()
    assert told["count"] == 0 and told["kills"]["count"] == 1
    assert (told["kills"]["latest"][0]["victim"], told["kills"]["latest"][0]["unjust"]) == (b.name, True)
    assert staff("GOD").get(f"/api/staff/characters/{character.pk}").json()["kills"]["count"] == 1
    data = Persistence._read([character.pk], None)[0]
    assert data.frags == 1 and len(data.unjust) == 1
    character.kills.update(killed_at=datetime.now(UTC) - timedelta(days=90))
    data = Persistence._read([character.pk], None)[0]
    assert data.frags == 1 and not data.unjust  # too long ago to matter


