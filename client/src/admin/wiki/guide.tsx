// The articles of the wiki. Every number that staff can change comes from the content, not from the text.
import type { ReactNode } from "react";
import { ATTRIBUTE_CAP } from "../../net/protocol";
import { capital } from "../../ui/items";
import { bonusText, CLASSES, enchantEffect, powerText, RARITIES, STAGES } from "../../ui/tiers";
import { duration, number } from "../words";
import type { Book } from "./book";
import { Beast, Go, Gold, List, Rows, Thing, Things } from "./parts";

export interface Article {
  key: string;
  title: string;
  icon: string;
  group: string;
  about: string;
  body: (book: Book) => ReactNode;
}

const KEYS: [string, string][] = [
  ["W A S D or arrows", "Walk; two at once for diagonals"], ["Ctrl + W A S D or arrows", "Turn on the spot. In a browser tab use Ctrl + up, because Ctrl + W closes the tab"], ["Left or right click", "Walk there. Hold the button and you follow the pointer"], ["Ctrl or Shift + left click", "Attack, talk, open a chest, look through loot. If it is too far away, you walk there first"],
  ["Left and right button at once", "Look: at players, monsters, people, the ground and your things"], ["Right click on a thing you carry", "Use it with: then left-click whom or what to use it on, for runes, potions and exercise weapons. Equipment goes on or comes off"],
  ["Space", "Next monster in the battle list"], ["1 to 4, 9, 0", "The action bar"], ["E", "Talk to somebody, open a chest, climb a ladder or rope"], ["F", "Pick up everything next to you"], ["Q", "Chase on or off"], ["L, V", "Battle list, skills"],
  ["I, C, J, H", "Inventory, character, quests, hotkeys"], ["X", "Spells"], ["R, Y, O, Z", "Bosses, bestiary, tracker, hunt analyser"], ["K, U, B", "Wheel of destiny, guild, store"], ["T, P", "Passive tree, pets"], ["M, N", "Map, bots"], ["G", "Staff powers, for staff"],
  ["Enter", "Chat"], ["Escape", "Close windows, then drop the target"],
]; // prettier-ignore

const COMMANDS: [string, string][] = [
  ["/goto, /bring, /town", "Move yourself or somebody else"], ["/kick", "Throw somebody out"], ["/item", "Give out a test item"], ["/monster, /echo", "Make monsters or an echo appear"], ["/raid, /raid stop", "Begin or end a raid"], ["/announce", "Tell everybody something"],
  ["/ghost, /noclip", "Be invisible, walk through walls"], ["/god, /slayer", "Take no damage, kill at a stroke"],
]; // prettier-ignore

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const times = (percent: number) => `${Number((percent / 100).toFixed(1))}×`;
const bp = (value: number) => `${value / 100}%`;

const Table = ({ rows, heads }: { rows: [string, string][]; heads: string[] }) => (
  <Rows heads={heads}>
    {rows.map(([name, text]) => (
      <tr key={name}>
        <td>
          <strong>{name}</strong>
        </td>
        <td className="wide">{text}</td>
      </tr>
    ))}
  </Rows>
);

