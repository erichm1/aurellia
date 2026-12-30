// The icons of spells, items and the menu, enlarged without steps while Full HD is on. Until they are ready the drawn ones show.
import { ITEM_SIZE, loadArt, picture, watchArt } from "../game/art";
import { FINE } from "../game/fine";
import { getOptions, onOptions } from "../game/options";
import menuSheet from "./menu.png";

const style = document.documentElement.style;
const SHEETS = { "--spell-icons": () => picture("/sprites/icons.png"), "--menu-icons": () => picture(menuSheet), "--fine-items": async () => (await loadArt()).items };

function enlarged(sheet: HTMLImageElement | HTMLCanvasElement): Promise<string> {
  const { width, height } = sheet;
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [width, height];
  const context = canvas.getContext("2d")!;
  context.drawImage(sheet, 0, 0);
  const pixels = context.getImageData(0, 0, width, height).data;
  const worker = new Worker(new URL("../game/refiner.ts", import.meta.url), { type: "module" });
  return new Promise<string>((resolve, reject) => {
    worker.onerror = () => reject(new Error("The icons could not be enlarged."));
    worker.onmessage = ({ data }: MessageEvent<Uint8ClampedArray<ArrayBuffer>>) => {
      [canvas.width, canvas.height] = [width * FINE, height * FINE];
      context.putImageData(new ImageData(data, canvas.width, canvas.height), 0, 0);
      canvas.toBlob((blob) => (blob ? resolve(URL.createObjectURL(blob)) : reject(new Error("The icons could not be saved."))));
    };
    worker.postMessage({ sheet: pixels, width, height, tile: ITEM_SIZE }, [pixels.buffer]);
  }).finally(() => worker.terminate());
}

let round = 0;
let on = false;

async function show(): Promise<void> {
  const mine = ++round;
  for (const [name, load] of Object.entries(SHEETS)) {
    try {
      const url = await enlarged(await load());
      if (mine !== round) return URL.revokeObjectURL(url);
      style.setProperty(name, `url("${url}")`);
      style.setProperty(`${name}-look`, "auto");
    } catch {
      // Then these stay as they were drawn.
    }
  }
}

function apply(): void {
  if (getOptions().fullHd === on) return;
  on = !on;
  if (on) return void show();
  round++;
  for (const name of Object.keys(SHEETS)) for (const what of [name, `${name}-look`]) style.removeProperty(what);
}

/** Call it once, when the page begins. */
export function fineIcons(): void {
  apply();
  onOptions(apply);
  watchArt(() => on && void show()); // somebody drew new items
}
