// Coming back by itself after a restart of the server or a dropped connection.
import { CLOSE_RESTARTING } from "../net/protocol";

const WAITS = [1, 2, 4, 6, 10]; // seconds before each attempt, the last one for all that follow
export const MOST_TRIES = 60; // about ten minutes

/** Whether trying again can help. The server's own reasons, from 4000 on, are final, except for a restart. */
export const canComeBack = (code: number) => code < 4000 || code === CLOSE_RESTARTING;

/** Up to two seconds more by chance, so that not everybody comes back in the same moment. */
export const waitBefore = (attempt: number, chance = Math.random()) => WAITS[Math.min(attempt, WAITS.length - 1)] + Math.round(chance * 2);
