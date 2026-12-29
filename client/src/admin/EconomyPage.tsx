import type { ReactNode } from "react";
import { getEconomy } from "./api";
import { Card, CharacterLink, InfoTile, Page, Problem, useLoad, Waiting } from "./parts";
import { CAUSES, number } from "./words";

export function EconomyPage() {
  const { data, error, reload } = useLoad(getEconomy, []);
  if (!data) return <Waiting error={error} hint="The first check goes through every log there is, which can take a few seconds." />;
  const flows = Object.entries(data.flows).sort(([, a], [, b]) => b[0] + b[1] - a[0] - a[1]);
  const fine = data.problems.length === 0;
  return (
    <Page
      title="Economy"
      tools={
        <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
          Check again
        </button>
      }
    >
      <Problem text={error} />
      <div className="tiles">
        <InfoTile tone={fine ? "success" : "danger"} icon={fine ? "check-lg" : "exclamation-lg"} value={fine ? "Yes" : "No"} label="Adds up" />
        <InfoTile tone="warning" icon="coin" value={number(data.gold)} label="Gold players carry" />
        <InfoTile tone="primary" icon="bank" value={number(data.bank)} label="Gold in the bank" />
        <InfoTile tone="secondary" icon="cpu" value={number(data.cpu_gold)} label="Gold of computers" hint="Carried and in the bank by the computer players" />
        <InfoTile tone="info" icon="box-seam" value={number(data.items)} label="Stacks of items" />
      </div>
      <Card title="Does everything add up?" icon="clipboard-check">
        {fine ? (
          <p className="alert alert-success">Yes. Every item and every coin of the players can be explained by the logs.</p>
        ) : (
          <>
            <p className="alert alert-danger">No. The logs cannot explain what these characters own. It may be a duplication bug, or a change made directly in the database.</p>
            <Rows heads={["Character", "What", "Too much"]}>
              {data.problems.map((problem, i) => (
                <tr key={i}>
                  <td>
                    <CharacterLink id={problem.character} name={problem.name} />
                  </td>
                  <td>{problem.what}</td>
                  <td className="number">{number(problem.extra)}</td>
                </tr>
              ))}
            </Rows>
          </>
        )}
        <p className="text-body-secondary">Computer players are not part of this check, because what they find and sell is not written into the logs.</p>
      </Card>
      <div className="columns flows">
        <Card title="Gold in the last 24 hours" icon="arrow-left-right">
          <Rows heads={["Reason", "Received", "Paid"]}>
            {flows.map(([reason, [earned, spent]]) => (
              <tr key={reason}>
                <td>{CAUSES[reason] ?? reason}</td>
                <td className="number">{number(earned)}</td>
                <td className="number">{number(spent)}</td>
              </tr>
            ))}
          </Rows>
        </Card>
        <Card title="Earned most in 24 hours" icon="graph-up-arrow">
          <Rows heads={["Character", "Changes", "Gold"]}>
            {data.earners.map((row) => (
              <tr key={row.character}>
                <td>
                  <CharacterLink id={row.character} name={row.name} />
                </td>
                <td className="number">{number(row.times)}</td>
                <td className="number">{number(row.gained)}</td>
              </tr>
            ))}
          </Rows>
        </Card>
        <Card title="Richest" icon="gem">
          <Rows heads={["Character", "Gold"]}>
            {data.richest.map((row) => (
              <tr key={row.character}>
                <td>
                  <CharacterLink id={row.character} name={row.name} />
                  {row.cpu && <span className="badge text-bg-secondary">computer</span>}
                </td>
                <td className="number">{number(row.total)}</td>
              </tr>
            ))}
          </Rows>
        </Card>
      </div>
    </Page>
  );
}

function Rows({ heads, children }: { heads: string[]; children: ReactNode[] }) {
  if (!children.length) return <p className="text-body-secondary">Nothing yet.</p>;
  return (
    <div className="table-responsive">
      <table className="table table-hover">
        <thead>
          <tr>
            {heads.map((head, i) => (
              <th key={head} className={i > 0 && head !== "What" ? "number" : ""}>
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
