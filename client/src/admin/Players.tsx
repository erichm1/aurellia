import { useEffect, useState } from "react";
import { type Account, type AccountRow, findAccounts, getAccount, liftPunishment, punish, type Punishment, type PunishmentKind, setRoles } from "./api";
import { Ask, Card, CharacterLine, Page, Problem, useLoad, useStaff, Waiting } from "./parts";
import { PUNISHMENTS, when } from "./words";

const FILTERS = { "": "Everybody", online: "In the game", punished: "Punished", staff: "Staff" };

export function Players() {
  const { may } = useStaff();
  const [typed, setTyped] = useState("");
  const [text, setText] = useState("");
  const [only, setOnly] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setText(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const { data, error } = useLoad(() => findAccounts(text, only), [text, only]);
  return (
    <Page title="Players">
      <div className="line filters">
        <input
          className="form-control form-control-sm"
          type="search"
          autoFocus
          aria-label="Search"
          placeholder={`Character, username${may("players.private") ? " or email" : ""}`}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
        <select className="form-select form-select-sm" aria-label="Show" value={only} onChange={(event) => setOnly(event.target.value)}>
          {Object.entries(FILTERS).map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <Problem text={error} />
      {data?.length === 0 && <p>Nobody matches.</p>}
      {!!data?.length && (
        <Card aria-label="Accounts">
          <div className="table-responsive">
            <table className="table table-hover">
              <thead>
                <tr>
                  <th>Account</th>
                  <th>Characters</th>
                  <th>Last login</th>
                </tr>
              </thead>
              <tbody>
                {data.map((row) => (
                  <Row key={row.id} row={row} />
                ))}
              </tbody>
            </table>
          </div>
          {data.length === 50 && <p className="text-body-secondary">Only the 50 most recent are shown. Search to find others.</p>}
        </Card>
      )}
    </Page>
  );
}

function Row({ row }: { row: AccountRow }) {
  const { matrix } = useStaff();
  return (
    <tr>
      <td>
        <a href={`#/account/${row.id}`}>{row.username}</a>
        {row.roles.map((role) => (
          <span key={role} className="badge text-bg-info">
            {matrix.roles[role]?.name ?? role}
          </span>
        ))}
        {row.punished.map((kind) => (
          <span key={kind} className="badge text-bg-danger">
            {PUNISHMENTS[kind as PunishmentKind]}
          </span>
        ))}
      </td>
      <td>
        {row.characters.map((character) => (
          <div key={character.id}>
            <CharacterLine character={character} />
          </div>
        ))}
      </td>
      <td>{when(row.last_login)}</td>
    </tr>
  );
}

export function AccountPage({ id }: { id: number }) {
  const { matrix, may } = useStaff();
  const { data, error, reload } = useLoad(() => getAccount(id), [id]);
  if (!data) return <Waiting error={error} />;
  const below = matrix.rank > data.rank;
  const active = data.punishments.filter((p) => p.active);
  return (
    <Page
      title={
        <>
          {data.username}
          {data.roles.map((role) => (
            <span key={role} className="badge text-bg-info">
              {matrix.roles[role]?.name ?? role}
            </span>
          ))}
          {active.map((p) => (
            <span key={p.id} className="badge text-bg-danger">
              {PUNISHMENTS[p.kind]}
            </span>
          ))}
        </>
      }
      tools={
        <>
          {below && may("roles.manage") && <Roles account={data} onDone={reload} />}
          {below && may("players.punish") && <Punish account={data} onDone={reload} />}
          {may("logs.view") && (
            <a className="btn btn-sm btn-outline-secondary" href={`#/logs/staff?account=${id}`}>
              Staff log
            </a>
          )}
        </>
      }
    >
      <Problem text={error} />
      {!below && id !== matrix.account && <p className="text-body-secondary">Their rank is not below yours, so you can look but not change anything.</p>}
      <Card title="Account" icon="person-vcard">
        <dl className="facts">
          <div>
            <dt>Registered</dt>
            <dd>{when(data.created_at)}</dd>
          </div>
          <div>
            <dt>Last login</dt>
            <dd>{when(data.last_login)}</dd>
          </div>
          {data.email && (
            <div>
              <dt>Email{data.verified ? "" : " (not confirmed)"}</dt>
              <dd>{data.email}</dd>
            </div>
          )}
        </dl>
      </Card>
      <Card title="Characters" icon="people-fill">
        {data.characters.length === 0 && <p className="text-body-secondary">None yet.</p>}
        {data.characters.map((character) => (
          <p key={character.id} className="tight">
            <CharacterLine character={character} />
          </p>
        ))}
      </Card>
      <Card title="Bans, mutes and jail" icon="slash-circle">
        {data.punishments.length === 0 && <p className="text-body-secondary">None so far.</p>}
        {data.punishments.length > 0 && <History punishments={data.punishments} mayLift={below && may("players.punish")} onDone={reload} />}
      </Card>
      {data.logins && (
        <Card title="Logins" icon="box-arrow-in-right">
          {!!data.same_address?.length && (
            <p>
              From the same address:{" "}
              {data.same_address.map((other, i) => (
                <span key={other.id}>
                  {i > 0 && ", "}
                  <a href={`#/account/${other.id}`}>{other.username}</a>
                </span>
              ))}
            </p>
          )}
          <div className="table-responsive short">
            <table className="table table-hover">
              <tbody>
                {data.logins.map((login, i) => (
                  <tr key={i}>
                    <td>{when(login.at)}</td>
                    <td>{login.ip}</td>
                    <td>{login.succeeded ? "" : <span className="badge text-bg-danger">wrong password</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </Page>
  );
}

function History({ punishments, mayLift, onDone }: { punishments: Punishment[]; mayLift: boolean; onDone: () => void }) {
  return (
    <div className="table-responsive">
      <table className="table table-hover">
        <thead>
          <tr>
            <th>What</th>
            <th>Why</th>
            <th>From</th>
            <th>Until</th>
            <th>By</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {punishments.map((p) => (
            <tr key={p.id} className={p.active ? "" : "past"}>
              <td>{PUNISHMENTS[p.kind]}</td>
              <td className="wide">{p.reason}</td>
              <td>{when(p.created_at)}</td>
              <td>{p.lifted_at ? `ended ${when(p.lifted_at)} by ${p.lifted_by ?? "somebody"}` : p.expires_at ? when(p.expires_at) : "for good"}</td>
              <td>{p.by ?? "somebody"}</td>
              <td>
                {p.active && mayLift && (
                  <Ask label="End" title={`${PUNISHMENTS[p.kind]}: end it now?`} confirm="End it" onSend={(_, reason) => liftPunishment(p.id, reason)} onDone={onDone} />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const LENGTHS = { 10: "10 minutes", 60: "1 hour", 360: "6 hours", 1440: "1 day", 4320: "3 days", 10080: "1 week", 43200: "30 days", "": "For good" };

export function Punish({ account, onDone }: { account: Pick<Account, "id" | "username">; onDone: () => void }) {
  return (
    <Ask
      label="Punish"
      className="btn-outline-danger"
      title={`Punish ${account.username}`}
      confirm="Do it"
      onDone={onDone}
      onSend={(form, reason) => {
        const minutes = String(form.get("minutes"));
        return punish(account.id, form.get("kind") as PunishmentKind, minutes ? Number(minutes) : null, reason);
      }}
    >
      <label>
        What
        <select className="form-select form-select-sm" name="kind" defaultValue="MUTE">
          <option value="MUTE">Mute: they cannot talk</option>
          <option value="JAIL">Jail: they cannot leave a cell</option>
          <option value="BAN">Ban: they cannot log in</option>
        </select>
      </label>
      <label>
        For how long
        <select className="form-select form-select-sm" name="minutes" defaultValue="60">
          {Object.entries(LENGTHS).map(([minutes, name]) => (
            <option key={minutes} value={minutes}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="text-body-secondary">It counts for all their characters, and they will read the reason.</p>
    </Ask>
  );
}

function Roles({ account, onDone }: { account: Account; onDone: () => void }) {
  const { matrix } = useStaff();
  const roles = Object.entries(matrix.roles).filter(([, role]) => role.rank < matrix.rank);
  return (
    <Ask
      label="Roles"
      title={`Roles of ${account.username}`}
      confirm="Save"
      onDone={onDone}
      onSend={(form, reason) => setRoles(account.id, form.getAll("role").map(String), reason)}
    >
      {roles.map(([key, role]) => (
        <label key={key} className="check role">
          <input className="form-check-input" type="checkbox" name="role" value={key} defaultChecked={account.roles.includes(key)} />
          <span>
            {role.name}
            <small className="text-body-secondary">{role.permissions.map((permission) => matrix.permissions[permission]).join(" · ")}</small>
          </span>
        </label>
      ))}
    </Ask>
  );
}
