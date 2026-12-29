import { type FormEvent, useState } from "react";
import { login, type Session } from "../net/api";
import { Problem } from "./parts";

/** Everything else about accounts, such as a forgotten password, is on the game's own page. */
export function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      onLogin(await login(String(form.get("login")), String(form.get("password"))));
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }
  return (
    <main className="login-page bg-body-secondary">
      <div className="login-box">
        <h1 className="login-logo">
          <b>Aurellia</b> staff
        </h1>
        <div className="card">
          <form className="card-body login-card-body rounded" onSubmit={submit}>
            <p className="login-box-msg">Log in with your staff account</p>
            <Problem text={error} />
            <div className="input-group mb-3">
              <span className="input-group-text">
                <i className="bi bi-person-fill" aria-hidden />
              </span>
              <input name="login" className="form-control" aria-label="Username or email" placeholder="Username or email" autoComplete="username" required autoFocus />
            </div>
            <div className="input-group mb-3">
              <span className="input-group-text">
                <i className="bi bi-lock-fill" aria-hidden />
              </span>
              <input name="password" type="password" className="form-control" aria-label="Password" placeholder="Password" autoComplete="current-password" required />
            </div>
            <button className="btn btn-primary w-100" disabled={busy}>
              Log in
            </button>
            <p className="mt-3 mb-0 text-center">
              <a href="/">Back to the game</a>
            </p>
          </form>
        </div>
      </div>
    </main>
  );
}
