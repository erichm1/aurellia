// The list of all quests, to choose those that the bot is to do.
import { useState } from "react";
import type { GameClient } from "../game/GameClient";
import type { GuideQuest } from "../net/api";
import type { Quest } from "../net/protocol";
import { untilAgain } from "./QuestWindow";
import { useClientEvents } from "./useClient";

const REPEATS = { NEVER: "", DAILY: "Every day", WEEKLY: "Every week", ALWAYS: "Any time" };

/** Where somebody stands with a quest. */
export function standing(quest: GuideQuest, quests: ReadonlyMap<string, Quest>, level: number, all: GuideQuest[], now = Date.now()): string {
  const mine = quests.get(quest.key);
  if (mine?.state === "READY") return "The reward is waiting";
  if (mine?.state === "ACTIVE") return `In progress, step ${mine.stage + 1} of ${quest.stages.length}`;
  if (mine && quest.repeat === "NEVER") return "Done";
  const again = mine && untilAgain(mine, now);
  if (again) return `Again in ${again}`;
  if (quest.level > level) return `Trains until level ${quest.level} first`;
  const before = quest.requires && quests.get(quest.requires)?.state !== "DONE" && all.find(({ key }) => key === quest.requires);
  return before ? `Does “${before.name}” first` : "";
}

export function QuestChoice({ client, chosen, onChange }: { client: GameClient; chosen: string[]; onChange: (keys: string[]) => void }) {
  useClientEvents(client, "quests", "sheet", "atlas");
  const [search, setSearch] = useState("");
  const [finished, setFinished] = useState(false);
  const guide = client.atlas?.guide;
  if (!guide) return <p className="muted">Fetching the quests…</p>;
  const level = client.sheet?.level ?? 1;
  const over = (quest: GuideQuest) => quest.repeat === "NEVER" && client.quests.get(quest.key)?.state === "DONE";
  const words = search.trim().toLowerCase();
  const giver = (quest: GuideQuest) => guide.people.find(({ key }) => key === quest.giver)?.name ?? "";
  const shown = guide.quests
    .filter((quest) => (finished || !over(quest) || chosen.includes(quest.key)) && `${quest.name} ${giver(quest)}`.toLowerCase().includes(words))
    .sort((a, b) => Number(over(a)) - Number(over(b)) || a.level - b.level || a.name.localeCompare(b.name));
  const names = chosen.map((key) => guide.quests.find((quest) => quest.key === key)?.name).filter(Boolean);
  return (
    <fieldset className="quest-choice">
      <legend>Which quests</legend>
      <p>
        {names.length ? `Only ${names.join(", ")}, with everything they take: earlier quests, bosses and dungeons.` : "Every quest you are ready for. Tick those in the list to do only them."}{" "}
        {names.length > 0 && (
          <button className="link" onClick={() => onChange([])}>
            Do every quest
          </button>
        )}
      </p>
      <input type="search" placeholder="Search by quest or person" aria-label="Search quests" value={search} onChange={(event) => setSearch(event.target.value)} />
      <ul className="rows" aria-label="Quests">
        {shown.map((quest) => {
          const about = [`Level ${quest.level}`, giver(quest), REPEATS[quest.repeat]].filter(Boolean).join(" · ");
          const state = standing(quest, client.quests, level, guide.quests);
          return (
            <li key={quest.key} className={over(quest) ? "muted" : ""}>
              <label>
                <input
                  type="checkbox"
                  checked={chosen.includes(quest.key)}
                  disabled={over(quest) && !chosen.includes(quest.key)}
                  onChange={(event) => onChange(event.target.checked ? [...chosen, quest.key] : chosen.filter((key) => key !== quest.key))}
                />
                <span>
                  {quest.name}
                  <small>{about}</small>
                  {state && <small className="standing">{state}</small>}
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {!shown.length && <p className="muted">No quest is called that.</p>}
      <label className="check">
        <input type="checkbox" checked={finished} onChange={(event) => setFinished(event.target.checked)} />
        Show those that are done for good
      </label>
    </fieldset>
  );
}
