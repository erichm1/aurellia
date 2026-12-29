import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import type { ChatLine, GameClient } from "../game/GameClient";
import { isTyping } from "../input/keyboard";
import { CHAT_GUILD, CHAT_HELP, CHAT_LOCAL, CHAT_PARTY, CHAT_PRIVATE, CHAT_TRADE, CHAT_WORLD, MAX_CHAT_LENGTH, OFFICER } from "../net/protocol";
import { useClientEvents } from "./useClient";

const MAX_LINES = 300;
/** One tab for each channel. The first shows everything, and talks to those nearby. */
const TABS: [channel: number, name: string, placeholder: string, style: string][] = [
  [CHAT_LOCAL, "All", "Talk to everybody nearby", ""],
  [CHAT_WORLD, "World", "Talk to the whole world", "world"],
  [CHAT_TRADE, "Trade", "What do you buy or sell?", "trading"],
  [CHAT_HELP, "Help", "Ask how something works", "help"],
  [CHAT_PARTY, "Group", "Talk to your group", "group"],
  [CHAT_GUILD, "Guild", "Talk to your guild", "guild"],
  [CHAT_PRIVATE, "Private", "Only they can read it", "private"],
];
const STYLES: Record<string, string> = { ...Object.fromEntries(TABS.map(([channel, , , style]) => [channel, style])), notice: "notice", note: "note" };
const NAMES: Record<string, string> = Object.fromEntries(TABS.slice(1).map(([channel, name]) => [channel, name]));

/** Whether a line belongs on a tab. What the server wants you to know is on all of them. */
export const shows = (tab: number, line: Pick<ChatLine, "channel">) => tab === CHAT_LOCAL || line.channel === tab || line.channel === "notice";

const IGNORED = "ignored players";
const loadIgnored = (): string[] => {
  try {
    const names = JSON.parse(localStorage.getItem(IGNORED) ?? "[]");
    return Array.isArray(names) ? names.map(String) : [];
  } catch {
    return [];
  }
};

interface Props {
  client: GameClient;
  /** Only the tabs are left then. */
  folded: boolean;
  onFold: (folded: boolean) => void;
  onReport: (name: string) => void;
}

