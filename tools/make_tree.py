"""Draws the passive tree and writes content/tree.json. Always gives the same tree.

    server\\.venv\\Scripts\\python tools\\make_tree.py

Careful: this replaces whatever was changed in the studio. Numbers of nodes
follow from their place, so characters lose what they learned where the shape
changes; they get those points back. What the studio changed about the rules, such
as the most points, stays.

Seven rings around the middle, where the five classes start, all equally far
apart. Between the rings lie the clusters: a wheel of small nodes around a
notable. Keystones sit on the outside, augment sockets on the rings.
Necromancers came later: they begin between two others, so that nothing had to
move, and have a field of graves of their own beyond the last ring.
"""

import json
import math
import random
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "content" / "tree.json"
RINGS = [520, 880, 1250, 1640, 2050, 2470, 2900]
SPACING = 175  # between the steps on a ring
WHEEL = 78  # radius of a cluster
SECTORS = ("vanguard", "monk", "ranger", "arcanist", "warden")  # clockwise from the top, each next to those most like it
SPOKES = 2 * len(SECTORS)
SOCKETS = {1: 5, 2: 10, 3: 10, 4: 10, 5: 15, 6: 15}  # on each ring
FIRST = 100_000  # added to all numbers but those of the starts. Another one makes sure that nobody keeps nodes that have moved
GROWTH = (1.0, 1.2, 1.4, 1.65, 1.9, 2.15)  # clusters further out are stronger

