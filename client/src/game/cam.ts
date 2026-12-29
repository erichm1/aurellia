// The cam: records what you see of the world as a video, with your name, your health and what is said below it.
// Nothing is sent anywhere. Recordings stay in the memory of this window until you save them.

import * as p from "../net/protocol";
import type { ChatLine, GameClient } from "./GameClient";

const FRAMES = 30;
const BITS = 5_000_000;
/** The longest side of the video. */
const WIDEST = 1600;
/** It stops by itself then, so that it cannot fill up the memory: about 2 GB. */
export const LONGEST_MS = 60 * 60_000;
const LINES = 5;
const LINE_MS = 12_000;
/** What everybody may read. What is said in private, in a group or a guild stays out of the video. */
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

export const formatsHere = (): string[] => (typeof MediaRecorder === "undefined" ? [] : FORMATS.filter((type) => MediaRecorder.isTypeSupported(type)));

class Cam {
  /** Since when it has been recording, or null. */
  since: number | null = null;
  recordings: Recording[] = [];
  problem = "";
  private film: { client: GameClient; canvas: HTMLCanvasElement; pen: CanvasRenderingContext2D; recorder: MediaRecorder; lines: (ChatLine & { at: number })[]; quiet: () => void; timer: number } | null = null;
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

  start(client: GameClient, view: HTMLCanvasElement, formats = formatsHere()): void {
    if (this.recording) return;
    this.problem = "";
    if (!formats.length) return this.fail("This browser cannot record video.");
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = videoSize(view.width, view.height);
    const pen = canvas.getContext("2d", { alpha: false })!;
    const [type, ...others] = formats;
    const began = new Date();
    const since = performance.now();
    const chunks: Blob[] = [];
    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(canvas.captureStream(FRAMES), { mimeType: type, videoBitsPerSecond: BITS });
    } catch {
      return this.start(client, view, others);
    }
    recorder.ondataavailable = ({ data }) => data.size && chunks.push(data);
    // Some say that they can record a format and then fail at the first picture.
    recorder.onerror = () => {
      const nothing = !chunks.length;
      this.stop();
      if (nothing) this.start(client, view, others);
    };
    recorder.onstop = () => {
      for (const track of recorder.stream.getTracks()) track.stop();
      if (!chunks.length) return;
      const blob = new Blob(chunks, { type: type.split(";")[0] });
      const name = client.me.info.name;
      this.recordings = [{ id: ++this.number, name: `${name}, ${began.toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit" })}`, file: fileName(name, began, type), url: URL.createObjectURL(blob), size: blob.size, ms: ended - since, saved: false }, ...this.recordings];
      this.changed();
    };
    let ended = since;
    const lines: (ChatLine & { at: number })[] = [];
    const quiet = client.on("chat", (line) => {
      if (!(String(line.channel) in COLORS)) return;
      lines.push({ ...line, at: performance.now() });
      if (lines.length > LINES) lines.shift();
    });
    this.film = { client, canvas, pen, recorder, lines, quiet: () => ((ended = performance.now()), quiet()), timer: window.setInterval(() => (performance.now() - since > LONGEST_MS ? this.stop() : this.changed()), 1000) };
    this.since = since;
    this.last = 0;
    this.shoot(view, since);
    recorder.start(1000);
    this.changed();
  }

  stop(): void {
    const { film } = this;
    if (!film) return;
    this.film = this.since = null;
    clearInterval(film.timer);
    film.quiet();
    if (film.recorder.state !== "inactive") film.recorder.stop();
    this.changed();
  }

  private fail(text: string): void {
    this.problem = text;
    this.changed();
  }

  /** Called whenever the game has drawn a picture, while that is still there. */
  shoot(view: HTMLCanvasElement, now = performance.now()): void {
    if (!this.film || now - this.last < 1000 / FRAMES - 4) return;
    this.last = now;
    const { client, canvas, pen, lines } = this.film;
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