export function Chat({ client, folded, onFold, onReport }: Props) {
  useClientEvents(client, "party", "guild");
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [tab, setTab] = useState<number>(CHAT_LOCAL);
  const [unread, setUnread] = useState<number[]>([]);
  const [to, setTo] = useState("");
  const [ignored, setIgnored] = useState(loadIgnored);
  const [person, setPerson] = useState<{ id: number; name: string } | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const recipient = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLOListElement>(null);
  const now = useRef({ tab, ignored }); // the listener outlives renders
  now.current = { tab, ignored };

  const tabs = TABS.filter(([channel]) => (channel !== CHAT_PARTY || client.party) && (channel !== CHAT_GUILD || client.guild.guild));
  const [channel, , placeholder] = tabs.find(([channel]) => channel === tab) ?? tabs[0]; // your group may be gone
  const shown = lines.filter((line) => shows(channel, line));

  useEffect(
    () =>
      client.on("chat", (line) => {
        const mine = line.id === client.me.info.id;
        if (line.name && !mine && now.current.ignored.includes(line.name)) return;
        setLines((old) => [...old, line].slice(-MAX_LINES));
        if (line.channel === CHAT_PRIVATE && !mine) setTo((old) => old || line.name!);
        if (typeof line.channel === "number" && !shows(now.current.tab, line)) setUnread((old) => [...new Set([...old, line.channel as number])]);
      }),
    [client],
  );

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [lines, channel, folded]);

  useEffect(() => {
    const open = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Enter" || isTyping(event.target) || event.target instanceof HTMLButtonElement) return;
      event.preventDefault();
      onFold(false);
      setTimeout(() => input.current?.focus()); // it may only now appear
    };
    window.addEventListener("keydown", open);
    return () => window.removeEventListener("keydown", open);
  }, []);

  function choose(next: number) {
    setTab(next);
    setUnread(next === CHAT_LOCAL ? [] : unread.filter((other) => other !== next));
    setPerson(null);
    if (folded) onFold(false);
  }

  function ignore(names: string[]) {
    setIgnored(names);
    localStorage.setItem(IGNORED, JSON.stringify(names));
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return; // choosing a character in an input method
    const box = event.currentTarget;
    if (event.key === "Enter") {
      event.stopPropagation(); // the same key press must not reopen the box
      if (box.value.trim() && channel === CHAT_PRIVATE && !box.value.startsWith("/")) {
        if (!to.trim()) return recipient.current?.focus();
        client.whisper(to, box.value);
      } else if (box.value.trim()) client.chat(channel === CHAT_PRIVATE ? CHAT_LOCAL : channel, box.value);
      box.value = "";
      box.blur();
    } else if (event.key === "Escape") box.blur();
  }

  const choices: [label: string, act: () => void][] = person
    ? [
        [
          "Message",
          () => {
            setTo(person.name);
            choose(CHAT_PRIVATE);
            setTimeout(() => input.current?.focus());
          },
        ],
        ...(client.others.has(person.id) ? [["Invite to group", () => client.askToGroup(person.id)] as [string, () => void]] : []),
        ...((client.guild.guild?.rank ?? 0) >= OFFICER ? [["Invite to guild", () => client.guildAct("invite", person.name)] as [string, () => void]] : []),
        ["Ignore", () => ignore([...ignored, person.name])],
        ["Report", () => onReport(person.name)],
      ]
    : [];

  return (
    <div className={`chat ${folded ? "folded" : ""}`} data-tour="chat">
      <div className="channels" role="tablist" aria-label="Channels">
        {tabs.map(([key, name]) => (
          <button key={key} role="tab" aria-selected={key === channel} onClick={() => choose(key)}>
            {name}
            {unread.includes(key) && <span className="unread" aria-label="new" />}
          </button>
        ))}
        <button className="fold" onClick={() => onFold(!folded)} aria-expanded={!folded} title={folded ? "Unfold the chat" : "Fold the chat"} aria-label={folded ? "Unfold the chat" : "Fold the chat"}>
          {folded ? "+" : "−"}
        </button>
      </div>
      <ol ref={log} aria-live="polite">
        {shown.map((line) => {
          const mine = line.id === client.me.info.id;
          return (
            <li key={line.key} className={STYLES[line.channel]}>
              {channel === CHAT_LOCAL && NAMES[line.channel] && <small>{NAMES[line.channel]} </small>}
              {line.title && <span className="title">{line.title} </span>}
              {line.name &&
                (mine ? (
                  <b>{line.to ? `To ${line.to}` : line.name}: </b>
                ) : (
                  <button className="speaker" aria-expanded={person?.id === line.id} onClick={() => setPerson(person?.id === line.id ? null : { id: line.id!, name: line.name! })}>
                    {line.name}:{" "}
                  </button>
                ))}
              {line.text}
            </li>
          );
        })}
      </ol>
      {person && (
        <div className="buttons" role="group" aria-label={person.name}>
          <strong>{person.name}</strong>
          {choices.map(([label, act]) => (
            <button
              key={label}
              onClick={() => {
                setPerson(null);
                act();
              }}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {channel === CHAT_PRIVATE && ignored.length > 0 && (
        <div className="buttons">
          <small>You ignore</small>
          {ignored.map((name) => (
            <button key={name} title={`Stop ignoring ${name}`} onClick={() => ignore(ignored.filter((other) => other !== name))}>
              {name} ×
            </button>
          ))}
        </div>
      )}
      <div className="chat-input">
        {channel === CHAT_PRIVATE && (
          <input
            ref={recipient}
            className="to"
            value={to}
            maxLength={20}
            placeholder="To whom"
            aria-label="To whom"
            onChange={(event) => setTo(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter") return;
              event.stopPropagation();
              input.current?.focus();
            }}
          />
        )}
        <input ref={input} maxLength={MAX_CHAT_LENGTH} placeholder={placeholder} onKeyDown={onKeyDown} aria-label="Chat message" />
      </div>
    </div>
  );
}
