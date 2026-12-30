"""Checks the passive tree in tree.json. A part of sync.py."""

from game import rules, tree as web

MOST_NODES = 3000
FIELDS = {
    "per_level": (1, 10), "most": (0, MOST_NODES), "per_ascension": (0, 200), "attribute": (1, 100), "socket": (100, 1000),
    "refund": (0, 10_000), "free_until": (0, 1000),
}  # fmt: skip
NODE = {"id", "kind", "name", "x", "y", "effects"}
SPECIAL = ("RAGE", "EXECUTE", "OPENING", "SHIELD", "BLOOD", "SERVANTS")  # too strong for small nodes


def check(sync, data: dict, vocations: list[dict]) -> dict:
    fail, whole = sync.ContentError, sync._whole
    if not isinstance(data, dict) or set(data) != {*FIELDS, "nodes", "links"}:
        raise fail("The passive tree is incomplete or has an unknown field.")
    tree = {key: whole(data[key], *limits, f"The passive tree: {key.replace('_', ' ')}") for key, limits in FIELDS.items()}
    if not isinstance(data["nodes"], list) or not 1 <= len(data["nodes"]) <= MOST_NODES:
        raise fail(f"The passive tree can have up to {MOST_NODES} nodes.")
    nodes = [_node(sync, entry) for entry in data["nodes"]]
    ids = {node["id"] for node in nodes}
    if len(ids) != len(nodes):
        raise fail("Two nodes of the passive tree have the same number.")

    links = set()
    for link in data["links"]:
        if not isinstance(link, list) or len(link) != 2 or link[0] == link[1] or not ids.issuperset(link):
            raise fail("A line in the passive tree does not connect two nodes.")
        links.add((min(link), max(link)))
    starts = {node["id"]: node["class"] for node in nodes if node["kind"] == "START"}
    first = {entry["key"]: entry["name"] for entry in vocations if entry.get("tier", 1) == 1}
    if sorted(starts.values()) != sorted(first):
        raise fail("The passive tree needs exactly one start for every class that characters can start with.")
    near: dict[int, set[int]] = {id: set() for id in ids}
    for a, b in links:
        near[a].add(b)
        near[b].add(a)
    for id, key in starts.items():
        # Starts of other classes are no way through, because nobody can learn them.
        seen, queue = {id}, [id]
        while queue:
            for there in near[queue.pop()] - seen - starts.keys():
                seen.add(there)
                queue.append(there)
        if missing := len(ids) - len(starts) - len(seen) + 1:
            lonely = next(node for node in nodes if node["id"] not in seen and node["kind"] != "START")
            raise fail(f"{first[key]} cannot reach {missing} nodes of the passive tree, such as {lonely['name']} (number {lonely['id']}).")
    return tree | {"nodes": nodes, "links": [list(link) for link in sorted(links)]}


def _node(sync, entry) -> dict:
    fail, whole = sync.ContentError, sync._whole
    if not isinstance(entry, dict) or set(entry) != NODE | ({"class"} if entry.get("kind") == "START" else set()):
        raise fail("A node of the passive tree is incomplete or has an unknown field.")
    name, kind = sync._text(entry["name"], 40, "The name of a node"), entry["kind"]
    if kind not in web.KINDS:
        raise fail(f"{name}: unknown kind of node.")
    effects = entry["effects"]
    if not isinstance(effects, list) or len(effects) > 6:
        raise fail(f"{name} can do up to 6 things.")
    if bool(effects) != (kind in ("SMALL", "NOTABLE", "KEYSTONE")):
        raise fail(f"{name}: {'choose what it does' if not effects else 'this kind of node has no effects of its own'}.")
    found = []
    for effect in effects:
        if not isinstance(effect, dict) or set(effect) != {"effect", "target", "value"}:
            raise fail(f"{name}: an effect is incomplete.")
        what, target = effect["effect"], effect["target"]
        if what not in web.EFFECTS or target not in sync.TARGETS.get(what, ("",)):
            raise fail(f"{name}: choose what it does.")
        if what in SPECIAL and kind == "SMALL":
            raise fail(f"{name}: only notables and keystones can do that.")
        most = min(web.EFFECTS[what], rules.ATTRIBUTE_CAP)
        value = whole(effect["value"], -most if kind == "KEYSTONE" else 1, most, f"{name}: strength")
        if not value:
            raise fail(f"{name}: an effect of nothing.")
        found.append({"effect": what, "target": target, "value": value})
    if len({(e["effect"], e["target"]) for e in found}) != len(found):
        raise fail(f"{name} has the same effect twice.")
    node = {
        "id": whole(entry["id"], 1, 1_000_000, f"{name}: number"), "kind": kind, "name": name,
        "x": whole(entry["x"], -20_000, 20_000, f"{name}: place"), "y": whole(entry["y"], -20_000, 20_000, f"{name}: place"), "effects": found,
    }  # fmt: skip
    return node | ({"class": entry["class"]} if kind == "START" else {})
