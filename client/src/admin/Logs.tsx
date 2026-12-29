import { type ReactNode, useEffect, useState } from "react";
import { type ChatRow, type GoldDay, getLog, type GoldRow, type ItemDay, type ItemRow, type StaffRow } from "./api";
import { Card, CharacterLink, Page, Problem, usePages, useStaff } from "./parts";
import { CAUSES, CHANNELS, describe, number, when } from "./words";

const KINDS = { staff: "Staff", items: "Items", gold: "Gold", itemdays: "Items by day", golddays: "Gold by day", chat: "Chat" };
export type LogKind = keyof typeof KINDS;
export const isLog = (kind: string | undefined): kind is LogKind => kind !== undefined && kind in KINDS;

const FILTERS: Record<string, string> = { character: "one character", account: "one account", item: "one item", operation: "one exchange" };

export function Logs({ kind, filter }: { kind: LogKind; filter: Record<string, string> }) {
  const names = Object.keys(filter)
    .map((key) => FILTERS[key])
    .filter(Boolean);
  return (
    <Page
      title="Logs"
      tools={
        <>
          <nav className="btn-group" aria-label="Which log">
            {(Object.keys(KINDS) as LogKind[]).map((key) => (
              <a
                key={key}
                className={`btn btn-sm btn-outline-primary${key === kind ? " active" : ""}`}
                aria-current={key === kind}
                href={`#/logs/${key}${filter.character ? `?character=${filter.character}` : ""}`}
              >
                {KINDS[key]}
              </a>
            ))}
          </nav>
        </>
      }
    >
      {names.length > 0 && (
        <p>
          Only {names.join(" and ")}
          {filter.character && (
            <>
              {" "}
              (<CharacterLink id={Number(filter.character)} name="open" />)
            </>
          )}
          . <a href={`#/logs/${kind}`}>Show all</a>
        </p>
      )}
      {kind === "staff" && <StaffLog filter={filter} />}
      {kind === "items" && <ItemLog filter={filter} />}
      {kind === "gold" && <GoldLog filter={filter} />}
      {kind === "itemdays" && <ItemDays filter={filter} />}
      {kind === "golddays" && <GoldDays filter={filter} />}
      {kind === "chat" && <ChatLog filter={filter} />}
    </Page>
  );
}

