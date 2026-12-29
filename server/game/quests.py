"""Quests, and everything people in the world have to say.

A quest is a list of stages. Each stage has objectives; once all of them are met
the next stage begins, and after the last one the reward waits with whoever the
quest names. A conversation is made of pages: a text and a few choices. The
client sends back the id of a choice, and whatever it leads to is checked again.
"""

import datetime
import time

from . import combat, items, pets
from . import protocol as p
from .content import ObjectiveDef, QuestDef
from .creatures import Npc, Player, Progress
from .words import coins, several

MOST_ACTIVE = 25
DAY = 86400


def finished(player: Player, key: str) -> bool:
    return key in player.quests and player.quests[key].times > 0


def unavailable(world, player: Player, quest: QuestDef) -> str | None:
    """Why somebody cannot start a quest now, or None."""
    state = player.quests.get(quest.key)
    if state and state.state != "DONE":
        return "You are already doing that."
    if state and state.times and quest.repeat == "NEVER":
        return "You have already done that."
    if state and time.time() < state.available_at:
        return "You have done that for now. Come back later."
    if player.level < quest.level:
        return f"You need level {quest.level} for that."
    if quest.requires and not finished(player, quest.requires):
        return "There is something else you have to do first."
    return None


def next_time(repeat: str, now: float) -> float:
    """When a quest finished now can be done again. Days and weeks change at midnight UTC."""
    midnight = (now // DAY + 1) * DAY
    if repeat == "DAILY":
        return midnight
    if repeat == "WEEKLY":
        weekday = datetime.datetime.fromtimestamp(midnight, datetime.UTC).weekday()
        return midnight + (7 - weekday) % 7 * DAY
    return 0.0


# ---------------------------------------------------------------- progress


def _store(world, player: Player, quest: QuestDef) -> None:
    player.quests_changed.add(quest.key)
    player.next_marks_at = 0.0
    world.journal.quest(player, quest.id, player.quests.get(quest.key))


def _running(world, player: Player):
    """Quests somebody is working on: definition, progress and the objectives of the current stage."""
    for key, state in player.quests.items():
        quest = world.content.quests.get(key)
        if quest and state.state == "ACTIVE":
            yield quest, state, _objectives(quest, state)


def _objectives(quest: QuestDef, state: Progress) -> tuple[ObjectiveDef, ...]:
    """Also makes the counts fit, because the quest may have been edited since."""
    state.stage = min(state.stage, len(quest.stages) - 1)
    objectives = quest.stages[state.stage].objectives
    state.counts = (state.counts + [0] * len(objectives))[: len(objectives)]
    return objectives


def accept(world, player: Player, quest: QuestDef) -> str | None:
    if problem := unavailable(world, player, quest):
        return problem
    if sum(state.state != "DONE" for state in player.quests.values()) >= MOST_ACTIVE:
        return f"You can do at most {MOST_ACTIVE} quests at the same time."
    old = player.quests.get(quest.key)
    state = Progress(quest.id, "ACTIVE", 0, [0] * len(quest.stages[0].objectives), old.times if old else 0)
    player.quests[quest.key] = state
    _store(world, player, quest)
    player.events.append((p.E_NOTE, f"New quest: {quest.name}."))
    explored(world, player)  # they may be standing right there
    return None


def abandon(world, player: Player, key: str) -> str | None:
    quest, state = world.content.quests.get(key), player.quests.get(key)
    if quest is None or state is None or state.state == "DONE":
        return "You are not doing that quest."
    if state.times:
        state.state = "DONE"  # still counts as done before
    else:
        del player.quests[key]
    _store(world, player, quest)
    return None


def _advance(world, player: Player, quest: QuestDef, state: Progress, index: int, amount: int) -> None:
    objectives = _objectives(quest, state)
    state.counts[index] = min(objectives[index].amount, state.counts[index] + amount)
    if all(count >= o.amount for count, o in zip(state.counts, objectives, strict=True)):
        state.stage += 1
        if state.stage < len(quest.stages):
            state.counts = [0] * len(quest.stages[state.stage].objectives)
            player.events.append((p.E_HINT, f"{quest.name}: {quest.stages[state.stage].journal}"))
        else:
            state.state, state.stage, state.counts = "READY", len(quest.stages) - 1, [o.amount for o in objectives]
            player.events.append((p.E_HINT, f"{quest.name} is complete. Go back for your reward."))
    _store(world, player, quest)


def _happened(world, player: Player, kind: str, target: str) -> None:
    for quest, state, objectives in list(_running(world, player)):
        for i, objective in enumerate(objectives):
            if objective.kind == kind and objective.target == target and state.counts[i] < objective.amount:
                _advance(world, player, quest, state, i, 1)
                break  # the stage may have changed


def needs(world, player: Player, key: str) -> bool:
    """Whether a quest they are doing asks for some of these."""
    for quest_key, state in player.quests.items():
        quest = world.content.quests.get(quest_key)
        if quest and state.state == "ACTIVE":
            wanted = (goal for stage in quest.stages[state.stage :] for goal in stage.objectives)
            if any(goal.kind == "DELIVER" and goal.target == key for goal in wanted):
                return True
    return False


def killed(world, player: Player, monster: str) -> None:
    _happened(world, player, "KILL", monster)


def explored(world, player: Player) -> None:
    for place in world.places_at(player.x, player.y):
        _happened(world, player, "EXPLORE", place)


# ------------------------------------------------------------------ reward


def _xp(world, player: Player, quest: QuestDef) -> int:
    """Grows with the server's rate, or quests would be worthless next to hunting."""
    return round(quest.xp * world.rate_for(player, "XP"))


def finish(world, player: Player, quest: QuestDef) -> str | None:
    state = player.quests.get(quest.key)
    if state is None or state.state != "READY":
        return "You have not done that yet."
    if problem := items.reward(world, player, quest.gold, quest.items, "QUEST", quest=quest.key):
        return problem
    state.state, state.times = "DONE", state.times + 1
    state.available_at = next_time(quest.repeat, time.time())
    _store(world, player, quest)
    player.events.append((p.E_NOTE, f"Quest complete: {quest.name}."))
    if xp := _xp(world, player, quest):
        combat.gain_xp(world, player, xp)
    return None


# --------------------------------------------------------------- promotion


def promotions(world, player: Player) -> list:
    return [v for v in world.content.vocations.values() if v.promotes_from == player.vocation.key]


def not_ready(world, player: Player, vocation) -> str | None:
    """Why somebody cannot be promoted to a class yet, or None."""
    if player.level < vocation.level:
        return f"Come back when you have reached level {vocation.level}."
    if vocation.quest and not finished(player, vocation.quest):
        quest = world.content.quests.get(vocation.quest)
        return f"First you have to prove yourself: finish the quest {quest.name if quest else vocation.quest}."
    if player.gold < vocation.gold:
        return f"The ceremony costs {coins(vocation.gold)}. You carry {coins(player.gold)}."
    return None


def promote(world, player: Player, vocation) -> str | None:
    if problem := not_ready(world, player, vocation):
        return problem
    become(world, player, vocation)
    return None


def become(world, player: Player, vocation) -> None:
    items.change_gold(world, player, -vocation.gold, "PROMOTION", world.journal.operation())
    before, player.vocation = player.vocation, vocation
    new = [s for s in world.content.spells.values() if s.level <= player.level and not s.mastery and vocation.is_a(s.vocations) and not before.is_a(s.vocations)]
    combat.tell_learned(player, new)
    world.set_look(player, player.outfit or vocation.look)
    player.recompute()
    player.hp, player.mp = player.max_hp, player.max_mp
    player.next_marks_at = 0.0
    world.health_changed(player)
    world.journal.promoted(player)
    world.show(player.x, player.y, p.E_AREA, "HOLY", [(player.x + dx, player.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    world.show(player.x, player.y, p.E_TEXT, player.x, player.y, f"{vocation.name}!")
    world.notices.append(f"{player.name} is now a {vocation.name}.")


# ------------------------------------------------------------ conversation


def _at(world, player: Player, npc: str) -> list[tuple[QuestDef, str]]:
    """The quests somebody can talk about here: "?" there is something to do now, "!" new, "" under way."""
    found = []
    for quest in world.content.quests.values():
        state = player.quests.get(quest.key)
        if state and state.state == "READY":
            if quest.receiver == npc:
                found.append((quest, "?"))
            elif quest.giver == npc:
                found.append((quest, ""))
        elif state and state.state == "ACTIVE":
            here = [
                o for o, count in zip(_objectives(quest, state), state.counts, strict=True)
                if o.npc == npc and count < o.amount
            ]  # fmt: skip
            if here:
                ready = any(o.kind == "TALK" or items.spare(player, world.content.items[o.target]) >= o.amount for o in here)
                found.append((quest, "?" if ready else ""))
            elif quest.giver == npc:
                found.append((quest, ""))
        elif quest.giver == npc and not unavailable(world, player, quest):
            found.append((quest, "!"))
    return found


def marks(world, player: Player) -> dict[int, str]:
    """What to show over the heads of townspeople in view."""
    found = {}
    for npc in player.known:
        if isinstance(npc, Npc):
            signs = {sign for _, sign in _at(world, player, npc.kind.key)}
            if npc.kind.trainer and any(not_ready(world, player, v) is None for v in promotions(world, player)):
                signs.add("!")
            if sign := "?" if "?" in signs else "!" if "!" in signs else "":
                found[npc.id] = sign
    return found


def _page(text: str, *choices: tuple, reward: dict | None = None) -> dict:
    """Each choice is an id, a label and maybe a sign."""
    return {"text": text, "choices": [(*choice, "")[:3] for choice in choices], "reward": reward}


POWER_NAMES = {"HEALTH": "health", "MANA": "mana", "POWER": "damage", "HEALING": "healing", "CRIT": "critical hits"}

BACK = ("", "Let us talk about something else.")


def _reward(world, player: Player, quest: QuestDef) -> dict:
    return {"xp": _xp(world, player, quest), "gold": quest.gold, "items": [(kind.key, amount) for kind, amount in quest.items]}


def _topic(npc: Npc, path: str) -> dict | None:
    """`path` is the way to a topic: "0.2" is the third answer to the first."""
    here = {"topics": npc.kind.topics}
    try:
        for step in path.split("."):
            here = here.get("topics", ())[int(step)]
    except (ValueError, IndexError):
        return None
    return here


def talk(world, player: Player, npc: Npc, choice: str) -> dict | str:
    """The page a choice leads to, or why it leads nowhere."""
    kind = npc.kind
    word, _, rest = choice.partition(":")
    if word == "t" and (topic := _topic(npc, rest)):
        more = [(f"t:{rest}.{i}", t["ask"]) for i, t in enumerate(topic.get("topics", ()))]
        return _page(topic["say"], *more, BACK)
    if word == "promote" and kind.trainer:
        return _promotion(world, player, rest)
    if word == "ascend" and kind.trainer:
        return _ascension(world, player, rest == "yes")
    quest = world.content.quests.get(rest)
    if quest and word in ("quest", "accept", "give", "finish"):
        if quest.key not in {q.key for q, _ in _at(world, player, kind.key)}:
            return "They have nothing to say about that any more."
        if word == "accept" and quest.giver == kind.key:
            if problem := accept(world, player, quest):
                return problem
            return _page(quest.stages[0].journal, ("", "I am on it."))
        if word == "finish" and quest.receiver == kind.key:
            if problem := finish(world, player, quest):
                return problem
            return _start(world, player, npc)
        if word == "give" and (problem := _give(world, player, quest, kind.key)):
            return problem
        return _about(world, player, quest, kind.key)
    return _start(world, player, npc)


def _start(world, player: Player, npc: Npc) -> dict:
    kind = npc.kind
    choices = [(f"quest:{quest.key}", quest.name, sign) for quest, sign in _at(world, player, kind.key)]
    if kind.trainer:
        choices += [(f"promote:{v.key}", f"I want to become a {v.name}.") for v in promotions(world, player)]
        if pets.next_ascension(world, player):
            choices.append(("ascend", "What is ascension?"))
    choices += [(f"t:{i}", topic["ask"]) for i, topic in enumerate(kind.topics)]
    return _page(kind.greeting, *choices)


def _about(world, player: Player, quest: QuestDef, npc: str) -> dict:
    state = player.quests.get(quest.key)
    if state is None or state.state == "DONE":
        if problem := unavailable(world, player, quest):
            return _page(problem, BACK)
        return _page(
            quest.offer, (f"accept:{quest.key}", "I will do it."), ("", "Maybe later."), reward=_reward(world, player, quest)
        )
    if state.state == "READY":
        if quest.receiver == npc:
            return _page(quest.done, (f"finish:{quest.key}", "Thank you."), reward=_reward(world, player, quest))
        return _page("You are done. Go and get your reward.", BACK)
    objectives = _objectives(quest, state)
    for i, objective in enumerate(objectives):
        if objective.npc != npc or state.counts[i] >= objective.amount:
            continue
        if objective.kind == "TALK":
            _advance(world, player, quest, state, i, 1)
            more = (f"quest:{quest.key}", "Go on.") if quest.key in {q.key for q, sign in _at(world, player, npc) if sign == "?"} else BACK
            return _page(objective.say, more)
        wanted = world.content.items[objective.target]
        have = items.spare(player, wanted)
        if have >= objective.amount:
            return _page(f"Did you bring {several(objective.amount, wanted.name)}?", (f"give:{quest.key}", "Here you are."), BACK)
        return _page(f"I am waiting for {several(objective.amount, wanted.name)}. You have {have} so far.", BACK)
    return _page(quest.stages[state.stage].journal, BACK)


def _give(world, player: Player, quest: QuestDef, npc: str) -> str | None:
    state = player.quests.get(quest.key)
    if state is None or state.state != "ACTIVE":
        return "You are not doing that quest."
    for i, objective in enumerate(_objectives(quest, state)):
        if objective.kind == "DELIVER" and objective.npc == npc and state.counts[i] < objective.amount:
            wanted = world.content.items[objective.target]
            if items.spare(player, wanted) < objective.amount:
                return f"You do not have {several(objective.amount, wanted.name)}."
            items.spend(world, player, wanted, objective.amount, world.journal.operation(), "QUEST", quest=quest.key)
            _advance(world, player, quest, state, i, objective.amount)
            return None
    return "There is nothing to hand over."


def _promotion(world, player: Player, key: str) -> dict | str:
    key, _, sure = key.partition(":")
    vocation = next((v for v in promotions(world, player) if v.key == key), None)
    if vocation is None:
        return "That is not a path you can take."
    problem = not_ready(world, player, vocation)
    if sure:
        return problem or promote(world, player, vocation) or _page(f"Rise, {player.name} the {vocation.name}.", ("", "Thank you."))
    old = player.vocation
    better = [
        f"{vocation.hp_per_level - old.hp_per_level:+} health and {vocation.mp_per_level - old.mp_per_level:+} mana for every level",
        f"{vocation.hp_regen} health and {vocation.mp_regen} mana back every 10 seconds instead of {old.hp_regen} and {old.mp_regen}",
        f"{vocation.death_loss_bp / 100:g}% of your experience lost on death instead of {old.death_loss_bp / 100:g}%",
    ]
    better += [
        f"{key.lower()} worth {vocation.scaling[key] * 100 - 100:+.0f}%" for key in vocation.scaling if vocation.scaling[key] != 1
    ]
    better += [f"the spell {s.name}" for s in world.content.spells.values() if vocation.key in s.vocations]
    text = f"As a {vocation.name} you get {'; '.join(better)}."
    if problem:
        return _page(f"{text} {problem}", BACK)
    cost = f" It costs {coins(vocation.gold)}." if vocation.gold else ""
    return _page(f"{text}{cost} There is no way back.", (f"promote:{key}:yes", f"Make me a {vocation.name}."), BACK)


def _ascension(world, player: Player, sure: bool) -> dict | str:
    step = pets.next_ascension(world, player)
    if step is None:
        return "There is nothing above you any more."
    problem = pets.not_ready(player, step)
    if sure:
        return problem or pets.ascend(world, player) or _page(f"You have risen, {player.name}. Now walk the way again.", ("", "Thank you."))
    gains = [f"{percent}% more {POWER_NAMES[power]}" for power, percent in step.powers]
    gains += [f"{step.points} attribute points"] if step.points else []
    cost = [coins(step.gold)] if step.gold else []
    cost += [several(amount, kind.name) for kind, amount in step.items]
    text = (
        f"Whoever ascends starts again from level {step.back_to}, but keeps everything else. You get {', '.join(gains)}, for good. "
        f"It takes level {step.level} and {', '.join(cost) or 'nothing more'}."
    )
    if problem:
        return _page(f"{text} {problem}", BACK)
    return _page(f"{text} There is no way back.", ("ascend:yes", "Let me ascend."), BACK)


# --------------------------------------------------------------- quest log


def describe(world, player: Player, key: str) -> dict | None:
    """How the quest log shows a quest, or None if it does not."""
    quest, state = world.content.quests.get(key), player.quests.get(key)
    if quest is None or state is None:
        return None
    entry = {"name": quest.name, "state": state.state, "repeat": quest.repeat, "text": "", "stage": state.stage, "goals": [], "again": 0}
    if state.state == "DONE":
        return entry | {"again": state.available_at if quest.repeat != "NEVER" else 0}
    if state.state == "READY":
        name = next((n.name for n in world.content.npcs if n.key == quest.receiver), "")
        return entry | {"text": f"Go back to {name} for your reward."}
    objectives = _objectives(quest, state)
    goals = [(o.text, count, o.amount) for o, count in zip(objectives, state.counts, strict=True)]
    return entry | {"text": quest.stages[state.stage].journal, "goals": goals}
