// The cam: records the whole window of the game as a video, with every panel and what is written in it.
// Where that is not allowed it records the world alone, with your name, your health and what is said below it.
// Nothing is sent anywhere. Recordings stay in the memory of this window until you save them.

import * as p from "../net/protocol";
import type { ChatLine, GameClient } from "./GameClient";

const FRAMES = 30;
/** At most this much. Panels hardly change, so this is enough to read everything, and ten minutes are about 110 MB. */
export const BITS = 1_500_000;
/** Whole pictures take the most room. In between, only what has changed is stored. */
const WHOLE_MS = 10_000;
/** The longest side of the video. */
const WIDEST = 1920;
/** It stops by itself then, so that it cannot fill up the memory: about 700 MB. */
export const LONGEST_MS = 60 * 60_000;
const LINES = 5;
const LINE_MS = 12_000;
/** For the world alone: what everybody may read. What is said in private, in a group or a guild stays out of it. */
const COLORS: Partial<Record<string, string>> = { [p.CHAT_LOCAL]: "#f0ead8", [p.CHAT_WORLD]: "#ecc868", [p.CHAT_TRADE]: "#e8a56a", notice: "#ff9a7a", note: "#a9d08a" };
/** The first that works here. Everything plays mp4; not every browser can record it. */
const FORMATS = ["video/mp4;codecs=avc1.4d0028", "video/mp4;codecs=avc1.42E01F", "video/webm;codecs=vp8", "video/webm"];

export interface Recording {
  id: number;
  name: string;
  /** Of the file. */
  file: string;
  url: string;
  size: number;
  ms: number;
  saved: boolean;
}

export const clock = (ms: number): string => {
  const seconds = Math.floor(ms / 1000);
  const [h, m, s] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return `${h ? `${h}:${String(m).padStart(2, "0")}` : m}:${String(s).padStart(2, "0")}`;
};
const two = (n: number) => String(n).padStart(2, "0");
export const fileName = (name: string, at: Date, type: string): string =>
  `Aurellia ${name.replace(/[^\p{L}\p{N} _-]/gu, "")} ${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())} ${two(at.getHours())}.${two(at.getMinutes())}.${two(at.getSeconds())}.${type.includes("mp4") ? "mp4" : "webm"}`;

/** The size of the video for a picture: the same shape, not too large, and even, because video cannot be odd. */
export function videoSize(width: number, height: number): [width: number, height: number] {
  const scale = Math.min(1, WIDEST / Math.max(width, height, 1));
  const even = (n: number) => Math.max(2, 2 * Math.round((n * scale) / 2));
  return [even(width), even(height)];
}

const inDesktopApp = () => navigator.userAgent.includes("Electron/");

/** The whole window of the game. Browsers ask before they show it; then it is null if the player says no. Throws where it cannot be done. */
async function wholeWindow(): Promise<MediaStream | null> {
  if (!navigator.mediaDevices?.getDisplayMedia) throw new Error("not here");
  const wanted = { video: { frameRate: { max: FRAMES }, width: { max: WIDEST }, height: { max: WIDEST } }, audio: false, preferCurrentTab: true, selfBrowserSurface: "include" };
  try {
    return await navigator.mediaDevices.getDisplayMedia(wanted as DisplayMediaStreamOptions);
  } catch (error) {
    if (!inDesktopApp() && (error as Error).name === "NotAllowedError") return null;
    throw error;
  }
}

export const formatsHere = (): string[] => (typeof MediaRecorder === "undefined" ? [] : FORMATS.filter((type) => MediaRecorder.isTypeSupported(type)));

class Cam {
  /** Since when it has been recording, or null. */
  since: number | null = null;
  recordings: Recording[] = [];
  problem = "";
  /** Says why there are no panels in the video. */
  note = "";
  private film: { recorder: MediaRecorder; end: () => void; timer: number; paint?: (view: HTMLCanvasElement, now: number) => void } | null = null;
  /** Counts up, so that an answer that comes after you have left starts nothing. */
  private asked = 0;
  private asking = false;
  private last = 0;
  private number = 0;
  private listeners = new Set<() => void>();

