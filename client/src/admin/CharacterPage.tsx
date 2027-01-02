import { type FormEvent, useEffect, useState } from "react";
import { getWorkshop, type ItemKind, listItems, type Workshop } from "../net/api";
import { capital, ItemIcon } from "../ui/items";
import { enchantEffect, mostTiers, RARITIES, STAGES, STRENGTHS, titled, WEARABLE } from "../ui/tiers";
import { actOn, type CharacterDetail, editCharacter, getCharacter, getStatus, type Live, type OwnedItem } from "./api";
import { DayBars } from "./DayBars";
import { Ask, Card, Page, Problem, useLoad, useStaff, Waiting } from "./parts";
import { dayName, number, PLACES, QUEST_STATES, when } from "./words";

const LOGS = { items: "Items", gold: "Gold", chat: "Chat", staff: "Staff" };

export function CharacterPage({ id }: { id: number }) {
  const { may } = useStaff();
  const { data, error, reload } = useLoad(() => getCharacter(id), [id]);
  if (!data) return <Waiting error={error} />;
  return (
    <Page
      title={
        <>
          {data.name}
          {data.online && <span className="badge text-bg-success">online</span>}
          {data.deleted && <span className="badge text-bg-secondary">deleted</span>}
        </>
      }
      tools={
        <>
          <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
            Refresh
          </button>
          {!data.deleted && <Actions character={data} onDone={reload} />}
        </>
      }
    >
      <Problem text={error} />
      <Card title="Character" icon="person-vcard">
        <dl className="facts">
          <div>
            <dt>Account</dt>
            <dd>
              <a href={`#/account/${data.account}`}>{data.username}</a>
            </dd>
          </div>
          <div>
            <dt>Position</dt>
            <dd>
              {data.map} {data.x}, {data.y}
            </dd>
          </div>
          <div>
            <dt>Crowns</dt>
            <dd>{number(data.crowns)}, for the whole account</dd>
          </div>
          <div>
            <dt>VIP</dt>
            <dd>
              Level {data.vip}, {number(data.vip_points)} points, for the whole account
            </dd>
          </div>
          <div>
            <dt>Achievements</dt>
            <dd>
              {data.achievements.character}, and {data.achievements.account} of the account
            </dd>
          </div>
          <div>
            <dt>Created</dt>
            <dd>{when(data.created_at)}</dd>
          </div>
          <div>
            <dt>Last seen</dt>
            <dd>{data.online ? "now" : when(data.last_seen_at)}</dd>
          </div>
          {may("logs.view") && (
            <div>
              <dt>Logs</dt>
              <dd>
                {Object.entries(LOGS).map(([kind, name], i) => (
                  <span key={kind}>
                    {i > 0 && " · "}
                    <a href={`#/logs/${kind}?character=${id}`}>{name}</a>
                  </span>
                ))}
                {" · "}
                <a href={`#/market?character=${id}`}>Market</a>
                {" · "}
                <a href={`#/victories?character=${id}`}>Boss fights</a>
              </dd>
            </div>
          )}
        </dl>
      </Card>
      <Values key={JSON.stringify([data.level, data.ascension, data.points, data.class, data.gold, data.bank, data.attributes, data.skills])} character={data} onDone={reload} />
      <Days days={data.days} />
      <DeathCard deaths={data.deaths} />
      <KillCard kills={data.kills} />
      <Items character={data} onDone={reload} />
      <Pets character={data} />
      {data.passives.learned > 0 && (
        <Card title="Passive tree" icon="diagram-3-fill">
          <p>
            {data.passives.learned} learned{data.passives.notable.length > 0 && `, with ${data.passives.notable.join(", ")}`}.
            {data.passives.gems.length > 0 && ` ${data.passives.gems.length} gems in it.`}
          </p>
        </Card>
      )}
      <Quests character={data} />
    </Page>
  );
}