E = tuple[str, str, float]
# Clusters by class: the small nodes, then the notables: a name and what it does. Values are those of the inner clusters.
P, H, M = ("POWER", "", 3), ("HEALTH", "", 3), ("MANA", "", 4)
THEMES: dict[str, list[tuple[str, list[E], list[tuple[str, list[E]]]]]] = {
    "vanguard": [
        ("Physical damage", [("DAMAGE", "PHYSICAL", 2)], [("Bonebreaker", [("DAMAGE", "PHYSICAL", 10), ("SKILL", "CLUB", 3)]), ("Heavy Hands", [("DAMAGE", "PHYSICAL", 8), P]), ("Crushing Weight", [("DAMAGE", "PHYSICAL", 9), ("ARMOR", "", 8)])]),
        ("Health", [H], [("Oak Heart", [("HEALTH", "", 14)]), ("Blood of Giants", [("HEALTH", "", 11), ("ATTRIBUTE", "STRENGTH", 15)]), ("Thick Skin", [("HEALTH", "", 9), ("GUARD", "", 2)])]),
        ("Mana leech", [("MANA_LEECH", "", 0.5)], [("Spellbreaker", [("MANA_LEECH", "", 2), ("RESIST", "ARCANE", 5)]), ("Second Breath", [("MANA_LEECH", "", 2), ("REGEN", "", 15)])]),
        ("Armor", [("ARMOR", "", 5)], [("Iron Hide", [("ARMOR", "", 22)]), ("Bulwark", [("ARMOR", "", 15), ("SKILL", "SHIELDING", 5)]), ("Tempered Plate", [("ARMOR", "", 14), ("RESIST", "FIRE", 6)])]),
        ("Sword skill", [("SKILL", "SWORD", 1)], [("Blade Dancer", [("SKILL", "SWORD", 6), ("SWIFT", "", 4)]), ("Duelist", [("SKILL", "SWORD", 5), ("CRIT", "", 3)])]),
        ("Axe skill", [("SKILL", "AXE", 1)], [("Headhunter", [("SKILL", "AXE", 6), ("EXECUTE", "", 12)]), ("Woodcutter", [("SKILL", "AXE", 6), ("POWER", "", 6)])]),
        ("Club skill", [("SKILL", "CLUB", 1)], [("Skullcracker", [("SKILL", "CLUB", 6), ("DEADLY", "", 4)]), ("Earthshaker's Grip", [("SKILL", "CLUB", 6), ("HEALTH", "", 6)])]),
        ("Damage", [P], [("Warlord's Command", [("POWER", "", 14)]), ("Battle Rage", [("POWER", "", 7), ("RAGE", "", 15)]), ("First Strike", [("POWER", "", 6), ("OPENING", "", 18)])]),
        ("Health regeneration", [("REGEN", "", 10)], [("Second Breath", [("REGEN", "", 45)]), ("Troll Blood", [("REGEN", "", 30), ("HEALTH", "", 6)])]),
        ("Damage taken", [("GUARD", "", 1)], [("Unshaken", [("GUARD", "", 4)]), ("Shield Wall", [("GUARD", "", 3), ("SKILL", "SHIELDING", 4)])]),
        ("Life leech", [("LIFE_LEECH", "", 0.5)], [("Bloodthirst", [("LIFE_LEECH", "", 2), ("POWER", "", 4)]), ("Red Harvest", [("LIFE_LEECH", "", 2), ("SWIFT", "", 4)])]),
        ("Shielding skill", [("SKILL", "SHIELDING", 1)], [("Gatekeeper", [("SKILL", "SHIELDING", 7)]), ("Phalanx", [("SKILL", "SHIELDING", 5), ("GUARD", "", 2)])]),
        ("Fire resistance", [("RESIST", "FIRE", 2)], [("Forged in Fire", [("RESIST", "FIRE", 9), ("ARMOR", "", 8)]), ("Dragonslayer", [("RESIST", "FIRE", 7), ("DAMAGE", "PHYSICAL", 5)])]),
        ("Critical hits", [("CRIT", "", 1)], [("Splitting Blow", [("CRIT", "", 4), ("DEADLY", "", 3)]), ("Battle Instinct", [("CRIT", "", 4), ("ATTRIBUTE", "STRENGTH", 12)])]),
        ("Attack speed", [("SWIFT", "", 2)], [("War Drums", [("SWIFT", "", 8), ("RAGE", "", 10)]), ("No Quarter", [("SWIFT", "", 7), ("EXECUTE", "", 10)])]),
        ("Holy damage", [("DAMAGE", "HOLY", 2)], [("Oathbound", [("DAMAGE", "HOLY", 9), ("GUARD", "", 1)]), ("Banner of Dawn", [("DAMAGE", "HOLY", 7), ("HEALTH", "", 5)])]),
    ],
    "ranger": [
        ("Distance skill", [("SKILL", "DISTANCE", 1)], [("Eagle Eye", [("SKILL", "DISTANCE", 7)]), ("Steady Aim", [("SKILL", "DISTANCE", 5), ("CRIT", "", 3)]), ("Bowyer", [("SKILL", "DISTANCE", 5), ("SWIFT", "", 5)])]),
        ("Attack speed", [("SWIFT", "", 2)], [("Quick Draw", [("SWIFT", "", 10)]), ("Flurry", [("SWIFT", "", 8), ("ATTRIBUTE", "DEXTERITY", 15)]), ("Rapid Fire", [("SWIFT", "", 7), ("POWER", "", 5)])]),
        ("Mana leech", [("MANA_LEECH", "", 0.5)], [("Moonlit Hunt", [("MANA_LEECH", "", 2), ("CRIT", "", 2)]), ("Silver Fletching", [("MANA_LEECH", "", 2), ("SWIFT", "", 4)])]),
        ("Critical hits", [("CRIT", "", 1)], [("Weak Spot", [("CRIT", "", 5)]), ("Cold Precision", [("CRIT", "", 4), ("DAMAGE", "ICE", 5)]), ("Lucky Star", [("CRIT", "", 3), ("ATTRIBUTE", "LUCK", 20)])]),
        ("Dodging", [("DODGE", "", 0.8)], [("Will-o'-Wisp", [("DODGE", "", 4)]), ("Light Feet", [("DODGE", "", 3), ("SPEED", "", 3)]), ("Untouchable", [("DODGE", "", 3), ("HEALTH", "", 5)])]),
        ("Movement speed", [("SPEED", "", 1)], [("Wayfarer", [("SPEED", "", 6)]), ("Wind at Your Back", [("SPEED", "", 5), ("DODGE", "", 1)])]),
        ("Deadly blows", [("DEADLY", "", 1)], [("Assassin's Patience", [("DEADLY", "", 5)]), ("Ambush", [("DEADLY", "", 3), ("OPENING", "", 15)])]),
        ("Nature damage", [("DAMAGE", "NATURE", 2)], [("Venom Tips", [("DAMAGE", "NATURE", 10)]), ("Thornheart", [("DAMAGE", "NATURE", 8), ("RESIST", "NATURE", 6)])]),
        ("Damage", [P], [("Hunter's Mark", [("POWER", "", 10), ("EXECUTE", "", 10)]), ("Big Game Hunter", [("POWER", "", 9), ("OPENING", "", 12)]), ("Killing Ground", [("POWER", "", 14)])]),
        ("Health", [H], [("Weathered", [("HEALTH", "", 12), ("RESIST", "ICE", 5)]), ("Survivalist", [("HEALTH", "", 9), ("REGEN", "", 20)])]),
        ("Ice resistance", [("RESIST", "ICE", 2)], [("Winter Coat", [("RESIST", "ICE", 9), ("HEALTH", "", 5)]), ("Frostproof", [("RESIST", "ICE", 8), ("GUARD", "", 2)])]),
        ("Life leech", [("LIFE_LEECH", "", 0.5)], [("Hunter's Feast", [("LIFE_LEECH", "", 2), ("POWER", "", 4)]), ("Leeching Barbs", [("LIFE_LEECH", "", 2), ("CRIT", "", 2)])]),
        ("Physical damage", [("DAMAGE", "PHYSICAL", 2)], [("Broadheads", [("DAMAGE", "PHYSICAL", 10)]), ("Heavy Draw", [("DAMAGE", "PHYSICAL", 8), ("DEADLY", "", 3)])]),
        ("Ice damage", [("DAMAGE", "ICE", 2)], [("Frozen Arrowheads", [("DAMAGE", "ICE", 10)]), ("North Wind", [("DAMAGE", "ICE", 7), ("SPEED", "", 3)])]),
        ("Health regeneration", [("REGEN", "", 10)], [("Campfire", [("REGEN", "", 42)]), ("Herbalist", [("REGEN", "", 28), ("HEALING", "", 8)])]),
        ("Nature resistance", [("RESIST", "NATURE", 2)], [("Snake Charmer", [("RESIST", "NATURE", 9), ("DODGE", "", 1)]), ("Child of the Forest", [("RESIST", "NATURE", 8), ("HEALTH", "", 5)])]),
    ],
    "monk": [
        ("Fist skill", [("SKILL", "MELEE", 1)], [("Open Palm", [("SKILL", "MELEE", 6), ("SWIFT", "", 5)]), ("Tiger Claw", [("SKILL", "MELEE", 6), ("CRIT", "", 2)]), ("Iron Fist", [("SKILL", "MELEE", 7)])]),
        ("Attack speed", [("SWIFT", "", 2)], [("Hundred Hands", [("SWIFT", "", 10)]), ("Rolling Thunder", [("SWIFT", "", 7), ("POWER", "", 5)])]),
        ("Mana leech", [("MANA_LEECH", "", 0.5)], [("Stolen Chi", [("MANA_LEECH", "", 2), ("CLARITY", "", 3)]), ("Pressure Points", [("MANA_LEECH", "", 2), ("EXECUTE", "", 8)])]),
        ("Holy damage", [("DAMAGE", "HOLY", 2)], [("Radiant Chi", [("DAMAGE", "HOLY", 10)]), ("Temple Bell", [("DAMAGE", "HOLY", 8), ("HEALING", "", 6)]), ("Sunrise Kata", [("DAMAGE", "HOLY", 8), ("SWIFT", "", 3)])]),
        ("Physical damage", [("DAMAGE", "PHYSICAL", 2)], [("Breaking Stone", [("DAMAGE", "PHYSICAL", 10)]), ("Pressure Points", [("DAMAGE", "PHYSICAL", 7), ("DEADLY", "", 4)])]),
        ("Dodging", [("DODGE", "", 0.8)], [("Flowing Water", [("DODGE", "", 4)]), ("Empty Sleeve", [("DODGE", "", 3), ("GUARD", "", 2)]), ("Reed in the Wind", [("DODGE", "", 3), ("SPEED", "", 3)])]),
        ("Health", [H], [("Tempered Body", [("HEALTH", "", 12), ("ARMOR", "", 8)]), ("Mountain Stance", [("HEALTH", "", 10), ("GUARD", "", 2)])]),
        ("Healing", [("HEALING", "", 4)], [("Warm Hands", [("HEALING", "", 14), ("REGEN", "", 20)]), ("Circle of Breath", [("HEALING", "", 13), ("HEALTH", "", 5)])]),
        ("Clarity", [("CLARITY", "", 1)], [("Silent Mind", [("CLARITY", "", 7)]), ("Morning Meditation", [("CLARITY", "", 5), ("MANA", "", 8)])]),
        ("Damage", [P], [("One Breath, One Blow", [("POWER", "", 8), ("OPENING", "", 15)]), ("Finishing Touch", [("POWER", "", 8), ("EXECUTE", "", 12)]), ("Master's Form", [("POWER", "", 14)])]),
        ("Life leech", [("LIFE_LEECH", "", 0.5)], [("Borrowed Breath", [("LIFE_LEECH", "", 2), ("SWIFT", "", 4)]), ("Yin and Yang", [("LIFE_LEECH", "", 1.5), ("MANA_LEECH", "", 1.5)])]),
        ("Movement speed", [("SPEED", "", 1)], [("Walking on Leaves", [("SPEED", "", 6)]), ("Crane Step", [("SPEED", "", 4), ("DODGE", "", 2)])]),
        ("Health regeneration", [("REGEN", "", 10)], [("Inner Fire", [("REGEN", "", 42)]), ("Fasting Moon", [("REGEN", "", 30), ("MANA", "", 6)])]),
        ("Critical hits", [("CRIT", "", 1)], [("Eye of the Needle", [("CRIT", "", 5)]), ("Dragon Strike", [("CRIT", "", 3), ("DEADLY", "", 4)])]),
        ("Shorter cooldowns", [("COOLDOWN", "", 1)], [("Unbroken Rhythm", [("COOLDOWN", "", 5)]), ("Second Form", [("COOLDOWN", "", 4), ("SWIFT", "", 3)])]),
        ("Arcane resistance", [("RESIST", "ARCANE", 2)], [("Closed Gate", [("RESIST", "ARCANE", 9), ("HEALTH", "", 4)]), ("Still Pond", [("RESIST", "ARCANE", 8), ("CLARITY", "", 3)])]),
    ],
    "arcanist": [
        ("Magic level", [("SKILL", "MAGIC", 1)], [("Deep Study", [("SKILL", "MAGIC", 6)]), ("Forbidden Pages", [("SKILL", "MAGIC", 5), ("POWER", "", 6)]), ("Inscribed Mind", [("SKILL", "MAGIC", 5), ("MANA", "", 8)])]),
        ("Mana", [M], [("Deep Well", [("MANA", "", 18)]), ("Overflowing", [("MANA", "", 13), ("REGEN", "", 20)]), ("Reservoir", [("MANA", "", 12), ("SHIELD", "", 8)])]),
        ("Life leech", [("LIFE_LEECH", "", 0.5)], [("Blood Price", [("LIFE_LEECH", "", 2), ("POWER", "", 4)]), ("Vampiric Rune", [("LIFE_LEECH", "", 2), ("SHIELD", "", 5)])]),
        ("Fire damage", [("DAMAGE", "FIRE", 2)], [("Pyromancer", [("DAMAGE", "FIRE", 10)]), ("Ember Soul", [("DAMAGE", "FIRE", 8), ("RESIST", "FIRE", 6)]), ("Wildfire", [("DAMAGE", "FIRE", 8), ("CRIT", "", 2)])]),
        ("Ice damage", [("DAMAGE", "ICE", 2)], [("Heart of Winter", [("DAMAGE", "ICE", 10)]), ("Shatterpoint", [("DAMAGE", "ICE", 7), ("EXECUTE", "", 14)])]),
        ("Arcane damage", [("DAMAGE", "ARCANE", 2)], [("Ley Lines", [("DAMAGE", "ARCANE", 10)]), ("Unravel", [("DAMAGE", "ARCANE", 8), ("CLARITY", "", 4)])]),
        ("Shorter cooldowns", [("COOLDOWN", "", 1)], [("Quick Wits", [("COOLDOWN", "", 5)]), ("Echoing Words", [("COOLDOWN", "", 4), ("CLARITY", "", 4)]), ("Time Slip", [("COOLDOWN", "", 4), ("SPEED", "", 3)])]),
        ("Damage", [P], [("Spellweaver", [("POWER", "", 14)]), ("Overcharge", [("POWER", "", 11), ("MANA", "", 6)]), ("Arc Surge", [("POWER", "", 8), ("OPENING", "", 15)])]),
        ("Clarity", [("CLARITY", "", 1)], [("Clear Mind", [("CLARITY", "", 7)]), ("Moment of Insight", [("CLARITY", "", 5), ("ATTRIBUTE", "INTELLIGENCE", 15)])]),
        ("Mana leech", [("MANA_LEECH", "", 0.5)], [("Siphon", [("MANA_LEECH", "", 2.5)]), ("Soul Tap", [("MANA_LEECH", "", 2), ("LIFE_LEECH", "", 1)])]),
        ("Fire resistance", [("RESIST", "FIRE", 2)], [("Ashwalker", [("RESIST", "FIRE", 9), ("DAMAGE", "FIRE", 4)]), ("Fireproof", [("RESIST", "FIRE", 9), ("HEALTH", "", 5)])]),
        ("Arcane resistance", [("RESIST", "ARCANE", 2)], [("Counterspell", [("RESIST", "ARCANE", 9), ("COOLDOWN", "", 1)]), ("Null Field", [("RESIST", "ARCANE", 8), ("SHIELD", "", 6)])]),
        ("Health", [H], [("Homunculus", [("HEALTH", "", 12)]), ("Philosopher's Stone", [("HEALTH", "", 9), ("MANA", "", 8)])]),
        ("Critical hits", [("CRIT", "", 1)], [("Perfect Formula", [("CRIT", "", 5)]), ("Chain Reaction", [("CRIT", "", 3), ("DEADLY", "", 4)])]),
        ("Movement speed", [("SPEED", "", 1)], [("Blink", [("SPEED", "", 6)]), ("Levitation", [("SPEED", "", 4), ("DODGE", "", 2)])]),
        ("Ice resistance", [("RESIST", "ICE", 2)], [("Frozen Heart", [("RESIST", "ICE", 9), ("DAMAGE", "ICE", 4)]), ("Hearthstone", [("RESIST", "ICE", 8), ("REGEN", "", 15)])]),
    ],
    "warden": [
        ("Healing", [("HEALING", "", 4)], [("Gentle Touch", [("HEALING", "", 18)]), ("Spring Rain", [("HEALING", "", 14), ("REGEN", "", 20)]), ("Lifegiver", [("HEALING", "", 13), ("MANA", "", 8)])]),
        ("Nature damage", [("DAMAGE", "NATURE", 2)], [("Bramble King", [("DAMAGE", "NATURE", 10)]), ("Verdant Wrath", [("DAMAGE", "NATURE", 8), ("HEALING", "", 6)])]),
        ("Life leech", [("LIFE_LEECH", "", 0.5)], [("Red Sap", [("LIFE_LEECH", "", 2), ("HEALING", "", 6)]), ("Mistletoe", [("LIFE_LEECH", "", 2), ("REGEN", "", 15)])]),
        ("Holy damage", [("DAMAGE", "HOLY", 2)], [("Dawnbringer", [("DAMAGE", "HOLY", 10)]), ("Judgement", [("DAMAGE", "HOLY", 7), ("EXECUTE", "", 14)])]),
        ("Health regeneration", [("REGEN", "", 10)], [("Deep Roots", [("REGEN", "", 45)]), ("Evergreen", [("REGEN", "", 32), ("HEALTH", "", 6)])]),
        ("Health", [H], [("Old Growth", [("HEALTH", "", 14)]), ("Bark Skin", [("HEALTH", "", 9), ("ARMOR", "", 12)]), ("Ancient Vigor", [("HEALTH", "", 10), ("ATTRIBUTE", "VITALITY", 15)])]),
        ("Mana", [M], [("Moonwell", [("MANA", "", 18)]), ("Quiet Waters", [("MANA", "", 12), ("COOLDOWN", "", 2)])]),
        ("Nature resistance", [("RESIST", "NATURE", 2)], [("Antidote", [("RESIST", "NATURE", 9), ("REGEN", "", 15)]), ("One with the Wild", [("RESIST", "NATURE", 8), ("DAMAGE", "NATURE", 5)])]),
        ("Damage taken", [("GUARD", "", 1)], [("Sanctuary", [("GUARD", "", 4)]), ("Guardian Spirit", [("GUARD", "", 3), ("HEALING", "", 8)]), ("Mantle of Moss", [("GUARD", "", 3), ("SHIELD", "", 6)])]),
        ("Magic level", [("SKILL", "MAGIC", 1)], [("Druidic Lore", [("SKILL", "MAGIC", 6)]), ("Songs of the Grove", [("SKILL", "MAGIC", 5), ("HEALING", "", 8)])]),
        ("Shorter cooldowns", [("COOLDOWN", "", 1)], [("Seasons Turn", [("COOLDOWN", "", 5)]), ("Restless Wind", [("COOLDOWN", "", 4), ("SPEED", "", 3)])]),
        ("Clarity", [("CLARITY", "", 1)], [("Listening Woods", [("CLARITY", "", 7)]), ("Old Songs", [("CLARITY", "", 5), ("HEALING", "", 6)])]),
        ("Holy resistance", [("RESIST", "HOLY", 2)], [("Blessed Bark", [("RESIST", "HOLY", 9), ("ARMOR", "", 8)]), ("Vigil", [("RESIST", "HOLY", 8), ("MANA", "", 6)])]),
        ("Damage", [P], [("Stampede", [("POWER", "", 13)]), ("Law of the Wild", [("POWER", "", 9), ("EXECUTE", "", 10)])]),
        ("Mana leech", [("MANA_LEECH", "", 0.5)], [("Thirsty Roots", [("MANA_LEECH", "", 2.5)]), ("Circle of Seasons", [("MANA_LEECH", "", 2), ("REGEN", "", 15)])]),
        ("Movement speed", [("SPEED", "", 1)], [("Deer Paths", [("SPEED", "", 6)]), ("Migrating Birds", [("SPEED", "", 4), ("REGEN", "", 15)])]),
    ],
}  # fmt: skip
KEYSTONES: dict[str, list[tuple[str, list[E]]]] = {
    "vanguard": [
        ("Titan's Blood", [("HEALTH", "", 70), ("POWER", "", -20)]),
        ("Unbreakable", [("GUARD", "", 25), ("SPEED", "", -20)]),
        ("Berserker", [("RAGE", "", 100), ("ARMOR", "", -40)]),
        ("Executioner", [("EXECUTE", "", 100), ("OPENING", "", -40)]),
        ("Iron Colossus", [("ARMOR", "", 100), ("SWIFT", "", -20), ("DODGE", "", -20)]),
        ("Vampire Lord", [("LIFE_LEECH", "", 12), ("REGEN", "", -100), ("HEALING", "", -50)]),
        ("Last One Standing", [("REGEN", "", 200), ("GUARD", "", 10), ("POWER", "", -20)]),
        ("Weapon Master", [("SKILL", "SWORD", 20), ("SKILL", "AXE", 20), ("SKILL", "CLUB", 20), ("RESIST", "ARCANE", -20)]),
        ("Juggernaut", [("ARMOR", "", 60), ("HEALTH", "", 35), ("SPEED", "", -25)]),
        ("Red Mist", [("SWIFT", "", 40), ("CRIT", "", 12), ("GUARD", "", -20)]),
        ("Blood for Blood", [("LIFE_LEECH", "", 12), ("SWIFT", "", 10), ("ARMOR", "", -40)]),
    ],
    "ranger": [
        ("Glass Cannon", [("POWER", "", 80), ("HEALTH", "", -40)]),
        ("Storm of Arrows", [("SWIFT", "", 50), ("POWER", "", -18)]),
        ("Phantom Step", [("DODGE", "", 22), ("ARMOR", "", -50)]),
        ("One Perfect Shot", [("OPENING", "", 100), ("SWIFT", "", -15)]),
        ("Gambler", [("CRIT", "", 30), ("GUARD", "", -15)]),
        ("Windrunner", [("SPEED", "", 28), ("HEALTH", "", -15)]),
        ("Dead Eye", [("SKILL", "DISTANCE", 25), ("SPEED", "", -12)]),
        ("Poisoner", [("DAMAGE", "NATURE", 50), ("CRIT", "", -15)]),
        ("Night Hunter", [("LIFE_LEECH", "", 10), ("DEADLY", "", 10), ("REGEN", "", -80)]),
        ("Winter's Bite", [("DAMAGE", "ICE", 45), ("RESIST", "FIRE", -25)]),
        ("Leech Arrow", [("LIFE_LEECH", "", 8), ("MANA_LEECH", "", 8), ("OPENING", "", -30)]),
    ],
    "monk": [
        ("Empty Hand", [("SKILL", "MELEE", 25), ("ARMOR", "", -40)]),
        ("Inner Dragon", [("POWER", "", 55), ("MANA", "", -50)]),
        ("Perfect Balance", [("DODGE", "", 12), ("SWIFT", "", 20), ("HEALTH", "", -20)]),
        ("Enlightenment", [("DAMAGE", "HOLY", 50), ("DAMAGE", "PHYSICAL", -25)]),
        ("Diamond Body", [("GUARD", "", 18), ("REGEN", "", 100), ("SWIFT", "", -20)]),
        ("Endless Kata", [("COOLDOWN", "", 20), ("CLARITY", "", 15), ("HEALTH", "", -20)]),
        ("Thousand Palms", [("SWIFT", "", 45), ("DAMAGE", "PHYSICAL", -15)]),
        ("Way of the Lotus", [("HEALING", "", 80), ("REGEN", "", 80), ("POWER", "", -20)]),
        ("Way of the Tiger", [("CRIT", "", 20), ("DEADLY", "", 12), ("DODGE", "", -15)]),
        ("Weightless", [("SPEED", "", 22), ("DODGE", "", 12), ("ARMOR", "", -50)]),
        ("Endless Exchange", [("LIFE_LEECH", "", 8), ("MANA_LEECH", "", 8), ("REGEN", "", -100)]),
    ],
    "arcanist": [
        ("Mind over Body", [("SHIELD", "", 45), ("HEALTH", "", -15)]),
        ("Blood Magic", [("BLOOD", "", 100), ("POWER", "", 40)]),
        ("Archmage's Burden", [("POWER", "", 60), ("COOLDOWN", "", -25)]),
        ("Endless Thought", [("COOLDOWN", "", 25), ("POWER", "", -15)]),
        ("Elemental Convergence", [("DAMAGE", "FIRE", 18), ("DAMAGE", "ICE", 18), ("DAMAGE", "ARCANE", 18), ("LIFE_LEECH", "", -10)]),
        ("Mana Vortex", [("MANA", "", 120), ("HEALTH", "", -25)]),
        ("Heart of the Volcano", [("DAMAGE", "FIRE", 55), ("RESIST", "ICE", -30)]),
        ("Absolute Zero", [("DAMAGE", "ICE", 55), ("RESIST", "FIRE", -30)]),
        ("Living Library", [("SKILL", "MAGIC", 25), ("SPEED", "", -12)]),
        ("Perpetual Motion", [("CLARITY", "", 30), ("MANA_LEECH", "", 6), ("HEALTH", "", -25)]),
        ("Mana Vampire", [("MANA_LEECH", "", 14), ("CLARITY", "", 10), ("REGEN", "", -100)]),
    ],
    "warden": [
        ("Tree of Life", [("REGEN", "", 200), ("SPEED", "", -10)]),
        ("Saint", [("HEALING", "", 100), ("POWER", "", -25)]),
        ("Wrath of the Wild", [("DAMAGE", "NATURE", 40), ("HEALING", "", -40)]),
        ("Ward of Ages", [("RESIST", "FIRE", 20), ("RESIST", "ICE", 20), ("RESIST", "NATURE", 20), ("RESIST", "ARCANE", 20), ("ARMOR", "", -30)]),
        ("Holy Fire", [("DAMAGE", "HOLY", 25), ("DAMAGE", "FIRE", 25), ("MANA", "", -25)]),
        ("Stillness", [("CLARITY", "", 35), ("SPEED", "", -15)]),
        ("World Tree", [("HEALTH", "", 50), ("HEALING", "", 40), ("SPEED", "", -20)]),
        ("Storm Caller", [("POWER", "", 45), ("CRIT", "", 10), ("HEALING", "", -60)]),
        ("Moonlight Pact", [("MANA", "", 90), ("CLARITY", "", 15), ("ARMOR", "", -40)]),
        ("Thornmail", [("GUARD", "", 20), ("DAMAGE", "NATURE", 20), ("SWIFT", "", -25)]),
        ("Symbiosis", [("LIFE_LEECH", "", 8), ("HEALING", "", 30), ("POWER", "", -15)]),
    ],
}  # fmt: skip
STARTS = {"vanguard": "The Vanguard", "ranger": "The Ranger", "monk": "The Monk", "arcanist": "The Arcanist", "warden": "The Warden", "necromancer": "The Necromancer"}
NUMBERS = {"vanguard": 1, "ranger": 2, "arcanist": 3, "warden": 4, "monk": 5, "necromancer": 6}
GRAVES = 0.7  # where the necromancers are, on the way around
# Their own clusters, in two rows: how far to the side of that, the small nodes, the notable, and what it does.
GRAVE_ROWS: list[tuple[int, list[tuple[float, str, list[E], str, list[E]]]]] = [
    (3530, [
        (-1, "Arcane damage", [("DAMAGE", "ARCANE", 4)], "Corpse Wind", [("DAMAGE", "ARCANE", 18), ("POWER", "", 6)]),
        (0, "Stronger servants", [("LEGION", "", 4)], "Gravecaller", [("LEGION", "", 20), ("SKILL", "MAGIC", 4)]),
        (1, "Stronger servants", [("LEGION", "", 4)], "Commander of Bones", [("SERVANTS", "", 1), ("LEGION", "", 10)]),
    ]),
    (3790, [
        (-0.5, "Life leech", [("LIFE_LEECH", "", 1)], "Marrow Drinker", [("LIFE_LEECH", "", 4), ("MANA_LEECH", "", 2)]),
        (0.5, "Stronger servants", [("LEGION", "", 5)], "Endless Ranks", [("SERVANTS", "", 1), ("HEALTH", "", 10)]),
    ]),
]  # fmt: skip
GRAVE_KEYSTONES: list[tuple[float, str, list[E]]] = [
    (-0.9, "The Lonely Grave", [("POWER", "", 45), ("SERVANTS", "", -3)]),
    (0, "Lord of the Legion", [("SERVANTS", "", 3), ("POWER", "", -25)]),
    (0.9, "Grave Pact", [("LEGION", "", 80), ("HEALTH", "", -20)]),
]


