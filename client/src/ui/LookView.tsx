import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { type Art, drawnFrame, FRAME, loadArt, lookKey, paint, shape, watchArt } from "../game/art";
import { FINE, poseFrame } from "../game/fine";
import { finer, type Sheet } from "../game/finer";
import { getOptions, onOptions } from "../game/options";
import type { Look } from "../game/worldmap";

/** The sprite sheets, or null while they load. */
export function useArt(): Art | null {
  const [art, setArt] = useState<Art | null>(null);
  useEffect(() => {
    const load = () => void loadArt().then(setArt, () => undefined); // without pictures the forms still work
    load();
    return watchArt(load);
  }, []);
  return art;
}

interface Props {
  look: Look;
  /** Screen pixels per sprite pixel. */
  zoom?: number;
  /** North, east, south, west. */
  facing?: number;
  walking?: boolean;
  /** Show its size, up to this many percent. Otherwise everything is drawn the same size. */
  fit?: number;
  /** Finer than it was drawn, like in the game, if Full HD is on. Making that takes a moment, so it is not for long lists. */
  fine?: boolean;
}

/** Pictures for a step with each foot, and how long they last. */
const STEPS = 16;
const STEP_MS = 55;

export function LookView({ look, zoom = 1, facing = 2, walking = false, fit, fine = false }: Props) {
  const art = useArt();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [step, setStep] = useState(0);
  const key = lookKey(look);
  const { fullHd } = useSyncExternalStore(onOptions, getOptions);
  const [made, setMade] = useState<{ key: string; sheet: Sheet } | null>(null);
  const sheet = fine && fullHd && made?.key === key ? made.sheet : null;

  useEffect(() => {
    if (art && fine && fullHd) return finer(art, look, (sheet) => setMade({ key, sheet }));
    // biome-ignore lint: `key` stands for `look`, which is a new object on every render
  }, [art, key, fine, fullHd]);

  useEffect(() => {
    if (!walking) {
      setStep(0);
      return;
    }
    const timer = setInterval(() => setStep((s) => (s + 1) % STEPS), STEP_MS);
    return () => clearInterval(timer);
  }, [walking]);

  const scale = fit ? (look.scale ?? 100) / fit : 1;
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!art || !context) return;
    const pixels = sheet ? FINE : 1;
    context.setTransform(pixels, 0, 0, pixels, 0, 0);
    context.clearRect(0, 0, FRAME, FRAME);
    context.imageSmoothingEnabled = !!sheet;
    const size = Math.round(FRAME * Math.min(1, scale));
    // Sprites stand in the bottom right corner of their frame; show them in the middle.
    const { center, height } = shape(art, look);
    const left = Math.round(FRAME / 2 - (center * size) / FRAME);
    const top = Math.round((FRAME - size) / 2 + ((height - FRAME) * size) / FRAME / 2);
    const pose = Math.sin((step / STEPS) * 2 * Math.PI);
    if (sheet) {
      const { picture, width: w, height: h } = sheet;
      const part = size / FRAME / FINE;
      context.drawImage(picture, poseFrame(pose) * w, facing * h, w, h, left + sheet.left * part, top + sheet.top * part, w * part, h * part);
    } else context.drawImage(paint(art, look), (facing * 3 + drawnFrame(pose)) * FRAME, 0, FRAME, FRAME, left, top, size, size);
    // biome-ignore lint: `key` stands for `look`, which is a new object on every render
  }, [art, key, facing, step, scale, sheet]);

  const across = FRAME * (sheet ? FINE : 1);
  return (
    <canvas ref={canvas} className={`look ${sheet ? "fine" : ""}`} width={across} height={across} style={{ width: FRAME * zoom, height: FRAME * zoom }} aria-hidden />
  );
}