function Actions({ character, onDone }: { character: CharacterDetail; onDone: () => void }) {
  const { may } = useStaff();
  const { id, name } = character;
  return (
    <>
      {may("items.test") && <Give character={character} onDone={onDone} />}
      {may("crowns.edit") && (
        <Ask
          label="Crowns"
          title={`Give or take crowns: ${name}`}
          confirm="Change"
          onDone={onDone}
          onSend={(form, reason) => actOn(id, "crowns", { amount: Number(form.get("amount")), reason })}
        >
          <label>
            How many to add. Below zero takes them away
            <input className="form-control form-control-sm" name="amount" type="number" required min={-1e6} max={1e6} />
          </label>
          <p className="text-body-secondary">They have {number(character.crowns)}. Crowns belong to the account and pay for things in the store.</p>
        </Ask>
      )}
      {may("crowns.edit") && (
        <Ask
          label="VIP"
          title={`Give or take VIP points: ${name}`}
          confirm="Change"
          onDone={onDone}
          onSend={(form, reason) => actOn(id, "vip", { amount: Number(form.get("amount")), reason })}
        >
          <label>
            How many points to add. Below zero takes them away
            <input className="form-control form-control-sm" name="amount" type="number" required min={-1e6} max={1e6} />
          </label>
          <p className="text-body-secondary">
            The account is VIP {character.vip} with {number(character.vip_points)} points. The wiki says how many each level takes.
          </p>
        </Ask>
      )}
      {may("players.move") && <Move character={character} onDone={onDone} />}
      {may("players.edit") && (
        <Ask label="Rename" title={`Rename ${name}`} onDone={onDone} onSend={(form, reason) => actOn(id, "rename", { name: String(form.get("name")).trim(), reason })}>
          <label>
            New name
            <input className="form-control form-control-sm" name="name" required minLength={3} maxLength={20} defaultValue={name} autoComplete="off" />
          </label>
          {character.online && <p className="text-body-secondary">They have to join again afterwards.</p>}
        </Ask>
      )}
      {character.online && may("players.punish") && (
        <Ask label="Kick" className="btn-outline-danger" title={`Kick ${name}`} onDone={onDone} onSend={(_, reason) => actOn(id, "kick", { reason })}>
          <p className="text-body-secondary">They can come back at once. They will read the reason.</p>
        </Ask>
      )}
    </>
  );
}

