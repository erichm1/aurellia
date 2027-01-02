// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it } from "vitest";
import { guardTab, MovementKeys } from "../src/input/keyboard";

const turns: number[] = [];
const keys = new MovementKeys((direction) => turns.push(direction));
let detach: () => void;
beforeEach(() => {
  document.body.innerHTML = "<input id='chat'>";
  turns.length = 0;
  detach = keys.attach();
});
afterEach(() => detach());

const chat = () => document.getElementById("chat")!;
const fire = (type: string, code: string, target: EventTarget = document.body, extra = {}) =>
  target.dispatchEvent(new KeyboardEvent(type, { code, bubbles: true, ...extra }));

it("treats WASD and arrows the same", () => {
  for (const code of ["KeyW", "ArrowUp"]) {
    fire("keydown", code);
    expect(keys.take()).toBe(0);
    fire("keyup", code);
  }
  expect(keys.take()).toBeNull();
});

it("combines keys from both sets into a diagonal", () => {
  fire("keydown", "KeyW");
  fire("keydown", "ArrowRight");
  expect(keys.take()).toBe(1);
});

it("does not double up when both sets point the same way", () => {
  fire("keydown", "KeyD");
  fire("keydown", "ArrowRight");
  fire("keydown", "KeyA");
  expect(keys.take()).toBe(2);
});

it("remembers a tap shorter than a frame, once", () => {
  fire("keydown", "KeyS");
  fire("keyup", "KeyS");
  expect(keys.take()).toBe(4);
  expect(keys.take()).toBeNull();
});

it("ignores keys typed into chat", () => {
  fire("keydown", "KeyW", chat());
  fire("keydown", "ArrowLeft", chat());
  expect(keys.take()).toBeNull();
});

it("stops walking when chat gets focus, even if the key stays down", () => {
  fire("keydown", "KeyW");
  chat().dispatchEvent(new FocusEvent("focusin", { bubbles: true }));
  expect(keys.take()).toBeNull();
});

it("turns on the spot with Ctrl, and takes no step afterwards", () => {
  for (const code of ["ArrowUp", "KeyD", "KeyS", "ArrowLeft"]) fire("keydown", code, document.body, { ctrlKey: true });
  expect(turns).toEqual([0, 2, 4, 6]);
  fire("keydown", "ArrowLeft", document.body, { ctrlKey: true, repeat: true });
  expect(turns.length).toBe(4);
  fire("keydown", "ArrowLeft", document.body, { repeat: true }); // Ctrl was let go first
  expect(keys.take()).toBeNull();
  fire("keydown", "KeyA", chat(), { ctrlKey: true });
  fire("keydown", "KeyA", document.body, { ctrlKey: true, shiftKey: true });
  expect(turns.length).toBe(4);
});

it("has the browser ask before Ctrl+W closes the tab, and only then", () => {
  const stop = guardTab();
  const asks = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
  expect(asks()).toBe(false);
  fire("keydown", "ControlLeft", document.body, { ctrlKey: true });
  expect(asks()).toBe(true);
  fire("keyup", "ControlLeft");
  expect(asks()).toBe(false);
  stop();
});

it("needs a new press after being told to forget, so that stairs do not carry you back", () => {
  fire("keydown", "KeyW");
  keys.clear();
  fire("keydown", "KeyW", document.body, { repeat: true });
  expect(keys.take()).toBeNull();
  fire("keyup", "KeyW");
  fire("keydown", "KeyW");
  expect(keys.take()).toBe(0);
});