class Drawing:
    def __init__(self):
        self.nodes: list[dict] = []
        self.links: set[tuple[int, int]] = set()

    def node(self, id: int, kind: str, name: str, x: float, y: float, effects=(), **more) -> int:
        if kind != "START":
            id += FIRST
        entries = [{"effect": e, "target": t, "value": v} for e, t, v in effects]
        self.nodes.append({"id": id, "kind": kind, "name": name, "x": round(x), "y": round(y), "effects": entries, **more})
        return id

    def link(self, a: int, b: int) -> None:
        self.links.add((min(a, b), max(a, b)))

    def place(self, id: int) -> tuple[int, int]:
        return next((n["x"], n["y"]) for n in self.nodes if n["id"] == id)


def polar(radius: float, turn: float) -> tuple[float, float]:
    """`turn` goes from 0 at the top once around, clockwise, to 1."""
    return radius * math.sin(turn * 2 * math.pi), -radius * math.cos(turn * 2 * math.pi)


def sector(turn: float) -> str:
    return SECTORS[round(turn * len(SECTORS)) % len(SECTORS)]


def stronger(effects: list[E], factor: float) -> list[E]:
    """All values are whole numbers of percent."""
    return [(e, t, (max(1, round(v * factor)) if v > 0 else round(v * factor))) for e, t, v in effects]


