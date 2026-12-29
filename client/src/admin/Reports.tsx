import { useState } from "react";
import { getReportChat, getReports, handleReport, type Report } from "./api";
import { ChatTable } from "./Logs";
import { Ask, CharacterLink, Page, Problem, useLoad, usePages, useStaff } from "./parts";
import { Punish } from "./Players";
import { when } from "./words";

const STATUS = { OPEN: "Open", ESCALATED: "For a game master", CLOSED: "Closed" };

export function Reports({ onCount }: { onCount: (open: number) => void }) {
  const [closed, setClosed] = useState(false);
  const { rows, loaded, error, button, reload } = usePages(
    async (before) => {
      const { open, reports } = await getReports(closed, before);
      onCount(open);
      return { rows: reports, more: reports.length === 50 };
    },
    [closed],
  );
  return (
    <Page
      title="Reports"
      tools={
        <>
          <label className="check">
            <input className="form-check-input" type="checkbox" checked={closed} onChange={(event) => setClosed(event.target.checked)} />
            Show closed ones
          </label>
        </>
      }
    >
      <Problem text={error} />
      {loaded && rows.length === 0 && <p>{closed ? "None were closed yet." : "Nothing to do. Players can report somebody from the game."}</p>}
      {rows.map((report) => (
        <Entry key={report.id} report={report} onDone={reload} />
      ))}
      {button && <div>{button}</div>}
    </Page>
  );
}

function Entry({ report, onDone }: { report: Report; onDone: () => void }) {
  const { may } = useStaff();
  const [open, setOpen] = useState(false);
  return (
    <article className="card card-body">
      <header>
        <strong>
          <CharacterLink {...report.target} />
        </strong>
        {report.status !== "OPEN" && <span className="badge text-bg-secondary">{STATUS[report.status]}</span>}
        <small className="text-body-secondary">
          reported by <CharacterLink {...report.reporter} />, {when(report.created_at)}
        </small>
      </header>
      <p>{report.body}</p>
      {report.answer && (
        <p className="text-body-secondary">
          {report.handled_by}: {report.answer}
        </p>
      )}
      <div className="buttons">
        <button className="btn btn-sm btn-outline-secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide the chat" : "What was said"}
        </button>
        {may("players.punish") && <Punish account={{ id: report.target.account, username: report.target.name }} onDone={() => undefined} />}
        {report.status === "OPEN" && !may("players.punish") && <Handle label="Pass to a game master" report={report} status="ESCALATED" onDone={onDone} />}
        {report.status !== "CLOSED" ? (
          <Handle label="Close" report={report} status="CLOSED" onDone={onDone} />
        ) : (
          <Handle label="Open again" report={report} status="OPEN" onDone={onDone} />
        )}
      </div>
      {open && <Said id={report.id} />}
    </article>
  );
}

function Handle({ label, report, status, onDone }: { label: string; report: Report; status: Report["status"]; onDone: () => void }) {
  return (
    <Ask
      label={label}
      title={`${label}: report about ${report.target.name}`}
      confirm={label}
      reason={false}
      onDone={onDone}
      onSend={(form) => handleReport(report.id, status, String(form.get("answer")))}
    >
      <label>
        What you did or found (only staff see this)
        <input className="form-control form-control-sm" name="answer" maxLength={300} defaultValue={report.answer} autoComplete="off" />
      </label>
    </Ask>
  );
}

function Said({ id }: { id: number }) {
  const { data, error } = useLoad(() => getReportChat(id), [id]);
  if (error) return <Problem text={error} />;
  if (!data) return <p>Loading…</p>;
  return data.length ? <ChatTable rows={data} /> : <p className="text-body-secondary">Neither of them said anything around that time.</p>;
}
