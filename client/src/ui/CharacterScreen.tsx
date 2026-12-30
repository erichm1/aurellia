import { type FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  changeOutfit,
  type Character,
  createCharacter,
  deleteCharacter,
  listCharacters,
  listVocations,
  type Vocation,
} from "../net/api";
import type { Look } from "../game/worldmap";
import { ask } from "./ask";
import { LookView } from "./LookView";
import { OutfitPicker } from "./OutfitPicker";

interface Props {
  username: string;
  onPlay: (character: Character) => void;
  onLogout: () => void;
  staff: boolean;
}

const dressed = ({ outfit, vocation, worn }: Character): Look => ({ ...(outfit ?? vocation.look), ...(Object.keys(worn ?? {}).length > 0 && { worn }) });

export function CharacterScreen({ username, onPlay, onLogout, staff }: Props) {
  const [characters, setCharacters] = useState<Character[] | null>(null);
  const [vocations, setVocations] = useState<Vocation[]>([]);
  const [creating, setCreating] = useState(false);
  const [chosen, setChosen] = useState(0); // class of the new character
  const [outfit, setOutfit] = useState<Look | null>(null);
  const [dressing, setDressing] = useState<Character | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([listCharacters(), listVocations()]).then(
      ([mine, all]) => {
        setCharacters(mine);
        setVocations(all);
        setChosen(all[0]?.id ?? 0);
        setCreating(mine.length === 0);
      },
      (reason: Error) => setError(reason.message),
    );
  }, []);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    try {
      const made = await createCharacter(String(form.get("name")).trim(), chosen, outfit);
      setCharacters([...(characters ?? []), made]);
      setCreating(false);
      setOutfit(null);
    } catch (reason) {
      setError((reason as ApiError).message);
    }
  }

  async function dress(character: Character) {
    try {
      const changed = await changeOutfit(character.id, outfit);
      setCharacters((characters ?? []).map((c) => (c.id === changed.id ? changed : c)));
      setDressing(null);
      setOutfit(null);
      setError("");
    } catch (reason) {
      setError((reason as ApiError).message);
    }
  }

  async function remove(character: Character) {
    if ((await ask(`This deletes ${character.name} for good. Type the name to confirm.`, "Delete")) !== character.name) return;
    try {
      await deleteCharacter(character.id);
      setCharacters((characters ?? []).filter((c) => c !== character));
      setError("");
    } catch (reason) {
      setError((reason as ApiError).message);
    }
  }

  return (
    <main className="screen">
      <header className="account">
        <h1>Choose your character</h1>
        <span>
          {username} {staff && (
            <a className="button" href="/admin.html">
              Staff panel
            </a>
          )}{" "}
          <button onClick={onLogout}>Log out</button>
        </span>
      </header>
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
      {dressing && (
        <section className="card">
          <h2>What {dressing.name} wears</h2>
          <OutfitPicker value={outfit} classLook={dressing.vocation.look} onChange={setOutfit} />
          <div className="actions">
            <button onClick={() => setOutfit(null)}>Wear class clothes</button>
            <button
              onClick={() => {
                setDressing(null);
                setOutfit(null);
              }}
            >
              Cancel
            </button>
            <button className="primary" onClick={() => dress(dressing)}>
              Save outfit
            </button>
          </div>
        </section>
      )}
      {characters && !creating && !dressing && (
        <section className="card">
          <ul className="characters">
            {characters.map((character) => (
              <li key={character.id}>
                <LookView look={dressed(character)} fine />
                <div>
                  <strong>{character.name}</strong>
                  <small>
                    Level {character.level} {character.vocation.name}
                    {character.online && " · online"}
                  </small>
                </div>
                <button
                  className="quiet"
                  aria-label={`Change what ${character.name} wears`}
                  onClick={() => {
                    setOutfit(character.outfit);
                    setDressing(character);
                  }}
                >
                  Outfit
                </button>
                <button className="quiet" onClick={() => remove(character)} aria-label={`Delete ${character.name}`}>
                  Delete
                </button>
                <button className="primary" onClick={() => onPlay(character)}>
                  Play
                </button>
              </li>
            ))}
          </ul>
          <button onClick={() => setCreating(true)}>New character</button>
        </section>
      )}
      {characters && creating && (
        <form className="card" onSubmit={create}>
          <label>
            Name
            <input name="name" required minLength={3} maxLength={20} autoFocus autoComplete="off" />
          </label>
          <fieldset>
            <legend>Class</legend>
            {vocations.map((vocation) => (
              <label key={vocation.id} className="vocation">
                <input type="radio" name="vocation" value={vocation.id} checked={chosen === vocation.id} onChange={() => setChosen(vocation.id)} />
                <LookView look={vocation.look} fine />
                <span>
                  <strong>{vocation.name}</strong>
                  <small>{vocation.description}</small>
                  <small>
                    +{vocation.hp_per_level} HP and +{vocation.mp_per_level} MP per level
                  </small>
                </span>
              </label>
            ))}
          </fieldset>
          <details>
            <summary>Change outfit</summary>
            {chosen !== 0 && (
              <OutfitPicker value={outfit} classLook={vocations.find((v) => v.id === chosen)!.look} onChange={setOutfit} />
            )}
          </details>
          <div className="actions">
            {characters.length > 0 && (
              <button type="button" onClick={() => setCreating(false)}>
                Back
              </button>
            )}
            <button className="primary">Create character</button>
          </div>
        </form>
      )}
    </main>
  );
}
