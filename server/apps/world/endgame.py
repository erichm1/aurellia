"""Checks what refining, rarities, gems, recipes, evolution and pets cost and do. A part of sync.py.

Besides plain mistakes this refuses everything that would make gold out of
nothing: whatever comes out of a workshop is never worth more to a merchant than
what went in.
"""

from game import rules, wheel
from game.gear import AMMO, BACKPACK, ENCHANT_EFFECTS, MOST_PLUS, RARITIES, SLOTS, STAGES

from .models import ItemDef

WEARABLE = [slot for i, slot in enumerate(SLOTS) if i not in (AMMO, BACKPACK)]
MOST_GRADES = 6
FILES = ("refining.json", "rarities.json", "gems.json", "recipes.json", "evolution.json", "pets.json")


class Checks:
    """Shares the small checks of sync.py, which imports this module."""

    def __init__(self, sync, items: dict[str, ItemDef]):
        self.s, self.items = sync, items

    def fail(self, text: str):
        raise self.s.ContentError(text)

    def item(self, key, where: str) -> str:
        return self.s._item(self.items, key, where).key

    def goods(self, entries, where: str) -> list[dict]:
        found = self.s._goods(entries, self.items, where)
        if len({entry["item"] for entry in found}) != len(found):
            self.fail(f"{where} asks for the same item twice.")
        return found

    def worth(self, goods: list[dict]) -> int:
        return sum(self.items[entry["item"]].value * entry["quantity"] for entry in goods)

    def rows(self, value, low: int, high: int, what: str) -> list[dict]:
        if not isinstance(value, list) or not low <= len(value) <= high or not all(isinstance(row, dict) for row in value):
            self.fail(f"{what}: there must be {low if low == high else f'{low} to {high}'} of them.")
        return value

    def known(self, given: dict, fields: set[str], where: str) -> None:
        if not isinstance(given, dict) or set(given) != fields:
            odd = set(given) ^ fields if isinstance(given, dict) else {"everything"}
            self.fail(f"{where}: check the field {sorted(odd)[0]}.")

    def effect(self, entry, where: str, more: tuple[str, ...] = ()) -> dict:
        """{"effect", "target", "value"}: something an item or pet does."""
        self.known(entry, {"effect", "target", "value"}, where)
        effect, target = entry["effect"], entry["target"]
        if effect in more:
            if target:
                self.fail(f"{where}: this effect has no target.")
            return {"effect": effect, "target": "", "value": self.s._whole(entry["value"], 1, 100, f"{where}: strength")}
        self.check_effect(effect, target, where)
        return {"effect": effect, "target": target, "value": self.s._whole(entry["value"], 1, self.most(effect), f"{where}: strength")}

    def check_effect(self, effect, target, where: str) -> None:
        if not isinstance(effect, str) or effect not in ENCHANT_EFFECTS or target not in self.s.TARGETS.get(effect, ("",)):
            self.fail(f"{where}: choose what it does.")

    @staticmethod
    def most(effect: str) -> int:
        return rules.ATTRIBUTE_CAP if effect == "ATTRIBUTE" else 75 if effect == "RESIST" else ENCHANT_EFFECTS[effect] or 100

    # ---------------------------------------------------------------- files

    def refining(self, data) -> dict:
        self.known(data, {"ward", "levels"}, "Refining")
        whole, levels = self.s._whole, []
        for n, row in enumerate(self.rows(data["levels"], 1, MOST_PLUS, "The steps of refining"), start=1):
            where = f"Refining to +{n}"
            self.known(row, {"gold", "items", "success_bp", "fail_bp", "downgrade_bp", "break_bp", "power"}, where)
            odds = {key: whole(row[key], 0, 10_000, f"{where}: every chance") for key in ("success_bp", "fail_bp", "downgrade_bp", "break_bp")}
            if sum(odds.values()) != 10_000:
                self.fail(f"{where}: the four chances add up to {sum(odds.values()) / 100:g}%, but it has to be 100%.")
            if not odds["success_bp"]:
                self.fail(f"{where}: it needs some chance to work.")
            power = whole(row["power"], levels[-1]["power"] if levels else 0, 1000, f"{where}: power, at least that of the step before,")
            levels.append(
                {"gold": whole(row["gold"], 0, 10**6, f"{where}: gold"), "items": self.goods(row["items"], where), **odds, "power": power}
            )
        return {"ward": self.item(data["ward"], "Refining"), "levels": levels}

    def rarities(self, data) -> dict:
        self.known(data, {"ranks", "affixes", "boss_rolls", "scrap", "scrap_levels", "essence", "boss_levels", "level_power", "ahead"}, "The rarities")
        whole, ranks = self.s._whole, []
        for name, row in zip(RARITIES, self.rows(data["ranks"], len(RARITIES), len(RARITIES), "Rarities"), strict=True):
            self.known(row, {"affixes", "weight", "power", "essence", "gold", "items", "rise", "levels", "from_level"}, name)
            ranks.append(
                {
                    "affixes": whole(row["affixes"], 0, 8, f"{name}: bonuses"), "weight": whole(row["weight"], 0, 10**6, f"{name}: how likely"),
                    "power": whole(row["power"], 0, 1000, f"{name}: power"), "essence": whole(row["essence"], 0, 1000, f"{name}: what melting gives"),
                    "gold": whole(row["gold"], 0, 10**6, f"{name}: gold"), "items": self.goods(row["items"], name),
                    "rise": whole(row["rise"], 0, 100, f"{name}: chance to become rarer"),
                    "levels": whole(row["levels"], ranks[-1]["levels"] if ranks else 0, 100, f"{name}: item levels, at least those of the rarity before,"),
                    "from_level": whole(row["from_level"], 1, 1000, f"{name}: from level"),
                }
            )  # fmt: skip
        if ranks[0]["affixes"] or not ranks[0]["weight"] or ranks[0]["levels"] or ranks[0]["from_level"] > 1:
            self.fail("Common items are plain, and it must be possible to find them everywhere.")
        if ranks[-1]["rise"]:
            self.fail(f"Nothing is rarer than {RARITIES[-1]}.")
        scrap, essence = (self.item(data[key], "Melting") for key in ("scrap", "essence"))
        if scrap == essence:
            self.fail("Melting needs two different materials.")
        found = {
            "ranks": ranks, "affixes": [self.affix(row) for row in self.rows(data["affixes"], 1, 60, "Bonuses")],
            "boss_rolls": whole(data["boss_rolls"], 1, 20, "How often a boss rolls"), "scrap": scrap,
            "scrap_levels": whole(data["scrap_levels"], 1, 1000, "Levels for one more piece of scrap"), "essence": essence,
            "boss_levels": whole(data["boss_levels"], 0, 100, "Item levels for bosses"), "level_power": whole(data["level_power"], 0, 20, "Percent stronger for each item level"),
            "ahead": whole(data["ahead"], 0, 1000, "How far below the item level it can be worn"),
        }  # fmt: skip
        keys = [affix["key"] for affix in found["affixes"]]
        if len(set(keys)) != len(keys):
            self.fail("Two bonuses have the same key.")
        self.no_gold_from_melting(found)
        return found

    def affix(self, row: dict) -> dict:
        name = self.s._text(row.get("name"), 40, "A bonus's name")
        self.known(row, {"key", "name", "effect", "target", "slots", "rank", "low", "high", "growth", "weight"}, name)
        self.s._text(row["key"], 40, f"{name}: key")
        self.check_effect(row["effect"], row["target"], name)
        if not isinstance(row["slots"], list) or not row["slots"] or not all(slot in WEARABLE for slot in row["slots"]):
            self.fail(f"{name}: choose what can have it.")
        whole, most = self.s._whole, self.most(row["effect"])
        low = whole(row["low"], 1, most, f"{name}: the least")
        return row | {
            "low": low, "high": whole(row["high"], low, most, f"{name}: the most"), "growth": whole(row["growth"], 0, 100, f"{name}: growth"),
            "rank": whole(row["rank"], 1, len(RARITIES) - 1, f"{name}: rarity"), "weight": whole(row["weight"], 1, 10**6, f"{name}: how likely"),
        }  # fmt: skip

    def no_gold_from_melting(self, data: dict) -> None:
        for row in self.items.values():
            if row.slot not in WEARABLE:
                continue
            scrap = self.items[data["scrap"]].value * (1 + row.level_required // data["scrap_levels"])
            if scrap + self.items[data["essence"]].value * data["ranks"][0]["essence"] > row.value:
                self.fail(f"Melting {row.name} would give more than it is worth to a merchant. Make the scrap worth less.")

    def gems(self, data) -> dict:
        self.known(data, {"combine", "grades"}, "The gems")
        whole = self.s._whole
        grades = []
        for n, row in enumerate(self.rows(data["grades"], 1, MOST_GRADES, "Grades of gems"), start=1):
            where = f"Gems of grade {n}"
            self.known(row, {"gold", "chance", "shatter", "safe_gold"}, where)
            grades.append(
                {
                    "gold": whole(row["gold"], 0, 10**8, f"{where}: gold"), "chance": whole(row["chance"], 1, 100, f"{where}: chance"),
                    "shatter": whole(row["shatter"], 0, 100, f"{where}: shatter"), "safe_gold": whole(row["safe_gold"], 0, 10**8, f"{where}: gold"),
                }
            )  # fmt: skip
        found = {"combine": whole(data["combine"], 2, 10, "Gems that make a better one"), "grades": grades}
        kinds: dict[tuple[str, int], ItemDef] = {}
        for row in self.items.values():
            if row.gem is None:
                continue
            thing = row.gem["family"], row.gem["grade"]
            if thing in kinds:
                self.fail(f"{row.name} and {kinds[thing].name} are the same gem.")
            if thing[1] > len(grades):
                self.fail(f"{row.name}: there are only {len(grades)} grades of gems.")
            kinds[thing] = row
        for (family, grade), row in kinds.items():
            better = kinds.get((family, grade + 1))
            if better and better.value > found["combine"] * row.value + grades[grade - 1]["gold"]:
                self.fail(f"{better.name} is worth more than what it is made of, which would make free gold.")
        return found

    def recipes(self, data) -> list[dict]:
        found, keys = [], set()
        for row in self.rows(data, 0, 300, "Recipes"):
            item = self.s._item(self.items, row.get("item"), "A recipe")
            where = f"The recipe for {item.name}"
            self.known(row, {"key", "item", "quantity", "level", "gold", "items", "chance"}, where)
            if self.s._text(row["key"], 50, f"{where}: key") in keys:
                self.fail(f"Two recipes have the key {row['key']}.")
            keys.add(row["key"])
            whole = self.s._whole
            made = {
                "key": row["key"], "item": item.key, "quantity": whole(row["quantity"], 1, 1000, f"{where}: how many"),
                "level": whole(row["level"], 1, 1000, f"{where}: level"), "gold": whole(row["gold"], 0, self.s.MOST_GOLD, f"{where}: gold"),
                "items": self.goods(row["items"], where), "chance": whole(row["chance"], 1, 100, f"{where}: chance"),
            }  # fmt: skip
            if not made["items"]:
                self.fail(f"{where} needs some materials.")
            if item.value * made["quantity"] > self.worth(made["items"]) + made["gold"]:
                self.fail(f"{where}: what comes out is worth more than what goes in, which would make free gold.")
            found.append(made)
        return found

    def evolution(self, data) -> dict:
        self.known(data, {"stages", "pets", "ascensions"}, "Evolution")
        whole = self.s._whole

        def steps(rows, what: str, plus: bool) -> list[dict]:
            made = []
            for name, row in zip(STAGES[1:], self.rows(rows, len(STAGES) - 1, len(STAGES) - 1, what), strict=True):
                where = f"{what}, stage {name}"
                self.known(row, {"gold", "items", "power", *(["plus"] if plus else [])}, where)
                made.append(
                    {
                        "gold": whole(row["gold"], 0, self.s.MOST_GOLD, f"{where}: gold"), "items": self.goods(row["items"], where),
                        "power": whole(row["power"], made[-1]["power"] if made else 1, 5000, f"{where}: power, at least that of the stage before,"),
                        **({"plus": whole(row["plus"], 0, MOST_PLUS, f"{where}: refined to")} if plus else {}),
                    }
                )  # fmt: skip
            return made

        ascensions = []
        for n, row in enumerate(self.rows(data["ascensions"], 0, 10, "Ascensions"), start=1):
            where = f"Ascension {n}"
            self.known(row, {"level", "back_to", "gold", "items", "points", "powers"}, where)
            level = whole(row["level"], 2, 1000, f"{where}: level")
            powers = [
                {"effect": power["effect"], "percent": whole(power["percent"], 1, 100, f"{where}: every bonus")}
                for power in self.rows(row["powers"], 0, 8, f"{where}, bonuses")
            ]
            if any(power["effect"] not in wheel.EFFECTS for power in powers) or len({power["effect"] for power in powers}) != len(powers):
                self.fail(f"{where}: choose different bonuses.")
            ascensions.append(
                {
                    "level": level, "back_to": whole(row["back_to"], 1, level - 1, f"{where}: the level to start again from"),
                    "gold": whole(row["gold"], 0, self.s.MOST_GOLD, f"{where}: gold"), "items": self.goods(row["items"], where),
                    "points": whole(row["points"], 0, 3000, f"{where}: attribute points"), "powers": powers,
                }
            )  # fmt: skip
        return {"stages": steps(data["stages"], "Items", True), "pets": steps(data["pets"], "Pets", False), "ascensions": ascensions}

    def pets(self, data) -> list[dict]:
        found, keys, wins = [], set(), {}
        for row in self.rows(data, 0, 100, "Pets"):
            name = self.s._text(row.get("name"), 40, "A pet's name")
            self.known(row, {"key", "name", "look", "item", "mount", "most_level", "bonuses"}, name)
            if self.s._text(row["key"], 50, f"{name}: key") in keys:
                self.fail(f"Two pets have the key {row['key']}.")
            keys.add(row["key"])
            item = self.s._item(self.items, row["item"], name)
            if item.kind != "GOODS" or item.gem:
                self.fail(f"{name}: what wins it over must be of the kind goods.")
            if item.key in wins:
                self.fail(f"{item.name} cannot win over both {wins[item.key]} and {name}.")
            wins[item.key] = name
            if type(row["mount"]) is not bool:
                self.fail(f"{name}: choose whether you can ride it.")
            bonuses = [self.effect(entry, name, ("RIDE",)) for entry in self.rows(row["bonuses"], 1, 5, f"{name}, bonuses")]
            if not row["mount"] and any(entry["effect"] == "RIDE" for entry in bonuses):
                self.fail(f"{name}: only animals you ride make you faster that way.")
            if len({(entry["effect"], entry["target"]) for entry in bonuses}) != len(bonuses):
                self.fail(f"{name} has the same bonus twice.")
            found.append(
                {
                    "key": row["key"], "name": name, "look": self.s._look(row["look"], name), "item": item.key, "mount": row["mount"],
                    "most_level": self.s._whole(row["most_level"], 2, 200, f"{name}: highest level"), "bonuses": bonuses,
                }
            )  # fmt: skip
        return found

    def gem(self, row: ItemDef) -> dict | None:
        """The field `gem` of an item."""
        if row.gem is None:
            return None
        self.known(row.gem, {"family", "grade", "weapon", "armor"}, f"{row.name}, as a gem")
        if row.kind != "GOODS":
            self.fail(f"{row.name}: gems are of the kind goods.")
        return {
            "family": self.s._text(row.gem["family"], 30, f"{row.name}: family"),
            "grade": self.s._whole(row.gem["grade"], 1, MOST_GRADES, f"{row.name}: grade"),
            "weapon": self.effect(row.gem["weapon"], f"{row.name}, in a weapon"),
            "armor": self.effect(row.gem["armor"], f"{row.name}, in armor"),
        }


def publish(sync, items: dict[str, ItemDef]) -> None:
    checks = Checks(sync, items)
    for file in FILES:
        key = file.removesuffix(".json")
        sync._rules(key, getattr(checks, key)(sync.read(file)))
