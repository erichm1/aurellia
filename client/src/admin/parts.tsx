import { createContext, type DependencyList, type FormEvent, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError } from "../net/api";
import type { Brief, Matrix } from "./api";

/** Who is using the panel, and what they may do. */
export const Staff = createContext<{ matrix: Matrix; may: (permission: string) => boolean }>(null!);
export const useStaff = () => useContext(Staff);

/** Loads something, again when `deps` change, and every `every` ms while the page is in view. */
export function useLoad<T>(load: () => Promise<T>, deps: DependencyList, every?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const newest = useRef(0);
  const reload = useCallback(async () => {
    const mine = ++newest.current;
    try {
      const loaded = await load();
      if (mine !== newest.current) return; // something newer is on its way
      setData(loaded);
      setError("");
    } catch (reason) {
      if (mine === newest.current) setError((reason as Error).message);
    }
  }, deps);
  useEffect(() => {
    void reload();
    const timer = every && setInterval(() => document.visibilityState === "visible" && void reload(), every);
    return () => {
      newest.current++;
      if (timer) clearInterval(timer);
    };
  }, [reload, every]);
  return { data, error, reload };
}

export const Problem = ({ text }: { text: string }) =>
  text ? (
    <p className="alert alert-danger" role="alert">
      <i className="bi bi-exclamation-triangle-fill me-2" aria-hidden />
      {text}
    </p>
  ) : null;

export const Icon = ({ name }: { name: string }) => <i className={`bi bi-${name}`} aria-hidden />;

/** One page of the panel: its heading, what can be done here, and what it shows. */
export function Page({ title, tools, children }: { title: ReactNode; tools?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="app-content-header">
        <div className="container-fluid page-head">
          <h1>{title}</h1>
          {tools && <div className="buttons">{tools}</div>}
        </div>
      </div>
      <div className="app-content">
        <div className="container-fluid page">{children}</div>
      </div>
    </>
  );
}

/** Until a page has something to show. */
export function Waiting({ error, hint }: { error: string; hint?: string }) {
  return (
    <Page title={error ? "That did not work" : "Loading…"}>
      <Problem text={error} />
      {!error && hint && <p className="text-body-secondary">{hint}</p>}
    </Page>
  );
}

export function Card({ title, icon, tools, children, ...rest }: { title?: ReactNode; icon?: string; tools?: ReactNode; children: ReactNode; "aria-label"?: string }) {
  return (
    <section className="card" {...rest}>
      {title && (
        <header className="card-header">
          <h2 className="card-title">
            {icon && <i className={`bi bi-${icon} me-2 text-body-secondary`} aria-hidden />}
            {title}
          </h2>
          {tools && <div className="card-tools">{tools}</div>}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  );
}

/** One entry of a `<dl className="facts">`. */
export const Fact = ({ name, hint, children }: { name: ReactNode; hint?: string; children: ReactNode }) => (
  <div>
    <dt title={hint}>{name}</dt>
    <dd>{children}</dd>
  </div>
);

/** A number that should be seen at once. */
export function Tile({ tone, icon, value, label, more }: { tone: string; icon: string; value: ReactNode; label: string; more?: [text: string, href: string] }) {
  return (
    <div className={`small-box text-bg-${tone}`}>
      <div className="inner">
        <h3>{value}</h3>
        <p>{label}</p>
      </div>
      <i className={`small-box-icon bi bi-${icon}`} aria-hidden />
      {more && (
        <a href={more[1]} className="small-box-footer link-underline-opacity-0 text-reset">
          {more[0]} <Icon name="arrow-right-circle" />
        </a>
      )}
    </div>
  );
}

export function InfoTile({ tone, icon, value, label, hint }: { tone: string; icon: string; value: ReactNode; label: string; hint?: string }) {
  return (
    <div className="info-box" title={hint}>
      <span className={`info-box-icon text-bg-${tone} shadow-sm`}>
        <Icon name={icon} />
      </span>
      <div className="info-box-content">
        <span className="info-box-text">{label}</span>
        <span className="info-box-number">{value}</span>
      </div>
    </div>
  );
}

interface AskProps {
  /** On the button that opens it. */
  label: string;
  title: string;
  children?: ReactNode;
  /** Whether to ask why. It goes into the staff log. */
  reason?: boolean;
  confirm?: string;
  onSend: (form: FormData, reason: string) => Promise<unknown>;
  onDone: () => void;
  className?: string;
}

/** A button that asks for the details, and for a reason, before it does anything. */
export function Ask({ label, title, children, reason = true, confirm = label, onSend, onDone, className }: AskProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) dialog.current?.showModal();
  }, [open]);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await onSend(form, String(form.get("reason") ?? "").trim());
      setOpen(false);
      onDone();
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        className={`btn btn-sm ${className ?? "btn-outline-secondary"}`}
        onClick={() => {
          setError("");
          setOpen(true);
        }}
      >
        {label}
      </button>
      {open && (
        <dialog ref={dialog} className="card" onClose={() => setOpen(false)}>
          <form onSubmit={send}>
            <header className="card-header">
              <h2 className="card-title">{title}</h2>
            </header>
            <div className="card-body">
              {children}
              {reason && (
                <label>
                  Reason
                  <input className="form-control form-control-sm" name="reason" required minLength={3} maxLength={300} autoComplete="off" />
                </label>
              )}
              <Problem text={error} />
            </div>
            <footer className="card-footer">
              <button className="btn btn-sm btn-outline-secondary" type="button" onClick={() => setOpen(false)}>
                Cancel
              </button>
              <button className="btn btn-sm btn-primary" disabled={busy}>
                {confirm}
              </button>
            </footer>
          </form>
        </dialog>
      )}
    </>
  );
}

export function CharacterLink({ id, name }: { id: number; name: string | null }) {
  return <a href={`#/character/${id}`}>{name ?? `Character ${id}`}</a>;
}

export function CharacterLine({ character }: { character: Brief }) {
  const { matrix } = useStaff();
  return (
    <>
      <CharacterLink id={character.id} name={character.name} />{" "}
      <small className="text-body-secondary">
        {character.level} {matrix.classes[character.class] ?? character.class}
      </small>
      {character.online && <span className="badge text-bg-success">online</span>}
      {character.deleted && <span className="badge text-bg-secondary">deleted</span>}
    </>
  );
}

/** Loads further back each time you ask. */
export function usePages<T extends { id: number }>(load: (before?: number) => Promise<{ rows: T[]; more: boolean }>, deps: DependencyList) {
  const first = useLoad(() => load(), deps);
  const [older, setOlder] = useState<{ rows: T[]; more: boolean }>({ rows: [], more: true });
  const [error, setError] = useState("");
  useEffect(() => setOlder({ rows: [], more: true }), [first.data]);
  const rows = [...(first.data?.rows ?? []), ...older.rows];
  const more = first.data?.more && older.more;
  const button = more && (
    <button
      className="btn btn-sm btn-outline-secondary"
      onClick={async () => {
        const from = first.data;
        try {
          const next = await load(rows.at(-1)!.id);
          if (from === first.data) setOlder((old) => ({ rows: [...old.rows, ...next.rows], more: next.more }));
          setError("");
        } catch (problem) {
          setError((problem as Error).message);
        }
      }}
    >
      Show older
    </button>
  );
  return { rows, loaded: first.data !== null, error: first.error || error, button, reload: first.reload };
}
