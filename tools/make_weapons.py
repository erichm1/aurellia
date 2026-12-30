"""Gives every class weapons of its own: swords, axes and clubs for vanguards, bows and crossbows for rangers,
wands for arcanists, rods for wardens, fist weapons for monks and scythes for necromancers.

    server\\.venv\\Scripts\\python tools\\make_weapons.py

Run it after make_ordeals.py and make_wilds.py. It can run as often as you like:
what is already as it should be stays as it is.
"""

from ways import SCYTHES, merged, read, twinned, write

CLASS = {"SWORD": "vanguard", "AXE": "vanguard", "CLUB": "vanguard", "DISTANCE": "ranger", "MELEE": "monk"}
# Magic weapons: wands for one class, rods for the other. Their keys are older than their names.
WANDS = {"apprentice_wand": "Apprentice Wand", "ember_wand": "Ember Wand", "frost_staff": "Frost Wand", "mourning_staff": "Mourning Wand"}
RODS = {"oak_staff": "Oak Rod", "vine_staff": "Vine Rod", "dawn_sceptre": "Dawn Rod"}
# For necromancers: as good as the wand each one goes with. The scythes of the bosses have words of their own.
REAPING = {
    "bone_sickle": ("Bone Scythe", "ARCANE", ""), "grave_scythe": ("Grave Scythe", "ARCANE", ""), "soul_scythe": ("Soul Scythe", "ICE", ""),
    "mourning_scythe": ("Mourning Scythe", "ARCANE", ""), "ascendant_scythe": ("Ascendant Scythe", "ARCANE", "He kept it for the day his servants would leave him."),
    "riven_scythe": ("Riven Scythe", "ICE", "It counts under its breath."), "bloodroot_scythe": ("Bloodroot Scythe", "NATURE", "What it cuts grows back wrong."),
    "dreamshard_scythe": ("Dreamshard Scythe", "ARCANE", "Whoever it touches dreams of standing up again."),
}  # fmt: skip
SHOP = {"brann": (("heavy_crossbow", 1400), ("fire_bolt", 12)), "mirelle": (("bone_sickle", 30), ("grave_scythe", 390))}


def like(items, source, key, name, **changes):
    return {**items[source], "key": key, "name": name, "sprite": key, **changes}


def main():
    items = {item["key"]: item for item in read("items.json")}
    new = [
        like(items, "long_bow", "heavy_crossbow", "Heavy Crossbow", ammo="BOLT", attack=18, value=700, level_required=22),
        like(items, "hollow_bow", "hollow_crossbow", "Hollow Crossbow", ammo="BOLT", attack=27),
        like(items, "mourning_staff", "mourning_rod", "Mourning Rod", element="NATURE", vocations=["warden"]),
        like(items, "fire_arrow", "fire_bolt", "Fire Bolt", ammo="BOLT", attack=10, value=4, level_required=16),
        like(items, "steel_arrow", "steel_bolt", "Steel Bolt", ammo="BOLT", attack=13, value=7, level_required=24),
    ]
    for wand, scythe in SCYTHES.items():
        name, element, words = REAPING[scythe]
        new.append(like(items, wand, scythe, name, element=element, vocations=["necromancer"], **({"description": words} if words else {})))
    all_items = merged(read("items.json"), new)
    for item in all_items:
        if item.get("vocations") == ["arcanist", "warden"]:  # what all who live by their mana can wear
            item["vocations"].append("necromancer")
        if item["key"] in WANDS:
            item |= {"name": WANDS[item["key"]], "vocations": ["arcanist"]}
        elif item["key"] in RODS:
            item |= {"name": RODS[item["key"]], "vocations": ["warden"]}
        elif item.get("slot") == "AMMO":
            item["vocations"] = ["ranger"]
        elif item.get("weapon_skill") in CLASS:
            item["vocations"] = [CLASS[item["weapon_skill"]]]
    write("items.json", all_items)

    monsters = read("monsters.json")
    for monster in monsters:
        monster["loot"] = twinned(monster.get("loot", []))
    write("monsters.json", monsters)

    world = read("world.json")
    for npc in (npc for entry in world["maps"] for npc in entry["npcs"]):
        sold = {row["item"] for row in npc.get("sells", [])}
        npc["sells"] = npc.get("sells", []) + [{"item": key, "price": price} for key, price in SHOP.get(npc["key"], ()) if key not in sold]
    write("world.json", world)
    print(f"{sum(item.get('slot') in ('MAIN_HAND', 'AMMO') for item in all_items)} weapons and kinds of ammunition, each for its class")


main()
