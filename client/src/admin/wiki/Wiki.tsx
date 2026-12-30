// A wiki of the whole game for staff. It is written from the content, so it follows whatever the studio changes.
import { type ReactNode, useEffect, useMemo, useState } from "react";
import type { ItemEntry, MonsterEntry } from "../../net/api";
import { capital, facts, ItemIcon, SKILL_NAMES } from "../../ui/items";
import { LookView } from "../../ui/LookView";
import { getWiki } from "../api";
import { Card, Fact, Icon, Page, useLoad, Waiting } from "../parts";
import { duration, number } from "../words";
import { bind, type Book, chance, type Home, ladder, type Link, type Place, search, type Seen, type Sort, SORTS, type Source, sortOf } from "./book";
import { ARTICLES } from "./guide";
import { addressOf, Beast, Go, Gold, List, needsLevel, Of, Opened, Resists, Rows, Some, seconds, Thing, Things, useBook } from "./parts";
import { PlaceMap } from "./PlaceMap";

const SECTIONS: Record<string, [name: string, icon: string]> = {
  "": ["Start", "house-fill"],
  guides: ["Guides", "book-fill"],
  classes: ["Classes", "person-badge-fill"],
  spells: ["Spells", "stars"],
  monsters: ["Monsters", "bug-fill"],
  bosses: ["Bosses", "fire"],
  items: ["Items", "box-seam-fill"],
  places: ["Places", "map-fill"],
  people: ["People", "chat-dots-fill"],
  quests: ["Quests", "patch-exclamation-fill"],
};
/** Which section a page belongs to. */
const HOME_OF: Record<string, string> = { guide: "guides", class: "classes", spell: "spells", monster: "monsters", item: "items", place: "places", person: "people", quest: "quests" };
const TOPIC_NAMES: Record<string, string> = { monster: "Monster", item: "Item", spell: "Spell", class: "Class", place: "Place", person: "Person", quest: "Quest", guide: "Guide" };

/** The book is kept while you look at other pages, and read again when you come back to the wiki. */
export default function Wiki({ path }: { path: string[] }) {
  const { data, error } = useLoad(getWiki, []);
  const book = useMemo(() => data && bind(data), [data]);
  if (!book) return <Waiting error={error} hint="The whole game at once: this takes a moment." />;
  return (
    <Opened.Provider value={book}>
      <Pages path={path} />
    </Opened.Provider>
  );
}

function Pages({ path: [section = "", key = ""] }: { path: string[] }) {
  const book = useBook();
  const [text, setText] = useState("");
  const address = `${section}/${key}`;
  useEffect(() => setText(""), [address]);
  const found = useMemo(() => {
    const guides: Link[] = ARTICLES.map((it) => ({ topic: "guide", key: it.key, name: it.title, about: it.about }));
    return search([...guides, ...book.all], text);
  }, [book, text]);
  const [title, body] = text.trim() ? ["Search", <Found key="found" links={found} text={text} />] : show(book, section, key);
  const here = section === "monster" && book.monsters.get(key)?.is_boss ? "bosses" : (HOME_OF[section] ?? section);
  return (
    <Page title={title}>
      <div className="wiki-head">
        <ul className="nav nav-pills">
          {Object.entries(SECTIONS).map(([id, [name, icon]]) => (
            <li key={id} className="nav-item">
              <a className={`nav-link${here === id ? " active" : ""}`} href={`#/wiki${id && `/${id}`}`} aria-current={here === id ? "page" : undefined}>
                <Icon name={icon} /> {name}
              </a>
            </li>
          ))}
        </ul>
        <input className="form-control form-control-sm" type="search" aria-label="Search the wiki" placeholder="Search the wiki" value={text} onChange={(event) => setText(event.target.value)} />
      </div>
      <div className="wiki stack" key={text.trim() ? "search" : address}>
        {body}
      </div>
    </Page>
  );
}

function show(book: Book, section: string, key: string): [title: ReactNode, body: ReactNode] {
  switch (section) {
    case "":
      return ["Wiki of Aurellia", <Start key="start" />];
    case "guides":
      return ["Guides", <Guides key="guides" />];
    case "classes":
      return ["Classes", <Classes key="classes" />];
    case "spells":
      return ["Spells", <Spells key="spells" />];
    case "monsters":
      return ["Monsters", <Monsters key="monsters" bosses={false} />];
    case "bosses":
      return ["Bosses", <Monsters key="bosses" bosses />];
    case "items":
      return ["Items", <Items key={key} sort={SORTS.find((sort) => sort.toLowerCase() === key) ?? "Weapons"} />];
    case "places":
      return ["Places", <Places key="places" />];
    case "people":
      return ["People", <People key="people" />];
    case "quests":
      return ["Quests", <Quests key="quests" />];
  }
  const article = section === "guide" && ARTICLES.find((it) => it.key === key);
  if (article) return [article.title, <Card key={key}>{article.body(book)}</Card>];
  const [monster, item, spell, kind, place, person, quest] = [book.monsters, book.items, book.spells, book.classes, book.places, book.people, book.quests].map((map) => map.get(key));
  if (section === "monster" && monster) return [monster.name, <MonsterPage key={key} monster={monster as MonsterEntry} />];
  if (section === "item" && item) return [item.name, <ItemPage key={key} item={item as ItemEntry} />];
  if (section === "spell" && spell) return [spell.name, <SpellPage key={key} id={key} />];
  if (section === "class" && kind) return [kind.name, <ClassPage key={key} id={key} />];
  if (section === "place" && place) return [place.name, <PlacePage key={key} place={place as unknown as Place} />];
  if (section === "person" && person) return [person.name, <PersonPage key={key} id={key} />];
  if (section === "quest" && quest) return [quest.name, <QuestPage key={key} id={key} />];
  return ["Not in the wiki", <p key="none">There is no such page any more. Perhaps it was renamed or deleted in the studio.</p>];
}

// -------------------------------------------------------- start and search

