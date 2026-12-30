// The passive tree in the studio: move, connect, add and change its nodes.
import { useMemo, useState } from "react";
import { Web } from "../game/passives";
import type { NodeKind, TreeNode, TreeRules } from "../net/api";
import { bonusText } from "../ui/tiers";
import { TreeCanvas } from "../ui/TreeCanvas";
import { EFFECTS, firstTarget, TARGETS } from "./EffectFields";
import { Choice, NumberField, Section } from "./fields";
import { type EditorProps, RulesPage } from "./pages";

const KINDS: Record<NodeKind, string> = { START: "Start of a class", ATTRIBUTE: "Attribute of your choice", SMALL: "Small bonus", NOTABLE: "Notable", KEYSTONE: "Keystone", SOCKET: "Augment socket" };
/** What a node can do, and the most of it, as in server/game/tree.py. */
const NAMES: Record<string, string> = {
  POWER: "More damage", ...EFFECTS, ARMOR: "More armor", REGEN: "Faster recovery", HEALING: "More healing from spells", DODGE: "Dodge attacks", DEADLY: "Hits for 60% more",
  SWIFT: "Faster attacks", CLARITY: "Chance of shorter waits after spells", COOLDOWN: "Shorter waits after spells", LEGION: "Stronger servants",
}; // prettier-ignore
const SPECIAL: Record<string, string> = {
  RAGE: "More damage when hurt", EXECUTE: "More damage to the almost dead", OPENING: "More damage to the unhurt", SHIELD: "Damage costs mana instead", BLOOD: "Spells cost health instead", SERVANTS: "More servants",
}; // prettier-ignore
const MOST: Record<string, number> = {
  POWER: 200, HEALTH: 150, MANA: 200, ARMOR: 150, GUARD: 35, HEALING: 150, REGEN: 300, CRIT: 40, DODGE: 25, DEADLY: 30, SWIFT: 60, SPEED: 30, CLARITY: 40, COOLDOWN: 30,
  LIFE_LEECH: 15, MANA_LEECH: 15, DAMAGE: 100, RESIST: 60, SKILL: 60, ATTRIBUTE: 1000, RAGE: 100, EXECUTE: 100, OPENING: 100, SHIELD: 60, BLOOD: 100, LEGION: 200, SERVANTS: 5,
}; // prettier-ignore
const target = (effect: string) => (effect in TARGETS ? firstTarget(effect as "DAMAGE") : "");
const plain = (kind: NodeKind) => kind === "ATTRIBUTE" || kind === "SOCKET" || kind === "START";

export function TreeEditor(props: EditorProps) {
  return (
    <RulesPage {...props} file="tree" title="Passive tree">
      {(draft, set) => <Editor {...props} draft={draft} set={set} />}
    </RulesPage>
  );
}

