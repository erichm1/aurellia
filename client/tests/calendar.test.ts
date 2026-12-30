import { expect, it } from "vitest";
import type { CalendarEvent } from "../src/net/api";
import { coming, daysOf, effect, eventsOn } from "../src/ui/CalendarWindow";

const event = (name: string, from: Date, to: Date): CalendarEvent => ({ name, starts_at: from.toISOString(), ends_at: to.toISOString(), effects: [{ kind: "XP", multiplier: 2 }] });

it("shows a month in whole weeks from Monday on", () => {
  const days = daysOf(2026, 11); // December 2026 begins on a Tuesday
  expect(days.length % 7).toBe(0);
  expect([days[0].getDay(), days[0].getDate(), days[1].getDate()]).toEqual([1, 30, 1]);
  expect(days.filter((day) => day.getMonth() === 11).length).toBe(31);
  expect(daysOf(2027, 1).length).toBe(28); // four weeks exactly
});

it("puts an event on every day it goes on, and not on the one it ends with at midnight", () => {
  const weekend = event("Weekend", new Date(2026, 11, 4, 18), new Date(2026, 11, 7, 0));
  const on = (day: number) => eventsOn([weekend], new Date(2026, 11, day)).length;
  expect([3, 4, 5, 6, 7].map(on)).toEqual([0, 1, 1, 1, 0]);
});

it("lists what is going on, then what begins next, without what is over", () => {
  const day = (n: number) => new Date(2026, 11, n);
  const events = [event("later", day(20), day(21)), event("over", day(1), day(2)), event("soon", day(12), day(13)), event("now", day(9), day(11))];
  const { running, next } = coming(events, day(10).getTime());
  expect([running, next].map((list) => list.map(({ name }) => name))).toEqual([["now"], ["soon", "later"]]);
});

it("says what an event does", () => {
  expect([effect({ kind: "XP", multiplier: 2 }), effect({ kind: "RESPAWN", multiplier: 3 })]).toEqual(["2× experience", "Monsters come back 3× as fast"]);
});
