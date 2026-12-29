// Elite and infernal monsters: ordinary ones that are several times stronger and pay for it.

import type { EntityInfo } from "../net/protocol";

type Info = Pick<EntityInfo, "name" | "level" | "strain" | "look">;

/** What it is, without "Elite" or "Infernal". */
export const plainName = ({ name, strain }: Info): string => (strain && name.startsWith(`${strain[0]} `) ? name.slice(strain[0].length + 1) : name);

/** The level of an ordinary monster that is about as hard to beat. */
export const threat = ({ level, strain }: Info): number => level + (strain ? Math.round(8 * Math.log2(Math.max(1, strain[1]))) : 0);

/** The same for whoever hunts alone: what hits this many times as hard may kill with a single blow, so it takes many more levels. */
export const risk = (info: Info): number => threat(info) + (info.strain && info.strain[1] >= 5 ? 15 : 0);

/** The colour of its name, which is that of its glow. */
export const strainColor = ({ strain, look }: Info): string | undefined => (strain ? (look.aura ?? "#ffc24a") : undefined);