def graves(drawing: Drawing, closest) -> None:
    """Where the necromancers begin, and what is made for them."""
    start = drawing.node(NUMBERS["necromancer"], "START", STARTS["necromancer"], *polar(240, GRAVES), **{"class": "necromancer"})
    call = drawing.node(95_000, "NOTABLE", "Call of the Grave", *polar(384, GRAVES), [("LEGION", "", 10), ("SKILL", "MAGIC", 3)])
    drawing.link(start, call)
    drawing.link(call, closest(0, GRAVES))
    for side in (-1, 1):
        id = drawing.node(95_001 + (side > 0), "SMALL", "Stronger servants", *polar(370, GRAVES + side * 0.0305), [("LEGION", "", 5)])
        drawing.link(start, id)
        drawing.link(id, closest(0, GRAVES + side * 0.05))
    before = closest(len(RINGS) - 1, GRAVES)
    for i, radius in enumerate((3030, 3180, 3330)):  # between two keystones and out into the field
        step = drawing.node(95_010 + i, "SOCKET" if i == 2 else "ATTRIBUTE", "Augment Socket" if i == 2 else "Attribute", *polar(radius, GRAVES))
        drawing.link(before, step)
        before = step
    aside = lambda radius, steps: GRAVES + steps * 240 / (2 * math.pi * radius)  # noqa: E731
    doors, wheels = [before], []
    for row, (radius, clusters) in enumerate(GRAVE_ROWS):
        wheels = []
        for i, (side, title, small, name, big) in enumerate(clusters):
            cx, cy = polar(radius, aside(radius, side))
            base = 95_100 + 100 * row + 10 * i
            door = min(doors, key=lambda id: math.dist(drawing.place(id), (cx, cy)))
            first = math.atan2(drawing.place(door)[1] - cy, drawing.place(door)[0] - cx)
            wheel = [
                drawing.node(base + 1 + k, "SMALL", title, cx + WHEEL * math.cos(first + k * math.pi / 3), cy + WHEEL * math.sin(first + k * math.pi / 3), small)
                for k in range(6)
            ]  # fmt: skip
            drawing.link(door, wheel[0])
            for a, b in zip(wheel, wheel[1:] + wheel[:1], strict=True):
                drawing.link(a, b)
            drawing.link(drawing.node(base, "NOTABLE", name, cx, cy, big), wheel[3])
            wheels.append(wheel)
        doors = [wheel[3] for wheel in wheels]
    for i, (side, name, effects) in enumerate(GRAVE_KEYSTONES):
        x, y = polar(3990, aside(3990, side))
        stone = drawing.node(95_900 + i, "KEYSTONE", name, x, y, effects)
        drawing.link(min(doors, key=lambda id: math.dist(drawing.place(id), (x, y))), stone)