function KillCard({ kills }: { kills: CharacterDetail["kills"] }) {
  return (
    <Card title={`Players killed: ${number(kills.count)}`} icon="crosshair">
      {kills.count ? (
        <div className="table-responsive">
          <table className="table table-hover">
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>Where</th>
                <th className="number">At level</th>
                <th className="number">Experience gained</th>
                <th>Justified</th>
              </tr>
            </thead>
            <tbody>
              {kills.latest.map((it) => (
                <tr key={it.killed_at}>
                  <td>{when(it.killed_at)}</td>
                  <td>{it.victim}</td>
                  <td>{it.map}</td>
                  <td className="number">{number(it.level)}</td>
                  <td className="number">{number(it.xp)}</td>
                  <td>{it.unjust ? "No" : "Yes"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>None.</p>
      )}
    </Card>
  );
}

function DeathCard({ deaths }: { deaths: CharacterDetail["deaths"] }) {
  return (
    <Card title={`Deaths: ${number(deaths.count)}`} icon="heartbreak-fill">
      {deaths.count ? (
        <div className="table-responsive">
          <table className="table table-hover">
            <thead>
              <tr>
                <th>When</th>
                <th>Killed by</th>
                <th>Where</th>
                <th className="number">At level</th>
                <th className="number">Levels lost</th>
                <th className="number">Experience lost</th>
              </tr>
            </thead>
            <tbody>
              {deaths.latest.map((it) => (
                <tr key={it.died_at}>
                  <td>{when(it.died_at)}</td>
                  <td>{it.killer}</td>
                  <td>{it.map}</td>
                  <td className="number">{number(it.level)}</td>
                  <td className="number">{number(it.levels_lost)}</td>
                  <td className="number">{number(it.xp_lost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>None since deaths are being written down. Those of computer players are not kept.</p>
      )}
      {deaths.count > deaths.latest.length && <p className="text-body-secondary">The latest {deaths.latest.length}.</p>}
    </Card>
  );
}

function Days({ days }: { days: CharacterDetail["days"] }) {
  const oldestFirst = [...days].reverse();
  return (
    <Card title="Progress per day" icon="bar-chart-fill">
      <div className="charts">
        <DayBars title="Experience earned" days={oldestFirst.map(([day, xp]) => [day, xp])} />
        <DayBars title="Level-ups" days={oldestFirst.map(([day, , levels]) => [day, levels])} />
      </div>
      <details>
        <summary>As a table</summary>
        <table className="table table-hover">
          <thead>
            <tr>
              <th>Day</th>
              <th className="number">Experience earned</th>
              <th className="number">Level-ups</th>
            </tr>
          </thead>
          <tbody>
            {days.map(([day, xp, levels]) => (
              <tr key={day}>
                <td>{dayName(day)}</td>
                <td className="number">{number(xp)}</td>
                <td className="number">{number(levels)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </Card>
  );
}

function Move({ character, onDone }: { character: CharacterDetail; onDone: () => void }) {
  const [maps, setMaps] = useState<Live["maps"]>([]);
  const [map, setMap] = useState("");
  useEffect(
    () =>
      void getStatus().then(
        (status) => status.running && setMaps(status.maps),
        () => undefined,
      ),
    [],
  );
  return (
    <Ask
      label="Move"
      title={`Move ${character.name}`}
      onDone={onDone}
      reason={false}
      onSend={(form) => {
        const [x, y] = [String(form.get("x")), String(form.get("y"))];
        const to = x && y ? [Number(x), Number(y)] : null;
        return actOn(character.id, "move", { to, map, reason: String(form.get("why")) });
      }}
    >
      <label>
        Map
        <select className="form-select form-select-sm" value={map} onChange={(event) => setMap(event.target.value)}>
          <option value="">The one they are on ({character.map})</option>
          {maps.map(({ key, name }) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div className="line">
        <label>
          X
          <input className="form-control form-control-sm" name="x" type="number" min={0} max={1023} required={!!map} />
        </label>
        <label>
          Y
          <input className="form-control form-control-sm" name="y" type="number" min={0} max={1023} required={!!map} />
        </label>
      </div>
      {!map && <p className="text-body-secondary">Leave both empty to send them to town.</p>}
      <label>
        Reason (optional)
        <input className="form-control form-control-sm" name="why" maxLength={300} autoComplete="off" />
      </label>
    </Ask>
  );
}

function Give({ character, onDone }: { character: CharacterDetail; onDone: () => void }) {
  const { may } = useStaff();
  const [kinds, setKinds] = useState<ItemKind[]>([]);
  useEffect(() => void listItems().then(setKinds, () => undefined), []);
  return (
    <Ask
      label="Give an item"
      title={`Give ${character.name} an item`}
      confirm="Give"
      onDone={onDone}
      onSend={(form, reason) =>
        actOn(character.id, "give", {
          item: String(form.get("item")),
          quantity: Number(form.get("quantity")),
          test: form.get("real") !== "on",
          tier: Number(form.get("tier")),
          reason,
        })
      }
    >
      <label>
        Item
        <input className="form-control form-control-sm" name="item" required list="kinds" autoComplete="off" />
      </label>
      <datalist id="kinds">
        {kinds.map((kind) => (
          <option key={kind.key} value={kind.name} />
        ))}
      </datalist>
      <label>
        How many
        <input className="form-control form-control-sm" name="quantity" type="number" required min={1} max={100000} defaultValue={1} />
      </label>
      <label>
        Tier
        <input className="form-control form-control-sm" name="tier" type="number" required min={0} max={15} defaultValue={0} />
      </label>
      {may("players.edit") && (
        <label className="check">
          <input className="form-check-input" type="checkbox" name="real" />
          Real item, not one for testing
        </label>
      )}
      <p className="text-body-secondary">Test items cannot be sold, traded or left on the ground.</p>
    </Ask>
  );
}

const readable = (key: string) =>
  key
    .split("_")
    .map((word) => capital(word.toUpperCase()))
    .join(" ");
const shown = (value: unknown) => (typeof value === "number" ? number(value) : String(value));

/** Everything that is a number, and the class. Sends only what you changed. */
function Values({ character, onDone }: { character: CharacterDetail; onDone: () => void }) {
  const { matrix, may } = useStaff();
  const [changed, setChanged] = useState<Record<string, unknown>>({});
  const editable = may("players.edit") && !character.deleted;
  const most = may("players.override_cap") ? 100_000 : 3000;

  function collect(event: FormEvent<HTMLFormElement>) {
    const form = new FormData(event.currentTarget);
    const next: Record<string, unknown> = {};
    for (const key of ["level", "points", "gold", "bank", "ascension"] as const) if (Number(form.get(key)) !== character[key]) next[key] = Number(form.get(key));
    if (form.get("class") !== character.class) next.class = form.get("class");
    for (const group of ["attributes", "skills"] as const) {
      const part = Object.fromEntries(
        Object.entries(character[group]).flatMap(([key, old]) => {
          const value = Number(form.get(`${group}.${key}`));
          return value === old ? [] : [[key, value]];
        }),
      );
      if (Object.keys(part).length) next[group] = part;
    }
    setChanged(next);
  }

  const field = (name: string, label: string, value: number, min: number, max: number) => (
    <label key={name}>
      {label}
      {editable ? <input className="form-control form-control-sm" name={name} type="number" required min={min} max={max} defaultValue={value} /> : <output>{number(value)}</output>}
    </label>
  );
  return (
    <>
      <form id="values" className="values" onChange={collect} onSubmit={(event) => event.preventDefault()}>
        <Card title="Level, class and gold" icon="sliders">
          <div className="fields">
            {field("level", "Level", character.level, 1, 5000)}
            <label>
              Class
              {editable ? (
                <select className="form-select form-select-sm" name="class" defaultValue={character.class}>
                  {Object.entries(matrix.classes).map(([key, name]) => (
                    <option key={key} value={key}>
                      {name}
                    </option>
                  ))}
                </select>
              ) : (
                <output>{matrix.classes[character.class]}</output>
              )}
            </label>
            {field("gold", "Gold", character.gold, 0, 1e15)}
            {field("bank", "Gold in the bank", character.bank, 0, 1e15)}
            {field("points", "Points not spent", character.points, 0, 1e6)}
            {field("ascension", "Ascended (times)", character.ascension, 0, 10)}
          </div>
        </Card>
        <Card title="Attributes" icon="bar-chart-steps">
          <div className="fields">{Object.entries(character.attributes).map(([key, value]) => field(`attributes.${key}`, readable(key), value, 1, Math.max(most, value)))}</div>
        </Card>
        <Card title="Skills" icon="stars">
          <div className="fields">{Object.entries(character.skills).map(([key, value]) => field(`skills.${key}`, key === "MELEE" ? "Fist" : readable(key), value, 0, 1000))}</div>
        </Card>
      </form>
      {editable && Object.keys(changed).length > 0 && (
        <div className="save">
          <Save
            character={character}
            changed={changed}
            onDone={() => {
              setChanged({});
              onDone();
            }}
          />
          <button className="btn btn-sm btn-outline-secondary" type="reset" form="values" onClick={() => setChanged({})}>
            Undo
          </button>
          {"class" in changed && character.online && <small className="text-body-secondary">After a change of class they have to join again.</small>}
        </div>
      )}
    </>
  );
}

/** Outside of the form with the values, because its dialog has a form of its own. */
function Save({ character, changed, onDone }: { character: CharacterDetail; changed: Record<string, unknown>; onDone: () => void }) {
  return (
    <Ask
      label="Save changes"
      className="btn-primary"
      title={`Change ${character.name}`}
      confirm="Save"
      onDone={onDone}
      onSend={(_, reason) => editCharacter(character.id, changed, reason)}
    >
      <ul>
        {Object.entries(changed).flatMap(([key, value]) =>
          typeof value === "object" && value
            ? Object.entries(value).map(([inner, to]) => (
                <li key={inner}>
                  {readable(inner)}: {shown(character[key as "attributes" | "skills"][inner])} → {shown(to)}
                </li>
              ))
            : [
                <li key={key}>
                  {readable(key)}: {shown(character[key as keyof CharacterDetail])} → {shown(value)}
                </li>,
              ],
        )}
      </ul>
    </Ask>
  );
}

function Items({ character, onDone }: { character: CharacterDetail; onDone: () => void }) {
  const { may } = useStaff();
  const [workshop, setWorkshop] = useState<Workshop | null>(null);
  useEffect(() => void getWorkshop().then(setWorkshop, () => undefined), []);
  return (
    <Card title="Items" icon="backpack-fill">
      {character.items.length === 0 && <p className="text-body-secondary">None.</p>}
      {character.items.length > 0 && (
        <div className="table-responsive short tall">
          <table className="table table-hover">
            <tbody>
              {character.items.map((item) => (
                <tr key={item.id}>
                  <td className="icon-cell">
                    <ItemIcon sprite={item.sprite} />
                  </td>
                  <td>
                    {titled(item.name, item.tier, [item.plus, item.rarity, item.stage, item.affixes, item.gems, item.level])}{" "}
                    {item.level > 0 && <small className="text-body-secondary">Item level {item.level} </small>}
                    {item.affixes.map(([key, value]) => {
                      const affix = workshop?.rarities.affixes.find((a) => a.key === key);
                      return (
                        <span key={key} className="badge text-bg-secondary">
                          {affix ? enchantEffect(affix, value) : `${key} ${value}`}
                        </span>
                      );
                    })}{" "}
                    {item.gems.map((key, i) => (
                      <span key={i} className="badge text-bg-secondary">
                        {readable(key)}
                      </span>
                    ))}{" "}
                    {item.enchants.map(([key, level]) => (
                      <span key={key} className="badge text-bg-secondary">
                        {STRENGTHS[level - 1]} {workshop?.enchants.find((e) => e.key === key)?.name ?? key}
                      </span>
                    ))}{" "}
                    {item.test && <span className="badge text-bg-info">test</span>}
                  </td>
                  <td className="number">{number(item.quantity)}</td>
                  <td>{PLACES[item.place]}</td>
                  <td className="text-body-secondary">{may("logs.view") ? <a href={`#/logs/items?item=${item.id}`}>History</a> : ""}</td>
                  <td className="buttons">
                    {workshop && may("players.edit") && !character.deleted && WEARABLE.includes(item.worn_on) && (
                      <Improve character={character} item={item} workshop={workshop} onDone={onDone} />
                    )}
                    {may("players.edit") && !character.deleted && (
                      <Ask
                        label="Take"
                        className="btn-outline-danger"
                        title={`Take ${item.name} from ${character.name}`}
                        confirm="Take"
                        onDone={onDone}
                        onSend={(form, reason) => actOn(character.id, "take", { item_id: item.id, quantity: Number(form.get("quantity")), reason })}
                      >
                        <label>
                          How many
                          <input className="form-control form-control-sm" name="quantity" type="number" required min={1} max={item.quantity} defaultValue={item.quantity} />
                        </label>
                        <p className="text-body-secondary">It is gone for good. Items cannot be moved to another player.</p>
                      </Ask>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

/** Sets what has been done to something they own. */
function Improve({ character, item, workshop, onDone }: { character: CharacterDetail; item: OwnedItem; workshop: Workshop; onDone: () => void }) {
  const possible = workshop.enchants.filter((enchant) => enchant.slots.includes(item.worn_on));
  const most = mostTiers({ ...item, gem: null, key: "", kind: "EQUIPMENT" }, workshop.forge);
  const [kinds, setKinds] = useState<ItemKind[]>([]);
  useEffect(() => void listItems().then(setKinds, () => undefined), []);
  const gems = kinds.filter((kind) => kind.gem).sort((a, b) => a.gem!.family.localeCompare(b.gem!.family) || a.gem!.grade - b.gem!.grade);
  return (
    <Ask
      label="Improve"
      title={`Improve ${item.name} of ${character.name}`}
      confirm="Save"
      onDone={onDone}
      onSend={(form, reason) => {
        const enchants = form
          .getAll("enchant")
          .filter((value) => value !== "")
          .map((value) => String(value).split("/"))
          .map(([key, level]) => ({ key, level: Number(level) }));
        const craft = {
          plus: Number(form.get("plus")),
          rarity: Number(form.get("rarity")),
          stage: Number(form.get("stage")),
          level: Number(form.get("level")),
          // Until the list of gems is there, they stay as they are.
          gems: gems.length ? form.getAll("gem").filter((key) => key !== "") : item.gems,
        };
        return actOn(character.id, "improve", { item_id: item.id, tier: Number(form.get("tier")), enchants, craft, reason });
      }}
    >
      <label>
        Tier (at most {most})
        <input className="form-control form-control-sm" name="tier" type="number" required min={0} max={most} defaultValue={item.tier} />
      </label>
      <div className="line">
        <label>
          Refined to + (at most {item.most_plus})
          <input className="form-control form-control-sm" name="plus" type="number" required min={0} max={Math.max(item.most_plus, item.plus)} defaultValue={item.plus} />
        </label>
        <label>
          Rarity
          <select className="form-select form-select-sm" name="rarity" defaultValue={item.rarity}>
            {RARITIES.map((name, i) => (
              <option key={name} value={i}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Item level (if rare)
          <input className="form-control form-control-sm" name="level" type="number" required min={0} max={1000} defaultValue={item.level} />
        </label>
        <label>
          Evolved to
          <select className="form-select form-select-sm" name="stage" defaultValue={item.stage}>
            {STAGES.slice(0, Math.max(item.most_stage, item.stage) + 1).map((name, i) => (
              <option key={name} value={i}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {Array.from({ length: gems.length ? item.sockets : 0 }, (_, i) => (
        <label key={`gem${i}`}>
          Gem {i + 1}
          <select className="form-select form-select-sm" name="gem" defaultValue={item.gems[i] ?? ""}>
            <option value="">None</option>
            {gems.map((gem) => (
              <option key={gem.key} value={gem.key}>
                {gem.name}
              </option>
            ))}
          </select>
        </label>
      ))}
      {Array.from({ length: item.enchant_slots }, (_, i) => (
        <label key={i}>
          Enchantment {i + 1}
          <select className="form-select form-select-sm" name="enchant" defaultValue={item.enchants[i] ? `${item.enchants[i][0]}/${item.enchants[i][1]}` : ""}>
            <option value="">None</option>
            {possible.map((enchant) => (
              <optgroup key={enchant.key} label={enchant.name}>
                {enchant.levels.map((_, level) => (
                  <option key={level} value={`${enchant.key}/${level + 1}`}>
                    {STRENGTHS[level]} {enchant.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
      ))}
      <p className="text-body-secondary">
        New enchantments last as long as those from an enchanter. Another rarity or item level comes with new random bonuses. Item level 0 leaves it as it is.
      </p>
    </Ask>
  );
}

function Pets({ character }: { character: CharacterDetail }) {
  return (
    <Card title="Pets" icon="heart-fill">
      {!character.pets.length && <p className="text-body-secondary">None.</p>}
      {character.pets.map((pet) => (
        <p key={pet.key}>
          {readable(pet.key)} {pet.stage > 0 && STAGES[pet.stage]}, level {pet.level} {pet.active && <span className="badge text-bg-success">with them</span>}
        </p>
      ))}
    </Card>
  );
}

function Quests({ character }: { character: CharacterDetail }) {
  return (
    <Card title="Quests and dungeons" icon="map-fill">
      {!character.quests.length && !character.lockouts.length && <p className="text-body-secondary">None.</p>}
      {(character.quests.length > 0 || character.lockouts.length > 0) && (
        <div className="table-responsive">
          <table className="table table-hover">
            <tbody>
              {character.quests.map((quest) => (
                <tr key={quest.name}>
                  <td>{quest.name}</td>
                  <td>
                    {QUEST_STATES[quest.state] ?? quest.state}
                    {quest.state === "ACTIVE" && `, step ${quest.stage}`}
                  </td>
                  <td className="text-body-secondary">
                    {quest.times > 0 && `${quest.times === 1 ? "Done once" : `Done ${number(quest.times)} times`}`}
                    {quest.again && new Date(quest.again) > new Date() && `, again from ${when(quest.again)}`}
                  </td>
                </tr>
              ))}
              {character.lockouts.map((dungeon) => (
                <tr key={dungeon.name}>
                  <td>{dungeon.name}</td>
                  <td>Closed for them</td>
                  <td className="text-body-secondary">until {when(dungeon.until)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
