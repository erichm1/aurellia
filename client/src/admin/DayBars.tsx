import { useEffect, useRef, useState } from "react";
import { roundUp } from "./LineChart";
import { dayName, number, short } from "./words";

const HEIGHT = 130;
const PAD = { top: 10, right: 6, bottom: 20, left: 40 };

/** One bar for each day, oldest first. The newest value stands next to the title. */
export function DayBars({ title, days }: { title: string; days: [day: string, value: number][] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(300);
  const [picked, setPicked] = useState<number | null>(null);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(frame.current!);
    return () => observer.disconnect();
  }, []);

  const top = Math.max(2, roundUp(Math.max(...days.map(([, value]) => value))));
  const room = Math.max(1, width - PAD.left - PAD.right) / Math.max(1, days.length);
  const bar = Math.min(24, Math.max(1, room - 2));
  const middle = (i: number) => PAD.left + (i + 0.5) * room;
  const y = (value: number) => PAD.top + (1 - value / top) * (HEIGHT - PAD.top - PAD.bottom);
  const shown = picked === null ? undefined : days[picked];
  const newest = days.at(-1);

  return (
    <figure className="chart">
      <figcaption>
        {title} <strong title={newest && number(newest[1])}>{newest ? `${short(newest[1])} today` : "–"}</strong>
      </figcaption>
      <div ref={frame}>
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`${title} per day, today ${number(newest?.[1] ?? 0)}. The table below has every value.`}
          onPointerMove={(event) => {
            const i = Math.floor((event.clientX - event.currentTarget.getBoundingClientRect().left - PAD.left) / room);
            setPicked(days[i] ? i : null);
          }}
          onPointerLeave={() => setPicked(null)}
          onBlur={() => setPicked(null)}
          onKeyDown={(event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (!step || !days.length) return;
            event.preventDefault();
            setPicked((old) => Math.max(0, Math.min(days.length - 1, (old ?? days.length) + step)));
          }}
        >
          {[0, top / 2, top].map((tick) => (
            <g key={tick}>
              <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} />
              <text x={PAD.left - 6} y={y(tick) + 4} textAnchor="end">
                {short(tick)}
              </text>
            </g>
          ))}
          {days.map(([day, value], i) => {
            const [left, high] = [middle(i) - bar / 2, y(value)];
            const round = Math.min(4, bar / 2, y(0) - high);
            return (
              value > 0 && (
                <path
                  key={day}
                  className={`bar${picked === null || picked === i ? "" : " other"}`}
                  d={`M${left},${y(0)}V${high + round}q0,${-round} ${round},${-round}H${left + bar - round}q${round},0 ${round},${round}V${y(0)}Z`}
                />
              )
            );
          })}
          {newest && (
            <>
              <text x={PAD.left} y={HEIGHT - 4}>
                {dayName(days[0][0])}
              </text>
              <text x={width - PAD.right} y={HEIGHT - 4} textAnchor="end">
                {dayName(newest[0])}
              </text>
            </>
          )}
        </svg>
        {shown && (
          <div className="chart-tip" style={middle(picked!) > width / 2 ? { right: width - middle(picked!) + bar / 2 + 6 } : { left: middle(picked!) + bar / 2 + 6 }}>
            <strong>{number(shown[1])}</strong> {dayName(shown[0])}
          </div>
        )}
      </div>
    </figure>
  );
}
