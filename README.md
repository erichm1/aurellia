[![Tests and builds](https://img.shields.io/github/actions/workflow/status/erichm1/aurellia/release.yml?branch=main&label=tests%20and%20builds&logo=githubactions&logoColor=white)](https://github.com/erichm1/aurellia/actions/workflows/release.yml)
[![release](https://img.shields.io/github/v/release/erichm1/aurellia?label=release&color=blue)](https://github.com/erichm1/aurellia/releases/latest)
[![Released](https://img.shields.io/github/release-date/erichm1/aurellia?label=released&color=blue)](https://github.com/erichm1/aurellia/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/erichm1/aurellia/total?label=downloads&color=blue)](https://github.com/erichm1/aurellia/releases)

[![Windows](https://img.shields.io/github/v/release/erichm1/aurellia?label=Windows&color=0078D4)](https://github.com/erichm1/aurellia/releases/latest)
[![Mac](https://img.shields.io/github/v/release/erichm1/aurellia?label=Mac&color=555555&logo=apple&logoColor=white)](https://github.com/erichm1/aurellia/releases/latest)
[![Linux](https://img.shields.io/github/v/release/erichm1/aurellia?label=Linux&color=E3A008&logo=linux&logoColor=white)](https://github.com/erichm1/aurellia/releases/latest)

![Python](https://img.shields.io/badge/python-3.15-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/django-6.1-092E20?logo=django&logoColor=white)
![SQLite](https://img.shields.io/badge/sqlite-3-003B57?logo=sqlite&logoColor=white)
![React](https://img.shields.io/badge/react-19-087EA4?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/typescript-7-3178C6?logo=typescript&logoColor=white)
![Phaser](https://img.shields.io/badge/phaser-4-8B3FBF)
![Electron](https://img.shields.io/badge/electron-45-47848F?logo=electron&logoColor=white)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196?logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org)

<p align="center"><img src="desktop/build/icon.png" alt="Aurellia" width="96"></p>

# Aurellia

A 2D tile-based online RPG. Django + SQLite for accounts, a Python WebSocket
server that decides everything that happens in the world, and a Phaser + React
client.

**[Download the newest version](https://github.com/erichm1/aurellia/releases/latest)** for Windows, Mac or Linux: see [The desktop program](#the-desktop-program).

<p align="center"><img src="docs/images/login.webp" alt="The login page: Vhorazul, an Abyssal Maw and an Infernal Maw before the walls of Rivermeet" width="90%"></p>
<p align="center"><img src="docs/images/fight.webp" alt="A fight in the Catacombs of Rathmoor" width="90%"></p>
<p align="center">
  <img src="docs/images/town.webp" alt="The square of Rivermeet, with the skills on the left" width="44%">
  <img src="docs/images/character.webp" alt="The Character window" width="44%">
</p>
<p align="center"><img src="docs/images/tree.webp" alt="The passive tree with its 2,000 nodes" width="60%"></p>

## Settings and secrets

Everything secret and everything that differs from one computer to another is in one file, `.env` in the project folder:
the secret key, the mail password, the domain, ports, limits, and where the database and backups are.
`tools/dev.py` makes it the first time, with a random key of its own. `.env.example` explains every line. Git
ignores `.env`: never publish it or send it to anybody. Changes count after a restart.

## Play locally

Double-click `Start Aurellia.bat`, or run

    server\.venv\Scripts\python tools\dev.py

Open http://localhost:5173, or the desktop program. Emails are printed in that same window, so look
there for the link that confirms a new account. Ctrl+C saves everyone and stops.

To play as two people, use a second browser or a private window: one account
can only have one character online. The login page shows how many people play;
in the game a small light shows how fast the connection is: green up to 40 ms,
yellow up to 200 ms, red above. Point at it to read the number.

| Key | What it does |
|---|---|
| WASD or arrows | Walk, two at once for diagonals |
| Ctrl + WASD or arrows | Turn on the spot. In a browser tab use Ctrl + up instead of Ctrl + W, which closes the tab (the browser asks first). In full screen and in the desktop program both work |
| Left or right click | Walk there. Hold the button and you follow the pointer. A bot goes on afterwards |
| Ctrl or Shift + left click | Attack, talk to somebody, open a chest, look through loot. If it is too far away, you walk there first |
| Left and right button at once | Look: who somebody is, with level, class and guild, how a monster is doing, what lies on the ground, what your things are good for |
| Right click on a thing you carry | *Use with*: the pointer becomes a crosshair, and a left click uses it there. A rune goes on a monster or a tile, a potion on yourself or a player next to you, an exercise weapon on a dummy. Equipment goes on or comes off. Another right click cancels |
| Space | Next monster in the battle list; Ctrl + click in the world or a click on the list also picks one |
| 1 to 4, 9 and 0 | The action bar: spells and potions, changeable |
| E | Talk to somebody, open a chest, climb a ladder or rope |
| L, V | Battle list, skills |
| I, C, J, H | Inventory, character, quests, hotkeys |
| X | Spells |
| R, Y, O, Z | Bosses and raids, bestiary, tracker, hunt analyser |
| K, U, B | Wheel of destiny, guild, store |
| T, P | Passive tree, pets |
| M, N | Map, bots |
| G | Staff powers, for staff |
| F | Pick up everything next to you |
| Q | Chase on or off |
| Escape | Close windows, then drop the target |
| Enter | Chat, in the channel whose tab is open |

The **action bar** has twelve buttons in a row, and up to three rows (**+** and **−** next to it).
A button counts down the seconds until its spell or potion can be used again, and shows its key in the lower right corner.
Click an empty button, or right-click any, to choose its key and up to three spells and items.
They are numbered 0, 1 and 2: one press uses the first that is ready, or all that are if you
prefer. You can also drag items from the inventory onto a button, and buttons onto each other
to swap them. **↻** resets the bar: every spell you can cast goes onto it once, in order, and your potions and other items after
them. Spells come by themselves, with your level, a promotion or a mastered attribute, and go onto
a free button once. **Spells** (X) lists all of your class with what they need, and the words that cast them:
say those in the chat, on the tab **All**, instead of pressing a button. **Hotkeys** (H) shows all of them in one list, for export and import too.

**Options** in the menu holds the look of your character and the graphics. With **Full HD** on, the game draws every pixel of
your screen, up to 2560 across; without it the picture is softer, and a slow computer has less than half the work.
**Full screen** is there too, and on F11. The browser remembers Full HD for all your characters.

The panels at the sides hold the map, your health, the **Menu** and whatever you dock there.
What you wear is on the right, just below your health. Each button of the menu opens a window and closes it again;
point at one to see its name and key.
Drag a panel by its title to put it anywhere over the game, or to a side to dock it there. They fold with **−**, unfold
with **+** and close with **×**; a free one can be pulled to another size at its corner. The chat folds too. The browser remembers it all.

The **Skills** panel (V) begins with your level and all the experience you have. The yellow bar fills up until the next level;
point at it to see how much is missing.
Then comes your **Bonus XP**, and what it is made of: the rate of the server for your level
with the events that are on, a boost from the store, and sharing in a group.
Below the skills it sums up what the passive tree and the wheel of destiny give you.

The **Battle** list shows everything around you. Click a monster to attack it, and click it
again to stop. Pointing at a line marks that creature in the world. The buttons above the
list choose who is in it, and the box below them the order.

Click something of yours and choose **Lock** to keep it: it is not sold, dropped, traded, spent or melted until you unlock it,
and what you wear is not replaced by something better. **Lock what I wear** in the Backpacks panel does all of that at once.

With **Chase** on you walk after the monster you attack until your weapon reaches it: next to it with a blade, from a distance with
a bow, wand or rod. It goes around marked ground, and the keys you walk with come first. The button is beside your boots.

**Cam** in the menu records the whole window as a video, with every open panel and the chat. Browsers ask for permission first. A minute is at most
11 MB, and the file can go to YouTube as it is. Older desktop apps record only the world, so install the newest one.
Save a recording as a file before you close the game: until then it is only in memory.

Double-click an item to use or wear it, and drag it to move or drop it. A backpack has 20
slots and a bag 8. You wear one and can carry more next to it. Each opens in a panel of its own, free over the game,
and later where you left it. The **Backpacks** panel lists them all: drag one up, down or into another to arrange them, give it a name, and say what it is
for: equipment, supplies, gems or anything else. What you pick up then goes there first. **Sort** tidies
one of them up and **Organise** all at once. You can own
20 backpacks and 20 bags at most, and have to empty one before you drop, sell or store it. Click a
shopkeeper, the banker or a depot chest while standing next to them. To trade,
pick a player as target and press **Trade**; it starts once they ask too.

What a monster leaves goes straight to whoever did the most damage, and bosses have something for
everyone who did enough, as described below. What does not fit into your backpack stays on the ground.
For 30 seconds only you may take it then. Loot disappears after 3 minutes, dropped things after 5, boss loot after 10,
and all of it when the server restarts.

Coins exchange themselves: 100 gold are 1 platinum, 100 platinum 1 crystal and 100 crystal 1 purple.
Wherever you type in an amount, it is in gold.

Merchants buy everything, whatever has become of it, but pay for the plain thing. Under **Sell**, tick which sorts are to go and up to which rarity:
one button then sells it all. What is improved, enchanted or socketed, treasures and backpacks only go if you tick them yourself.

**Auto sell**, in the **Backpacks** panel, sells for you: either whenever you talk to a
merchant, for the full price, or at once when you pick something up from a monster, for 80% of it (what you already carry then goes at the merchant's).
Select an item and press **Auto sell** to put its kind on the list, or choose all common equipment.
What is rare, improved or enchanted stays with you, and so does what a quest asks for.

When your backpacks are **full**, everything in them is sold on the spot for the same 80%, without exception: gems, treasures,
potions, rare and improved things, also what a quest asks for. Only what you have **locked** stays, what is better than what you wear, and what nobody buys. Untick **Sell everything when my backpacks are full** to stop that. The backpacks themselves stay, and so does what you wear.

Nothing that sells by itself or many things at once ever takes the best you carry for a slot if it is **better than what you wear** there, also when
your own is locked or you are not ready for it yet. Of several, only the best stays. You can still sell it with its own **Sell** button.

Better equipment **goes on by itself** when you get it or reach the level for it, and the gems and enchantments of the
old one move over as far as they fit, free of charge. What you put on by hand stays on, and a weapon only makes
way for one of the same kind. **Wear the best now** looks through everything you carry. Both are in the **Backpacks** panel.

Arrows, bolts and the like stack up to 1000. When the last one of those you wear is shot, you put on the next ones from your backpack by yourself.

Every class has weapons of its own: swords, axes and clubs for vanguards, bows with arrows and crossbows with bolts for
rangers, wands for arcanists, rods for wardens, fist weapons for monks and scythes for necromancers.

Rare equipment has an **item level**, which depends on the monster that left it and on its rarity.
A higher one makes it stronger, and sets the level you need to wear it. Its bonuses, enchantments and gems are always of use to
whoever wears it: a sword never raises Axe or Distance skill, and what only one class can wear raises only what that class fights with.

In the chat, click a name to write to that player, invite, ignore or report them.
**All** shows every channel and talks to those nearby. Group and guild have a tab
while you are in one.

The first time you play in a browser with a character below level 8, a **quick tour** shows the screen: what is where, how to walk and fight, quests, the tree and
the cavebot. You can go on playing meanwhile, and end it with Skip or Escape. **Tour** in the menu starts it again. Its texts are in `client/src/ui/tour.ts`.

### The world

Rivermeet is a walled town with a gate on each side, four of them, and towers on its corners. Its houses have floors, furniture and roofs. The roof of
a house lifts when you go in and closes behind you, and nobody sees from outside who is under it. Some houses have a second storey, up the stairs.

In the south-east corner a small gate leads to the **training yard**, with nine dummies and a drill master, Harl. Hitting a dummy trains whatever you hit it
with: sword, axe, club, fist or distance, and with a wand or rod magic. It strikes back at everybody who trains on it, near or far, so shielding grows as well, with or
without a shield. Its blows never take you below 90% of your health. A dummy heals itself every second, so nobody can destroy it, and it pays neither experience nor
loot. Training costs no arrows or bolts for ordinary attacks and does not count as a fight. In the studio any monster can be made a **training dummy**.

Behind it is the court for **exercise weapons**, with four blue dummies that work with nothing else and never hit back. The store sells a sword, axe, club, wraps,
bow, wand and shield for exercise, each with 5,000, 7,500, 14,000 or 25,000 charges; the more at once, the less a charge costs. Use one next to an exercise dummy, or
within seven tiles with a bow or wand, and it goes on by itself: a charge every two seconds, each worth seven hits on a training dummy. In high skills, where a level takes millions of hits, it is worth more: 5,000 charges are always a whole level at skill 50, and half of one at 100. Walking away, attacking
something or using it again stops it, and what is left stays for the next time. Only wand and shield are for every class. No bulk sale and no cavebot ever sells one.

Stairs, holes, ladders, ropes and portals lead to other maps. The Sunken Crypt is a
dungeon: it takes a Bone Key, every group gets its own copy, and after beating the
boss you have to wait before you can go in again. People with a **!** have a quest, and with a **?**
something to do. Master Orin promotes characters to a higher class.

You are always in the middle of the small map. A click on it walks there, and the wheel zooms. To look around, open the large map (M).
**Map** (M) shows every map.

Now and then a monster appears as an **elite**, with 3 times the damage and health, or as an
**infernal** one, with 10 times. They give much more experience, gold and loot, and
better rarities. When an infernal one appears, everybody is told.

Monsters walk straight and turn as little as they have to; they only step diagonally past something that is in the way. Those that
fight close come right up to you and never back off, the others keep their distance.

### Bosses and raids

Bosses mark the ground before their heavy attacks: step out of it. Some of it goes on
burning. They change at the lines on their health bar, may be protected while their
helpers live, and lose their patience if a fight takes too long.

Damage, healing others and taking blows all count towards your share of the work. The share
decides your rank (Fighter from 3%, Veteran from 12%, Champion from 25%, less when there are more
than ten of you), and the rank how good your loot is. Afterwards everybody sees who did what.

Raids bring waves of monsters and a boss at fixed times, with a warning before. The
**Bosses** window (R) shows where every boss is, when the next raid begins, who won lately, and
the rules for rewards. A restart does not bring a boss back early.

### The wild regions

A portal in the middle of Rivermeet leads to the **Wayfarers' Crossing**, a hall with a door to each
of ten regions, from the Tanglewood (level 6) to World's End (level 115). Each has ten kinds of monsters,
stronger the further you go, and five bosses, each at the end of a dead end.

World's End goes on below: five more floors with fifty more kinds of monsters and twenty-five bosses, down to **The Last Dark** at
level 300. The stairs down are at the far end of each floor, and let you pass from ten levels below its weakest
monster. What lives there may leave equipment of the great quests.

The crossing also has a door to **The Catacombs of Rathmoor**, from level 295: one large floor whose two halves mirror
each other around a pillared nave. Eleven kinds of monsters of level 305 to 360 come back every minute, and three bosses wait in
the two far corners and at the end of the nave. Tamsin trades at the entrance.

Next to it is the door to **The Tidewrack**, from level 355, a drowned town with a tide. Every two minutes the water turns. While it is low
you walk over the bed of the sea and into the houses; when it rises it carries you up to the closest roof, with whatever lies on the
ground, and rafts lead from roof to roof. Different monsters live below and above, of level 365 to 400. The clock on the
small map says when the water turns. The old well in the south-east leads down to Nerith, the Undertow, whatever the water does.

A place with a tide is two maps of the same size that take turns. `content/tides.json` says which ones, how many seconds each lasts, and what players
are told. All ways lead to the map for low water; the water decides the rest. Computer players stay out of such places.

### The island of Nhalgrim

The door in the middle of the Wayfarers' Crossing leads, from level 390, to **Nhalgrim**: an island with two valleys, a ruined city, mines, a flooded
cistern and a volcano. Twelve kinds of monsters of level 400 to 530 live there, among them the Abyssal Maw, the Infernal Maw and Robotron. There is a
camp where the ship lands, and Haven, a walled town in the north-west.

Below the city lies a **prison of eight floors**. The first is for level 440, the last for level 2,400, and each floor is far harder than the
one before. Wardens hold the second, fourth, sixth and eighth floor.

In the green hollow in the south, from level 2,800, a hole leads down to **Vhorazul, the Waking Nightmare**, with 400 million health the hardest boss of the
game. He changes five times, loses his patience after half an hour, and leaves the **Dreamshard** equipment, the best there is. Bring everybody you know.

### Endurance

Another portal in Rivermeet, from level 8, leads to the **Endless Stair**: room after room, only for you.
The monsters of the first room have level 8, and those of each room after it two levels more. Every fifth
room has a champion. A room pays when it is clear, and only then the way on opens:

- all of its experience, 10% more for each room cleared before it;
- gold, supplies and equipment, never above your level and always made for your class.

If you die you lose nothing, but the room you die in pays nothing, and you begin again at the first. The
stairs lead out at any time. The bot can climb it for you, see **Bots**. The numbers are in `content/endurance.json`.

### The three great quests

The portal in the north of Rivermeet, from level 30, leads to the **Threshold**. Three people there each
know a way down. First you look around and thin out what lives there, then the lairs open. All the bosses of a
quest together open the way to the last one, which is meant for a group. A boss you have beaten can be fought again after
20 hours.

| Quest | From level | Bosses | What is special |
|---|---|---|---|
| The Ascendant | 34 | 7, then Malvareth | The seals stay broken for good |
| The War of Souls | 48 | 5, then Veshnar | 14 days, 5 taints, 12% better loot for each |
| Blood of the Deep | 63 | 4, then Orrakhar | 14 days, 4 taints, 20% better loot for each |

Every boss you beat leaves a **taint** on you, always in the same order. They only work in the places of that
quest: monsters jump at you, refuse to die, hurt you more, and so on. Beating the last boss washes them off.
The tab **Challenges** in the **Bosses** window (R) shows how far you are.

### Echo raids

After about every 250th kill, a monster leaves a violet **echo** where it died. Nothing happens
until somebody steps on it. Then more of its kind come in waves, or fewer but elite ones. Each kill
counts twice in the bestiary, and beating all of them within 8 minutes gives extra experience. Sometimes a **warden**
comes last; the others near it hit harder as long as it lives. There are none in dungeons,
and the bots walk around them.

### Bestiary

The **Bestiary** (Y) counts what you kill. In three steps you learn how strong a creature is,
what it resists and leaves, and how often. Finishing one earns points, and so does your first
warden of each kind. Points buy **marks**: each works on one creature you have finished, for more damage,
protection, loot or experience. Bosses have their own points. They make your favorite boss leave more,
and later let you have a second one.

Press **Follow** on up to 10 creatures and bosses, and the **Tracker** (O) at the side counts
along. It also shows how an echo raid around you goes.

### Necromancers

Whatever dies in sight of a **necromancer** leaves a corpse for a while, bones with a green shimmer. **Raise Skeleton** and **Raise Skeletal Mage**
wake the closest one as a servant that fights for 90 seconds, **Corpse Explosion** blows up the one with the most enemies around it, and **Flay** tears one
out of an enemy that still lives, for fights with a single boss. A Gravelord **revives** the strongest corpse as what it was, and with
the ultimate, **Legion**, all of them rise at once.

There can be two servants at first and seven at level 80, and up to five more with the tree. They attack what their master attacks, or else what
attacks their master, take 30% of the blows meant for their master, follow through every portal and stand in nobody's way. What they do counts as done by
their master. The cavebot wakes and blows up corpses by itself.

### Computer players

The computer plays one character of each class, with **CPU** in front of the name. They
hunt, shop, wear what they find and grow like anybody else, but pick up only what they want to carry, and do not answer or trade.
All of them are one group that shares experience: the first one leads, and they hunt, rest and shop together. People cannot join it.
They need no account of their own and are not counted as players online. Staff switch
them off in the panel under **Maintenance**; `CPU_PLAYERS=0` does it for good.

### Bots

The **Bots** window (N) can play for you: **Cavebot** picks a cave
for your level, works out the waypoints for a round through it and moves on when you have
outgrown it. It walks all floors of that cave and fights everything there that your level can
take on. You can also choose a cave yourself, or a **whole place**: every floor, every monster
and every boss, however strong, dungeons and lairs too if you have what it takes to get in. In
a dungeon it stays until nobody is left. Or record your own waypoints, or set them on the map. **Automatic** finds a hunting ground for your level by itself,
and **Quests** accepts and finishes quests: every one it is ready for, or only those you tick in its list, with their bosses and dungeons, until they are done. If a quest, a boss or a dungeon is not available yet, it does another one first, or hunts until then. Bosses that keep the way to another one closed come first. **Stair** climbs the Endless Stair: it walks there, clears room after room, and after a fall it recovers, buys what it needs and begins again. It can also leave after a room that you set. All of them fight, heal, pick up loot, and walk
to town to sell and buy, following what you set under **Rules**, where you also choose the haste spell that it keeps going. They walk straight on through the marked ground of a monster's spell and keep fighting; tick **Step out of marked attacks** to have them avoid it, which is slower. With full backpacks the cavebot
sells everything that is not locked: at once, on the spot, for 80%, or, if you choose that, it walks to town, sells it for the full price, buys more
backpacks, up to the limit of 20, and goes back to its cave. It only leaves itself what is better than what you wear,
the potions and ammunition you set, keys, and while it does quests what they ask for. Untick **Sell everything that is not locked or better than what you wear** and it keeps gems, treasures, improved things, what
quests want and what you owned before, and sells equipment up to the rarity you choose. If backpacks
full of such things leave next to nothing to sell, it stays where it is and goes on, and says that they are full: make some room then, as a quest that gives
you things cannot be finished without it. They work while the browser tab is in the background, but not when it is closed.

Set `BOTS_ALLOWED=0` in `.env` to hide them. That only takes
them out of this client: they send what a player would send, so the server cannot tell
them apart.

### Helper

With the **Helper** in the menu you walk yourself, and it does the rest. It has three parts, each with a switch of its own, also in the bar that shows while it is on:

- **Healing**: a healing spell, a stronger one for emergencies, health potions and mana potions, each below the percentage you set. It can also heal your group and keep a haste spell going.
- **Target**: attacks the nearest, weakest or strongest monster within the distance you set, and hits back at players who attack you. Whom you choose yourself it leaves alone, and after Escape it waits a moment. With Chase on you also walk after them.
- **Spells**: casts your attack spells in the order you set. Area spells wait for as many monsters as you say, and attacks stop below the mana you want to keep.

While the cavebot runs, the helper waits, because the cavebot does all of it by its own rules. `BOTS_ALLOWED=0` hides both.

### Players against players

As in Tibia there are three kinds of worlds, which staff choose under **Maintenance**, along with the level below which players are left alone (20):

| World | What it means |
|---|---|
| Optional | Nobody can attack a player |
| Open | Everybody can, but whoever does so without a reason gets a skull |
| Hardcore | There are no skulls, and killing a player gives experience. New worlds are like this |

Nobody fights in safe zones or within a group. **Secure mode**, the button beside your boots, is on at first: you only hit players who have
attacked you, also with spells that hit an area. **Attack** in the frame of a player switches it off, and starting the cavebot switches it on. Players take a tenth of the damage a monster would
and never more than a third of their health at once. Whoever attacks a player cannot enter a safe zone for a minute, and after killing somebody who had not attacked them for 15. Whoever leaves the game in that time stays in the world until it is over. Nobody loses items by dying.

On a hardcore world everybody who hurt the victim in the last minute shares the experience by damage: a twentieth of all the victim has, less the higher your level is above
theirs and nothing from 12% above, and never more than the victim lost. Events and boosts do not count.

On an open world a white skull is for attacking somebody who had not attacked you or your group, a red one for 3 such kills in a day, 5 in a week or 10 in 30 days, and a black one for twice as many
(6, 10 and 20). Everybody may attack those with a skull. Red stays for 30 days and black for 45. With a black one you can only fight those who attack you, take double damage, and wake up with 40 health.

Computer players never attack a player first, but they and their group hit back. The character window and the staff panel list the players somebody has killed.

### Groups and guilds

Pick a player as target and press **Invite**. The leader of a group can hand over the
lead, remove members and, while not fighting, turn on **shared experience**. Then everybody earns the same, and all together
more of it, for monsters worth at least 20 experience:

| Different classes in the group | More experience |
|---|---|
| 1 | 20% |
| 2 | 35% |
| 3 | 70% |
| 4 or more | 100% |

It works as long as the lowest level is at least two thirds of the highest, everybody is within 30 tiles of the
leader (also one floor up or down, over the stairs), and everybody has hit a monster or healed another
member in the last two minutes. Otherwise everybody earns their own, and the group says what is missing.

From level 20, anybody can found a guild for 10,000 gold. It has a leader, officers
who can invite and remove, a message for the members, a chat channel, and a tag
behind every name. There is no guild bank.

### Hunt analyser

The **Analyser** (Z) counts from your first fight until you start it again. **Hunt** shows experience
per hour, the time to the next level, loot, supplies and the balance; **Impact** your damage and
healing per hour and the damage you took; **Group** the same for everybody in your group, and who has to
give whom how much gold so that all gain the same. Loot counts for what merchants pay for it, supplies for
what they cost. Only the leader can start the sums of the group again. Nothing of it is saved.

### Better equipment

Brann fuses two of the same item into one of the next tier, or moves a tier to
another item. It can fail, and then one of the two loses a tier or breaks. Tiers add attack and armor, and
a small chance of something special. Mirelle puts enchantments on items. They wear off
with time spent fighting.

Brann also refines items up to **+15**, makes new ones from recipes, melts what you do not
need, rolls new rarities from Common to Mythic, and evolves what has been refined far
enough: **II**, **III**, **Awakened**. The higher steps of refining can fail, cost a step or
break the item, unless you use a Guardian Charm. Mirelle puts gems into sockets, takes
them out and combines them. **Life leech** and **mana leech** turn part of your damage into health and
mana. They are on some weapons and jewellery, in bloodstones and moonstones, on enchantments and
rare items, and in the passive tree. Equipment adds at most 30% and 20%. Ore lies in veins in the mines; Ctrl + click on one to dig.

Pets are won over with an item and come along (P). They gain levels and evolve too. From
level 100, Master Orin lets you **ascend**: you go back to level 60 and are stronger for
good.

### What others see of your equipment

Your character is drawn with what you wear: weapon, shield, helmet, armour, legs, boots and backpack, in the colours of the item's
picture, with the wings, horns or crest of the helmet. In **Options** you choose between **What I wear** and **My outfit**. For your
outfit you pick clothes and colours right there, while you play. **Show what I wear on my character** in the backpacks does the same.

### Attributes

Every level gives five points for the attributes, under **Character**. All six together can have 3,000, so you choose what you are
good at; points above 1,000 in one count half, and above 2,000 a quarter. What equipment adds comes on top, up to 3,000 for a single one.

### Achievements and VIP

**Achievements** in the menu has those of characters, which every one of your characters can earn for itself, and those of the
account, which are earned once by whichever character gets there. What you did before counts. Each brings points for the **VIP
level** of the account, 0 to 15, and so does every crown spent in the store. The level gives all your characters more experience,
faster skills and more loot, and dying costs less. The lists are in `content/achievements.json` and `content/vip.json`;
run `manage.py sync_content` after changing them. Computer players earn nothing.

### Market and store

The market opens from any depot chest. What you offer is kept there while you are
away, for two weeks, and what you earn waits until you collect it. The fee is 2% and is
not given back. Enchanted things and test items cannot be sold there.

The store takes crowns, which belong to the whole account. For now only GOD can give
crowns, in the staff panel: there is no way to pay with real money yet.

### Wheel of destiny

The wheel has points of its own: 5 for every level, until there are enough for all four sides. They have nothing to do
with attribute points or the passive tree. You choose which side to fill first: each quarter of it gives a quarter of a fixed bonus, and a
full one teaches an ultimate spell. A side takes 600 points, so the whole wheel is full at level 481. Emptying it is
free, but not in a fight. The numbers can be changed in the studio.

### Passive tree

Every level gives a point, until the whole tree is learned, and each ascension 12 more. They are spent in a web
of two thousand nodes (T). Each of the six classes begins in another place, with clusters
and keystones made for it. A click on any node
plans the shortest way to it. **Notables** in the middle of a cluster are strong,
**keystones** on the rim change how you fight and take something away in return, and
**augment sockets** take a gem that counts three times as much as in armor. Forgetting is
free below level 20 and costs gold after that.

With many points, let the tree fill **by itself**: choose what comes first (a bit of everything, damage, survival, or mana and
spells) and it plans all points at once, for you to look at before you press **Learn**. It goes by your class and weapon, stops
adding what is at its cap, and leaves out keystones that would cost you something. **Learn by itself with every new level**
goes on doing that while you play; this is remembered in your browser.

## Staff

Register an account in the game, then make it the owner:

    cd server
    .venv\Scripts\python manage.py role YOUR_USERNAME GOD

Log in again and press **Staff panel** on the character screen, or open
http://localhost:5173/admin.html. This command is the only way to make somebody GOD;
every other role can be given in the panel. `--remove` takes a role away.

| Role | What it is for |
|---|---|
| EDITOR | The studio: maps, quests, classes, monsters, items, tiers, enchantments, the wheel and the store |
| TUTOR | Answers questions in the help channel and looks at reports |
| CM | Announcements, rates and events, reports, making monsters appear |
| GM | Kick, mute, jail and ban, move players, test items, all logs, being invisible |
| GOD | Everything, including changing characters, giving crowns and restarting the game |

Nobody can act on somebody of the same or a higher rank. What each role allows is
listed in `server/apps/staff/roles.py`. Everything staff do goes into a log that
cannot be changed or deleted.

In the game, staff have a **Staff** window, or can type into the chat: `/goto`,
`/bring`, `/town`, `/kick`, `/item`, `/monster`, `/echo`, `/raid`, `/raid stop`, `/announce`, `/ghost`, `/noclip`,
`/god` and `/slayer`, depending on the role. Test items cannot be sold, traded or
left for others.

Bans, mutes and jail always count for the whole account. The jail is a zone on the
map, drawn with the **Zones** tool of the map editor. What players say is kept for
14 days, so that staff can judge reports; `CHAT_LOG_DAYS` changes that.

The overview of the panel starts and ends raids and brings back bosses that are away.
**Boss fights** lists every victory and what each fighter did.

**Restart the game** in the panel warns players, saves everyone and ends the game
with exit code 3. `tools/dev.py` then starts it again; on a real server, whatever
runs `manage.py rungame` has to do the same.

## Studio

The studio is under **Content** in the staff panel. Saving is live: people who are
playing see the change within a few seconds. **Generate** makes new monsters and
bosses for a level; the same seed always gives the same ones.

Items get their stats and price under **Items**. Loot is set on each monster, what
new characters start with on each class, and shopkeepers with the **People** tool on
the map. Deleting an item only stops it from being found or bought: players who
own one keep it.

Maps have layers of their own for roofs, which open for whoever is below, for ways to other maps, chests and dungeon rules.
**Quests** has the goals, texts and rewards. **Tiers** sets what each step costs and adds, and
**Enchantments** what an enchanter offers; how high an item can go is part of the
item. **Wheel** has the bonuses and ultimate spells, and **Store** what crowns buy.
**Refining**, **Rarities**, **Gems**, **Recipes**, **Evolution** and **Pets** have the rest of what
craftsmen do, **Elites** how often stronger monsters appear and how strong they are, **Echo raids** and
**Bestiary** the rules for both, and
**Raids** when raids begin, their waves, and what a share in a boss fight earns, and
**Passive tree** every node: drag them, connect them, and change what they do. Whoever has
learned something that you take away gets the points back. `tools\make_tree.py` draws the
original tree again and replaces yours.

**Sprites** is a pixel editor for your own creatures, outfits and pictures of items. Start with an empty picture, one of the game's
own or a PNG file, draw the twelve pictures of a creature (four directions, each standing and with either foot in front), and watch it walk beside it.
Afterwards you can choose it for monsters, pets and items, and players can wear outfits. What you draw is kept in
`content/drawn.json`, apart from the game's own sprites, so `tools\make_sprites.py` never touches it. A sprite that is in use cannot be deleted.

The studio writes the files in `content`, which are what the game is built from.
The last 40 versions of each file are kept in `server/data/content-backups`; to go
back, copy one over the file in `content` and run `manage.py sync_content`.

Rates and events are in the staff panel. An event multiplies experience, skills, magic or loot for a while, or is a **rapid respawn**:
monsters come back that many times as fast, but bosses do not. Players see all of them in the **Calendar** (in the menu): a month at a glance,
what is going on now, and what comes next. `manage.py rates` also shows and changes the experience, skill, magic and loot rates,
for example `rates event loot 2 --hours 48`. The loot rate changes how often items
drop.

## Open it to the public

You need a computer that is always on, a domain that points to it, and a mail provider that sends
the confirmation emails.

1. Copy `.env.example` to `.env`, set `GAME_MODE=public` and fill in the secret key, the domain and the mail
   provider. Keep that file to yourself.
2. Build the client: `npm run build` in `client`.
3. Get [Caddy](https://caddyserver.com), change the marked line in `deploy/Caddyfile`, and run
   `caddy run --config deploy/Caddyfile --envfile .env` in the project folder. It fetches the
   certificates for https by itself. Only ports 80 and 443 should be reachable from outside.
4. Start the game with `server\.venv\Scripts\python tools\serve.py`. It brings the database up to
   date, runs the API and the game, and starts either again if it stops. On Linux, `deploy/aurellia.service` does that
   when the computer starts.

`https://YOUR_DOMAIN/api/health` answers 200 while everything works and 503 when it does not, for
a service that watches it. Logs are in `server/data/logs`.

**Ranking** in the staff panel lists the best players with the experience and the level-ups of each day (by the
server's clock), week by week, with a small green ▲ for whoever went up and a red ▼ for whoever lost more than they gained by dying; the page of a character shows its last two weeks,
and its deaths: when, by whom, where and what each cost. Players see their own in the **Character** window.

**Economy** in the staff panel compares what players own with the item and gold logs, all at one moment, so
it is right while they hunt. Computer players are left out, because their loot is never logged.

**Wiki** in the staff panel describes the whole game: every monster, boss, item, spell, class, place, person and quest, with links between
them, maps, loot chances and where to get what, and guides to the rules. It is written from the content each time it is opened, so it follows
the studio by itself. Everybody on the staff can read it.

The panel looks like [AdminLTE](https://adminlte.io) (MIT license). The button at the top right switches between light and dark.

**Maintenance** in the staff panel (GOD only) plans restarts on days and at times you choose; players are
warned before, and their browsers come back by themselves. **Monsters in caves** says how many there are of the ordinary ones
from level 20 on, in percent of what the maps ask for: 200 unless you change it, and it changes at once. It also shows the backups and makes new ones.

A backup is one file with the database and the content. One is made every few hours and before every update, in
`server/data/backups`. **Copy them to another disk or computer**, or set `BACKUP_DIR`: they do not help if that disk
breaks. They hold email addresses and password hashes, so keep them safe. To go back, stop the game and run

    cd server
    .venv\Scripts\python manage.py restore NAME

At most 300 characters are in the game at once (`MAX_ONLINE`); staff always get in. The game runs on one
processor core. On a laptop plugged in, 200 bots that fight all the time still got all 20 steps a
second, and 300 on battery got about 14. Test your own server with the load test below before you raise the limit.

## The desktop program

`desktop` holds a program for Windows, Mac and Linux: the game in a window of its own, without a browser. GitHub builds it for all
three, see below. For the system you are on, build it yourself with

    cd desktop
    npm install
    npm run build

This puts the files into `desktop/dist`:

| System | Files |
|---|---|
| Windows | **Aurellia-Setup** installs it for one Windows user, with a shortcut and an uninstaller. **Aurellia-Portable** runs without installing |
| Mac | **Aurellia-Mac** (`.dmg`), for Apple chips and Intel |
| Linux | **Aurellia-Linux** as `.deb` for Ubuntu, Debian and the like, and as `.AppImage` for the others |

Before you hand out what you built yourself, write the address of your server into `gameServer` in `desktop/package.json`, such as
`https://play.example.com`, and raise `version`. As delivered it opens the game on this computer.
Anything but this computer needs https.

It shows what the server sends, so players get every update of the game without a new
program. If the server cannot be reached it says so, keeps trying, and lets people enter another
address. F11 is full screen. Links to other websites open in the normal browser.

Without a certificate, Windows and Macs warn people the first time. On Windows they choose **More info**, then
**Run anyway**; on a Mac **System Settings > Privacy & Security**, then **Open Anyway**. Only certificates, which cost money, take that away.
`tools/make_icon.py` draws the icon from the game's sprites. `npm run smoke -- PROGRAM` checks that a program you built starts.

## Tests and releases on GitHub

On every push to `main`, `.github/workflows/release.yml` runs all tests. If they pass, it builds the desktop program for Windows,
Mac and Linux and starts each one to see that it works. The tests are in `ci.yml`, which also runs them on every pull request.

1. Once: on GitHub, under **Settings > Secrets and variables > Actions > Variables**, set `GAME_SERVER` to the address
   of your server, such as `https://play.example.com`. Without it the program looks for the game on the player's own computer.
2. To get the programs, open the newest **Release** run under **Actions**: the files are at the bottom of its page for two weeks.
   You have to be logged in to GitHub. **Run workflow** builds them again.
3. Versions and tags come by themselves, by the rules of [semver.org](https://semver.org). What your commit messages begin with decides:

   | Commit message | Next version after 1.4.2 |
   |---|---|
   | `fix: ...` or `perf: ...` | 1.4.3 |
   | `feat: ...` | 1.5.0 |
   | `feat!: ...`, or a line `BREAKING CHANGE: ...` | 2.0.0 |
   | anything else, such as `docs: ...` or `ci: ...` | no release |

   When all tests have passed and every program has started, the tag, the files and a list of what is new are on the **Releases**
   page for everybody. For a test version, push a tag yourself: `git tag v1.5.0-beta.1`, then `git push origin v1.5.0-beta.1`.

The first version is the one in `desktop/package.json`, which does not have to change after that. With
certificates, the files are signed: the secrets for that are listed at the top of `release.yml`. It does not touch the server of the game.

## Setup on another computer

Needs Python 3.15 and Node.js 24 or newer.

    cd server
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    cd ..\client
    npm install

## Tests

    cd server; .venv\Scripts\python -m pytest -n 6
    cd client; npm test; npm run typecheck
    cd desktop; npm test
    server\.venv\Scripts\python tools\loadtest.py 100 200

The load test uses its own temporary database.

## Where things are

| Path | What |
|---|---|
| `server/apps` | Accounts, characters, maps and login tickets (Django) |
| `server/game` | Game loop, movement, combat, items, trading, protocol, saving |
| `server/apps/items` | Who owns what, the ledgers of every item and gold change, and what becomes of old ones (`ledgers.py`) |
| `client/src/game` | Movement prediction and drawing |
| `client/src/ui` | Login, character, outfit and in-game screens |
| `client/src/admin`, `server/apps/staff` | The staff panel, roles, punishments, reports and logs |
| `server/game/desk.py` | Carries out what staff ask for, in the running game |
| `client/src/studio`, `server/apps/studio` | The editors and their API |
| `server/game/forge.py`, `market.py`, `store.py` | Tiers and enchantments, the market, the store |
| `server/game/anvil.py`, `pets.py` | Refining, rarities, gems, recipes and evolution, pets |
| `server/game/bosses.py`, `raids.py` | Contribution, rewards and rage of bosses; raids and their calendar |
| `client/src/ui/Sidebar.tsx`, `layout.ts`, `BattleList.tsx` | The docked panels, the menu and the battle list |
| `server/game/echoes.py`, `bestiary.py` | Echo raids; kills, steps, marks and the tracker |
| `server/game/ordeals.py`, `endurance.py` | The great quests and their taints; the rooms of the Endless Stair |
| `server/game/packs.py`, `arrange.py` | Backpacks and bags, and how they are arranged |
| `server/game/outfit.py`, `autosell.py` | Wearing better things and selling by itself |
| `server/game/cpu.py` | The characters that the computer plays |
| `server/apps/liveops` | Backups, restarts, clean-up, rates, and the commands for the server |
| `deploy`, `tools/serve.py` | Running it for the public |
| `server/game/tree.py`, `passives.py` | The passive tree: its rules, and learning in it |
| `client/src/game/bot.ts`, `plans.ts`, `caves.ts`, `atlas.ts` | The bots: what they do, what they decide, caves and their waypoints, and finding the way |
| `server/game/pvp.py`, `client/src/game/pvp.ts` | Fights between players: who may attack whom, skulls, and experience for kills |
| `client/src/game/helper.ts`, `caster.ts` | The helper, and what it shares with the bots: using spells and potions |
| `client/src/game/chase.ts`, `cam.ts` | Walking after what you attack, and recording videos |
| `client/src/game/shots.ts` | The pictures of everything that flies: arrows, bolts and magic |
| `client/src/game/fine.ts`, `finer.ts` | The fine pictures of figures for Full HD: enlarged without steps, and with pictures in between for the walk |
| `client/src/game/view.ts`, `options.ts` | How sharp the world is drawn and what of it is in view, and the player's options |
| `client/src/ui/ActionBar.tsx`, `server/apps/characters/hotkeys.py` | The action bar and hotkeys |
| `desktop` | The desktop program |
| `.github/workflows` | Tests and releases on GitHub |
| `server/game/wheel.py`, `guild.py`, `party.py` | The wheel of destiny, guilds, groups |
| `server/game/hunt.py`, `client/src/game/analysis.ts` | What the hunt analyser counts, and what it makes of it |
| `server/game/training.py`, `exercise.py` | Training dummies, and exercise weapons |
| `server/game/legion.py` | Corpses, and the servants of the necromancers |
| `server/game/generator.py` | Families and fighting styles for generated monsters |
| `content` | Maps, classes, monsters, items, quests, spells, the wheel, the store and sprites |
| `tools/make_keyart.py` | Paints the picture of the login page from the creatures in `keyart_models.py`. It needs numpy, scipy and pillow, which the game does not |
| `tools/make_menu.py`, `make_icons.py`, `spell_pictures.py` | Draw the icons of the menu and of the spells, a different one for each spell |
| `tools/make_sprites.py`, `headgear.py` | Cuts the sprites out of `tools/art`; add new ones here. Builds the helmets, hats, wings and horns that characters wear |
| `tools/creatures.py` | Models the monsters the art shows from one side only, so that they turn and walk; used by the one above |
| `docs/schema.sql` | Approved database design for all phases |

`tools/make_map.py --overwrite` builds the starter map again from scratch, and
loses every change made to it. `tools/make_town.py --overwrite` then puts the town of Rivermeet there, with its walls, houses, roofs and training yard, and makes the floors upstairs.

`tools/make_ordeals.py`, `make_wilds.py` and `make_endurance.py` have made the great quests, the wild regions
with the floors below World's End, and the rooms of the Endless Stair. With `--overwrite` they make them again and lose
the changes made to those, but leave everything else alone. `make_catacombs.py`, which has made
the Catacombs of Rathmoor, `make_tidewrack.py`, and `make_nhalgrim.py`, which has made the island, its prison and its boss, come after `make_wilds.py`. Run `tools/make_weapons.py` afterwards: it gives every weapon to its class. `tools/make_exercise.py` makes the exercise weapons with their prices, and `tools/make_necromancer.py` has made the necromancers, their spells and their side of the wheel.

The art is the Open Tibia Sprite Pack, CC BY 4.0. Its licence requires the credit
on the login screen; see `content/CREDITS.md`.

The game server is the only program allowed to change a character that is
online. Everything else has to ask it. The same goes for items and gold; the
database refuses changes to the ledgers of items, gold and crowns, and to the staff log.
The one exception: after `LEDGER_DAYS` days (7, see `.env.example`), what was looted, bought from and sold to merchants, or used up becomes one total
for each day, and the database only lets go of rows that are in there. Trades, the market, crafting, quests and what staff did stay for good. **Logs** in
the staff panel shows both. The space is used again, and given back to the disk when the game starts if it is a lot.
