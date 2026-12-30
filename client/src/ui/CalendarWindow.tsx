// The events of the server: a month at a glance, and below it what is going on and what comes next.
import { useEffect, useState } from "react";
import { type CalendarEvent, getCalendar } from "../net/api";
import { when } from "./BossWindow";
import { Window } from "./Window";

/** How often to look for changes, while the window is open. */
const REFRESH_MS = 30_000;
const DAY_MS = 86_400_000;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const EFFECTS: Record<string, (times: number) => string> = {
  XP: (times) => `${times}× experience`,
  SKILL: (times) => `${times}× skills`,
  MAGIC: (times) => `${times}× magic`,
  LOOT: (times) => `${times}× loot`,
  RESPAWN: (times) => `Monsters come back ${times}× as fast`,
};
export const effect = ({ kind, multiplier }: CalendarEvent["effects"][number]) => EFFECTS[kind]?.(multiplier) ?? `${kind} ×${multiplier}`;

/** The days that a month is shown with: whole weeks, from Monday to Sunday. */
export function daysOf(year: number, month: number): Date[] {
  const first = (new Date(year, month, 1).getDay() + 6) % 7; // days of the week before the first
  const length = new Date(year, month + 1, 0).getDate();
  return Array.from({ length: Math.ceil((first + length) / 7) * 7 }, (_, i) => new Date(year, month, 1 - first + i));
}

/** The events that go on at some time of a day, by the clock of this computer. */
export function eventsOn(events: CalendarEvent[], day: Date): CalendarEvent[] {
  const from = new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime();
  const to = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1).getTime();
  return events.filter((event) => Date.parse(event.starts_at) < to && Date.parse(event.ends_at) > from);
}

/** What is going on comes first, then what begins next. */
export function coming(events: CalendarEvent[], now: number): { running: CalendarEvent[]; next: CalendarEvent[] } {
  const by = (key: "starts_at" | "ends_at") => (a: CalendarEvent, b: CalendarEvent) => Date.parse(a[key]) - Date.parse(b[key]);
  const left = events.filter((event) => Date.parse(event.ends_at) > now);
  return { running: left.filter((event) => Date.parse(event.starts_at) <= now).sort(by("ends_at")), next: left.filter((event) => Date.parse(event.starts_at) > now).sort(by("starts_at")) };
}

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
const time = (at: string) => new Date(at).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** "in 5:00", "Friday at 18:00", and from a week on "in 12 days". */
function until(at: string, now: number): string {
  const left = Date.parse(at) - now;
  return left < 6 * DAY_MS ? when(Date.parse(at) / 1000, now / 1000) : `in ${Math.round(left / DAY_MS)} days`;
}

function Row({ event, now }: { event: CalendarEvent; now: number }) {
  const [running, over] = [Date.parse(event.starts_at) <= now, Date.parse(event.ends_at) <= now];
  return (
    <li className={over ? "muted" : ""}>
      <span className={`dot ${over ? "over" : running ? "now" : ""}`} />
      <span>
        <strong>{event.name}</strong>
        <small className="under">{event.effects.map(effect).join(", ")}</small>
        <small className="under">
          {time(event.starts_at)} to {time(event.ends_at)}
        </small>
      </span>
      <small className={running && !over ? "good" : ""}>{over ? "Over" : running ? `Ends ${until(event.ends_at, now)}` : `Begins ${until(event.starts_at, now)}`}</small>
    </li>
  );
}

export function CalendarWindow({ onClose }: { onClose: () => void }) {
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [problem, setProblem] = useState("");
  const [now, setNow] = useState(Date.now);
  const [shown, setShown] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [day, setDay] = useState<Date | null>(null);
  useEffect(() => {
    let gone = false;
    const load = () =>
      getCalendar().then(
        (found) => gone || (setEvents(found), setProblem("")),
        (error: Error) => gone || setProblem(error.message),
      );
    void load();
    const loading = setInterval(load, REFRESH_MS);
    const ticking = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      gone = true;
      clearInterval(loading);
      clearInterval(ticking);
    };
  }, []);
  const all = events ?? [];
  const { running, next } = coming(all, now);
  const today = new Date(now);
  const go = (months: number) => {
    setDay(null);
    setShown(new Date(shown.getFullYear(), shown.getMonth() + months, 1));
  };
  const list = (title: string, rows: CalendarEvent[], none: string) => (
    <>
      <h3>{title}</h3>
      <ul className="rows">
        {rows.map((event) => (
          <Row key={`${event.name} ${event.starts_at} ${event.ends_at}`} event={event} now={now} />
        ))}
        {!rows.length && <li className="muted">{none}</li>}
      </ul>
    </>
  );
  return (
    <Window title="Calendar" onClose={onClose} className="calendar">
      <div className="month">
        <button onClick={() => go(-1)} aria-label="The month before">
          ‹
        </button>
        <strong aria-live="polite">{shown.toLocaleDateString("en", { month: "long", year: "numeric" })}</strong>
        <button onClick={() => go(1)} aria-label="The next month">
          ›
        </button>
      </div>
      <div className="days">
        {WEEKDAYS.map((name) => (
          <small key={name}>{name}</small>
        ))}
        {daysOf(shown.getFullYear(), shown.getMonth()).map((date) => {
          const found = eventsOn(all, date);
          const names = found.map(({ name }) => name).join(", ");
          return (
            <button
              key={date.toDateString()}
              className={`${date.getMonth() === shown.getMonth() ? "" : "other"} ${found.length ? "busy" : ""}`}
              aria-current={sameDay(date, today) ? "date" : undefined}
              aria-pressed={!!day && sameDay(date, day)}
              aria-label={`${date.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}${names && `: ${names}`}`}
              title={names || undefined}
              onClick={() => setDay(day && sameDay(date, day) ? null : date)}
            >
              {date.getDate()}
              <span className="dots">
                {found.slice(0, 3).map((event) => (
                  <i key={`${event.name} ${event.starts_at}`} className={`dot ${Date.parse(event.ends_at) <= now ? "over" : Date.parse(event.starts_at) <= now ? "now" : ""}`} />
                ))}
              </span>
            </button>
          );
        })}
      </div>
      {problem && (
        <p className="notice bad" role="alert">
          {problem}
        </p>
      )}
      {!events && !problem && <p className="muted">Loading…</p>}
      {events && day && list(day.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }), eventsOn(all, day), "There is no event on this day.")}
      {events && !day && running.length > 0 && list("Now", running, "")}
      {events && !day && list("Next events", next, "Nothing is planned yet. Look in again later.")}
    </Window>
  );
}