export const ARTICLES: Article[] = [
  // ------------------------------------------------------------- the basics
  {
    key: "start", title: "First steps", icon: "signpost-2-fill", group: "Basics", about: "From the first character to the first cave",
    body: ({ content, link }) => {
      const first = content.classes.filter(({ tier }) => tier === 1);
      return (
        <>
          <p>
            Choose one of {first.length} classes: <List links={first.map(({ key }) => link.class(key))} />. The class decides which weapons and spells you use, and cannot be changed later. You begin in <Go to={link.place(content.maps[0].key)} /> with a weapon and simple armor.
          </p>
          <ol>
            <li>People with a <strong>!</strong> above them have a quest for you, and with a <strong>?</strong> something to do. Quests are the fastest way through the first levels.</li>
            <li>Hunt what is about your level. The <a href="#/wiki/monsters">list of monsters</a> is sorted by it.</li>
            <li>Sell what you find to any merchant, and buy potions and better equipment.</li>
            <li>Spells come by themselves with your level. The window <strong>Spells</strong> (X) lists all of them.</li>
            <li>Every level gives a point for the <a href="#/wiki/guide/tree">passive tree</a> and points for the <a href="#/wiki/guide/wheel">wheel of destiny</a>.</li>
            <li>Later, Master Orin promotes you to a higher class.</li>
          </ol>
        </>
      );
    },
  },
  { key: "controls", title: "Controls", icon: "keyboard-fill", group: "Basics", about: "Keys and mouse", body: () => <Table rows={KEYS} heads={["Key", "What it does"]} /> },
  {
    key: "death", title: "Death", icon: "heartbreak-fill", group: "Basics", about: "What you lose",
    body: ({ content }) => (
      <>
        <p>Whoever dies wakes up in town and loses part of the experience for a level. Better classes lose less. In the Endless Stair nothing is lost.</p>
        <Rows heads={["Class", "#Tier", "#Experience lost"]}>
          {content.classes.map((it) => (
            <tr key={it.key}>
              <td><a href={`#/wiki/class/${it.key}`}>{it.name}</a></td>
              <td className="number">{it.tier}</td>
              <td className="number">{bp(it.death_loss_bp)}</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  {
    key: "groups", title: "Groups and guilds", icon: "people-fill", group: "Basics", about: "Shared experience, and founding a guild",
    body: () => (
      <>
        <p>Pick a player as target and press <strong>Invite</strong>. The leader can turn on <strong>shared experience</strong>: everybody earns the same, and all together more, for monsters worth at least 20 experience.</p>
        <Rows heads={["Different classes in the group", "#More experience"]}>
          {[["1", "20%"], ["2", "35%"], ["3", "70%"], ["4 or more", "100%"]].map(([many, more]) => (
            <tr key={many}><td>{many}</td><td className="number">{more}</td></tr>
          ))}
        </Rows>
        <p>It works as long as the lowest level is at least two thirds of the highest, everybody is within 30 tiles of the leader (one floor up or down counts), and everybody has hit a monster or healed another member in the last two minutes.</p>
        <p>From level 20, anybody can found a guild for <Gold gold={10_000} />. It has officers, a message, a chat channel, and a tag behind every name.</p>
      </>
    ),
  },
  {
    key: "bots", title: "The cavebot", icon: "robot", group: "Basics", about: "Letting the game hunt for you",
    body: () => (
      <>
        <p>The <strong>Bots</strong> window (N) can play for you, as long as the browser tab is open:</p>
        <ul>
          <li><strong>Cavebot</strong> picks a cave for your level, or walks one that you choose, floor by floor. A <strong>whole place</strong> has every floor, monster and boss. You can also set waypoints of your own on the map.</li>
          <li><strong>Automatic</strong> finds a hunting ground by itself.</li>
          <li><strong>Quests</strong> accepts and finishes quests: every one it is ready for, or only those you tick in the list.</li>
          <li><strong>Stair</strong> climbs the Endless Stair, room after room, and begins again after every fall.</li>
        </ul>
        <p>All of them fight, heal, pick up loot, sell and buy, following the <strong>Rules</strong>. A key you press or a click comes first; the bot goes on afterwards. In a place with a tide it hunts on whichever side is open.</p>
      </>
    ),
  },
  {
    key: "helper", title: "The helper", icon: "bandaid-fill", group: "Basics", about: "Healing, targets and spells by themselves while you walk",
    body: () => (
      <>
        <p>With the <strong>Helper</strong> in the menu you walk yourself, and it does the rest. It has three parts, each with a switch of its own:</p>
        <ul>
          <li><strong>Healing</strong>: a healing spell, a stronger one for emergencies, health and mana potions, each below the percentage you set. It can also heal your group and keep a haste spell going.</li>
          <li><strong>Target</strong>: attacks the nearest, weakest or strongest monster within the distance you set, and hits back at players. Whom you choose yourself it leaves alone.</li>
          <li><strong>Spells</strong>: casts your attack spells in the order you set. Area spells wait for as many monsters as you say, and attacks stop below the mana you want to keep.</li>
        </ul>
        <p>While the cavebot runs, the helper waits, because the cavebot does all of it by its own rules. Servers that do not allow bots do not allow the helper.</p>
      </>
    ),
  },
  {
    key: "pvp", title: "Players against players", icon: "crosshair", group: "Basics", about: "Secure mode, skulls, and experience for killing players",
    body: () => (
      <>
        <p>Staff choose the kind of world under <strong>Maintenance</strong>. In an <strong>optional</strong> world nobody can attack a player. In an <strong>open</strong> one everybody can, but whoever does so without a reason gets a skull. In a <strong>hardcore</strong> one there are no skulls, and killing a player gives experience.</p>
        <ul>
          <li>Nobody fights in safe zones or within a group, and players below the protection level are left alone.</li>
          <li><strong>Secure mode</strong>, the button beside the boots, is on at first: you only hit players who have attacked you. <strong>Attack</strong> in the frame of a player switches it off.</li>
          <li>Players take a tenth of the damage a monster would, and never more than a third of their health at once.</li>
          <li>Whoever attacks a player cannot enter a safe zone for 1 minute, and after killing somebody who had not attacked them for 15. Whoever leaves the game in that time stays in the world until it is over.</li>
        </ul>
        <Rows heads={["Skull", "For", "What it means"]}>
          <tr><td>White</td><td>Attacking without a reason, or one such kill</td><td>Everybody may attack you. It goes after 1 minute, or 15 after a kill.</td></tr>
          <tr><td>Red</td><td>3 such kills in a day, 5 in a week or 10 in 30 days</td><td>The same, for 30 days</td></tr>
          <tr><td>Black</td><td>6 in a day, 10 in a week or 20 in 30 days</td><td>For 45 days you can only fight those who attack you, take double damage, and wake up after dying with 40 health and no mana.</td></tr>
        </Rows>
        <p>In a hardcore world everybody who hurt the victim in the last minute shares the experience by damage: a twentieth of all the victim's experience, less the higher your level is above theirs and nothing from 12% above, and never more than they lost. Events and boosts do not count.</p>
      </>
    ),
  },
  {
    key: "money", title: "Gold, selling and the market", icon: "cash-coin", group: "Basics", about: "Coins, auto sell, locks and trading",
    body: () => (
      <>
        <p>100 gold are 1 platinum, 100 platinum 1 crystal, and 100 crystal 1 purple. Coins change into each other by themselves and take no space.</p>
        <ul>
          <li><strong>Merchants</strong> buy everything. One button sells all that is not locked.</li>
          <li><strong>Auto sell</strong> sells the kinds on your list whenever you talk to a merchant, or at once for 80% of the price.</li>
          <li><strong>Full backpacks</strong> are sold on the spot for 80%, except what is locked. This can be turned off.</li>
          <li><strong>Locked</strong> things are never sold, dropped, traded, spent or melted.</li>
          <li><strong>The market</strong> opens from any depot chest. Offers stay for two weeks. The fee is 2% and is not given back.</li>
        </ul>
        <p>Ammunition of a kind stays together in stacks, and the next stack goes on by itself when the last arrow is shot.</p>
      </>
    ),
  },
  // -------------------------------------------------------------- characters
  {
    key: "achievements", title: "Achievements and VIP", icon: "star-fill", group: "Your character", about: "What there is to achieve, and what VIP 0 to 15 gives",
    body: ({ content: { achievements, vip } }) => (
      <>
        <p>
          Achievements bring points for the <strong>VIP level</strong> of the account, and so does every crown spent in the store. The level counts for all characters of the account.
          What somebody did before counts at once. Computer players earn none.
        </p>
        <Rows heads={["VIP", "#Points", "#Experience", "#Skills", "#Loot", "#Lost by dying"]}>
          {vip.map((level, n) => (
            <tr key={level.points}>
              <td><strong>{n}</strong></td>
              <td className="number">{level.points.toLocaleString("en")}</td>
              <td className="number">+{level.xp}%</td>
              <td className="number">+{level.skill}%</td>
              <td className="number">+{level.loot}%</td>
              <td className="number">−{level.death}%</td>
            </tr>
          ))}
        </Rows>
        {[false, true].map((account) => (
          <div key={String(account)}>
            <h3>{account ? "Once for the whole account" : "For every character, each for itself"}</h3>
            <Rows heads={["Achievement", "What to do", "#VIP points"]}>
              {achievements.filter((it) => it.account === account).map((it) => (
                <tr key={it.key}>
                  <td><strong>{it.name}</strong></td>
                  <td className="wide">{it.description}</td>
                  <td className="number">{it.points}</td>
                </tr>
              ))}
            </Rows>
          </div>
        ))}
      </>
    ),
  },
  {
    key: "wheel", title: "Wheel of destiny", icon: "bullseye", group: "Your character", about: "Four sides, and an ultimate spell on each",
    body: ({ content: { wheel }, className }) => (
      <>
        <p>
          The wheel has points of its own: {wheel.per_level} for every level, until all four sides are full. A side takes {number(wheel.full)} points, so the whole wheel is full at level {Math.ceil((4 * wheel.full) / wheel.per_level) + 1}. Each quarter of a side gives a quarter of its bonus, and a full
          one teaches an ultimate spell. Emptying it is free.
        </p>
        {Object.entries(wheel.classes).map(([key, slices]) => (
          <section key={key}>
            <h3>{className(key)}</h3>
            <Rows heads={["Side", "Bonus when full", "Ultimate spell", "What it does", "#Mana"]}>
              {slices.map(({ attribute, spell }) => {
                const bonus = wheel.bonuses[attribute];
                return (
                  <tr key={attribute}>
                    <td>{capital(attribute)}</td>
                    <td>{bonus && powerText(bonus.effect, bonus.percent)}</td>
                    <td>{spell.name}{spell.words && <small className="text-body-secondary"> “{spell.words}”</small>}</td>
                    <td className="wide">{spell.description}</td>
                    <td className="number">{spell.mana_cost}</td>
                  </tr>
                );
              })}
            </Rows>
          </section>
        ))}
      </>
    ),
  },
  {
    key: "training", title: "Training and exercise weapons", icon: "bullseye", group: "Your character", about: "The yard, the court behind it, and what a charge is worth",
    body: ({ content, link }) => (
      <>
        <p>
          A <Go to={link.monster("training_dummy")} /> in the yard teaches whatever you hit it with, and shielding, for nothing. An <Go to={link.monster("exercise_dummy")} /> in the court behind it is only for exercise weapons
          from the store.
        </p>
        <ul>
          <li>Using one near such a dummy starts it: a charge every two seconds, until you walk away, attack something, use it again or run out. A bow or a wand reaches seven tiles, everything else has to touch the dummy.</li>
          <li>A charge is worth seven hits on a training dummy, but never less than its share of a level: one level takes at most a hundred charges for each level of the skill, so 5,000 at 50 and 15,000 at 150. Boosts and rates for skills count as usual.</li>
          <li>Wand and shield are for every class, the others only for the class that fights with such a weapon.</li>
          <li>Selling everything, full backpacks and the cavebot leave them alone. A merchant takes them one by one.</li>
        </ul>
        <h5>Exercise weapons</h5>
        <List links={content.items.filter(({ exercise }) => exercise).map(({ key }) => link.item(key))} />
      </>
    ),
  },
  {
    key: "legion", title: "Necromancers and their servants", icon: "people", group: "Your character", about: "Corpses, who rises from them, and how many",
    body: ({ content, link }) => {
      const spells = content.spells.filter(({ effect, raises }) => effect === "BURST" || raises);
      return (
        <>
          <p>
            Whatever dies in sight of a <Go to={link.class("necromancer")} /> leaves a corpse for 25 seconds. Their spells wake it, or blow it up. The server has the last word on which corpse a spell takes: the closest one, for Revive the strongest, and for an explosion the one with the most enemies around it.
          </p>
          <ul>
            <li>Two servants at first, and one more at level 10, 20, 35, 55 and 80. The passive tree has a field of graves beyond the last ring, with up to five more. If there are too many, the one that would fall apart first makes room.</li>
            <li>They go for what their master attacks, or else for whatever attacks their master, and follow through every portal. What they do counts as done by their master, with the same critical hits and leeches.</li>
            <li>A servant within four tiles takes 30% of every blow against its master. A skeleton has half of its master's health, a mage 35%, and a creature that was revived 80%.</li>
            <li>They block nobody's way, nobody can attack them, and in a safe zone they rest. They are gone when their master dies or leaves.</li>
          </ul>
          <h5>Spells for corpses</h5>
          <List links={spells.map(({ key }) => link.spell(key))} />
        </>
      );
    },
  },
  {
    key: "tree", title: "Passive tree", icon: "diagram-3-fill", group: "Your character", about: "Two thousand nodes, and what the keystones do",
    body: ({ content: { tree } }) => (
      <>
        <p>
          The tree has points of its own. Those for the six attributes are others: five for every level, spent in the Character window. All six
          attributes together can have {number(ATTRIBUTE_CAP)}, and equipment, the tree and gems add to that, up to {number(ATTRIBUTE_CAP)} for a single one.
        </p>
        <p>
          Every level gives {tree.per_level === 1 ? "a point" : `${tree.per_level} points`}, and each ascension {tree.per_ascension} more. They are spent in a web of {number(tree.size)} nodes, where each class begins in another place. A small step adds {tree.attribute} to an attribute. A <strong>socket</strong> makes a gem count{" "}
          {times(tree.socket)} as much as in armor. Forgetting is free below level {tree.free_until}. With many points, the tree can fill itself.
        </p>
        {(["KEYSTONE", "NOTABLE"] as const).map((kind) => {
          const seen = new Set<string>();
          const nodes = tree.nodes.filter((node) => node.kind === kind && !seen.has(node.name) && seen.add(node.name)).sort((a, b) => a.name.localeCompare(b.name));
          return (
            <section key={kind}>
              <h3>{kind === "KEYSTONE" ? "Keystones" : "Notables"} <small className="text-body-secondary">{nodes.length}</small></h3>
              <Rows heads={["Name", "What it does"]} className="tight">
                {nodes.map((node) => (
                  <tr key={node.id}>
                    <td><strong>{node.name}</strong></td>
                    <td className="wide">{node.effects.map(({ effect, target, value }) => bonusText(effect, target, value)).join("; ")}</td>
                  </tr>
                ))}
              </Rows>
            </section>
          );
        })}
      </>
    ),
  },
  {
    key: "evolution", title: "Ascension and evolution", icon: "stars", group: "Your character", about: "Going back to be stronger, and equipment II, III and Awakened",
    body: ({ content: { evolution } }) => (
      <>
        <h3>Ascending</h3>
        <p>Master Orin lets you go back to a lower level, and you are stronger for good.</p>
        <Rows heads={["#From level", "#Back to", "Gold", "Takes", "#Tree points", "For good"]}>
          {evolution.ascensions.map((step) => (
            <tr key={step.level}>
              <td className="number">{step.level}</td>
              <td className="number">{step.back_to}</td>
              <td><Gold gold={step.gold} /></td>
              <td><Things goods={step.items} /></td>
              <td className="number">{step.points}</td>
              <td className="wide">{step.powers.map(({ effect, percent }) => powerText(effect, percent)).join(", ")}</td>
            </tr>
          ))}
        </Rows>
        <h3>Evolving equipment</h3>
        <p>What has been refined far enough can evolve, at the smith's.</p>
        <Rows heads={["Becomes", "Refined to", "Gold", "Takes", "#Stronger by"]}>
          {evolution.stages.map((step, i) => (
            <tr key={step.plus}>
              <td>{STAGES[i + 1]}</td>
              <td>+{step.plus}</td>
              <td><Gold gold={step.gold} /></td>
              <td><Things goods={step.items} /></td>
              <td className="number">{step.power}%</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  {
    key: "pets", title: "Pets", icon: "heart-fill", group: "Your character", about: "Who comes along, and what each is good for",
    body: ({ content: { pets, evolution } }) => (
      <>
        <p>Pets are won over with an item and come along (P). They gain levels. The bonus is what they give at their highest level.</p>
        <Rows heads={["Pet", "Won over with", "#Highest level", "Bonus", "Can be ridden"]}>
          {pets.map((pet) => (
            <tr key={pet.key}>
              <td><strong>{pet.name}</strong></td>
              <td><Thing item={pet.item} /></td>
              <td className="number">{pet.most_level}</td>
              <td className="wide">{pet.bonuses.map(({ effect, target, value }) => bonusText(effect, target, value)).join(", ")}</td>
              <td>{pet.mount ? "Yes" : "No"}</td>
            </tr>
          ))}
        </Rows>
        <h3>Evolving a pet</h3>
        <Rows heads={["Step", "Gold", "Takes", "#Stronger by"]}>
          {evolution.pets.map((step, i) => (
            <tr key={step.power}>
              <td>{STAGES[i + 1]}</td>
              <td><Gold gold={step.gold} /></td>
              <td><Things goods={step.items} /></td>
              <td className="number">{step.power}%</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  {
    key: "bestiary", title: "Bestiary and marks", icon: "journal-bookmark-fill", group: "Your character", about: "Kills, points and what they buy",
    body: ({ content: { bestiary } }) => (
      <>
        <p>The <strong>Bestiary</strong> (Y) counts what you kill. In three steps you learn how strong a creature is, what it resists and what it leaves.</p>
        {([["Creatures", bestiary.creatures], ["Bosses", bestiary.bosses]] as const).map(([name, rows]) => (
          <section key={name}>
            <h3>{name}</h3>
            <Rows heads={["Difficulty", "#From level", "#Kills for each step", "#Points for each step"]}>
              {rows.map((row) => (
                <tr key={row.name}>
                  <td>{row.name}</td>
                  <td className="number">{row.from_level}</td>
                  <td className="number">{row.kills.map(number).join(" / ")}</td>
                  <td className="number">{row.points.join(" / ")}</td>
                </tr>
              ))}
            </Rows>
          </section>
        ))}
        <h3>Marks</h3>
        <p>Each mark works on one creature that you have finished.</p>
        <Rows heads={["Mark", "What it does", "#Points"]}>
          {bestiary.marks.map((mark) => (
            <tr key={mark.key}>
              <td>{mark.name}</td>
              <td>{{ DAMAGE: `${mark.percent}% more damage to it`, GUARD: `${mark.percent}% less damage from it`, LOOT: `${mark.percent}% more loot`, XP: `${mark.percent}% more experience` }[mark.effect]}</td>
              <td className="number">{mark.price}</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  // -------------------------------------------------------------- equipment
  {
    key: "recipes", title: "Crafting", icon: "hammer", group: "Equipment", about: "Everything the smith makes",
    body: ({ content: { recipes } }) => (
      <Rows heads={["Makes", "Takes", "Gold", "#From level", "#Works"]}>
        {[...recipes].sort((a, b) => a.level - b.level).map((recipe) => (
          <tr key={recipe.key}>
            <td><Thing item={recipe.item} amount={recipe.quantity} /></td>
            <td><Things goods={recipe.items} /></td>
            <td><Gold gold={recipe.gold} /></td>
            <td className="number">{recipe.level}</td>
            <td className="number">{recipe.chance}%</td>
          </tr>
        ))}
      </Rows>
    ),
  },
  {
    key: "refining", title: "Refining", icon: "graph-up-arrow", group: "Equipment", about: "From +1 to the highest step",
    body: ({ content: { refining } }) => (
      <>
        <p>The smith refines equipment step by step. Gold is what is shown, times the level of the item. With <Thing item={refining.ward} /> nothing worse can happen than that it does not work.</p>
        <Rows heads={["Step", "Gold", "Takes", "#Works", "#Loses a step", "#Breaks", "#Stronger by"]}>
          {refining.levels.map((step, i) => (
            <tr key={step.power}>
              <td><strong>+{i + 1}</strong></td>
              <td><Gold gold={step.gold} /></td>
              <td><Things goods={step.items} /></td>
              <td className="number">{bp(step.success_bp)}</td>
              <td className="number">{bp(step.downgrade_bp)}</td>
              <td className="number">{bp(step.break_bp)}</td>
              <td className="number">{step.power}%</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  {
    key: "tiers", title: "Tiers", icon: "layers-fill", group: "Equipment", about: "Fusing two of a kind",
    body: ({ content: { forge } }) => (
      <>
        <p>
          The smith fuses two of the same item into one of the next tier. It works {forge.chance}% of the time, and {forge.core_chance}% more with <Thing item={forge.core} />. If it fails, one of the two loses a tier or breaks; a second one of these prevents that {forge.core_saves}% of the time.
        </p>
        <p>Weapons gain a chance to hit harder, armor for the body a chance to dodge, and helmets a chance to halve the wait after a spell.</p>
        <Rows heads={["Tier", "Gold", "#Dust", "#Stronger by", "#Special chance"]}>
          {forge.tiers.map((step, i) => (
            <tr key={step.power}>
              <td><strong>{i + 1}</strong></td>
              <td><Gold gold={step.gold} /></td>
              <td className="number">{step.dust}</td>
              <td className="number">{step.power}%</td>
              <td className="number">{bp(step.effect_bp)}</td>
            </tr>
          ))}
        </Rows>
        <h3>Classes of items</h3>
        <Rows heads={["Class", "#Highest tier", "#Gold costs"]}>
          {forge.most.map((most, i) => (
            <tr key={CLASSES[i + 1]}>
              <td>{CLASSES[i + 1]}</td>
              <td className="number">{most}</td>
              <td className="number">{forge.cost[i]}×</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  {
    key: "rarities", title: "Rarities", icon: "award-fill", group: "Equipment", about: "Common to Mythic, and the bonuses they bring",
    body: ({ content: { rarities } }) => {
      const all = rarities.ranks.reduce((sum, { weight }) => sum + weight, 0);
      return (
        <>
          <p>Whatever equipment a monster leaves has a rarity. Bosses, elites and infernals roll it several times, and the best counts. The smith melts equipment into <Thing item={rarities.scrap} /> and <Thing item={rarities.essence} />, and rolls new bonuses for them.</p>
          <Rows heads={["Rarity", "#Of all", "#From level", "#Bonuses", "#Stronger by", "#Item levels", "#Essence when melted"]}>
            {rarities.ranks.map((rank, i) => (
              <tr key={RARITIES[i]}>
                <td className={`rarity-${i}`}><strong>{RARITIES[i]}</strong></td>
                <td className="number">{Number(((100 * rank.weight) / all).toPrecision(3))}%</td>
                <td className="number">{rank.from_level}</td>
                <td className="number">{rank.affixes}</td>
                <td className="number">{rank.power}%</td>
                <td className="number">+{rank.levels}</td>
                <td className="number">{rank.essence}</td>
              </tr>
            ))}
          </Rows>
          <h3>Bonuses</h3>
          <p>Items only get what their class can use. A weapon can have its own skill and attribute, but not those of others: a sword never has axe skill. Clothes for one class suit that class, and on things for everybody the bonuses go together. The same goes for gems and enchantments.</p>
          <Rows heads={["Name", "What it does", "Appears from", "On"]}>
            {rarities.affixes.map((it) => (
              <tr key={it.key}>
                <td>{it.name}</td>
                <td>
                  From {it.low} to {it.high}: {enchantEffect(it, it.high)}
                </td>
                <td className={`rarity-${it.rank}`}>{RARITIES[it.rank]}</td>
                <td className="wide">{it.slots.map(capital).join(", ")}</td>
              </tr>
            ))}
          </Rows>
        </>
      );
    },
  },
  {
    key: "enchantments", title: "Enchantments", icon: "magic", group: "Equipment", about: "Strong, and they wear off",
    body: ({ content: { enchants } }) => (
      <>
        <p>Mirelle puts enchantments on equipment. They wear off with time spent fighting.</p>
        {enchants.map((it) => (
          <section key={it.key}>
            <h3>{it.name} <small className="text-body-secondary">{it.slots.map(capital).join(", ")} · {it.hours} hours of fighting</small></h3>
            <Rows heads={["Step", "What it does", "Gold", "Takes"]}>
              {it.levels.map((step, i) => (
                <tr key={step.value}>
                  <td>{i + 1}</td>
                  <td>{enchantEffect(it, step.value)}</td>
                  <td><Gold gold={step.gold} /></td>
                  <td><Things goods={step.items} /></td>
                </tr>
              ))}
            </Rows>
          </section>
        ))}
      </>
    ),
  },
  {
    key: "gems", title: "Gems", icon: "gem", group: "Equipment", about: "Sockets, combining and prying them out",
    body: ({ content: { gems, items } }) => {
      const families = [...new Set(items.filter(({ gem }) => gem).map(({ gem }) => gem!.family))];
      return (
        <>
          <p>Mirelle puts gems into sockets, takes them out and combines {gems.combine} of a kind into one of the next grade.</p>
          <Rows heads={["Grade", "Gold to combine", "#Works", "#Shatters when pried out", "Gold to take it out safely"]}>
            {gems.grades.map((grade, i) => {
              const last = i === gems.grades.length - 1;
              return (
                <tr key={grade.shatter}>
                  <td>{i + 1}</td>
                  <td>{last ? "–" : <Gold gold={grade.gold} />}</td>
                  <td className="number">{last ? "–" : `${grade.chance}%`}</td>
                  <td className="number">{grade.shatter}%</td>
                  <td><Gold gold={grade.safe_gold} /></td>
                </tr>
              );
            })}
          </Rows>
          <h3>Families</h3>
          <Rows heads={["Best of its kind", "In a weapon", "In anything else"]}>
            {families.map((family) => {
              const best = items.filter(({ gem }) => gem?.family === family).sort((a, b) => b.gem!.grade - a.gem!.grade)[0];
              return (
                <tr key={family}>
                  <td><Thing item={best.key} /></td>
                  <td>{enchantEffect(best.gem!.weapon, best.gem!.weapon.value)}</td>
                  <td>{enchantEffect(best.gem!.armor, best.gem!.armor.value)}</td>
                </tr>
              );
            })}
          </Rows>
        </>
      );
    },
  },
  {
    key: "store", title: "Store", icon: "bag-fill", group: "Equipment", about: "What crowns buy",
    body: ({ content: { store } }) => (
      <>
        <p>Crowns belong to the whole account. Only GOD can give them, on the page of an account.</p>
        <Rows heads={["Offer", "Kind", "What it is", "Holds", "#Crowns"]}>
          {store.map((it) => (
            <tr key={it.key}>
              <td><strong>{it.name}</strong></td>
              <td>{it.category}</td>
              <td className="wide">{it.description}</td>
              <td>{it.items?.length ? <Things goods={it.items} /> : "A boost"}</td>
              <td className="number">{it.price}</td>
            </tr>
          ))}
        </Rows>
      </>
    ),
  },
  // -------------------------------------------------------------- the world
  {
    key: "elites", title: "Elites and infernals", icon: "lightning-fill", group: "The world", about: "Stronger ones that appear now and then",
    body: ({ content: { strains } }) => (
      <Rows heads={["Kind", "#How often", "#From level", "#Damage", "#Health", "#Experience", "#Gold", "#Loot", "#Rolls for rarity"]}>
        {strains.strains.map((it) => (
          <tr key={it.key}>
            <td><strong>{it.name}</strong></td>
            <td className="number">{bp(it.chance_bp)}</td>
            <td className="number">{it.from_level}</td>
            {[it.damage, it.health, it.xp, it.gold, it.loot].map((value, i) => <td key={i} className="number">{times(value)}</td>)}
            <td className="number">{it.rolls}</td>
          </tr>
        ))}
      </Rows>
    ),
  },
  {
    key: "echoes", title: "Echo raids", icon: "broadcast", group: "The world", about: "A violet echo, and what comes when you step on it",
    body: ({ content: { echoes } }) => (
      <>
        <p>
          After about every {number(Math.round(10_000 / echoes.chance_bp))}th kill, a monster from level {echoes.from_level} on leaves a violet <strong>echo</strong>. It stays for {duration(echoes.seconds)}. Whoever steps on it calls up more of its kind. Each kill counts {echoes.counts}× in the bestiary. Beating all of them within {echoes.minutes} minutes gives extra
          experience, worth {echoes.reward} of them.
        </p>
        <ul>
          {echoes.groups.map((it) => (
            <li key={it.name}><strong>{it.name}</strong>: {it.waves.length} waves of {it.waves[0]?.amount}{it.strain && `, all ${it.strain}`}.</li>
          ))}
        </ul>
        <p>With a chance of {echoes.warden.chance}% a <strong>warden</strong> comes last, with {times(echoes.warden.health)} the health and {times(echoes.warden.xp)} the experience. The others near it hit {echoes.warden.stronger}% harder as long as it lives. There are no echoes in dungeons.</p>
      </>
    ),
  },
  {
    key: "raids", title: "Raids", icon: "fire", group: "The world", about: "When they begin, and who comes",
    body: ({ content: { raids }, link }) => (
      <>
        <p>Raids begin at fixed times, by the server's clock, with a warning before. The share of the work against a boss decides your rank, and the rank how good your loot is. A point of healing counts {raids.healing}% of a point of damage, and one of damage taken {raids.taken}%.</p>
        <Rows heads={["Rank", "#From a share of", "#Loot", "#Gold", "#More rolls for rarity"]}>
          {raids.ranks.map((rank) => (
            <tr key={rank.name}>
              <td>{rank.name}</td><td className="number">{rank.share}%</td><td className="number">{rank.loot}%</td><td className="number">{rank.gold}%</td><td className="number">{rank.rolls}</td>
            </tr>
          ))}
        </Rows>
        {raids.raids.map((raid) => (
          <section key={raid.key}>
            <h3>{raid.name}</h3>
            <p>{raid.text}</p>
            <p>{raid.days.length ? raid.days.map((day) => DAYS[day]).join(", ") : "Every day"} at {raid.times.join(", ")}. It lasts {raid.minutes} minutes at most.</p>
            <Rows heads={["After", "", "Who comes", "#How many", "Where"]}>
              {raid.waves.map((wave, i) => (
                <tr key={i}>
                  <td>{duration(wave.after)}</td>
                  <td className="icon-cell"><Beast monster={wave.monster} zoom={0.5} /></td>
                  <td><Go to={link.monster(wave.monster)} /></td>
                  <td className="number">{wave.amount}</td>
                  <td><Go to={link.place(wave.map)} /></td>
                </tr>
              ))}
            </Rows>
          </section>
        ))}
      </>
    ),
  },
  {
    key: "ordeals", title: "The great quests", icon: "trophy-fill", group: "The world", about: "Three ways down, each with a last boss",
    body: ({ content: { ordeals }, link }) => (
      <>
        <p>The portal in the north of the first town leads to the Threshold, where each of the great quests begins. All the bosses of a quest together open the way to the last one, which is meant for a group.</p>
        {ordeals.map((it) => (
          <section key={it.key}>
            <h3>{it.name} <small className="text-body-secondary">from level {it.level}</small></h3>
            <p>{it.text}</p>
            <ul>
              <li>Bosses: <List links={it.bosses.map(link.monster)} />. Then <Go to={link.monster(it.final)} />.</li>
              <li>Places: <List links={it.maps.map(link.place)} />.</li>
              <li>{it.days ? `It takes ${it.days} days at most, and then begins again.` : "What you have done stays done."}{it.taints.length > 0 && ` Every boss leaves a taint on you. Each makes the loot there ${it.loot}% better, and does this:`}</li>
            </ul>
            {it.taints.length > 0 && <Table rows={it.taints.map(({ name, text }) => [name, text])} heads={["Taint", "What it does"]} />}
          </section>
        ))}
      </>
    ),
  },
  {
    key: "endurance", title: "Endurance", icon: "ladder", group: "The world", about: "Room after room, only for you",
    body: ({ content: { endurance: it }, link }) => (
      <>
        <p>
          The portal to <Go to={link.place(it.map)} /> is in the first town, from level {it.level}. The monsters of the first room have level {it.level}, and those of each room after it {it.step} more. Every {it.champion_every}th room has a champion.
        </p>
        <ul>
          <li>A room pays when it is clear: its experience, and {it.bonus}% more for each room cleared before it.</li>
          <li>Loot is never above your level and always made for your class.</li>
          <li>If you die you lose nothing, but begin again at the first room.</li>
        </ul>
      </>
    ),
  },
  {
    key: "tide", title: "The tide", icon: "water", group: "The world", about: "Places that are flooded and dry in turns",
    body: ({ content: { tides }, link }) => (
      <>
        {tides.map((it) => (
          <ul key={it.low}>
            <li>In <Go to={link.place(it.low)} /> the water turns every {duration(it.seconds)}. The small map counts down, and there is a warning {it.warn} seconds before.</li>
            <li>At low water you walk over the bed of the sea. When it rises it carries you up to the closest roof, with what lies on the ground, to <Go to={link.place(it.high)} />.</li>
            <li>Different monsters live below and above.</li>
          </ul>
        ))}
      </>
    ),
  },
  {
    key: "cpu", title: "Computer players", icon: "cpu-fill", group: "The world", about: "Those with CPU in front of the name",
    body: () => (
      <p>The computer plays one character of each class. They hunt, shop, wear what they find and grow like anybody else, as one group that shares experience. They do not answer or trade, and are not counted as players online. Staff switch them off under <strong>Maintenance</strong>.</p>
    ),
  },
  // ------------------------------------------------------------------ staff
  {
    key: "staff", title: "Commands for staff", icon: "shield-lock-fill", group: "Staff", about: "What to type into the chat",
    body: () => (
      <>
        <p>In the game, staff have a <strong>Staff</strong> window (G), or can type into the chat. Which of these work depends on the role. Everything goes into the staff log. Test items cannot be sold, traded or left for others.</p>
        <Table rows={COMMANDS} heads={["Command", "What it does"]} />
      </>
    ),
  },
]; // prettier-ignore
