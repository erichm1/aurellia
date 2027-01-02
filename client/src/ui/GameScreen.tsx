import Phaser from "phaser";
import { useEffect, useRef, useState } from "react";
import { Bot } from "../game/bot";
import { watchTree } from "../game/autotree";
import { cam } from "../game/cam";
import { Chase } from "../game/chase";
import { GameClient } from "../game/GameClient";
import { Helper } from "../game/helper";
import { getOptions, onOptions } from "../game/options";
import { sharpness } from "../game/view";
import { WorldScene } from "../game/WorldScene";
import { listenForHotkeys, newSpells } from "../input/hotkeys";
import { guardTab, isTyping, MovementKeys } from "../input/keyboard";
import { MOST_TRIES, waitBefore } from "../game/reconnect";
import { ApiError, type Character, getHotkeys, type HotkeySetup, learnSpells, listCharacters } from "../net/api";
import { BestiaryWindow } from "./BestiaryWindow";
import { BossWindow, ResultWindow } from "./BossWindow";
import type { FightResult } from "../net/protocol";
import { BotBar, BotWindow } from "./BotWindow";
import { ExerciseBar } from "./ExerciseBar";
import { CamLight, CamWindow } from "./CamWindow";
import { CharacterWindow } from "./CharacterWindow";
import { Chat } from "./Chat";
import { GuildWindow } from "./GuildWindow";
import { AchievementsWindow } from "./AchievementsWindow";
import { CalendarWindow } from "./CalendarWindow";
import { OptionsWindow } from "./OptionsWindow";
import { ActionBar, ButtonWindow } from "./ActionBar";
import { HelperBar, HelperWindow } from "./HelperWindow";
import { HotkeyWindow } from "./HotkeyWindow";
import { draggedItem, isItemDrag, TipArea } from "./items";
import { DepotWindow, NpcWindow, PileWindow, Requests, TradeWindow } from "./TradeWindows";
import { DOCKS, type DockName, useLayout, MAIN } from "./layout";
import { MapWindow } from "./MapWindow";
import { MarketWindow } from "./MarketWindow";
import { PetWindow } from "./PetWindow";
import { QuestWindow } from "./QuestWindow";
import { ReportWindow } from "./ReportWindow";
import { type MenuEntry, Sidebars } from "./Sidebar";
import { isStaff, StaffWindow } from "./StaffWindow";
import { SpellWindow } from "./SpellWindow";
import { StoreWindow } from "./StoreWindow";
import { isDue } from "./tour";
import { TourCard } from "./TourCard";
import { TreeWindow } from "./TreeWindow";
import { useClientEvents } from "./useClient";
import { WheelWindow } from "./WheelWindow";
import { Announcement, BossFrame, Connection, Darkness, Hint, PartyFrame, PlaceName, PvpFrame, TargetFrame } from "./Hud";

type WindowName = DockName | "character" | "spells" | "bosses" | "bestiary" | "wheel" | "tree" | "quests" | "guild" | "pets" | "store" | "hotkeys" | "bots" | "helper" | "cam" | "achievements" | "calendar" | "options" | "staff";
const WINDOW_KEYS: Record<string, WindowName> = {
  KeyI: "inventory", KeyL: "battle", KeyV: "skills", KeyR: "bosses", KeyY: "bestiary", KeyO: "tracker", KeyC: "character", KeyX: "spells", KeyK: "wheel", KeyZ: "analyser", KeyT: "tree", KeyJ: "quests", KeyU: "guild", KeyP: "pets", KeyB: "store", KeyH: "hotkeys", KeyN: "bots", KeyG: "staff",
};

const isDock = (name: WindowName): name is DockName => (DOCKS as WindowName[]).includes(name);
/** What the menu offers, in this order. */
const MENU: [name: WindowName, label: string][] = [
  ["inventory", "Inventory"], ["backpacks", "Backpacks"], ["battle", "Battle"], ["skills", "Skills"], ["character", "Character"], ["spells", "Spells"], ["tree", "Tree"], ["wheel", "Wheel"], ["quests", "Quests"], ["bosses", "Bosses"], ["bestiary", "Bestiary"], ["tracker", "Tracker"], ["analyser", "Analyser"],
  ["guild", "Guild"], ["pets", "Pets"], ["achievements", "Achievements"], ["calendar", "Calendar"], ["store", "Store"], ["bots", "Bots"], ["helper", "Helper"], ["cam", "Cam"], ["hotkeys", "Hotkeys"], ["options", "Options"], ["staff", "Staff"],
];
const keyOf = (name: WindowName) => Object.keys(WINDOW_KEYS).find((code) => WINDOW_KEYS[code] === name)?.slice(3);