const PLURAL: Record<string, (book: Book) => number> = {
  guides: () => ARTICLES.length,
  classes: (book) => book.classes.size,
  spells: (book) => book.spells.size,
  monsters: (book) => book.content.monsters.filter((it) => !it.is_boss).length,
  bosses: (book) => book.content.monsters.filter((it) => it.is_boss).length,
  items: (book) => book.items.size,
  places: (book) => book.places.size,
  people: (book) => book.people.size,
  quests: (book) => book.quests.size,
};

function Start() {
  const book = useBook();
  return (
    <>
      <p>Everything there is in Aurellia, straight from the content of the game: what the studio changes is here at once.</p>
      <div className="shelf">
        {Object.entries(PLURAL).map(([id, count]) => (
          <a key={id} href={`#/wiki/${id}`}>
            <Icon name={SECTIONS[id][1]} />
            <span>
              <strong>{SECTIONS[id][0]}</strong>
              <small>{number(count(book))}</small>
            </span>
          </a>
        ))}
      </div>
      <Guides />
    </>
  );
}

function Guides() {
  return [...new Set(ARTICLES.map(({ group }) => group))].map((group) => (
    <Card key={group} title={group}>
      <div className="shelf">
        {ARTICLES.filter((it) => it.group === group).map((it) => (
          <a key={it.key} href={`#/wiki/guide/${it.key}`}>
            <Icon name={it.icon} />
            <span>
              <strong>{it.title}</strong>
              <small>{it.about}</small>
            </span>
          </a>
        ))}
      </div>
    </Card>
  ));
}

function Picture({ link: { topic, key } }: { link: Link }) {
  const book = useBook();
  if (topic === "monster") return <Beast monster={key} zoom={0.6} />;
  if (topic === "item") return <ItemIcon sprite={book.items.get(key)!.sprite} />;
  if (topic === "spell") return <SpellIcon icon={book.spells.get(key)!.icon} />;
  const look = topic === "class" ? book.classes.get(key)?.look : topic === "person" ? book.people.get(key)?.look : null;
  if (look) return <LookView look={look} zoom={0.6} />;
  return <Icon name={topic === "guide" ? (ARTICLES.find((it) => it.key === key)?.icon ?? "book-fill") : SECTIONS[HOME_OF[topic]][1]} />;
}