  on(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  }

  private changed(): void {
    for (const listener of this.listeners) listener();
  }

  get recording(): boolean {
    return this.since !== null;
  }

  /** Resolves to whether the whole window is in the video. */
  async start(client: GameClient, view: HTMLCanvasElement): Promise<boolean> {
    if (this.recording || this.asking) return false;
    this.problem = this.note = "";
    if (!formatsHere().length) return this.fail("This browser cannot record video.");
    const asked = ++this.asked;
    this.asking = true;
    let all: MediaStream | null = null;
    try {
      all = await wholeWindow();
      if (!all && asked === this.asked) return this.fail("Nothing is recorded, because the browser was not allowed to show this window. Press Record again and choose Allow.");
    } catch {
      this.note = inDesktopApp() ? "This version of the desktop app can only record the world. Install the newest one to have the panels in the video too." : "This browser can only record the world here, without the panels.";
    } finally {
      this.asking = false;
    }
    if (asked !== this.asked) {
      all?.getTracks().forEach((track) => track.stop());
      return false;
    }
    if (all) {
      // The browser has a button of its own to end this.
      all.getVideoTracks()[0].addEventListener("ended", () => this.stop());
      this.roll(client.me.info.name, all, formatsHere());
    } else this.world(client, view);
    return Boolean(all) && this.recording;
  }

  /** Only what is drawn of the world, with a few lines written on it. */
  private world(client: GameClient, view: HTMLCanvasElement): void {
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = videoSize(view.width, view.height);
    const pen = canvas.getContext("2d", { alpha: false })!;
    const lines: (ChatLine & { at: number })[] = [];
    const quiet = client.on("chat", (line) => {
      if (!(String(line.channel) in COLORS)) return;
      lines.push({ ...line, at: performance.now() });
      if (lines.length > LINES) lines.shift();
    });
    this.roll(client.me.info.name, canvas.captureStream(FRAMES), formatsHere(), { quiet, paint: (from, now) => this.paint(client, canvas, pen, lines, from, now) });
    this.shoot(view);
  }

