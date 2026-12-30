import { type FormEvent, useEffect, useState } from "react";
import { ApiError, forgotPassword, getOnline, login, register, resendVerification, resetPassword, type Session } from "../net/api";

export interface Notice {
  kind: "good" | "bad";
  text: string;
}

type Mode = "login" | "register" | "forgot" | "reset";
const ACTIONS: Record<Mode, string> = { login: "Log in", register: "Create account", forgot: "Send me a link", reset: "Save new password" };

const ASK_MS = 20_000;

/** How many people are in the game now. */
function Online() {
  const [players, setPlayers] = useState<number | null | undefined>(undefined);
  useEffect(() => {
    let here = true;
    const ask = () =>
      getOnline().then(
        (found) => here && setPlayers(found.players),
        () => here && setPlayers(null),
      );
    void ask();
    const timer = setInterval(ask, ASK_MS);
    return () => {
      here = false;
      clearInterval(timer);
    };
  }, []);
  if (players === undefined) return null;
  return (
    <p className={`online ${players === null ? "off" : ""}`} role="status">
      {players === null ? "The world is asleep. Try again in a moment." : `${players.toLocaleString("en")} ${players === 1 ? "player" : "players"} online`}
    </p>
  );
}

interface Props {
  initialNotice: Notice | null;
  /** From the link in a password email. */
  resetToken?: string | null;
  onLogin: (session: Session) => void;
}

export function AuthScreen({ initialNotice, resetToken, onLogin }: Props) {
  const [mode, setMode] = useState<Mode>(resetToken ? "reset" : "login");
  const [notice, setNotice] = useState(initialNotice);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [unverified, setUnverified] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function switchTo(next: Mode) {
    setMode(next);
    setNotice(null);
    setErrors({});
    setUnverified(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const field = (name: string) => String(form.get(name) ?? "");
    setBusy(true);
    setNotice(null);
    setErrors({});
    setUnverified(null);
    try {
      if (mode === "login") {
        onLogin(await login(field("login"), field("password")));
      } else {
        const { detail } = await (mode === "register"
          ? register(field("username"), field("email"), field("password"))
          : mode === "forgot"
            ? forgotPassword(field("login"))
            : resetPassword(resetToken!, field("password")));
        setMode("login");
        setNotice({ kind: "good", text: detail });
      }
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setErrors(error.fields);
      if (!Object.keys(error.fields).length) setNotice({ kind: "bad", text: error.message });
      if (error.code === "email_unverified") setUnverified(field("login"));
    } finally {
      setBusy(false);
    }
  }

  const input = (name: string, label: string, props: React.ComponentProps<"input">) => (
    <label>
      {label}
      <input name={name} required aria-invalid={name in errors} {...props} />
      {errors[name] && <small className="error">{errors[name]}</small>}
    </label>
  );

  const newPassword = (label: string, autoFocus = false) =>
    input("password", `${label} (10 characters or more)`, { type: "password", autoComplete: "new-password", minLength: 10, autoFocus });

  return (
    <main className="screen gate">
      <div className="embers" aria-hidden="true">
        {Array.from({ length: 14 }, (_, i) => (
          <i key={i} />
        ))}
      </div>
      <header>
        <h1>Aurellia</h1>
        <p>The nightmare is waking</p>
      </header>
      <section className="card narrow">
        <div className="tabs">
          <button type="button" aria-pressed={mode === "login"} onClick={() => switchTo("login")}>
            Log in
          </button>
          <button type="button" aria-pressed={mode === "register"} onClick={() => switchTo("register")}>
            Create account
          </button>
        </div>
        {notice && (
          <p className={`notice ${notice.kind}`} role="status">
            {notice.text}
          </p>
        )}
        {unverified && (
          <button
            type="button"
            className="link"
            onClick={async () => {
              try {
                setNotice({ kind: "good", text: (await resendVerification(unverified)).detail });
              } catch (error) {
                setNotice({ kind: "bad", text: (error as Error).message });
              }
            }}
          >
            Send the link again
          </button>
        )}
        <form key={mode} onSubmit={submit}>
          {mode === "forgot" && input("login", "Username or email", { autoComplete: "username", autoFocus: true })}
          {mode === "reset" && newPassword("Your new password", true)}
          {mode === "login" && (
            <>
              {input("login", "Username or email", { autoComplete: "username", autoFocus: true })}
              {input("password", "Password", { type: "password", autoComplete: "current-password" })}
            </>
          )}
          {mode === "register" && (
            <>
              {input("username", "Username", { autoComplete: "username", autoFocus: true, maxLength: 20 })}
              {input("email", "Email", { type: "email", autoComplete: "email" })}
              {newPassword("Password")}
            </>
          )}
          <button className="primary" disabled={busy}>
            {ACTIONS[mode]}
          </button>
        </form>
        {mode === "login" && (
          <button type="button" className="link" onClick={() => switchTo("forgot")}>
            Forgot your password?
          </button>
        )}
      </section>
      <Online />
      <small className="credits">
        Art from the{" "}
        <a href="https://github.com/peonso/opentibia_sprite_pack" target="_blank" rel="noreferrer">
          Open Tibia Sprite Pack
        </a>{" "}
        by its{" "}
        <a href="https://github.com/peonso/opentibia_sprite_pack/blob/master/AUTHORS.md" target="_blank" rel="noreferrer">
          artists
        </a>
        , changed for this game,{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
          CC BY 4.0
        </a>
      </small>
    </main>
  );
}