function Found({ links, text }: { links: Link[]; text: string }) {
  if (!links.length) return <p>Nothing is called “{text.trim()}”.</p>;
  return (
    <div className="shelf">
      {links.map((link) => (
        <a key={`${link.topic} ${link.key}`} href={addressOf(link)}>
          <Picture link={link} />
          <span>
            <strong>{link.name}</strong>
            <small>
              {TOPIC_NAMES[link.topic]}
              {link.about && ` · ${link.about}`}
            </small>
          </span>
        </a>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- monsters

const ORDERS = { level: "Level", name: "Name", health: "Health", xp: "Experience" };

function Monsters({ bosses }: { bosses: boolean }) {
  const book = useBook();
  const [text, setText] = useState("");
  const [least, setLeast] = useState("");
  const [most, setMost] = useState("");
  const [order, setOrder] = useState<keyof typeof ORDERS>("level");
  const words = text.trim().toLowerCase();
  const rows = book.content.monsters
    .filter((it) => !!it.is_boss === bosses && it.level >= (Number(least) || 0) && it.level <= (Number(most) || Infinity))
    .filter((it) => !words || it.name.toLowerCase().includes(words) || book.homes.get(it.key)?.some(({ place }) => place.name.toLowerCase().includes(words)))
    .sort((a, b) => (order === "name" ? a.name.localeCompare(b.name) : order === "health" ? b.hp_max - a.hp_max : order === "xp" ? b.xp_reward - a.xp_reward : a.level - b.level));
  return (
    <>
      <div className="line filters">
        <input className="form-control form-control-sm" type="search" aria-label="Name or place" placeholder="Name or place" value={text} onChange={(event) => setText(event.target.value)} />
        <input className="form-control form-control-sm" type="number" min={1} aria-label="From level" placeholder="From level" value={least} onChange={(event) => setLeast(event.target.value)} />
        <input className="form-control form-control-sm" type="number" min={1} aria-label="To level" placeholder="To level" value={most} onChange={(event) => setMost(event.target.value)} />
        <select className="form-select form-select-sm" aria-label="Sorted by" value={order} onChange={(event) => setOrder(event.target.value as keyof typeof ORDERS)}>
          {Object.entries(ORDERS).map(([key, name]) => (
            <option key={key} value={key}>
              By {name.toLowerCase()}
            </option>
          ))}
        </select>
      </div>
      <Some of={rows} key={`${words} ${least} ${most} ${order}`}>
        {(some) => (
          <Card title={`${number(rows.length)} ${bosses ? "bosses" : "monsters"}`}>
            <Rows heads={["", "Name", "#Level", "#Health", "#Experience", "Where"]}>
              {some.map((it) => (
                <tr key={it.key}>
                  <td className="icon-cell">
                    <Beast monster={it.key} />
                  </td>
                  <td>
                    <Go to={book.link.monster(it.key)} />
                  </td>
                  <td className="number">{it.level}</td>
                  <td className="number">{number(it.hp_max)}</td>
                  <td className="number">{number(it.xp_reward)}</td>
                  <td className="wide">
                    <Where homes={book.homes.get(it.key)} seen={book.seen.get(it.key)} />
                  </td>
                </tr>
              ))}
            </Rows>
          </Card>
        )}
      </Some>
    </>
  );
}

function Where({ homes = [], seen = [] }: { homes?: Home[]; seen?: Seen[] }) {
  const book = useBook();
  if (homes.length) return <List links={homes.map(({ place }) => book.link.place(place.key))} />;
  const [first] = seen;
  if (!first) return <span className="text-body-secondary">Nowhere now</span>;
  return "raid" in first ? (
    <a href="#/wiki/guide/raids">Comes with {first.raid}</a>
  ) : (
    <>
      Called by <Go to={first.calledBy} />
    </>
  );
}

const SHAPES: Record<string, string> = { CIRCLE: "a circle on its target", NOVA: "a circle around itself", CONE: "a cone in front of it", LINE: "a line to its target", RING: "a ring around itself", CROSS: "a cross through itself", EACH: "a circle on everybody near" };

const titled = (key: string) => key[0].toUpperCase() + key.slice(1).replaceAll("_", " ");

function attack(it: MonsterEntry["abilities"][number]): string {
  const far = it.range_tiles ?? 1;
  switch (it.kind) {
    case "MELEE":
      return "Up close";
    case "RANGED":
      return `From up to ${far} tiles away`;
    case "HEAL":
      return "Heals itself or a friend";
    default:
      return `Marks ${SHAPES[it.shape ?? "CIRCLE"]}, ${it.radius ?? 0} ${it.radius === 1 ? "tile" : "tiles"} far, ${seconds(it.telegraph_ms ?? 0)} before it hits${it.linger_ms ? `. The ground burns on for ${seconds(it.linger_ms)}` : ""}`;
  }
}

function MonsterPage({ monster: it }: { monster: MonsterEntry }) {
  const book = useBook();
  const step = ladder(book.content.bestiary, it);
  const homes = book.homes.get(it.key) ?? [];
  const seen = book.seen.get(it.key) ?? [];
  const quests = book.wanted.get(it.key) ?? [];
  return (
    <>
      <Card title={it.is_boss ? "Boss" : "Monster"} icon={it.is_boss ? "fire" : "bug-fill"}>
        <div className="portrait">
          <Beast monster={it.key} zoom={2} />
          <dl className="facts">
            <Fact name="Level">{it.level}</Fact>
            <Fact name="Health">{number(it.hp_max)}</Fact>
            <Fact name="Experience">{number(it.xp_reward)}</Fact>
            {it.is_dummy && <Fact name="Training dummy">{it.is_exercise ? "Only for exercise weapons. It cannot be destroyed and never hits back" : "It cannot be destroyed, and hits back gently"}</Fact>}
            <Fact name="Armor">{number(it.armor ?? 0)}</Fact>
            <Fact name="Time for a step">{seconds(it.step_ms)}</Fact>
            <Fact name="Notices you from">{it.aggro_range ? `${it.aggro_range} tiles` : "It leaves you alone"}</Fact>
            {!!it.flee_hp_bp && (it.preferred_range ?? 1) > 1 && <Fact name="Runs away below">{it.flee_hp_bp / 100}% health</Fact>}
            {!!it.enrage_seconds && <Fact name="Loses patience after">{duration(it.enrage_seconds)}</Fact>}
            {step && <Fact name="Bestiary">{`${step.name}, ${step.kills.map(number).join(" / ")} kills`}</Fact>}
          </dl>
        </div>
        <dl className="facts">
          <Fact name="Damage it takes">
            <Resists resist={it.resist} />
          </Fact>
          <Fact name="Gold">
            {it.gold_max ? (
              <span className="things">
                {it.gold_min ? <Gold gold={it.gold_min} /> : "Up"} to <Gold gold={it.gold_max} />
              </span>
            ) : (
              "None"
            )}
          </Fact>
          {quests.length > 0 && (
            <Fact name="Wanted for">
              <List links={quests} />
            </Fact>
          )}
        </dl>
      </Card>
      <div className="columns wide">
        <Card title="Attacks" icon="crosshair">
          <Rows heads={["Name", "Kind", "#Power", "#Every"]}>
            {it.abilities.map((ability) => (
              <tr key={ability.key}>
                <td>
                  {titled(ability.key)} <Of element={ability.element} />
                  {!!ability.from_phase && <small className="d-block text-body-secondary">from phase {ability.from_phase + 1}</small>}
                </td>
                <td className="wide">{attack(ability)}</td>
                <td className="number">
                  {number(ability.power_min)}–{number(ability.power_max)}
                </td>
                <td className="number">{seconds(ability.cooldown_ms)}</td>
              </tr>
            ))}
          </Rows>
        </Card>
        <Card title="Where it is" icon="geo-alt-fill">
          {homes.length > 0 && (
            <Rows heads={["Place", "#How many", "#Back after"]}>
              {homes.map(({ place, amount, seconds: back }) => (
                <tr key={place.key}>
                  <td>
                    <Go to={book.link.place(place.key)} />
                  </td>
                  <td className="number">{amount}</td>
                  <td className="number">{duration(back)}</td>
                </tr>
              ))}
            </Rows>
          )}
          {seen.length > 0 && (
            <ul>
              {seen.map((it, i) => (
                <li key={i}>
                  <Where seen={[it]} />
                </li>
              ))}
            </ul>
          )}
          {!homes.length && !seen.length && <p>It does not appear anywhere by itself now.</p>}
        </Card>
      </div>
      {!!it.phases?.length && (
        <Card title="Phases" icon="bar-chart-steps">
          <Rows heads={["#Below", "#Damage", "#Speed", "It says", "Calls"]}>
            {it.phases.map((phase) => (
              <tr key={phase.below}>
                <td className="number">{phase.below}%</td>
                <td className="number">{phase.power}%</td>
                <td className="number">{phase.speed}%</td>
                <td className="wide say">{phase.say}</td>
                <td>
                  {phase.summon ? (
                    <>
                      {phase.amount} × <Go to={book.link.monster(phase.summon)} />
                      {phase.guard && <small className="d-block text-body-secondary">They protect it while they live</small>}
                    </>
                  ) : (
                    "–"
                  )}
                </td>
              </tr>
            ))}
          </Rows>
        </Card>
      )}
      <Card title="Loot" icon="box-seam-fill">
        {it.loot?.length ? (
          <>
            <Rows heads={["Item", "Kind", "#How many", "#Chance", "Only for"]}>
              {[...it.loot]
                .sort((a, b) => b.chance_ppm - a.chance_ppm)
                .map((row) => (
                  <tr key={row.item}>
                    <td>
                      <Thing item={row.item} />
                    </td>
                    <td>{book.items.has(row.item) && sortOf(book.items.get(row.item)!)}</td>
                    <td className="number">{range(row.quantity_min ?? 1, row.quantity_max ?? 1)}</td>
                    <td className="number">{chance(row.chance_ppm)}</td>
                    <td>{rankName(book, row.rank)}</td>
                  </tr>
                ))}
            </Rows>
            <p className="text-body-secondary">Before the loot rate of the server, luck, marks and the like.</p>
          </>
        ) : (
          <p>It leaves no items.</p>
        )}
      </Card>
    </>
  );
}

const range = (least: number, most: number) => (least === most ? number(least) : `${number(least)}–${number(most)}`);
const rankName = (book: Book, rank: number | undefined) => (rank ? `${book.content.raids.ranks[rank - 1]?.name ?? "a higher rank"} or better` : "");

// ------------------------------------------------------------------- items

function Items({ sort }: { sort: Sort }) {
  const book = useBook();
  const [text, setText] = useState("");
  const [kind, setKind] = useState("");
  const words = text.trim().toLowerCase();
  const wears = sort === "Weapons" || sort === "Armor" || sort === "Jewellery" || sort === "Ammunition";
  const rows = book.content.items
    .filter((it) => sortOf(it) === sort && (!words || it.name.toLowerCase().includes(words)) && (!kind || !it.vocations?.length || it.vocations.includes(kind)))
    .sort((a, b) => needsLevel(a) - needsLevel(b) || a.name.localeCompare(b.name));
  return (
    <>
      <ul className="nav nav-tabs">
        {SORTS.map((name) => (
          <li key={name} className="nav-item">
            <a className={`nav-link${name === sort ? " active" : ""}`} href={`#/wiki/items/${name.toLowerCase()}`}>
              {name}
            </a>
          </li>
        ))}
      </ul>
      <div className="line filters">
        <input className="form-control form-control-sm" type="search" aria-label="Name" placeholder="Name" value={text} onChange={(event) => setText(event.target.value)} />
        {wears && (
          <select className="form-select form-select-sm" aria-label="Who can use it" value={kind} onChange={(event) => setKind(event.target.value)}>
            <option value="">All classes</option>
            {book.content.classes
              .filter(({ tier }) => tier === 1)
              .map(({ key, name }) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
          </select>
        )}
      </div>
      <Card title={`${rows.length} ${sort.toLowerCase()}`}>
        <Rows heads={["Item", "#Level", "What it does", "Merchants pay", "Best source"]}>
          {rows.map((it) => (
            <tr key={it.key}>
              <td>
                <Thing item={it.key} />
              </td>
              <td className="number">{needsLevel(it)}</td>
              <td className="wide">{facts(it, book.className).filter((line) => !line.startsWith("Needs level")).join(" · ") || it.description}</td>
              <td>
                <Gold gold={it.value ?? 0} />
              </td>
              <td>
                <From source={book.sources.get(it.key)?.[0]} />
              </td>
            </tr>
          ))}
        </Rows>
      </Card>
    </>
  );
}

const HOWS: Record<Source["how"], string> = { monster: "Left by", shop: "Sold by", chest: "In a chest in", quest: "Reward for", vein: "Dug up in", recipe: "Made:", start: "Starting kit of a", store: "The store, for crowns" };

function From({ source }: { source: Source | undefined }) {
  if (!source) return <span className="text-body-secondary">Not to be had now</span>;
  return (
    <>
      {HOWS[source.how]} {source.link && <Go to={source.link} />}
      {source.chance !== undefined && <span className="text-body-secondary"> {chance(source.chance)}</span>}
    </>
  );
}

function ItemPage({ item }: { item: ItemEntry }) {
  const book = useBook();
  const sources = book.sources.get(item.key) ?? [];
  const uses = book.uses.get(item.key) ?? [];
  const { forge } = book.content;
  const better = [
    !!item.tier_class && `Tier ${Math.min(forge.most[item.tier_class - 1] ?? 0, forge.tiers.length)} at most`, !!item.most_plus && `can be refined to +${item.most_plus}`, !!item.sockets && `${item.sockets} ${item.sockets === 1 ? "socket" : "sockets"} for gems`,
    !!item.enchant_slots && `${item.enchant_slots} ${item.enchant_slots === 1 ? "enchantment" : "enchantments"}`, !!item.most_stage && `evolves ${item.most_stage === 1 ? "once" : `${item.most_stage} times`}`,
  ].filter(Boolean); // prettier-ignore
  return (
    <>
      <Card title={sortOf(item)} icon="box-seam-fill">
        <div className="portrait">
          <ItemIcon sprite={item.sprite} zoom={2} />
          <ul className="mb-0">
            {facts(item, book.className).map((line) => (
              <li key={line}>{line}</li>
            ))}
            {better.length > 0 && <li>{better.join(", ")}</li>}
            {(item.max_stack ?? 1) > 1 && <li>Up to {number(item.max_stack!)} in a stack</li>}
          </ul>
        </div>
        {item.description && <p className="say">{item.description}</p>}
        <dl className="facts">
          <Fact name="Merchants pay">
            <Gold gold={item.value ?? 0} />
          </Fact>
          <Fact name="Key, for staff">
            <code>{item.key}</code>
          </Fact>
        </dl>
      </Card>
      <div className="columns wide">
        <Card title="Where it comes from" icon="signpost-split-fill">
          {sources.length ? (
            <Some of={sources}>
              {(some) => (
                <Rows heads={["From", "#How many", "#Chance", "Price"]}>
                  {some.map((source, i) => (
                    <tr key={i}>
                      <td className="wide">
                        {HOWS[source.how]} {source.link && <Go to={source.link} />}
                        {(source.link?.topic === "monster" || source.link?.topic === "person") && <small className="text-body-secondary"> {source.link.about}</small>}
                        {source.rank ? <small className="d-block text-body-secondary">{rankName(book, source.rank)}</small> : null}
                      </td>
                      <td className="number">{range(source.least, source.most)}</td>
                      <td className="number">{source.chance === undefined ? "" : chance(source.chance)}</td>
                      <td>{source.price === undefined ? "" : source.how === "store" ? `${source.price} crowns` : <Gold gold={source.price} />}</td>
                    </tr>
                  ))}
                </Rows>
              )}
            </Some>
          ) : (
            <p>Nothing leaves it or sells it now.</p>
          )}
        </Card>
        <Card title="What it is good for" icon="tools">
          {uses.length ? (
            <Rows heads={["Use", "#How many"]}>
              {uses.map((use, i) => (
                <tr key={i}>
                  <td className="wide">
                    {use.text} {use.link && <Go to={use.link} />}
                  </td>
                  <td className="number">{number(use.amount)}</td>
                </tr>
              ))}
            </Rows>
          ) : (
            <p>{item.kind === "GOODS" ? "Only for selling." : "To wear or to use."}</p>
          )}
        </Card>
      </div>
    </>
  );
}

// ------------------------------------------------------- classes and spells

const TARGETS: Record<string, string> = { SINGLE: "One target", SPOT: "Around a tile you choose", AROUND: "All around you", CONE: "In front of you", SELF: "Yourself", FRIEND: "You or a friend" };
const EFFECTS: Record<string, string> = { DAMAGE: "Damage", HEAL: "Healing", HASTE: "Speed", MANA: "Mana", RAISE: "Wakes corpses", BURST: "Blows up a corpse" };

function Spells() {
  const book = useBook();
  const [kind, setKind] = useState("");
  const rows = book.content.spells.filter((it) => !kind || it.vocations.some((key) => family(book, kind).includes(key))).sort((a, b) => a.level_required - b.level_required);
  return (
    <>
      <div className="line filters">
        <select className="form-select form-select-sm" aria-label="Class" value={kind} onChange={(event) => setKind(event.target.value)}>
          <option value="">All classes</option>
          {book.content.classes
            .filter(({ tier }) => tier === 1)
            .map(({ key, name }) => (
              <option key={key} value={key}>
                {name} and its promotions
              </option>
            ))}
        </select>
      </div>
      <Card title={`${rows.length} spells`} tools={<a href="#/wiki/guide/wheel">Ultimate spells of the wheel</a>}>
        <SpellRows keys={rows.map(({ key }) => key)} classes />
      </Card>
    </>
  );
}

const SpellIcon = ({ icon }: { icon: number }) => <span className="spell-icon" style={{ backgroundPositionX: -32 * icon }} aria-hidden />;

function SpellRows({ keys, classes = false }: { keys: string[]; classes?: boolean }) {
  const book = useBook();
  return (
    <Rows heads={["", "Spell", "Words", "#Level", "#Mana", "#Wait", "What it does", ...(classes ? ["For"] : [])]}>
      {keys.map((key) => {
        const it = book.spells.get(key)!;
        return (
          <tr key={key}>
            <td className="icon-cell">
              <SpellIcon icon={it.icon} />
            </td>
            <td>
              <Go to={book.link.spell(key)} />
            </td>
            <td>
              <code>{it.words}</code>
            </td>
            <td className="number">{it.level_required}</td>
            <td className="number">{it.mana_cost}</td>
            <td className="number">{seconds(it.cooldown_ms)}</td>
            <td className="wide">{it.description}</td>
            {classes && (
              <td className="wide">
                <List links={it.vocations.map(book.link.class)} />
              </td>
            )}
          </tr>
        );
      })}
    </Rows>
  );
}

function SpellPage({ id }: { id: string }) {
  const book = useBook();
  const it = book.spells.get(id)!;
  return (
    <Card title="Spell" icon="stars">
      <p>
        <SpellIcon icon={it.icon} /> {it.description}
      </p>
      <dl className="facts">
        <Fact name="Words">
          <code>{it.words}</code>
        </Fact>
        <Fact name="From level">{it.level_required}</Fact>
        <Fact name="Mana">{it.mana_cost}</Fact>
        <Fact name="Wait">{seconds(it.cooldown_ms)}</Fact>
        <Fact name="Effect">{EFFECTS[it.effect] ?? capital(it.effect)}</Fact>
        <Fact name="Target">{TARGETS[it.target] ?? capital(it.target)}</Fact>
        {!!it.range_tiles && <Fact name="Reach">{it.range_tiles} {it.range_tiles === 1 ? "tile" : "tiles"}</Fact>}
        {!!it.size && <Fact name="Size">{it.size} {it.size === 1 ? "tile" : "tiles"}</Fact>}
        {!!it.duration_ms && <Fact name="Lasts">{seconds(it.duration_ms)}</Fact>}
        {(it.effect === "DAMAGE" || it.effect === "BURST") && (
          <Fact name="Element">
            <Of element={it.element} />
          </Fact>
        )}
        {["DAMAGE", "HEAL", "RAISE", "BURST"].includes(it.effect) && <Fact name="Strength">{it.scaling === "WEAPON" ? `${it.power}× a hit of your weapon` : `${it.power}, grows with level, magic and intelligence`}</Fact>}
        <Fact name="Comes with">
          <List links={it.vocations.map(book.link.class)} />
        </Fact>
      </dl>
    </Card>
  );
}

/** A class with all that it can be promoted to. */
function family(book: Book, key: string): string[] {
  const line = [key];
  for (const known of line) for (const it of book.content.classes) if (it.promotes_from === known) line.push(it.key);
  return line;
}

function Classes() {
  const book = useBook();
  return book.content.classes
    .filter(({ tier }) => tier === 1)
    .map((first) => (
      <Card key={first.key} title={first.name} icon="person-badge-fill">
        <p>{first.description}</p>
        <div className="shelf">
          {family(book, first.key).map((key) => {
            const it = book.classes.get(key)!;
            return (
              <a key={key} href={addressOf(book.link.class(key))}>
                <LookView look={it.look} zoom={0.75} />
                <span>
                  <strong>{it.name}</strong>
                  <small>{it.tier === 1 ? "Where it begins" : `Promotion at level ${it.required_level}`}</small>
                </span>
              </a>
            );
          })}
        </div>
      </Card>
    ));
}

function ClassPage({ id }: { id: string }) {
  const book = useBook();
  const it = book.classes.get(id)!;
  const line = [id];
  for (let from = it.promotes_from; from; from = book.classes.get(from)?.promotes_from) line.unshift(from);
  const next = book.content.classes.filter((other) => other.promotes_from === id);
  const spells = book.content.spells.filter((spell) => spell.vocations.some((key) => line.includes(key))).sort((a, b) => a.level_required - b.level_required);
  const slices = book.content.wheel.classes[line[0]] ?? [];
  return (
    <>
      <Card title={`Class, tier ${it.tier}`} icon="person-badge-fill">
        <div className="portrait">
          <LookView look={it.look} zoom={2} />
          <dl className="facts">
            <Fact name="Health for each level">{it.hp_per_level}</Fact>
            <Fact name="Mana for each level">{it.mp_per_level}</Fact>
            <Fact name="Health in 10 s">{it.hp_regen_per_10s}</Fact>
            <Fact name="Mana in 10 s">{it.mp_regen_per_10s}</Fact>
            <Fact name="Lost by dying">{it.death_loss_bp / 100}% of a level's experience</Fact>
            {it.promotes_from && (
              <Fact name="Promoted from">
                <Go to={book.link.class(it.promotes_from)} />
              </Fact>
            )}
            {next.length > 0 && (
              <Fact name="Can become">
                <List links={next.map(({ key }) => book.link.class(key))} />
              </Fact>
            )}
          </dl>
        </div>
        <p>{it.description}</p>
        {it.promotes_from && (
          <p>
            Master Orin promotes you from level {it.required_level}, for <Gold gold={it.promotion_gold ?? 0} />
            {it.promotion_quest && (
              <>
                {" "}
                and after the quest <Go to={book.link.quest(it.promotion_quest)} />
              </>
            )}
            .
          </p>
        )}
      </Card>
      <div className="columns">
        <Card title="Practice" icon="activity">
          <p>How much practice each step of a skill takes. Less is faster.</p>
          <dl className="facts">
            {Object.entries(it.skill_factors).map(([skill, factor]) => (
              <Fact key={skill} name={SKILL_NAMES[skill] ?? capital(skill)}>
                {factor}
              </Fact>
            ))}
          </dl>
        </Card>
        {it.base_attributes && (
          <Card title="Attributes at the start" icon="clipboard-data-fill">
            <dl className="facts">
              {Object.entries(it.base_attributes).map(([key, value]) => (
                <Fact key={key} name={capital(key)}>
                  {value}
                </Fact>
              ))}
            </dl>
          </Card>
        )}
        {!!it.scaling && Object.keys(it.scaling).length > 0 && (
          <Card title="Attributes count more" icon="clipboard-data-fill">
            <dl className="facts">
              {Object.entries(it.scaling).map(([key, value]) => (
                <Fact key={key} name={capital(key)}>
                  {value}%
                </Fact>
              ))}
            </dl>
          </Card>
        )}
        {it.starting_items && (
          <Card title="Begins with" icon="bag-fill">
            <Things goods={it.starting_items} />
          </Card>
        )}
      </div>
      <Card title="Spells" icon="stars">
        <SpellRows keys={spells.map(({ key }) => key)} />
      </Card>
      {slices.length > 0 && (
        <Card title="Ultimate spells" icon="bullseye" tools={<a href="#/wiki/guide/wheel">Wheel of destiny</a>}>
          <Rows heads={["Side of the wheel", "Spell", "What it does"]}>
            {slices.map(({ attribute, spell }) => (
              <tr key={attribute}>
                <td>{capital(attribute)}</td>
                <td>{spell.name}</td>
                <td className="wide">{spell.description}</td>
              </tr>
            ))}
          </Rows>
        </Card>
      )}
    </>
  );
}

// -------------------------------------------------------- places and people

const KINDS: Record<Place["kind"], string> = { OVERWORLD: "Out in the open", CAVE: "Cave", DUNGEON: "Dungeon" };
const lowest = (book: Book, place: Place) => Math.min(...place.spawns.map((spawn) => book.monsters.get(spawn.monster)?.level ?? Infinity));

function Places() {
  const book = useBook();
  const rows = [...book.content.maps].sort((a, b) => lowest(book, a) - lowest(book, b));
  return (
    <Card title={`${rows.length} places`}>
      <Rows heads={["Place", "Kind", "What lives there", "Bosses", "People"]}>
        {rows.map((place) => (
          <tr key={place.key}>
            <td>
              <Go to={book.link.place(place.key)} />
            </td>
            <td>{KINDS[place.kind]}</td>
            <td>{book.levels(place.key)}</td>
            <td className="wide">
              <List links={[...new Set(place.spawns.map(({ monster }) => monster))].filter((key) => book.monsters.get(key)?.is_boss).map(book.link.monster)} />
            </td>
            <td className="wide">
              <List links={place.npcs.map(({ key }) => book.link.person(key))} />
            </td>
          </tr>
        ))}
      </Rows>
    </Card>
  );
}

function Needs({ level, item, quest, consumes }: { level?: number; item?: string; quest?: string; consumes?: boolean }) {
  const book = useBook();
  return (
    <span className="things">
      {(level ?? 1) > 1 && <span>Level {level}</span>}
      {item && (
        <span>
          <Thing item={item} />
          {consumes && " (used up)"}
        </span>
      )}
      {quest && (
        <span>
          The quest <Go to={book.link.quest(quest)} />
        </span>
      )}
      {(level ?? 1) <= 1 && !item && !quest && <span className="text-body-secondary">Nothing</span>}
    </span>
  );
}

function PlacePage({ place }: { place: Place }) {
  const book = useBook();
  const lives = [...new Set(place.spawns.map(({ monster }) => monster))].map((key) => book.monsters.get(key)!).filter(Boolean).sort((a, b) => a.level - b.level); // prettier-ignore
  const ways = [...new Map(place.links.map((way) => [`${way.to_map} ${way.level} ${way.item} ${way.quest}`, way])).values()];
  const entrances = (book.entrances.get(place.key) ?? []).filter(({ from }) => from !== place);
  const tide = book.content.tides.find(({ low, high }) => low === place.key || high === place.key);
  return (
    <>
      <Card title={KINDS[place.kind]} icon="map-fill">
        <dl className="facts">
          <Fact name="What lives there">{book.levels(place.key)}</Fact>
          {place.towns.length > 0 && <Fact name="Town">{place.towns.map(({ name }) => name).join(", ")}</Fact>}
          {place.dungeon && (
            <>
              <Fact name="From level">{place.dungeon.level}</Fact>
              <Fact name="Players">{place.dungeon.max_players} at most, with a copy of their own</Fact>
              <Fact name="Time">{place.dungeon.minutes} min</Fact>
              <Fact name="Again after">{duration(place.dungeon.lockout_minutes * 60)}</Fact>
            </>
          )}
          {tide && (
            <Fact name="Tide">
              <a href="#/wiki/guide/tide">
                {tide.low === place.key ? "Low water" : "High water"}, turns every {duration(tide.seconds)}
              </a>
            </Fact>
          )}
          <Fact name="Reached from">
            {entrances.length ? <List links={[...new Set(entrances.map(({ from }) => from.key))].map(book.link.place)} /> : tide ? "With the tide" : place.key === book.content.endurance.map ? <a href="#/wiki/guide/endurance">Endurance</a> : "–"}
          </Fact>
        </dl>
        <PlaceMap place={place} />
      </Card>
      {lives.length > 0 && (
        <Card title="Who lives there" icon="bug-fill">
          <Rows heads={["", "Name", "#Level", "#Health", "#Experience", "#How many", "#Back after"]}>
            {lives.map((it) => {
              const home = book.homes.get(it.key)!.find((home) => home.place.key === place.key)!;
              return (
                <tr key={it.key}>
                  <td className="icon-cell">
                    <Beast monster={it.key} />
                  </td>
                  <td>
                    <Go to={book.link.monster(it.key)} />
                    {it.is_boss && <span className="badge text-bg-danger">boss</span>}
                  </td>
                  <td className="number">{it.level}</td>
                  <td className="number">{number(it.hp_max)}</td>
                  <td className="number">{number(it.xp_reward)}</td>
                  <td className="number">{home.amount}</td>
                  <td className="number">{duration(home.seconds)}</td>
                </tr>
              );
            })}
          </Rows>
        </Card>
      )}
      <div className="columns wide">
        {place.npcs.length > 0 && (
          <Card title="People" icon="chat-dots-fill">
            <div className="shelf">
              {place.npcs.map((npc) => (
                <a key={npc.key} href={addressOf(book.link.person(npc.key))}>
                  <LookView look={npc.look} zoom={0.6} />
                  <span>
                    <strong>{npc.name}</strong>
                    <small>{jobs(npc).join(", ")}</small>
                  </span>
                </a>
              ))}
            </div>
          </Card>
        )}
        {ways.length > 0 && (
          <Card title="Ways out" icon="signpost-split-fill">
            <Rows heads={["To", "By", "Needs"]}>
              {ways.map((way) => (
                <tr key={`${way.x} ${way.y}`}>
                  <td>
                    <Go to={book.link.place(way.to_map)} />
                  </td>
                  <td>{capital(way.kind)}</td>
                  <td className="wide">
                    <Needs {...way} />
                  </td>
                </tr>
              ))}
            </Rows>
          </Card>
        )}
        {place.chests.length > 0 && (
          <Card title="Chests" icon="box2-fill">
            <Rows heads={["At", "Holds", "Needs", "Again after"]}>
              {place.chests.map((chest) => (
                <tr key={chest.key}>
                  <td>
                    {chest.x}, {chest.y}
                  </td>
                  <td className="wide">
                    <span className="things">
                      {!!chest.gold && <Gold gold={chest.gold} />}
                      {!!chest.items?.length && <Things goods={chest.items} />}
                    </span>
                  </td>
                  <td>
                    <Needs level={chest.level} quest={chest.quest} />
                  </td>
                  <td>{chest.hours ? `${chest.hours} h` : "Only once"}</td>
                </tr>
              ))}
            </Rows>
          </Card>
        )}
        {!!place.veins?.length && (
          <Card title="Ore" icon="gem">
            <Rows heads={["What", "At", "#How many", "#From level", "#Back after"]}>
              {place.veins.map((vein) => (
                <tr key={`${vein.x} ${vein.y}`}>
                  <td>
                    <Thing item={vein.item} />
                  </td>
                  <td>
                    {vein.x}, {vein.y}
                  </td>
                  <td className="number">{range(vein.least ?? 1, vein.most ?? 1)}</td>
                  <td className="number">{vein.level ?? 1}</td>
                  <td className="number">{vein.minutes ?? 0} min</td>
                </tr>
              ))}
            </Rows>
          </Card>
        )}
      </div>
    </>
  );
}

function jobs(npc: Place["npcs"][number]): string[] {
  const found = [npc.sells.length > 0 && "Merchant", npc.buys && !npc.sells.length && "Buys things", npc.bank && "Bank", npc.smith && "Smith", npc.enchanter && "Enchanter", npc.trainer && "Promotions"].filter(Boolean) as string[];
  return found.length ? found : ["Has something to say"];
}

function People() {
  const book = useBook();
  return (
    <div className="shelf">
      {[...book.people.values()].map((npc) => (
        <a key={npc.key} href={addressOf(book.link.person(npc.key))}>
          <LookView look={npc.look} zoom={0.75} />
          <span>
            <strong>{npc.name}</strong>
            <small>
              {jobs(npc).join(", ")} · {npc.place.name}
            </small>
          </span>
        </a>
      ))}
    </div>
  );
}

type Topics = Place["npcs"][number]["topics"];
function Talk({ topics }: { topics: Topics }) {
  return (
    <ul>
      {topics?.map((topic) => (
        <li key={topic.ask}>
          <strong>{topic.ask}</strong>
          <br />
          <span className="say">{topic.say}</span>
          {!!topic.topics?.length && <Talk topics={topic.topics} />}
        </li>
      ))}
    </ul>
  );
}

function PersonPage({ id }: { id: string }) {
  const book = useBook();
  const npc = book.people.get(id)!;
  const quests = book.content.quests.filter((it) => it.giver === id || it.receiver === id);
  return (
    <>
      <Card title={jobs(npc).join(", ")} icon="chat-dots-fill">
        <div className="portrait">
          <LookView look={npc.look} zoom={2} />
          <dl className="facts">
            <Fact name="Where">
              <Go to={book.link.place(npc.place.key)} /> {npc.x}, {npc.y}
            </Fact>
            <Fact name="Buys things">{npc.buys ? "Yes" : "No"}</Fact>
            {quests.length > 0 && (
              <Fact name="Quests">
                <List links={quests.map(({ key }) => book.link.quest(key))} />
              </Fact>
            )}
          </dl>
        </div>
        <p className="say">{npc.greeting}</p>
      </Card>
      <div className="columns wide">
        {npc.sells.length > 0 && (
          <Card title="Sells" icon="shop">
            <Rows heads={["Item", "#Level", "Price"]}>
              {npc.sells.map(({ item, price }) => (
                <tr key={item}>
                  <td>
                    <Thing item={item} />
                  </td>
                  <td className="number">{needsLevel(book.items.get(item) ?? ({} as ItemEntry))}</td>
                  <td>
                    <Gold gold={price} />
                  </td>
                </tr>
              ))}
            </Rows>
          </Card>
        )}
        {!!npc.topics?.length && (
          <Card title="What you can ask" icon="chat-quote-fill">
            <Talk topics={npc.topics} />
          </Card>
        )}
      </div>
    </>
  );
}

// ------------------------------------------------------------------ quests

const REPEATS: Record<string, string> = { NEVER: "Once", DAILY: "Every day", WEEKLY: "Every week", ALWAYS: "As often as you like" };

function Quests() {
  const book = useBook();
  const rows = [...book.content.quests].sort((a, b) => (a.level ?? 1) - (b.level ?? 1));
  return (
    <Card title={`${rows.length} quests`} tools={<a href="#/wiki/guide/ordeals">The great quests</a>}>
      <Rows heads={["Quest", "#From level", "From", "How often", "#Experience", "Gold"]}>
        {rows.map((it) => (
          <tr key={it.key}>
            <td>
              <Go to={book.link.quest(it.key)} />
            </td>
            <td className="number">{it.level ?? 1}</td>
            <td>
              <Go to={book.link.person(it.giver)} />
            </td>
            <td>{REPEATS[it.repeat ?? "NEVER"]}</td>
            <td className="number">{number(it.xp ?? 0)}</td>
            <td>
              <Gold gold={it.gold ?? 0} />
            </td>
          </tr>
        ))}
      </Rows>
    </Card>
  );
}

function QuestPage({ id }: { id: string }) {
  const book = useBook();
  const it = book.quests.get(id)!;
  const next = book.content.quests.filter(({ requires }) => requires === id);
  return (
    <Card title="Quest" icon="patch-exclamation-fill">
      <dl className="facts">
        <Fact name="From level">{it.level ?? 1}</Fact>
        <Fact name="Given by">
          <Go to={book.link.person(it.giver)} />
        </Fact>
        {it.receiver && it.receiver !== it.giver && (
          <Fact name="Reward from">
            <Go to={book.link.person(it.receiver)} />
          </Fact>
        )}
        <Fact name="How often">{REPEATS[it.repeat ?? "NEVER"]}</Fact>
        {it.requires && (
          <Fact name="First do">
            <Go to={book.link.quest(it.requires)} />
          </Fact>
        )}
        {next.length > 0 && (
          <Fact name="Leads to">
            <List links={next.map(({ key }) => book.link.quest(key))} />
          </Fact>
        )}
      </dl>
      <p className="say">{it.offer}</p>
      <h3>What to do</h3>
      <ol>
        {it.stages.map((stage, i) => (
          <li key={i}>
            {stage.journal}
            <ul>
              {stage.objectives.map((goal, j) => (
                <li key={j}>
                  {goal.kind === "KILL" && (
                    <>
                      Kill {goal.amount ?? 1} × <Go to={book.link.monster(goal.target!)} />
                    </>
                  )}
                  {goal.kind === "DELIVER" && (
                    <>
                      Bring <Thing item={goal.target!} amount={goal.amount} /> to <Go to={book.link.person(goal.npc!)} />
                    </>
                  )}
                  {goal.kind === "TALK" && (
                    <>
                      Talk to <Go to={book.link.person(goal.npc!)} />
                    </>
                  )}
                  {goal.kind === "EXPLORE" && <Explore zone={goal.target!} />}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      <h3>Reward</h3>
      <div className="things">
        {!!it.xp && <span>{number(it.xp)} experience</span>}
        {!!it.gold && <Gold gold={it.gold} />}
        {!!it.items?.length && <Things goods={it.items} />}
      </div>
      <p className="say">{it.done}</p>
    </Card>
  );
}

function Explore({ zone }: { zone: string }) {
  const book = useBook();
  const place = book.content.maps.find(({ zones }) => zones.some(({ key }) => key === zone));
  const spot = place?.zones.find(({ key }) => key === zone);
  return place && spot ? (
    <>
      Go to {spot.x1}–{spot.x2}, {spot.y1}–{spot.y2} in <Go to={book.link.place(place.key)} />
    </>
  ) : (
    <>Go to {zone}</>
  );
}
