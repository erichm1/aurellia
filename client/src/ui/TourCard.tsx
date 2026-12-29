// The quick tour through the screen. The game goes on below it, and everything can be used meanwhile.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { isTyping } from "../input/keyboard";
import type { LayoutControl } from "./layout";
import { type Area, placeCard, seen, STEPS } from "./tour";

const LOOK_MS = 200; // panels can be moved meanwhile

const areaOf = (name: string | undefined): Area | null => {
  const box = name && document.querySelector(`[data-tour="${name}"]`)?.getBoundingClientRect();
  return box && box.width ? { left: box.left, top: box.top, width: box.width, height: box.height } : null;
};

export function TourCard({ client, layout, onEnd }: { client: GameClient; layout: LayoutControl; onEnd: () => void }) {
  const [at, setAt] = useState(0);
  const [target, setTarget] = useState<Area | null>(null);
  const [size, setSize] = useState({ width: 320, height: 180 });
  const card = useRef<HTMLElement>(null);
  const steps = STEPS.filter(({ bots }) => !bots || client.atlas?.guide.bots !== false);
  const step = steps[Math.min(at, steps.length - 1)];
  const last = at >= steps.length - 1;
  const end = useRef(onEnd);
  end.current = onEnd;

  useEffect(() => {
    seen(); // also for somebody who closes the page in the middle
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || isTyping(event.target)) return;
      event.stopPropagation();
      end.current();
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, []);

  useEffect(() => {
    if (step.opens && (!layout.open.includes(step.opens) || layout.folded.includes(step.opens))) layout.toggle(step.opens, true);
    if (step.unfolds && layout.folded.includes(step.unfolds)) layout.fold(step.unfolds, false);
    document.querySelector(`[data-tour="${step.at}"]`)?.scrollIntoView({ block: "nearest" });
    const look = () =>
      setTarget((old) => {
        const now = areaOf(step.at);
        return JSON.stringify(now) === JSON.stringify(old) ? old : now;
      });
    look();
    const timer = setInterval(look, LOOK_MS);
    return () => clearInterval(timer);
  }, [step]);

  useLayoutEffect(() => {
    const { offsetWidth: width, offsetHeight: height } = card.current!;
    if (width !== size.width || height !== size.height) setSize({ width, height });
  });

  return (
    <>
      <div
        className={`tour-light ${target ? "" : "none"}`}
        style={target ? { left: target.left - 4, top: target.top - 4, width: target.width + 8, height: target.height + 8 } : undefined}
      />
      <section ref={card} className="card tour" role="dialog" aria-label="Quick tour" style={placeCard(target, size, { width: innerWidth, height: innerHeight })}>
        <div aria-live="polite">
          <h2>{step.title}</h2>
          <p>{step.text}</p>
        </div>
        <div className="actions">
          <small className="muted">
            {at + 1} of {steps.length}
          </small>
          {!last && <button onClick={onEnd}>Skip</button>}
          {at > 0 && <button onClick={() => setAt(at - 1)}>Back</button>}
          <button className="primary" onClick={() => (last ? onEnd() : setAt(at + 1))}>
            {last ? "Play" : "Next"}
          </button>
        </div>
      </section>
    </>
  );
}
