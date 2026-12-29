import { type PointerEvent, useEffect, useRef, useState } from "react";

const HEIGHT = 130;
const PAD = { top: 10, right: 10, bottom: 20, left: 34 };

/** The smallest round number that is not below `value`. */
export function roundUp(value: number): number {
  const power = 10 ** Math.floor(Math.log10(Math.max(1, value)));
  return [1, 2, 4, 5, 10].map((n) => n * power).find((n) => n >= value)!;
}

interface Props {
  title: string;
  unit?: string;
  /** Seconds since 1970, and the value then. */
  points: [at: number, value: number][];
  /** The axis reaches at least this far. */
  atLeast: number;
}

const clock = (at: number) => new Date(at * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

/** One series over time. The newest value stands next to the title. */
export function LineChart({ title, unit = "", points, atLeast }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(300);
  const [picked, setPicked] = useState<number | null>(null);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(frame.current!);
    return () => observer.disconnect();
  }, []);

  const newest = points.at(-1);
  const top = roundUp(Math.max(atLeast, ...points.map(([, value]) => Math.round(value)))); // 20.1 is no reason for a taller axis
  const from = points[0]?.[0] ?? 0;
  const span = Math.max(1, (newest?.[0] ?? 1) - from);
  const right = Math.max(PAD.left + 10, width - PAD.right);
  const x = (at: number) => PAD.left + ((at - from) / span) * (right - PAD.left);
  const y = (value: number) => PAD.top + (1 - value / top) * (HEIGHT - PAD.top - PAD.bottom);
  const line = points.map(([at, value], i) => `${i ? "L" : "M"}${x(at).toFixed(1)},${y(value).toFixed(1)}`).join("");
  const shown = picked === null ? undefined : points[Math.min(picked, points.length - 1)];

  function pick(event: PointerEvent<SVGSVGElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left;
    let best = 0;
    points.forEach(([time], i) => {
      if (Math.abs(x(time) - at) < Math.abs(x(points[best][0]) - at)) best = i;
    });
    setPicked(points.length ? best : null);
  }

  return (
    <figure className="chart">
      <figcaption>
        {title} <strong>{newest ? `${newest[1]}${unit}` : "–"}</strong>
      </figcaption>
      <div ref={frame}>
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`${title}, now ${newest?.[1] ?? "unknown"}${unit}. The table below has every value.`}
          onPointerMove={pick}
          onPointerLeave={() => setPicked(null)}
          onBlur={() => setPicked(null)}
          onKeyDown={(event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (!step || !points.length) return;
            event.preventDefault();
            setPicked((old) => Math.max(0, Math.min(points.length - 1, (old ?? points.length) + step)));
          }}
        >
          {[0, top / 2, top].map((tick) => (
            <g key={tick}>
              <line className="grid" x1={PAD.left} x2={right} y1={y(tick)} y2={y(tick)} />
              <text x={PAD.left - 6} y={y(tick) + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          {points.length > 1 && (
            <>
              <text x={PAD.left} y={HEIGHT - 4}>
                {clock(from)}
              </text>
              <text x={right} y={HEIGHT - 4} textAnchor="end">
                {clock(newest![0])}
              </text>
              <path className="area" d={`${line}L${x(newest![0])},${y(0)}L${x(from)},${y(0)}Z`} />
              <path className="line" d={line} />
            </>
          )}
          {newest && <circle className="dot" cx={x(newest[0])} cy={y(newest[1])} r={4} />}
          {shown && (
            <>
              <line className="cross" x1={x(shown[0])} x2={x(shown[0])} y1={PAD.top} y2={y(0)} />
              <circle className="dot" cx={x(shown[0])} cy={y(shown[1])} r={4} />
            </>
          )}
        </svg>
        {shown && (
          <div className="chart-tip" style={x(shown[0]) > width / 2 ? { right: width - x(shown[0]) + 10 } : { left: x(shown[0]) + 10 }}>
            <strong>
              {shown[1]}
              {unit}
            </strong>{" "}
            {clock(shown[0])}
          </div>
        )}
      </div>
      {points.length < 2 && <small className="text-body-secondary">The line starts after a few seconds.</small>}
    </figure>
  );
}
