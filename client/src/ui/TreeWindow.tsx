// The passive tree: a huge web of bonuses to spend the points of your levels on.
import { useEffect, useMemo, useState } from "react";
import { fillTree, loadAutoTree, storeAutoTree, type Style, STYLES, tasteOf } from "../game/autotree";
import type { GameClient } from "../game/GameClient";
import { type Family, Web } from "../game/passives";
import { type Bonus, getTree, type TreeNode } from "../net/api";
import { ATTRIBUTES, BAG } from "../net/protocol";
import { TipIcon } from "./items";
import { bonusText } from "./tiers";
import { FAMILY_COLORS, TreeCanvas } from "./TreeCanvas";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, coinWords } from "./words";

const FAMILY_NAMES: Record<Family, string> = { attack: "Attack", defence: "Defence", life: "Life", mind: "Mana and spells", body: "Skills and body" };
const GEM_COLORS: Record<string, string> = { FIRE: "#ff7a3c", ICE: "#8fd8ff", NATURE: "#7fd45a", ARCANE: "#c48cff", HOLY: "#ffe58a", PHYSICAL: "#d8d2c4" };
const KINDS: Record<TreeNode["kind"], string> = { START: "Where you begin", ATTRIBUTE: "Attribute", SMALL: "", NOTABLE: "Notable", KEYSTONE: "Keystone", SOCKET: "Augment socket" };
const MOST_RESULTS = 8;