  private roll(name: string, stream: MediaStream, formats: string[], drawn?: { quiet: () => void; paint: (view: HTMLCanvasElement, now: number) => void }): void {
    const [type, ...others] = formats;
    const give = () => {
      for (const track of stream.getTracks()) track.stop();
      drawn?.quiet();
    };
    if (!type) return give(), void this.fail("This browser cannot record video.");
    const began = new Date();
    const since = performance.now();
    const chunks: Blob[] = [];
    let recorder: MediaRecorder;
    let again = false;
    try {
      recorder = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: BITS, videoKeyFrameIntervalDuration: WHOLE_MS } as MediaRecorderOptions);
    } catch {
      return this.roll(name, stream, others, drawn);
    }
    recorder.ondataavailable = ({ data }) => data.size && chunks.push(data);
    // Some say that they can record a format and then fail at the first picture.
    recorder.onerror = () => {
      again = !chunks.length && this.film?.recorder === recorder;
      this.stop();
    };
    recorder.onstop = () => {
      if (again && !chunks.length) return this.roll(name, stream, others, drawn);
      give();
      if (!chunks.length) return;
      const blob = new Blob(chunks, { type: type.split(";")[0] });
      this.recordings = [{ id: ++this.number, name: `${name}, ${began.toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit" })}`, file: fileName(name, began, type), url: URL.createObjectURL(blob), size: blob.size, ms: ended - since, saved: false }, ...this.recordings];
      this.changed();
    };
    let ended = since;
    this.film = { recorder, paint: drawn?.paint, end: () => (ended = performance.now()), timer: window.setInterval(() => (performance.now() - since > LONGEST_MS ? this.stop() : this.changed()), 1000) };
    this.since = since;
    this.last = 0;
    recorder.start(1000);
    this.changed();
  }

  stop(): void {
    this.asked++;
    const { film } = this;
    if (!film) return;
    this.film = this.since = null;
    clearInterval(film.timer);
    film.end();
    if (film.recorder.state !== "inactive") film.recorder.stop();
    this.changed();
  }

  private fail(text: string): false {
    this.problem = text;
    this.changed();
    return false;
  }

  /** Called whenever the game has drawn a picture, while that is still there. */
  shoot(view: HTMLCanvasElement, now = performance.now()): void {
    if (!this.film?.paint || now - this.last < 1000 / FRAMES - 4) return;
    this.last = now;
    this.film.paint(view, now);
  }

  private paint(client: GameClient, canvas: HTMLCanvasElement, pen: CanvasRenderingContext2D, lines: (ChatLine & { at: number })[], view: HTMLCanvasElement, now: number): void {
    const { width, height } = canvas;
    // The view may have another shape by now, because panels came or went. The video cannot change.
    const scale = Math.min(width / Math.max(1, view.width), height / Math.max(1, view.height));
    const [w, h] = [view.width * scale, view.height * scale];
    pen.fillStyle = "#0d1411";
    pen.fillRect(0, 0, width, height);
    pen.drawImage(view, (width - w) / 2, (height - h) / 2, w, h);
    this.write(pen, client, lines, width, height, now);
  }

  private write(pen: CanvasRenderingContext2D, client: GameClient, lines: (ChatLine & { at: number })[], width: number, height: number, now: number): void {
    const size = Math.max(11, Math.round(height / 48));
    const edge = size * 0.8;
    pen.textBaseline = "middle";
    pen.lineJoin = "round";
    pen.strokeStyle = "rgb(0 0 0 / 0.85)";
    pen.lineWidth = size / 5;
    const text = (what: string, x: number, y: number, color: string, most: number) => {
      pen.strokeText(what, x, y, most);
      pen.fillStyle = color;
      pen.fillText(what, x, y, most);
    };
    pen.font = `600 ${size}px system-ui, sans-serif`;
    text(`${client.me.info.name}${client.sheet ? `, level ${client.sheet.level}` : ""}`, edge, edge + size / 2, "#f0ead8", width / 2);
    const [hp, maxHp, mp, maxMp] = client.vitals;
    const long = size * 12;
    [[hp, maxHp, "#b8382c"], [mp, maxMp, "#3a62b8"]].forEach(([value, most, color], i) => {
      const y = edge + size * (1.4 + i * 1.15);
      pen.fillStyle = "rgb(0 0 0 / 0.7)";
      pen.fillRect(edge, y, long, size);
      pen.fillStyle = color as string;
      pen.fillRect(edge + 1, y + 1, (long - 2) * Math.max(0, Math.min(1, Number(value) / Math.max(1, Number(most)))), size - 2);
      pen.font = `600 ${Math.round(size * 0.75)}px system-ui, sans-serif`;
      text(`${Number(value).toLocaleString("en")} / ${Number(most).toLocaleString("en")}`, edge + size * 0.4, y + size / 2, "#fff", long);
    });
    pen.font = `${size}px system-ui, sans-serif`;
    const recent = lines.filter(({ at }) => now - at < LINE_MS);
    recent.forEach((line, i) => text(line.name ? `${line.name}: ${line.text}` : line.text, edge, height - edge - size * (0.5 + 1.35 * (recent.length - 1 - i)), COLORS[line.channel] ?? "#fff", width - 2 * edge));
  }

  save(recording: Recording): void {
    const link = document.createElement("a");
    link.href = recording.url;
    link.download = recording.file;
    link.click();
    this.recordings = this.recordings.map((other) => (other.id === recording.id ? { ...other, saved: true } : other));
    this.changed();
  }

  remove(recording: Recording): void {
    URL.revokeObjectURL(recording.url);
    this.recordings = this.recordings.filter(({ id }) => id !== recording.id);
    this.changed();
  }
}

/** One for the whole window: recordings are still there after you change the character. */
export const cam = new Cam();
