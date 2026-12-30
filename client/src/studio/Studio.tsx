import { useCallback, useEffect, useRef, useState } from "react";
import { type ApiError, getStudio, type Studio as StudioData } from "../net/api";
import { ClassEditor } from "./ClassEditor";
import { EnchantEditor } from "./EnchantEditor";
import { EvolutionEditor, GemEditor, RarityEditor, RecipeEditor, RefiningEditor } from "./ForgeEditors";
import { BestiaryEditor, EchoEditor } from "./HuntingEditor";
import { ItemEditor } from "./ItemEditor";
import { MapEditor } from "./MapEditor";
import { MonsterEditor } from "./MonsterEditor";
import { PetEditor } from "./PetEditor";
import { QuestEditor } from "./QuestEditor";
import { RaidEditor } from "./RaidEditor";
import { SpriteEditor } from "./SpriteEditor";
import { StoreEditor } from "./StoreEditor";
import { StrainEditor } from "./StrainEditor";
import { TierEditor } from "./TierEditor";
import { TreeEditor } from "./TreeEditor";
import { WheelEditor } from "./WheelEditor";
import "./studio.css";

const TABS = { map: "Maps", quests: "Quests", classes: "Classes", monsters: "Monsters", bosses: "Bosses", raids: "Raids", strains: "Elites", echoes: "Echo raids", bestiary: "Bestiary", items: "Items", sprites: "Sprites", tiers: "Tiers", enchants: "Enchantments", refining: "Refining", rarities: "Rarities", gems: "Gems", recipes: "Recipes", evolution: "Evolution", pets: "Pets", wheel: "Wheel", tree: "Passive tree", store: "Store" };
type Tab = keyof typeof TABS;

export default function Studio({ onClose }: { onClose: () => void }) {
  const [studio, setStudio] = useState<StudioData | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("map");
  const dirty = useRef(false);
  const onDirty = useCallback((value: boolean) => {
    dirty.current = value;
  }, []);
  const leave = useCallback(() => !dirty.current || confirm("Discard your unsaved changes?"), []);

  useEffect(() => {
    getStudio().then(setStudio, (reason: ApiError) => setError(reason.message));
    const warn = (event: BeforeUnloadEvent) => {
      if (dirty.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  function go(next: Tab) {
    if (next === tab || !leave()) return;
    dirty.current = false;
    setTab(next);
  }

  const shared = { onDirty, leave };
  return (
    <div className="studio">
      <header className="studio-bar">
        <h1>Studio</h1>
        <nav className="tabs" aria-label="Editors">
          {(Object.keys(TABS) as Tab[]).map((key) => (
            <button key={key} aria-pressed={tab === key} onClick={() => go(key)}>
              {TABS[key]}
            </button>
          ))}
        </nav>
        <button onClick={() => leave() && onClose()}>Close studio</button>
      </header>
      {error && <p className="notice bad">{error}</p>}
      {!studio && !error && <p className="notice">Loading…</p>}
      {studio && tab === "map" && <MapEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "quests" && <QuestEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "classes" && <ClassEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "items" && <ItemEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "sprites" && <SpriteEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "tiers" && <TierEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "enchants" && <EnchantEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "refining" && <RefiningEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "rarities" && <RarityEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "gems" && <GemEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "recipes" && <RecipeEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "evolution" && <EvolutionEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "pets" && <PetEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "wheel" && <WheelEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "tree" && <TreeEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "echoes" && <EchoEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "bestiary" && <BestiaryEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "strains" && <StrainEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "raids" && <RaidEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "store" && <StoreEditor studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "monsters" && <MonsterEditor key="monsters" boss={false} studio={studio} onStudio={setStudio} {...shared} />}
      {studio && tab === "bosses" && <MonsterEditor key="bosses" boss studio={studio} onStudio={setStudio} {...shared} />}
    </div>
  );
}