export function TreeWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "tree", "sheet", "items");
  const [rules, setRules] = useState<Awaited<ReturnType<typeof getTree>> | null>(null);
  const [problem, setProblem] = useState("");
  const [plan, setPlan] = useState<ReadonlyMap<number, number | null>>(new Map());
  const [attribute, setAttribute] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [look, setLook] = useState<{ id: number | null; zoom?: number }>({ id: null });
  const [sure, setSure] = useState(false);
  const [auto, setAuto] = useState(loadAutoTree);
  const [style, setStyle] = useState<Style>(auto ?? "balanced");
  const [filled, setFilled] = useState(false);

  const web = useMemo(() => rules && new Web(rules), [rules]);
  const start = web?.start(client.line) ?? null;
  const { passives, augments, sheet } = client;
  useEffect(() => {
    getTree().then((found) => {
      setRules(found);
      setLook({ id: new Web(found).start(client.line), zoom: 0.55 });
    }, (error: Error) => setProblem(error.message)); // prettier-ignore
  }, [client]);
  // What has just been learned is no longer planned.
  useEffect(() => setPlan((old) => new Map([...old].filter(([id]) => !passives.has(id)))), [passives]);
  // Before it is chosen, the way to a node is shown.
  const way = useMemo(() => {
    if (!web || start === null || hover === null || passives.has(hover) || plan.has(hover)) return [];
    return web.path(start, new Map([...passives, ...plan]), hover) ?? [];
  }, [web, start, hover, passives, plan]);
  const words = search.trim().toLowerCase();
  const found = useMemo(() => {
    if (!web || words.length < 2) return null;
    const told = (node: TreeNode) => [node.name, KINDS[node.kind], ...node.effects.map(({ effect, target, value }) => bonusText(effect, target, value))].join(" ").toLowerCase();
    return web.rules.nodes.filter((node) => node.kind !== "START" && told(node).includes(words));
  }, [web, words]);

  if (!web || !rules || !sheet) {
    return (
      <Window title="Passive tree" className="tree" onClose={onClose}>
        {problem ? <p className="notice bad">{problem}</p> : <p>Loading…</p>}
      </Window>
    );
  }

  const all = sheet.passives;
  const left = all - passives.size - plan.size;
  const cost = sheet.level < rules.free_until ? 0 : rules.refund * sheet.level;
  const gemOf = (id: number): Bonus | undefined => client.kinds.get(augments.get(id) ?? "")?.gem?.armor;
  const node = chosen === null ? null : (web.nodes.get(chosen) ?? null);
  const together = new Map([...passives, ...plan]);
  const now = web.totals(passives, gemOf, rules.caps);
  const then = web.totals(together, gemOf, rules.caps);
  const totals = [...new Map([...now, ...then])].map(([key, bonus]) => ({ ...bonus, key, value: then.get(key)?.value ?? 0, before: now.get(key)?.value ?? 0 }));

  const pick = (id: number | null) => {
    setChosen(id);
    setSure(false);
    if (id === null || start === null || passives.has(id) || id === start) return;
    if (plan.has(id)) {
      // Without it, others may hang in the air.
      const rest = new Map([...plan].filter(([other]) => other !== id));
      setPlan(new Map(web.ordered(start, passives, rest).map((other) => [other, rest.get(other) ?? null])));
      return;
    }
    const path = web.path(start, together, id);
    if (path) setPlan(new Map([...plan, ...path.map((step) => [step, web.nodes.get(step)!.kind === "ATTRIBUTE" ? attribute : null] as const)]));
  };
  const fill = () => {
    if (start === null) return;
    setPlan(new Map([...plan, ...fillTree(web, start, together, left, tasteOf(client, style), rules.caps)]));
    setFilled(true);
    setLook({ id: null });
  };
  const lines = (which: TreeNode) => {
    if (which.kind === "ATTRIBUTE") {
      const choice = together.get(which.id);
      return [choice == null ? `+${rules.attribute} to an attribute of your choice` : `${ATTRIBUTES[choice]} +${rules.attribute}`];
    }
    if (which.kind === "SOCKET") {
      const [bonus] = web.effects(which, null, gemOf(which.id));
      return [bonus ? bonusText(bonus.effect, bonus.target, bonus.value) : `Takes a gem, which counts ${rules.socket / 100} times as much here as in armor`];
    }
    if (which.kind === "START") return ["Everything begins here."];
    return which.effects.map(({ effect, target, value }) => bonusText(effect, target, value));
  };
  const describe = (which: TreeNode) => (
    <>
      <strong className={which.kind === "KEYSTONE" ? "keystone" : ""}>{which.name}</strong>
      {KINDS[which.kind] && KINDS[which.kind] !== which.name && <small> {KINDS[which.kind]}</small>}
      {lines(which).map((line) => (
        <div key={line}>{line}</div>
      ))}
    </>
  );
  const gems = [...client.at(BAG).values()].filter((item, i, list) => client.kinds.get(item.key)?.gem && client.spare(item.key) && list.findIndex(({ key }) => key === item.key) === i);

  return (
    <Window title="Passive tree" className="tree" onClose={onClose}>
      <div className="line">
        <span className="points">
          <strong className={left < 0 ? "bad" : ""}>{amount(left)}</strong> of {amount(all)} points left
        </span>
        <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search, such as fire or health" aria-label="Search the tree" />
        <button onClick={() => setLook({ id: start, zoom: 0.55 })}>My start</button>
        <button onClick={() => setLook({ id: null })}>Everything</button>
      </div>
      <div className="tree-body">
        <TreeCanvas
          web={web}
          taken={passives}
          planned={new Set([...plan.keys(), ...way])}
          start={start}
          chosen={chosen}
          found={found && new Set(found.map(({ id }) => id))}
          gem={(id) => (augments.has(id) ? (GEM_COLORS[gemOf(id)?.target ?? ""] ?? "#e58fd0") : undefined)}
          onHover={setHover}
          onPick={pick}
          tip={(which) => (
            <>
              {describe(which)}
              {way.length > 0 && which.id === hover && <small className="hint-line">{way.length === 1 ? "1 point" : `${way.length} points to get here`}. Click to plan it.</small>}
              {plan.has(which.id) && <small className="hint-line">Planned. Click to take it out again.</small>}
            </>
          )}
          look={look}
          label="The passive tree. Search for a bonus to choose nodes without the mouse."
        />
        <aside>
          <section className="fill">
            <label>
              Fill the tree by itself
              <select
                value={style}
                onChange={(event) => {
                  const wanted = event.target.value as Style;
                  setStyle(wanted);
                  if (auto) (setAuto(wanted), storeAutoTree(wanted));
                }}
              >
                {Object.entries(STYLES).map(([key, name]) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <div className="buttons">
              <button disabled={left <= 0 || start === null} onClick={fill}>
                {left > 0 ? `Plan ${left === 1 ? "1 point" : `all ${amount(left)} points`}` : "No points left"}
              </button>
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={auto !== null}
                onChange={(event) => {
                  const wanted = event.target.checked ? style : null;
                  setAuto(wanted);
                  storeAutoTree(wanted);
                }}
              />
              Learn by itself with every new level
            </label>
            {filled && left > 0 && <small className="muted">{amount(left)} stay: what is left are keystones that take something away. Choose those yourself.</small>}
          </section>
          <label>
            Attribute nodes you pick give
            <select value={attribute} onChange={(event) => setAttribute(Number(event.target.value))}>
              {ATTRIBUTES.map((name, i) => (
                <option key={name} value={i}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          {plan.size > 0 && (
            <div className="deal">
              <p>
                Planned: {plan.size} {plan.size === 1 ? "point" : "points"}
                {left < 0 && <span className="bad">, {-left} more than you have</span>}
              </p>
              <div className="buttons">
                <button className="primary" disabled={left < 0} onClick={() => client.learn(web.ordered(start!, passives, plan).map((id) => [id, plan.get(id) ?? null]))}>
                  Learn
                </button>
                <button onClick={() => setPlan(new Map())}>Clear</button>
              </div>
            </div>
          )}
          {found && (
            <section>
              <h3>
                {found.length} found
              </h3>
              <ul className="results">
                {[...found].sort((a, b) => Number(b.kind !== "SMALL") - Number(a.kind !== "SMALL")).slice(0, MOST_RESULTS).map((which) => (
                  <li key={which.id}>
                    <button
                      onClick={() => {
                        setLook({ id: which.id, zoom: 0.7 });
                        if (!together.has(which.id)) pick(which.id);
                        else setChosen(which.id);
                      }}
                    >
                      {which.name}
                      <small>{lines(which).join(", ")}</small>
                    </button>
                  </li>
                ))}
              </ul>
              {found.length > MOST_RESULTS && <small className="muted">All of them are marked in the tree.</small>}
            </section>
          )}
          {node && (
            <section aria-live="polite">
              <h3>{node.name}</h3>
              {lines(node).map((line) => (
                <div key={line} className={line.includes("less") && node.kind === "KEYSTONE" ? "muted" : ""}>
                  {line}
                </div>
              ))}
              {node.kind === "ATTRIBUTE" && together.has(node.id) && (
                <div className="buttons choices" role="group" aria-label="Attribute">
                  {ATTRIBUTES.map((name, i) => (
                    <button key={name} aria-pressed={together.get(node.id) === i} onClick={() => (plan.has(node.id) ? setPlan(new Map(plan).set(node.id, i)) : client.learn([[node.id, i]]))}>
                      {name}
                    </button>
                  ))}
                </div>
              )}
              {node.kind === "SOCKET" &&
                passives.has(node.id) &&
                (augments.has(node.id) ? (
                  <button onClick={() => client.augment(node.id, "")}>Take the gem out</button>
                ) : gems.length ? (
                  <div className="buttons gems" role="group" aria-label="Gems you carry">
                    {gems.map(({ key }) => (
                      <button key={key} onClick={() => client.augment(node.id, key)} aria-label={`Put ${client.kinds.get(key)!.name} in`}>
                        <TipIcon client={client} itemKey={key} />
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="muted">You carry no gems.</p>
                ))}
              {passives.has(node.id) && !augments.has(node.id) && (
                <button disabled={start === null || !web.loose(start, passives, node.id)} onClick={() => client.forget(node.id)} title="Only what nothing else depends on">
                  Forget it{cost ? ` for ${coinWords(cost)}` : ""}
                </button>
              )}
              {passives.has(node.id) && node.kind === "ATTRIBUTE" && cost > 0 && <small className="muted">Another attribute costs {coinWords(cost)}.</small>}
            </section>
          )}
          <section>
            <h3>All bonuses</h3>
            {!totals.length && <p className="muted">Nothing yet. Click on a node: the shortest way to it is planned for you.</p>}
            <ul className="better">
              {totals.map(({ key, effect, target, value, before }) => (
                <li key={key} className={value > before ? "more" : value < before ? "fewer" : ""}>
                  {bonusText(effect, target, value || before)}
                </li>
              ))}
            </ul>
          </section>
          {passives.size > 0 &&
            (sure ? (
              <div className="deal">
                <p>
                  Forget all {passives.size}
                  {cost ? ` for ${coinWords(cost * passives.size)}` : ""}? Gems come back to your backpack.
                </p>
                <div className="buttons">
                  <button className="primary" onClick={() => (client.forgetAll(), setSure(false))}>
                    Start over
                  </button>
                  <button onClick={() => setSure(false)}>Keep them</button>
                </div>
              </div>
            ) : (
              <button className="quiet" onClick={() => setSure(true)}>
                Start over…
              </button>
            ))}
          <ul className="legend">
            {(Object.keys(FAMILY_NAMES) as Family[]).map((key) => (
              <li key={key}>
                <span style={{ background: FAMILY_COLORS[key] }} /> {FAMILY_NAMES[key]}
              </li>
            ))}
            <li>
              <span className="diamond" style={{ background: "#f0c04c" }} /> Keystone
            </li>
            <li>
              <span className="diamond" style={{ background: "#7fd6c2" }} /> Augment socket
            </li>
          </ul>
        </aside>
      </div>
    </Window>
  );
}
