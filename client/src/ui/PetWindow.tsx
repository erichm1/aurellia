import type { GameClient } from "../game/GameClient";
import { itemName, TipIcon } from "./items";
import { LookView } from "./LookView";
import { enchantEffect, STAGES } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { affordable, Price } from "./WorkshopParts";

/** Your pets: one can walk beside you and one can carry you. */
export function PetWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "pets", "items");
  const { workshop, pets } = client;
  const known = workshop?.pets ?? [];
  const left = known.filter(({ key }) => !pets.some((pet) => pet[0] === key));
  return (
    <Window title="Pets" onClose={onClose}>
      <p>
        <small>One of them can walk beside you and one can carry you. Both learn from your fights, and their bonuses grow with them.</small>
      </p>
      <ul className="pets">
        {pets.map(([key, stage, level, percent, active, bonuses]) => {
          const kind = known.find((pet) => pet.key === key);
          if (!kind || !workshop) return null;
          const step = workshop.evolution.pets[stage];
          const grown = level >= kind.most_level;
          return (
            <li key={key} className={active ? "active" : ""} aria-label={kind.name}>
              <LookView look={kind.look} walking={active} />
              <div>
                <strong>
                  {stage === 3 ? `Awakened ${kind.name}` : stage ? `${kind.name} ${STAGES[stage]}` : kind.name}
                </strong>
                <small>
                  Level {level} of {kind.most_level}
                </small>
                {!grown && <progress value={percent} max={100} aria-label={`To level ${level + 1}`} />}
                <ul className="better">
                  {bonuses.map(([effect, target, value]) => (
                    <li key={effect + target}>{enchantEffect({ effect: effect as "CRIT", target }, value)}</li>
                  ))}
                </ul>
                {grown && step && (
                  <div className="deal">
                    <p>It can evolve. It starts again from level 1, but is worth {step.power}% more than at first from then on.</p>
                    <Price client={client} gold={step.gold} items={step.items} />
                    <button disabled={!affordable(client, step.gold, step.items)} onClick={() => client.petAct("evolve", key)}>
                      Evolve
                    </button>
                  </div>
                )}
              </div>
              <button className={active ? "" : "primary"} onClick={() => client.petAct("call", key)}>
                {active ? (kind.mount ? "Get off" : "Send away") : kind.mount ? "Ride" : "Take along"}
              </button>
            </li>
          );
        })}
      </ul>
      {left.length > 0 && (
        <>
          <h3>Still out there</h3>
          <p>
            <small>Each is won over with something special. Creatures drop such things, and some people sell them.</small>
          </p>
          <ul className="wanted">
            {left.map((pet) => (
              <li key={pet.key}>
                <TipIcon client={client} itemKey={pet.item} /> {pet.name} <small>{itemName(client, pet.item)}</small>
              </li>
            ))}
          </ul>
        </>
      )}
    </Window>
  );
}