interface Ending {
  reason: string;
  removed: boolean;
  again: boolean;
}

interface Props {
  character: Character;
  onLeave: () => void;
}

/** Escape closes windows in the game and Ctrl+W turns you, so where the browser allows it, only holding Escape down leaves the full screen. */
async function toggleFull(): Promise<void> {
  if (document.fullscreenElement) return document.exitFullscreen();
  const { keyboard } = navigator as Navigator & { keyboard?: { lock?: (keys: string[]) => Promise<void> } };
  await document.documentElement.requestFullscreen({ navigationUI: "hide" }).then(() => keyboard?.lock?.(["Escape", "KeyW"])).catch(() => undefined); // then it stays a window
}

export function GameScreen({ character, onLeave }: Props) {
  const stage = useRef<HTMLDivElement>(null);
  const view = useRef<HTMLCanvasElement | null>(null); // what the world is drawn on
  const [attempt, setAttempt] = useState(0);
  const [client, setClient] = useState<GameClient | null>(null);
  const [bot, setBot] = useState<Bot | null>(null);
  const [aide, setAide] = useState<Helper | null>(null);
  const [mapOpen, setMapOpen] = useState(false);
  const [ping, setPing] = useState<number | null>(null);
  const [problem, setProblem] = useState<Ending | null>(null);
  const tries = useRef(0); // in a row, without getting in
  const [reporting, setReporting] = useState<string | null>(null);
  const [death, setDeath] = useState<{ killer: string; xpLost: number; level: number } | null>(null);
  const [setup, setSetup] = useState<HotkeySetup>({ spells: [], hotkeys: [], learned: [] });
  const [open, setOpen] = useState<Exclude<WindowName, DockName> | null>(null);
  const [result, setResult] = useState<FightResult | null>(null);
  const [button, setButton] = useState<number | null>(null); // of the action bar, being changed
  const [touring, setTouring] = useState(() => isDue(character.level));
  const layout = useLayout();
  const hotkeys = useRef(setup.hotkeys); // the key listener outlives renders
  hotkeys.current = setup.hotkeys;

  // Spells come by themselves with levels, promotions and mastered attributes, and then go onto the action bar.
  const asked = useRef(""); // so that a refusal is not repeated forever
  useEffect(() => {
    if (!client) return;
    const look = () => {
      const fresh = newSpells(setup, client.sheet?.level ?? 0, (spell) => client.mastered(spell));
      if (!fresh.length || asked.current === fresh.join()) return;
      asked.current = fresh.join();
      learnSpells(character.id, fresh).then(setSetup, () => {});
    };
    look();
    return client.on("sheet", look);
  }, [client, setup, character.id]);

  useEffect(() => (client ? watchTree(client) : undefined), [client]);

  const [full, setFull] = useState(false);
  useEffect(() => {
    const look = () => setFull(document.fullscreenElement !== null);
    document.addEventListener("fullscreenchange", look);
    return () => document.removeEventListener("fullscreenchange", look);
  }, []);

  /** Some are docked at the side. The others share one place. */
  const toggle = (name: WindowName) => (isDock(name) ? layout.toggle(name) : setOpen((old) => (old === name ? null : name)));

  useEffect(() => {
    const game = new GameClient();
    const helper = new Bot(game);
    helper.load(character.id);
    const aide = new Helper(game, () => helper.running && helper.mode !== "walk");
    const keys = new MovementKeys((direction) => game.turn(direction));
    const chase = new Chase(game);
    const steer = () => {
      const pressed = keys.take();
      if (pressed !== null) chase.pause();
      return helper.steer(pressed) ?? (helper.running ? null : chase.step());
    };
    if (import.meta.env.DEV) Object.assign(window, { game, bot: helper }); // for the browser console
    const cleanup: (() => void)[] = [];
    const release = () => cleanup.splice(0).forEach((stop) => stop());
    let phaser: Phaser.Game | undefined;
    let gone = false;
    game.on("ping", setPing);
    game.on("died", (news) => helper.running || setDeath(news)); // the bot has heard of it already, and may go on
    game.line = character.vocation.line;
    const learn = (loaded: HotkeySetup) => {
      game.spells = new Map(loaded.spells.map((spell) => [spell.key, spell]));
      setSetup(loaded);
    };
    game.on("promoted", async () => {
      const [loaded, mine] = await Promise.all([getHotkeys(character.id), listCharacters()]).catch(() => [null, []] as const);
      if (gone || !loaded) return;
      game.line = mine.find(({ id }) => id === character.id)?.vocation.line ?? game.line;
      learn(loaded);
    });
    const showInventory = () => {
      if (!game.depot && !game.trade) return;
      layout.toggle("inventory", true);
      layout.toggle(MAIN, true);
    };
    game.on("depot", showInventory);
    game.on("trade", showInventory);
    game.on("result", setResult);
    game.on("closed", (end) => {
      release();
      setProblem(end);
    });
    const onKeyDown = (event: KeyboardEvent) => {
      const field = event.target as HTMLElement;
      if (event.code === "Escape" && field.closest?.(".window")) field.blur(); // closes the window you are typing in
      else if (isTyping(field)) return;
      // Your own hotkeys come first: they have already handled the event.
      if (event.defaultPrevented) return;
      const plain = !event.repeat && !event.ctrlKey && !event.altKey && !event.metaKey && !event.shiftKey;
      if (plain && event.code in WINDOW_KEYS && (event.code !== "KeyG" || isStaff(game))) toggle(WINDOW_KEYS[event.code]);
      else if (plain && event.code === "KeyM") setMapOpen((old) => !old);
      else if (plain && event.code === "KeyF") game.gather();
      else if (plain && event.code === "KeyQ") game.setChase(!game.chase);
      else if (plain && event.code === "KeyE") game.interact();
      else if (event.code === "Space" && !(event.target instanceof HTMLButtonElement)) {
        event.preventDefault();
        if (!event.repeat) game.targetNext();
      } else if (event.code === "Escape") {
        if (game.aiming) game.setAiming(null);
        else if (game.pile) game.closePile();
        else if (game.npc) game.closeNpc();
        else if (game.market) game.closeMarket();
        else if (game.depot) game.closeDepot();
        else game.pick(null);
      }
    };

    Promise.all([game.connect(character.id), getHotkeys(character.id)]).then(
      ([, loaded]) => {
        if (gone) return;
        learn(loaded);
        cleanup.push(keys.attach(), guardTab());
        cleanup.push(listenForHotkeys(() => hotkeys.current, (hotkey) => game.useHotkey(hotkey)));
        window.addEventListener("keydown", onKeyDown);
        cleanup.push(() => window.removeEventListener("keydown", onKeyDown));
        phaser = new Phaser.Game({
          type: Phaser.AUTO,
          parent: stage.current!,
          backgroundColor: "#0d1411",
          smoothPixelArt: true, // sharp at any size, and it does not shimmer while you walk
          powerPreference: "high-performance",
          banner: false,
          audio: { noAudio: true },
          input: { keyboard: false },
          scale: { mode: Phaser.Scale.NONE },
          scene: new WorldScene(game, keys, steer, (x, y, reach, then) => helper.lead(game.spotOf(x, y), reach, then), () => helper.unlead()),
        });
        // What was drawn is gone after this event, so the cam looks at it now.
        phaser.events.on("postrender", () => cam.recording && cam.shoot(phaser!.canvas));
        phaser.events.once("ready", () => (view.current = phaser!.canvas));
        cleanup.push(() => cam.stop());
        const ticker = new Worker(new URL("../game/ticker.ts", import.meta.url), { type: "module" });
        ticker.onmessage = () => {
          if (document.hidden && (helper.running || aide.settings.on)) game.frame(steer); // nothing is drawn then, so nothing else moves it on
          helper.tick();
          aide.tick();
        };
        cleanup.push(() => ticker.terminate());
        // Panels at the sides and the chat leave it more or less room.
        const fit = () => {
          if (!phaser?.isBooted) return;
          const { clientWidth: width, clientHeight: height } = stage.current!;
          const { scale, canvas } = phaser;
          const sharp = sharpness(width, height, window.devicePixelRatio, getOptions().fullHd);
          scale.zoom = 1 / sharp;
          scale.resize(Math.round(width * sharp), Math.round(height * sharp));
          Object.assign(canvas.style, { width: `${width}px`, height: `${height}px` });
          scale.refresh(); // measures it again, for the mouse
        };
        phaser.events.once("ready", () => setTimeout(fit));
        const watcher = new ResizeObserver(fit);
        watcher.observe(stage.current!);
        cleanup.push(() => watcher.disconnect(), onOptions(fit));
        tries.current = 0;
        aide.load(character.id);
        setBot(helper);
        setAide(aide);
        setClient(game);
        if (game.chase) void game.loadAtlas().catch(() => undefined);
      },
      (error: Error) => {
        game.disconnect();
        const again = error instanceof ApiError && (error.status === 0 || error.status >= 500);
        if (!gone) setProblem((old) => old ?? { reason: error.message, removed: false, again });
      },
    );
    return () => {
      gone = true;
      release();
      helper.destroy();
      aide.destroy();
      game.disconnect();
      phaser?.destroy(true);
      setClient(null);
      setBot(null);
      setAide(null);
    };
  }, [character.id, attempt]);

  const entries: MenuEntry[] = [
    ...MENU.map(([name, label]) => ({ label, shortcut: keyOf(name), open: isDock(name) ? layout.open.includes(name) : open === name, act: () => toggle(name) })),
    { label: "Map", shortcut: "M", open: mapOpen, act: () => setMapOpen(!mapOpen) },
    { label: "Tour", open: touring, act: () => setTouring(!touring) },
    { label: "Leave", act: onLeave },
  ];
  const close = () => setOpen(null);
  return (
    <div
      className="game"
      // Clicking a button must not take the keyboard away from the game. Things that
      // can be dragged need the event, so they let go of the keyboard themselves.
      onMouseDown={(event) => (event.target as Element).closest("button:not([draggable=true])") && event.preventDefault()}
    >
      <div
        ref={stage}
        className="stage"
        // Dragging something out of the inventory drops it at your feet.
        onDragOver={(event) => isItemDrag(event) && event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          const id = draggedItem(event);
          if (id) client?.dropItem(id);
        }}
      />
      {client && bot && aide && (
        <TipArea client={client}>
          <Darkness client={client} />
          <div className="hud">
            <div className="frames">
              <TargetFrame client={client} onReport={setReporting} />
              <PvpFrame client={client} />
              <PartyFrame client={client} />
            </div>
            <BossFrame client={client} />
            <Connection ping={ping} />
            <Announcement client={client} />
            <PlaceName client={client} />
            <div className="windows">
              {open === "character" && <CharacterWindow client={client} onClose={close} onWheel={() => toggle("wheel")} />}
              {open === "spells" && <SpellWindow client={client} spells={setup.spells} onClose={close} />}
              {open === "wheel" && <WheelWindow client={client} onClose={close} />}
              {open === "tree" && <TreeWindow client={client} onClose={close} />}
              {open === "guild" && <GuildWindow client={client} onClose={close} />}
              {open === "pets" && <PetWindow client={client} onClose={close} />}
              {open === "achievements" && <AchievementsWindow client={client} onClose={close} />}
              {open === "calendar" && <CalendarWindow onClose={close} />}
              {open === "store" && <StoreWindow client={client} onClose={close} />}
              {open === "quests" && <QuestWindow client={client} onClose={close} />}
              {open === "bosses" && <BossWindow client={client} bot={bot} characterId={character.id} onClose={close} />}
              {open === "bestiary" && <BestiaryWindow client={client} onClose={close} />}
              {open === "hotkeys" && <HotkeyWindow client={client} character={character} setup={setup} onSaved={setSetup} onClose={close} />}
              {button !== null && <ButtonWindow key={button} client={client} character={character} setup={setup} place={button} onSaved={setSetup} onClose={() => setButton(null)} />}
              {open === "bots" && <BotWindow client={client} bot={bot} onClose={close} />}
              {open === "helper" && <HelperWindow client={client} helper={aide} onClose={close} />}
              {open === "options" && <OptionsWindow client={client} full={full} onFull={toggleFull} onClose={close} />}
              {open === "cam" && <CamWindow onStart={() => view.current && void cam.start(client, view.current).then((whole) => whole && close())} onClose={close} />}
              {mapOpen && <MapWindow client={client} bot={bot} onClose={() => setMapOpen(false)} />}
              {open === "staff" && isStaff(client) && <StaffWindow client={client} onClose={close} />}
              {reporting !== null && <ReportWindow key={reporting} character={character} name={reporting} onClose={() => setReporting(null)} />}
              {result && <ResultWindow result={result} me={character.name} onClose={() => setResult(null)} />}
              <WorldWindows client={client} />
            </div>
            <div className="center">
              <CamLight onStopped={() => setOpen("cam")} />
              <BotBar bot={bot} />
              <HelperBar helper={aide} onOpen={() => setOpen("helper")} />
              <ExerciseBar client={client} />
              <Requests client={client} />
              <Hint client={client} />
              <ActionBar client={client} character={character} setup={setup} onSaved={setSetup} onEdit={setButton} />
            </div>
          </div>
          <Chat client={client} onReport={setReporting} folded={layout.folded.includes("chat")} onFold={(folded) => layout.fold("chat", folded)} />
          <Sidebars
            client={client}
            bot={bot}
            character={character}
            layout={layout}
            entries={entries}
            mapOpen={mapOpen}
            onMap={() => setMapOpen(!mapOpen)}
            onAttributes={() => toggle("character")}
            onBestiary={() => toggle("bestiary")}
          />
          {touring && <TourCard client={client} layout={layout} onEnd={() => setTouring(false)} />}
        </TipArea>
      )}
      {!client && !problem && <div className="overlay">Entering the world…</div>}
      {death && !problem && (
        <div className="overlay">
          <div className="card narrow" role="alertdialog" aria-label="You died">
            <h2>You were killed by {death.killer}</h2>
            <p>
              {death.xpLost
                ? `You lost ${death.xpLost.toLocaleString("en")} experience and are now level ${death.level}.`
                : death.level < 8
                  ? "You lost no experience, because you are still below level 8."
                  : "You lost nothing."}
            </p>
            <div className="actions">
              <button className="primary" autoFocus onClick={() => setDeath(null)}>
                Continue
              </button>
            </div>
          </div>
        </div>
      )}
      {problem && (
        <Disconnected
          key={attempt}
          ending={problem}
          wait={problem.again && tries.current < MOST_TRIES ? waitBefore(tries.current) : null}
          onLeave={onLeave}
          onAgain={() => {
            tries.current++;
            setProblem(null);
            setAttempt(attempt + 1);
          }}
        />
      )}
    </div>
  );
}

