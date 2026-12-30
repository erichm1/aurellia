"""Makes the exercise weapons, what the store asks for them, and the dummy they are for.

    server\\.venv\\Scripts\\python tools\\make_exercise.py

It replaces only its own things, so running it again is safe, but prices that were changed in
the studio are lost. The dummies themselves stand where make_town.py puts them.
"""

from ways import merged, read, write

# skill: name, what it is for, who can use it
WEAPONS = {
    "SWORD": ("Sword", "sword skill", ["vanguard"]),
    "AXE": ("Axe", "axe skill", ["vanguard"]),
    "CLUB": ("Club", "club skill", ["vanguard"]),
    "MELEE": ("Wraps", "fist skill", ["monk"]),
    "SHIELDING": ("Shield", "shielding", []),
    "DISTANCE": ("Bow", "distance skill", ["ranger"]),
    "MAGIC": ("Wand", "magic level", []),
}
# Charges, and crowns: the more at once, the less for each.
SIZES = {"": (5000, 100), "Durable ": (7500, 145), "Lasting ": (14_000, 260), "Grand ": (25_000, 440)}

items, products = [], []
for skill, (thing, teaches, classes) in WEAPONS.items():
    for size, (charges, price) in SIZES.items():
        name = f"{size}Exercise {thing}"
        key = name.lower().replace(" ", "_")
        hours = f"{charges * 2 / 3600:.1f}".removesuffix(".0")
        items.append({
            "key": key, "name": name, "sprite": key, "kind": "GOODS", "value": 1, "max_stack": charges, "exercise": skill,
            "description": f"Use it near an exercise dummy. Each charge trains {teaches} at least seven times as much as a hit on a training dummy.",
        } | ({"vocations": classes} if classes else {}))  # fmt: skip
        products.append({
            "key": key, "name": name, "sprite": key, "category": "Exercise", "price": price,
            "description": f"{charges:,} charges, one every two seconds: about {hours} hours of {teaches}.", "items": [{"item": key, "quantity": charges}],
        })  # fmt: skip

DUMMY = {
    "key": "exercise_dummy", "name": "Exercise Dummy", "look": {"sprite": "exercise_dummy"}, "level": 1, "hp_max": 100_000, "xp_reward": 0, "step_ms": 1000,
    "armor": 0, "aggro_range": 0, "leash_range": 1, "retarget_rule": "NEAREST", "is_dummy": True, "is_exercise": True,
    "abilities": [{"key": "stand_still", "kind": "MELEE", "element": "PHYSICAL", "power_min": 1, "power_max": 1, "cooldown_ms": 2000}],
    "gold_min": 0, "gold_max": 0, "loot": [],
}  # fmt: skip

write("items.json", merged(read("items.json"), items))
write("store.json", merged(read("store.json"), products))
write("monsters.json", merged(read("monsters.json"), [DUMMY]))
print(f"{len(items)} exercise weapons")