function Table({ heads, children }: { heads: (string | [text: string, className: string])[]; children: ReactNode }) {
  return (
    <div className="table-responsive">
      <table className="table table-hover">
        <thead>
          <tr>
            {heads.map((head, i) =>
              typeof head === "string" ? (
                <th key={i}>{head}</th>
              ) : (
                <th key={i} className={head[1]}>
                  {head[0]}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

type Filter = { filter: Record<string, string> };
const useLog = <T extends { id: number }>(kind: LogKind, filter: Record<string, string>) =>
  usePages((before) => getLog<T>(kind, { ...filter, before }), [kind, JSON.stringify(filter)]);

function Frame({ log, children }: { log: { rows: unknown[]; loaded: boolean; error: string; button: ReactNode }; children: ReactNode }) {
  return (
    <>
      <Problem text={log.error} />
      {log.loaded && !log.rows.length ? <p>Nothing here.</p> : <Card aria-label="Entries">{children}</Card>}
      {log.button && <div>{log.button}</div>}
    </>
  );
}

function StaffLog({ filter }: Filter) {
  const { matrix } = useStaff();
  const [action, setAction] = useState("");
  const log = useLog<StaffRow>("staff", { ...filter, action });
  return (
    <>
      <div className="line filters">
        <select className="form-select form-select-sm" aria-label="Kind of action" value={action} onChange={(event) => setAction(event.target.value)}>
          <option value="">Every kind of action</option>
          {Object.entries(matrix.permissions)
            .filter(([key]) => !key.endsWith(".view") && key !== "players.private")
            .map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
        </select>
      </div>
      <Frame log={log}>
        <Table heads={["When", "Who", "To whom", "What", "Why"]}>
          {log.rows.map((row) => (
            <tr key={row.id}>
              <td title={row.ip ? `From ${row.ip}` : undefined}>{when(row.created_at)}</td>
              <td>{row.actor_id ? <a href={`#/account/${row.actor_id}`}>{row.actor_name}</a> : <span className="text-body-secondary">command line</span>}</td>
              <td>
                {row.target_type === "character" || row.target_type === "account" ? <a href={`#/${row.target_type}/${row.target_id}`}>{row.target_name}</a> : row.target_name}
              </td>
              <td className="wide">{describe(row.detail) || matrix.permissions[row.action] || row.action}</td>
              <td className="wide">{row.reason}</td>
            </tr>
          ))}
        </Table>
      </Frame>
    </>
  );
}

const Someone = ({ id, name }: { id: number | null; name: string | null }) =>
  id === null ? <span className="text-body-secondary">–</span> : <CharacterLink id={id} name={name} />;

/** Sales on the market have no giver or taker, because the market held the items meanwhile. */
const about = (row: ItemRow, side: "seller" | "buyer") => (row.kind === "MARKETSALE" ? Number(row.detail[side]) || null : null);

/** Several alike from one monster or one sale are one entry. */
const pieces = (row: ItemRow) => (Array.isArray(row.detail.ids) ? row.detail.ids.length : 1);

/** The entries go after some days, and their totals stay. */
const Older = ({ days, filter }: { days: LogKind } & Filter) => (
  <p className="text-body-secondary">
    What players find, buy, sell and use up is here for some days, and after that as{" "}
    <a href={`#/logs/${days}${filter.character ? `?character=${filter.character}` : ""}`}>totals of each day</a>. Everything else stays.
  </p>
);

function ItemLog({ filter }: Filter) {
  const log = useLog<ItemRow>("items", filter);
  return (
    <>
      <Older days="itemdays" filter={filter} />
      <Frame log={log}>
        <Table heads={["When", "Item", ["Quantity", "number"], "How", "From", "To", ""]}>
          {log.rows.map((row) => (
            <tr key={row.id}>
              <td>{when(row.at)}</td>
              <td>
                {row.item && pieces(row) === 1 ? (
                  <a href={`#/logs/items?item=${row.item}`} title="Everything that happened to this stack">
                    {row.name}
                  </a>
                ) : (
                  row.name
                )}
                {row.detail.test === true && <span className="badge text-bg-info">test</span>}
              </td>
              <td className="number" title={pieces(row) > 1 ? `${pieces(row)} stacks alike` : undefined}>
                {number(row.quantity)}
              </td>
              <td>{CAUSES[row.kind] ?? row.kind}</td>
              <td>
                <Someone id={row.from ?? about(row, "seller")} name={row.from_name} />
              </td>
              <td>
                <Someone id={row.to ?? about(row, "buyer")} name={row.to_name} />
              </td>
              <td>
                <a href={`#/logs/gold?operation=${row.operation}`}>Gold</a>
              </td>
            </tr>
          ))}
        </Table>
      </Frame>
    </>
  );
}

function GoldLog({ filter }: Filter) {
  const log = useLog<GoldRow>("gold", filter);
  return (
    <>
      <Older days="golddays" filter={filter} />
      <Frame log={log}>
        <Table heads={["When", "Character", ["Change", "number"], ["Balance", "number"], "Where", "Why", ""]}>
          {log.rows.map((row) => (
            <tr key={row.id}>
              <td>{when(row.at)}</td>
              <td>
                <CharacterLink id={row.character} name={row.name} />
              </td>
              <td className="number">
                {row.delta > 0 ? "+" : ""}
                {number(row.delta)}
              </td>
              <td className="number">{number(row.balance)}</td>
              <td>{row.purse === "BANK" ? "Bank" : "Carried"}</td>
              <td>{CAUSES[row.reason] ?? row.reason}</td>
              <td>
                <a href={`#/logs/items?operation=${row.operation}`}>Items</a>
              </td>
            </tr>
          ))}
        </Table>
      </Frame>
    </>
  );
}

function ItemDays({ filter }: Filter) {
  const log = useLog<ItemDay>("itemdays", filter);
  return (
    <Frame log={log}>
      <Table heads={["Day", "Character", "Item", ["Quantity", "number"], "How"]}>
        {log.rows.map((row) => (
          <tr key={row.id}>
            <td>{row.day}</td>
            <td>
              <CharacterLink id={row.character} name={row.character_name} />
            </td>
            <td>{row.name}</td>
            <td className="number">{number(row.quantity)}</td>
            <td>{CAUSES[row.kind] ?? row.kind}</td>
          </tr>
        ))}
      </Table>
    </Frame>
  );
}

function GoldDays({ filter }: Filter) {
  const log = useLog<GoldDay>("golddays", filter);
  return (
    <Frame log={log}>
      <Table heads={["Day", "Character", ["Received", "number"], ["Paid", "number"], "Why"]}>
        {log.rows.map((row) => (
          <tr key={row.id}>
            <td>{row.day}</td>
            <td>
              <CharacterLink id={row.character} name={row.character_name} />
            </td>
            <td className="number">{number(row.gained)}</td>
            <td className="number">{number(row.paid)}</td>
            <td>{CAUSES[row.reason] ?? row.reason}</td>
          </tr>
        ))}
      </Table>
    </Frame>
  );
}

function ChatLog({ filter }: Filter) {
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQ(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const log = useLog<ChatRow>("chat", { ...filter, q });
  return (
    <>
      <div className="line filters">
        <input
          className="form-control form-control-sm"
          type="search"
          aria-label="Search"
          placeholder="Words that were said"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </div>
      <p className="text-body-secondary">What players say is deleted after 14 days.</p>
      <Frame log={log}>
        <ChatTable rows={log.rows} />
      </Frame>
    </>
  );
}

export function ChatTable({ rows }: { rows: ChatRow[] }) {
  return (
    <Table heads={["When", "Channel", "Who", "What"]}>
      {rows.map((row) => (
        <tr key={row.id}>
          <td>{when(row.at)}</td>
          <td>
            {CHANNELS[row.channel]}
            {row.to && ` to ${row.to}`}
          </td>
          <td>
            <CharacterLink id={row.character} name={row.name} />
          </td>
          <td className="wide">{row.text}</td>
        </tr>
      ))}
    </Table>
  );
}