/** Says why, and comes back by itself if that can help. */
function Disconnected({ ending, wait, onLeave, onAgain }: { ending: Ending; wait: number | null; onLeave: () => void; onAgain: () => void }) {
  const [left, setLeft] = useState(wait);
  const go = useRef(onAgain);
  go.current = onAgain;
  useEffect(() => {
    if (left === null) return;
    const timer = setTimeout(() => (left > 1 ? setLeft(left - 1) : go.current()), 1000);
    return () => clearTimeout(timer);
  }, [left]);
  return (
    <div className="overlay">
      <div className="card narrow" role="alertdialog" aria-label="Disconnected">
        <p>{ending.reason}</p>
        {left !== null && <p className="muted">Connecting again in {left} s.</p>}
        <div className="actions">
          <button className={ending.removed ? "primary" : ""} onClick={onLeave}>
            Characters
          </button>
          {/* After staff removed you, the character may have another name or class. */}
          {!ending.removed && (
            <button className="primary" autoFocus onClick={onAgain}>
              {left === null ? "Reconnect" : "Connect now"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/** Whatever the world around you has opened. */
function WorldWindows({ client }: { client: GameClient }) {
  useClientEvents(client, "pile", "npc", "trade", "depot", "market");
  const { pile, npc, trade, depot, market } = client;
  return (
    <>
      {trade && <TradeWindow client={client} trade={trade} />}
      {npc && <NpcWindow key={npc.id} client={client} npc={npc} />}
      {market && <MarketWindow client={client} market={market} />}
      {depot && !market && <DepotWindow client={client} />}
      {pile && <PileWindow client={client} pile={pile} />}
    </>
  );
}
