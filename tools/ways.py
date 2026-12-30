"""Adds what a tool has made to the content, without touching anything else."""

import json

from cave import CONTENT, MAPS


def read(name):
    return json.loads((CONTENT / name).read_text("utf-8"))


def write(name, data):
    (CONTENT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n")


# What leaves the first thing leaves the other one just as often, so that rangers find crossbows as well as bows, and wardens rods.
TWINS = {
    "long_bow": "heavy_crossbow", "hollow_bow": "hollow_crossbow", "mourning_staff": "mourning_rod",
    **{f"{prefix}_{one}": f"{prefix}_{other}" for prefix in ("ascendant", "riven", "bloodroot") for one, other in (("bow", "crossbow"), ("staff", "rod"))},
}  # fmt: skip
# And what leaves a wand leaves a scythe for necromancers.
SCYTHES = {
    "apprentice_wand": "bone_sickle", "ember_wand": "grave_scythe", "frost_staff": "soul_scythe",
    **{f"{prefix}_staff": f"{prefix}_scythe" for prefix in ("mourning", "ascendant", "riven", "bloodroot", "dreamshard")},
}  # fmt: skip


def twinned(loot):
    for twins in (TWINS, SCYTHES):
        there = {row["item"] for row in loot}
        loot = [new for row in loot for new in (row, row | {"item": twins.get(row["item"])}) if new is row or new["item"] and new["item"] not in there]
    return loot


def merged(old, new):
    """What is already there keeps its place, and what this made before is replaced."""
    fresh = {entry["key"]: entry for entry in new}
    return [fresh.pop(entry["key"], entry) for entry in old] + list(fresh.values())


def open_gate(world, to_map, at, to, level=1, hall="starter"):
    """A portal that leads to another map, in Rivermeet or another hall."""
    start = next(entry for entry in world["maps"] if entry["key"] == hall)
    gate = {"kind": "PORTAL", "x": at[0], "y": at[1], "to_map": to_map, "to_x": to[0], "to_y": to[1], "level": level}
    others = [link["to_map"] for link in start["links"]]
    if to_map in others:
        start["links"][others.index(to_map)] = gate
    else:
        start["links"].append(gate)
    file = MAPS / f"{hall}.json"
    town = json.loads(file.read_text("utf-8"))
    tile = at[1] * town["width"] + at[0]
    if town["palette"][town["objects"][tile]] == "portal":
        return
    assert not town["objects"][tile], "Something else stands where the portal should be."
    if "portal" not in town["palette"]:
        town["palette"].append("portal")
    town["objects"][tile] = town["palette"].index("portal")
    file.write_text(json.dumps(town, separators=(",", ":")), "utf-8")
