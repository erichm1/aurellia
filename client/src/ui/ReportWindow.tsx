import { type FormEvent, useState } from "react";
import { type ApiError, type Character, report } from "../net/api";
import { Window } from "./Window";

/** Asks staff to look at what somebody did. */
export function ReportWindow({ character, name, onClose }: { character: Character; name: string; onClose: () => void }) {
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      const { detail } = await report(character.id, String(form.get("name")), String(form.get("body")));
      setMessage({ good: true, text: detail });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setBusy(false);
  }

  return (
    <Window title="Report a player" onClose={onClose} className="small">
      {message?.good ? (
        <p className="notice good" role="status">
          {message.text}
        </p>
      ) : (
        <form className="report" onSubmit={submit}>
          <label>
            Who
            <input name="name" required defaultValue={name} maxLength={20} autoComplete="off" />
          </label>
          <label>
            What happened
            <textarea name="body" required minLength={5} maxLength={500} rows={5} autoFocus />
          </label>
          <small>Staff also see what both of you said in the chat around this time.</small>
          {message && (
            <p className="notice bad" role="alert">
              {message.text}
            </p>
          )}
          <button className="primary" disabled={busy}>
            Send report
          </button>
        </form>
      )}
    </Window>
  );
}