def main() -> None:
    rng, drawing = random.Random(7), Drawing()
    share = 1 / len(SECTORS)  # of the way around, for each class
    for i, key in enumerate(SECTORS):
        drawing.node(NUMBERS[key], "START", STARTS[key], *polar(240, i * share), **{"class": key})

    rings: list[list[tuple[int, float]]] = []
    for r, radius in enumerate(RINGS):
        amount = round(2 * math.pi * radius / SPACING / SPOKES) * SPOKES  # so that the spokes meet a step on every ring
        sockets = {round((k + 0.5) * amount / SOCKETS[r]) % amount for k in range(SOCKETS[r])} if r in SOCKETS else set()
        ring = []
        for k in range(amount):
            id, turn = 1000 * (r + 1) + k, k / amount
            socket = k in sockets
            id = drawing.node(id, "SOCKET" if socket else "ATTRIBUTE", "Augment Socket" if socket else "Attribute", *polar(radius, turn))
            ring.append((id, turn))
        gaps = {round((k + 0.5) * amount / len(SECTORS)) + rng.choice((-1, 1)) for k in range(len(SECTORS))} if r else set()  # so that it is not just a circle
        for k in range(amount):
            if k not in gaps:
                drawing.link(ring[k][0], ring[(k + 1) % amount][0])
        rings.append(ring)

    def closest(ring: int, turn: float) -> int:
        return min(rings[ring], key=lambda entry: min(abs(entry[1] - turn), 1 - abs(entry[1] - turn)))[0]

    for i, key in enumerate(SECTORS):  # from each start three ways out
        drawing.link(NUMBERS[key], closest(0, i * share))
        for side in (-1, 1):
            id = drawing.node(100 + 10 * i + side, "ATTRIBUTE", "Attribute", *polar(370, (i + side * 0.21) * share))
            drawing.link(NUMBERS[key], id)
            drawing.link(id, closest(0, (i + side * 0.25) * share))
    for r in range(len(RINGS) - 1):  # spokes
        for i in range(SPOKES):
            turn = i / SPOKES
            id = drawing.node(200 + 10 * r + i, "ATTRIBUTE", "Attribute", *polar((RINGS[r] + RINGS[r + 1]) / 2, turn))
            drawing.link(closest(r, turn), id)
            drawing.link(id, closest(r + 1, turn))

    # What a class is about comes first, right next to where it starts.
    bags = {key: [*rng.sample(themes[1:], len(themes) - 1), themes[0]] for key, themes in THEMES.items()}
    names = {key: {theme[0]: 0 for theme in themes} for key, themes in THEMES.items()}
    used: set[str] = set()
    for r in range(len(RINGS) - 1):
        middle = (RINGS[r] + RINGS[r + 1]) / 2
        between = int(2 * math.pi * middle / SPOKES / (2 * WHEEL + 55)) - 1  # clusters between two spokes
        for k in range(SPOKES * between):
            turn = (k // between + (k % between + 1) / (between + 1)) / SPOKES
            key = sector(turn + rng.uniform(-0.2, 0.2) * share)
            if not bags[key]:
                bags[key] = rng.sample(THEMES[key], len(THEMES[key]))
            title, small, notables = bags[key].pop()
            name, big = notables[names[key][title] % len(notables)]
            times = names[key][title] // len(notables)
            names[key][title] += 1
            label = name if name not in used else f"{name} {'II' if times == 1 else 'III' if times == 2 else 'IV'}"
            if label in used:
                label = f"{label} of the {key.title()}"
            used.add(name)
            used.add(label)
            cx, cy = polar(middle, turn)
            base = 10_000 * (r + 1) + 10 * k
            centre = drawing.node(base, "NOTABLE", label, cx, cy, stronger(big, GROWTH[r]))
            amount = rng.choice((5, 6, 6, 7))
            ring = r if rng.random() < 0.6 else r + 1
            door = closest(ring, turn)
            dx, dy = drawing.place(door)[0] - cx, drawing.place(door)[1] - cy
            first = math.atan2(dy, dx)
            wheel = [
                drawing.node(base + 1 + i, "SMALL", title, cx + WHEEL * math.cos(first + i * 2 * math.pi / amount), cy + WHEEL * math.sin(first + i * 2 * math.pi / amount), stronger(small, GROWTH[r]))
                for i in range(amount)
            ]  # fmt: skip
            drawing.link(door, wheel[0])
            for a, b in zip(wheel, wheel[1:] + wheel[:1], strict=True):
                drawing.link(a, b)
            drawing.link(centre, wheel[amount // 2])  # the far side: a notable takes at least half of the wheel
            if amount > 5:
                drawing.link(centre, wheel[(amount + 1) // 2])
            if rng.random() < 0.3:  # some clusters lead on to the other ring
                other = closest(r + 1 if ring == r else r, turn)
                near = min(wheel, key=lambda id: math.dist(drawing.place(id), drawing.place(other)))
                drawing.link(near, other)

    amount = sum(map(len, KEYSTONES.values()))
    each = amount // len(SECTORS)
    for i, key in enumerate(SECTORS):
        for k, (name, effects) in enumerate(KEYSTONES[key]):
            turn = (i * share + (k + 0.5 - each / 2) / amount) % 1
            id = 90_000 + 20 * i + k
            step = drawing.node(id + 500, "ATTRIBUTE", "Attribute", *polar(RINGS[-1] + 130, turn))
            stone = drawing.node(id, "KEYSTONE", name, *polar(RINGS[-1] + 280, turn), effects)
            drawing.link(closest(len(RINGS) - 1, turn), step)
            drawing.link(step, stone)

    graves(drawing, closest)

    data = {
        "per_level": 1, "most": 0, "per_ascension": 12, "attribute": 8, "socket": 300, "refund": 5, "free_until": 20,
    }  # fmt: skip
    if FILE.exists():
        data = {key: value for key, value in json.loads(FILE.read_text("utf-8")).items() if key not in ("nodes", "links")}
    data |= {"nodes": drawing.nodes, "links": [list(link) for link in sorted(drawing.links)]}
    FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    kinds = {kind: sum(n["kind"] == kind for n in drawing.nodes) for kind in ("ATTRIBUTE", "SMALL", "NOTABLE", "KEYSTONE", "SOCKET")}
    print(len(drawing.nodes), "nodes", kinds, len(drawing.links), "lines")


if __name__ == "__main__":
    main()
