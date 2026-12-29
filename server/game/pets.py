"""Pets, mounts and ascension: what belongs to a character and grows with it.

One pet can walk beside you and one can carry you. Both learn from your fights,
and their bonuses grow with their level. At their highest level they can evolve:
they start again from level 1, but are worth more from then on.

Ascension is the same for characters. Whoever has come far enough starts again
from a lower level and keeps a bonus for good.
"""

from . import forge, items, rules
from . import protocol as p
from .content import AscensionDef, PetDef
from .creatures import Pet, Player, pet_bonuses
from .gear import STAGES

SAVE_SECONDS = 60  # how often what they have learned is stored


def adopt(world, player: Player, kind: PetDef) -> str | None:
    """Uses up the item that wins it over."""
    if kind.key in player.pets:
        return f"You already have {kind.name}."
    if problem := forge.missing(player, 0, [(kind.item, 1)]):
        return problem
    items.spend(world, player, kind.item, 1, world.journal.operation(), "PET", pet=kind.key)
    pet = player.pets[kind.key] = Pet(kind.key)
    _changed(world, player, pet)
    player.events.append((p.E_NOTE, f"{kind.name} is yours now. Open Pets to {'ride it' if kind.mount else 'take it along'}."))
    call(world, player, kind.key)
    return None


def _changed(world, player: Player, pet: Pet) -> None:
    player.pets_changed = True
    world.journal.pet(player, pet)


def call(world, player: Player, key: str) -> str | None:
    """Takes a pet along or sends it away. There is only ever one of each sort."""
    known = world.content.workshop.pets
    pet, kind = player.pets.get(key), known.get(key)
    if pet is None or kind is None:
        return "You do not have that pet."
    wanted = not pet.active
    for other in player.pets.values():
        if other.active and other.key in known and known[other.key].mount == kind.mount:
            other.active = False
            _changed(world, player, other)
    pet.active = wanted
    _changed(world, player, pet)
    player.recompute()
    world.redraw(player)
    return None


def learn(world, player: Player, amount: int) -> None:
    """Those that are with you learn from your fights."""
    grown = False
    for pet in player.pets.values():
        kind = world.content.workshop.pets.get(pet.key)
        if not pet.active or kind is None or pet.level >= kind.most_level:
            continue
        pet.xp += amount
        player.pets_changed = True
        before = pet.level
        while pet.level < kind.most_level and pet.xp >= (needed := rules.pet_xp(pet.level)):
            pet.xp -= needed
            pet.level += 1
        if pet.level >= kind.most_level:
            pet.xp = 0
        if pet.level > before:
            grown = True
            _changed(world, player, pet)
            player.events.append((p.E_NOTE, f"{kind.name} is now level {pet.level}."))
    if grown:
        player.recompute()
    if world.now >= player.pets_saved_at + SAVE_SECONDS:
        remember(world, player)


def remember(world, player: Player) -> None:
    """Call when they leave the game, so that nothing they learned is lost."""
    player.pets_saved_at = world.now
    for pet in player.pets.values():
        if pet.active:
            world.journal.pet(player, pet)


def evolve(world, player: Player, key: str) -> str | None:
    shop = world.content.workshop
    pet, kind = player.pets.get(key), shop.pets.get(key)
    if pet is None or kind is None:
        return "You do not have that pet."
    if pet.stage >= len(shop.evolution.pets):
        return f"{kind.name} cannot evolve any further."
    if pet.level < kind.most_level:
        return f"{kind.name} has to reach level {kind.most_level} first."
    step = shop.evolution.pets[pet.stage]
    if player.trade:
        return "Finish your trade first."
    if problem := forge.missing(player, step.gold, list(step.items)):
        return problem
    forge.pay(world, player, step.gold, list(step.items), "PET", world.journal.operation())
    pet.stage, pet.level, pet.xp = pet.stage + 1, 1, 0
    _changed(world, player, pet)
    player.recompute()
    world.redraw(player)
    player.events.append((p.E_NOTE, f"{kind.name} has evolved: stage {STAGES[pet.stage]}."))
    world.show(player.x, player.y, p.E_AREA, "HOLY", [(player.x, player.y)])
    return None


def act(world, player: Player, action: str, key: str) -> str | None:
    return evolve(world, player, key) if action == "evolve" else call(world, player, key)


def describe(player: Player) -> list[tuple]:
    """For their own client: key, stage, level, percent to the next level, whether it is with them, bonuses now."""
    shop = player.workshop
    return [
        (
            pet.key, pet.stage, pet.level, 0 if pet.level >= shop.pets[pet.key].most_level else pet.xp * 100 // rules.pet_xp(pet.level),
            pet.active, pet_bonuses(shop.pets[pet.key], pet, shop.evolution.pets),
        )
        for pet in player.pets.values() if pet.key in shop.pets
    ]  # fmt: skip


# --------------------------------------------------------------- ascension


def next_ascension(world, player: Player) -> AscensionDef | None:
    return next(iter(world.content.workshop.evolution.ascensions[player.ascension :]), None)


def not_ready(player: Player, step: AscensionDef) -> str | None:
    if player.level < step.level:
        return f"Come back when you have reached level {step.level}."
    return forge.missing(player, step.gold, list(step.items))


def ascend(world, player: Player) -> str | None:
    step = next_ascension(world, player)
    if step is None:
        return "There is nothing above you any more."
    if player.trade:
        return "Finish your trade first."
    if problem := not_ready(player, step):
        return problem
    forge.pay(world, player, step.gold, list(step.items), "ASCEND", world.journal.operation())
    player.ascension += 1
    player.points += step.points
    player.level = min(player.level, step.back_to)
    player.xp = rules.xp_for_level(player.level)
    player.recompute()
    player.hp, player.mp = player.max_hp, player.max_mp
    world.journal.ascended(player)
    world.redraw(player)
    world.health_changed(player)
    world.show(player.x, player.y, p.E_AREA, "HOLY", [(player.x + dx, player.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    world.show(player.x, player.y, p.E_TEXT, player.x, player.y, "Ascended!")
    world.notices.append(f"{player.name} has ascended for the {('first', 'second', 'third')[min(player.ascension, 3) - 1]} time.")
    return None