function Editor({ draft, set }: EditorProps & { draft: TreeRules; set: (part: Partial<TreeRules>) => void }) {
  const [chosen, setChosen] = useState<number | null>(null);
  const [tool, setTool] = useState<"select" | "add" | "connect">("select");
  const [look, setLook] = useState<{ id: number | null; zoom?: number }>({ id: null });
  const [search, setSearch] = useState("");
  const web = useMemo(() => new Web(draft), [draft]);
  const node = chosen === null ? undefined : web.nodes.get(chosen);
  const change = (part: Partial<TreeNode>) => set({ nodes: draft.nodes.map((old) => (old.id === chosen ? { ...old, ...part } : old)) });
  const words = search.trim().toLowerCase();
  const found = words.length < 2 ? null : new Set(draft.nodes.filter(({ name }) => name.toLowerCase().includes(words)).map(({ id }) => id));

  function pick(id: number | null, at: { x: number; y: number }) {
    if (tool === "add" && id === null) {
      const next = Math.max(0, ...draft.nodes.map((old) => old.id)) + 1;
      const fresh: TreeNode = { id: next, kind: "SMALL", name: "Health", x: Math.round(at.x), y: Math.round(at.y), effects: [{ effect: "HEALTH", target: "", value: 3 }] };
      set({ nodes: [...draft.nodes, fresh], links: chosen === null ? draft.links : [...draft.links, [chosen, next]] });
      setChosen(next);
    } else if (tool === "connect" && id !== null && chosen !== null && id !== chosen) {
      const joins = ([a, b]: [number, number]) => (a === chosen && b === id) || (a === id && b === chosen);
      set({ links: draft.links.some(joins) ? draft.links.filter((link) => !joins(link)) : [...draft.links, [chosen, id]] });
    } else setChosen(id);
  }

  return (
    <>
      <Section title="Points">
        <div className="grid">
          <NumberField label="For each level" value={draft.per_level} min={1} max={10} onChange={(per_level) => set({ per_level })} />
          <NumberField label="At most, from levels (0: the whole tree)" value={draft.most} min={0} max={3000} onChange={(most) => set({ most })} />
          <NumberField label="For each ascension" value={draft.per_ascension} max={200} onChange={(per_ascension) => set({ per_ascension })} />
          <NumberField label="An attribute node adds" value={draft.attribute} min={1} max={100} onChange={(attribute) => set({ attribute })} />
          <NumberField label="A gem in a socket counts (times)" value={draft.socket} min={100} max={1000} per={100} onChange={(socket) => set({ socket })} />
          <NumberField label="Gold to forget one, times level" value={draft.refund} max={10_000} onChange={(refund) => set({ refund })} />
          <NumberField label="Forgetting is free below level" value={draft.free_until} max={1000} onChange={(free_until) => set({ free_until })} />
        </div>
      </Section>
      <Section
        title={`${draft.nodes.length} nodes`}
        action={
          <div className="row">
            {(["select", "add", "connect"] as const).map((key) => (
              <button key={key} aria-pressed={tool === key} onClick={() => setTool(key)}>
                {{ select: "Select and move", add: "Add", connect: "Connect" }[key]}
              </button>
            ))}
            <button onClick={() => setLook({ id: null })}>Everything</button>
            <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search names" aria-label="Search names" />
          </div>
        }
      >
        <p className="muted">
          {
            {
              select: "Click on a node to change it below, or drag it to another place.",
              add: "Click on an empty place. The new node is connected to the one that is selected.",
              connect: "Select a node first, then click on another one to connect the two, or to take the line away.",
            }[tool]
          }
        </p>
        <div className="tree-edit">
          <TreeCanvas
            web={web}
            taken={new Set()}
            chosen={chosen}
            found={found}
            onPick={pick}
            onMove={tool === "select" ? (id, x, y) => set({ nodes: draft.nodes.map((old) => (old.id === id ? { ...old, x, y } : old)) }) : undefined}
            tip={(which) => (
              <>
                <strong>{which.name}</strong> <small>{KINDS[which.kind]}</small>
                {which.effects.map((bonus) => (
                  <div key={bonus.effect + bonus.target}>{bonusText(bonus.effect, bonus.target, bonus.value)}</div>
                ))}
              </>
            )}
            look={look}
            label="The passive tree"
          />
        </div>
      </Section>
      {node && (
        <Section
          title={node.name || "No name"}
          action={
            node.kind !== "START" && (
              <button
                className="quiet"
                onClick={() => {
                  set({ nodes: draft.nodes.filter(({ id }) => id !== node.id), links: draft.links.filter((link) => !link.includes(node.id)) });
                  setChosen(null);
                }}
              >
                Delete it
              </button>
            )
          }
        >
          <p className="muted">Whoever has learned a node that is deleted or cut off gets the points back.</p>
          <div className="grid">
            <label>
              Name
              <input value={node.name} maxLength={40} onChange={(event) => change({ name: event.target.value })} />
            </label>
            {node.kind !== "START" && (
              <Choice
                label="Kind"
                value={node.kind}
                options={Object.fromEntries(Object.entries(KINDS).filter(([key]) => key !== "START"))}
                onChange={(kind) => change({ kind: kind as NodeKind, effects: plain(kind as NodeKind) ? [] : node.effects.length ? node.effects : [{ effect: "HEALTH", target: "", value: 3 }] })}
              />
            )}
            <NumberField label="Across" value={node.x} min={-20_000} max={20_000} onChange={(x) => change({ x })} />
            <NumberField label="Down" value={node.y} min={-20_000} max={20_000} onChange={(y) => change({ y })} />
          </div>
          {!plain(node.kind) && (
            <>
              {node.effects.map((bonus, i) => {
                const put = (part: Partial<typeof bonus>) => change({ effects: node.effects.map((old, j) => (j === i ? { ...old, ...part } : old)) });
                const targets = TARGETS[bonus.effect as "DAMAGE"];
                return (
                  <div className="row" key={i}>
                    <Choice
                      label="Effect"
                      value={bonus.effect}
                      options={node.kind === "SMALL" ? NAMES : { ...NAMES, ...SPECIAL }}
                      onChange={(effect) => put({ effect, target: target(effect), value: Math.min(bonus.value, MOST[effect]) })}
                    />
                    {targets && <Choice label="Which" value={bonus.target} options={targets} onChange={(which) => put({ target: which })} />}
                    <NumberField label="How much" value={bonus.value} min={node.kind === "KEYSTONE" ? -MOST[bonus.effect] : 1} max={MOST[bonus.effect]} onChange={(value) => put({ value })} />
                    <small>{bonusText(bonus.effect, bonus.target, bonus.value)}</small>
                    {node.effects.length > 1 && (
                      <button className="quiet" onClick={() => change({ effects: node.effects.filter((_, j) => j !== i) })}>
                        Remove
                      </button>
                    )}
                  </div>
                );
              })}
              {node.effects.length < 6 && (
                <button
                  onClick={() => {
                    const free = Object.keys(NAMES).find((effect) => !node.effects.some((old) => old.effect === effect))!;
                    change({ effects: [...node.effects, { effect: free, target: target(free), value: 1 }] });
                  }}
                >
                  Add an effect
                </button>
              )}
              {node.kind === "KEYSTONE" && <p className="muted">Keystones can also take something away: use numbers below 0.</p>}
            </>
          )}
        </Section>
      )}
    </>
  );
}
