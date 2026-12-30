import { useEffect, useRef, useState } from "react";
import { type Art, FRAME, loadArt, lookKey, paint, shape, watchArt } from "../game/art";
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
}

const STEPS = [0, 1, 0, 2];

export function LookView({ look, zoom = 1, facing = 2, walking = false, fit }: Props) {
  const art = useArt();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [step, setStep] = useState(0);
  const key = lookKey(look);

  useEffect(() => {
    if (!walking) {
      setStep(0);
      return;
    }
    const timer = setInterval(() => setStep((s) => (s + 1) % STEPS.length), 220);
    return () => clearInterval(timer);
  }, [walking]);

  const scale = fit ? (look.scale ?? 100) / fit : 1;
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!art || !context) return;
    context.clearRect(0, 0, FRAME, FRAME);
    context.imageSmoothingEnabled = false;
    const size = Math.round(FRAME * Math.min(1, scale));
    // Sprites stand in the bottom right corner of their frame; show them in the middle.
    const { center, height } = shape(art, look);
    const left = Math.round(FRAME / 2 - (center * size) / FRAME);
    const top = Math.round((FRAME - size) / 2 + ((height - FRAME) * size) / FRAME / 2);
    const frame = (facing * 3 + STEPS[step]) * FRAME;
    context.drawImage(paint(art, look), frame, 0, FRAME, FRAME, left, top, size, size);
    // biome-ignore lint: `key` stands for `look`, which is a new object on every render
  }, [art, key, facing, step, scale]);

  return (
    <canvas ref={canvas} className="look" width={FRAME} height={FRAME} style={{ width: FRAME * zoom, height: FRAME * zoom }} aria-hidden />
  );
}
