// What flies from whoever attacks to what they hit: arrows, bolts and magic. Drawn once, pointing right, and then turned.

/** The pictures are thought out on paper this much larger than they are in the world. */
const PAPER = 4;
const WIDE = 176;
const HIGH = 72;
const MIDDLE = HIGH / 2;
/** Outlines are only there to set it off from the ground. */
const THIN = 0.6;

/** In here the first is the middle of the light, the second the colour, and the third the edge. */
const SHADES: Record<string, [light: string, color: string, edge: string]> = {
  PHYSICAL: ["#f4efe2", "#a79f8f", "#4d463b"],
  FIRE: ["#fff3b0", "#ff8a2a", "#c22a08"],
  ICE: ["#f2fcff", "#7fd0ff", "#1f6fc0"],
  NATURE: ["#eaffb8", "#7fd24a", "#2c7a1e"],
  ARCANE: ["#fbeaff", "#b06bff", "#5a1fb8"],
  HOLY: ["#fffdf0", "#ffdc6a", "#c9861a"],
};

/** The name of a picture. Arrows and bolts can burn or freeze, and everything else looks like its element. */
export function shotKey(element: string, look = ""): string {
  const kind = SHADES[element] ? element : "PHYSICAL";
  return ["ARROW", "BOLT", "BONE"].includes(look) ? `${look}:${kind}` : kind;
}

/** How long it flies: far shots are faster, so that nothing takes long. */
export const flightMs = (dx: number, dy: number): number => Math.round(150 * Math.sqrt(Math.max(1, Math.hypot(dx, dy))));

/** Magic bursts where it lands. Arrows and stones only hit. */
export const bursts = (key: string): boolean => !key.includes(":") && key !== "PHYSICAL";

/** Painted for a screen that shows each point of the world as `detail` pixels: one pixel of the picture is one of the screen. */
export function paintShot(key: string, detail: number): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil((WIDE * detail) / PAPER);
  canvas.height = Math.ceil((HIGH * detail) / PAPER);
  const c = canvas.getContext("2d")!;
  c.scale(detail / PAPER, detail / PAPER);
  c.lineJoin = c.lineCap = "round";
  const [look, element] = key.includes(":") ? key.split(":") : ["", key];
  const shades = SHADES[element];
  if (look === "BONE") bone(c);
  else if (look === "BOLT") quarrel(c, element, shades);
  else if (look) (ARROWS[element] ?? woodArrow)(c, shades);
  else if (element === "PHYSICAL") stone(c, shades);
  else {
    tail(c, shades, element === "FIRE" ? 1.15 : 0.9);
    MAGIC[element](c, shades);
  }
  return canvas;
}

type Pen = CanvasRenderingContext2D;
type Shades = [string, string, string];
type Painter = (c: Pen, shades: Shades) => void;
const ARROWS: Record<string, Painter> = { ICE: iceArrow, NATURE: vineArrow, FIRE: fireArrow, ARCANE: lightArrow, HOLY: lightArrow };
const MAGIC: Record<string, Painter> = { FIRE: ball, ICE: shard, NATURE: leaf, ARCANE: orb, HOLY: lance };

/** Light from above and shadow below, inside what was drawn last. This is what makes it round. */
function volume(c: Pen, top: number, bottom: number, strength = 1): void {
  c.save();
  c.clip();
  const light = c.createLinearGradient(0, top, 0, bottom);
  light.addColorStop(0, `rgb(255 255 255 / ${0.5 * strength})`);
  light.addColorStop(0.42, "rgb(255 255 255 / 0)");
  light.addColorStop(0.58, "rgb(0 0 0 / 0)");
  light.addColorStop(1, `rgb(10 4 20 / ${0.5 * strength})`);
  c.fillStyle = light;
  c.fillRect(0, top, WIDE, bottom - top);
  c.restore();
}

function shape(c: Pen, points: number[][], fill: string, line?: string, width = 5): void {
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.closePath();
  if (line) {
    c.strokeStyle = line;
    c.lineWidth = width * THIN;
    c.stroke();
  }
  c.fillStyle = fill;
  c.fill();
  const heights = points.map(([, y]) => y);
  if (line) volume(c, Math.min(...heights), Math.max(...heights));
}

/** Fire has no corners in front and thin ends behind, where it also fades. Every other point is the end of a flame. */
function flame(c: Pen, ends: number[][], front: number, half: number, fill: string, back: string): void {
  const last = Math.min(...ends.map(([x]) => x));
  const heat = c.createLinearGradient(last, 0, front, 0);
  heat.addColorStop(0, `${back}30`);
  heat.addColorStop(0.45, back);
  heat.addColorStop(1, fill);
  c.fillStyle = heat;
  c.beginPath();
  c.moveTo(front, MIDDLE);
  c.bezierCurveTo(front, MIDDLE - half * 0.8, front - half, MIDDLE - half, front - half * 1.6, MIDDLE - half);
  let [fromX, fromY] = [front - half * 1.6, MIDDLE - half];
  ends.forEach(([x, y], i) => {
    const next = ends[i + 1];
    const [rootX, rootY] = next ? [Math.max(x, next[0]) + half * 0.8, (y + next[1]) / 2] : [front - half * 1.6, MIDDLE + half];
    c.quadraticCurveTo((fromX + x) / 2, fromY, x, y);
    c.quadraticCurveTo((rootX + x) / 2, rootY, rootX, rootY);
    [fromX, fromY] = [rootX, rootY];
  });
  c.bezierCurveTo(front - half, MIDDLE + half, front, MIDDLE + half * 0.8, front, MIDDLE);
  c.fill();
}

/** A round shaft. */
const rod = (c: Pen, from: number, to: number, half: number, color: string, line: string): void =>
  shape(c, [[from, MIDDLE - half], [to, MIDDLE - half], [to, MIDDLE + half], [from, MIDDLE + half]], color, line, 5);

function glow(c: Pen, x: number, radius: number, color: string, strength: number): void {
  const light = c.createRadialGradient(x, MIDDLE, 1, x, MIDDLE, radius);
  light.addColorStop(0, color);
  light.addColorStop(1, `${color}00`);
  c.globalAlpha = strength;
  c.fillStyle = light;
  c.fillRect(x - radius, MIDDLE - radius, 2 * radius, 2 * radius);
  c.globalAlpha = 1;
}

/** The light that magic leaves behind it. */
function tail(c: Pen, [light, color]: Shades, thick: number): void {
  for (const [shade, half, from] of [[color, 20, 6], [light, 8, 50]] as const) {
    const fading = c.createLinearGradient(from, 0, 132, 0);
    fading.addColorStop(0, `${shade}00`);
    fading.addColorStop(1, `${shade}d0`);
    c.fillStyle = fading;
    c.beginPath();
    c.moveTo(from, MIDDLE);
    c.quadraticCurveTo(90, MIDDLE - half * thick, 134, MIDDLE - half * thick * 0.8);
    c.lineTo(134, MIDDLE + half * thick * 0.8);
    c.quadraticCurveTo(90, MIDDLE + half * thick, from, MIDDLE);
    c.fill();
  }
  glow(c, 134, 36, color, 0.75);
}

function ball(c: Pen, [light, color, edge]: Shades): void {
  flame(c, [[84, 6], [58, 20], [40, 37], [62, 51], [88, 65]], 164, 25, color, edge);
  flame(c, [[100, 18], [78, 28], [66, 38], [84, 46], [104, 54]], 162, 20, light, color);
  const heart = c.createRadialGradient(145, MIDDLE - 3, 2, 140, MIDDLE, 17);
  heart.addColorStop(0, "#ffffff");
  heart.addColorStop(0.45, light);
  heart.addColorStop(1, `${color}00`);
  c.fillStyle = heart;
  c.beginPath();
  c.arc(140, MIDDLE, 17, 0, 7);
  c.fill();
}

function shard(c: Pen, [light, color, edge]: Shades): void {
  shape(c, [[172, 36], [140, 22], [96, 29], [86, 36], [96, 43], [140, 50]], color, edge);
  shape(c, [[170, 35], [140, 24], [98, 30], [90, 35]], light);
  shape(c, [[122, 22], [104, 11], [110, 25]], light, edge, 4);
  shape(c, [[122, 50], [104, 61], [110, 47]], color, edge, 4);
}

function leaf(c: Pen, [light, color, edge]: Shades): void {
  c.beginPath();
  c.moveTo(170, MIDDLE);
  c.quadraticCurveTo(134, 8, 92, MIDDLE);
  c.quadraticCurveTo(134, 64, 170, MIDDLE);
  c.strokeStyle = edge;
  c.lineWidth = 6;
  c.stroke();
  c.fillStyle = color;
  c.fill();
  volume(c, 20, 52);
  c.strokeStyle = light;
  c.lineWidth = 2;
  c.beginPath();
  for (const [x1, y1, x2, y2] of [[80, 36, 162, 36], [110, 36, 122, 27], [110, 36, 122, 45], [130, 36, 142, 28], [130, 36, 142, 44]]) {
    c.moveTo(x1, y1);
    c.lineTo(x2, y2);
  }
  c.stroke();
}

function orb(c: Pen, [light, color, edge]: Shades): void {
  const round = c.createRadialGradient(132, MIDDLE - 5, 2, 136, MIDDLE, 20);
  round.addColorStop(0, "#ffffff");
  round.addColorStop(0.35, light);
  round.addColorStop(0.75, color);
  round.addColorStop(1, edge);
  c.fillStyle = round;
  c.beginPath();
  c.arc(136, MIDDLE, 18, 0, 7);
  c.fill();
  c.strokeStyle = light;
  c.lineWidth = 3;
  c.beginPath();
  c.ellipse(136, MIDDLE, 28, 9, -0.6, 0, 7);
  c.stroke();
}

function lance(c: Pen, [light, color, edge]: Shades): void {
  shape(c, [[174, 36], [138, 25], [60, 33], [60, 39], [138, 47]], color, edge, 4);
  shape(c, [[170, 36], [138, 30], [70, 35], [70, 37], [138, 42]], light);
  shape(c, [[138, 12], [143, 31], [143, 41], [138, 60], [133, 41], [133, 31]], light, color, 3);
}

function stone(c: Pen, [light, color, edge]: Shades): void {
  shape(c, [[152, 30], [142, 18], [124, 18], [112, 30], [114, 46], [128, 55], [146, 50]], color, edge, 7);
  shape(c, [[142, 22], [126, 21], [117, 31], [130, 32]], light);
}

function bone(c: Pen): void {
  glow(c, 120, 36, "#8dffb0", 0.5);
  for (const [color, width, knob] of [["#2c2419", 13, 10.5], ["#a8966c", 9, 8.5], ["#efe7cd", 6, 7]] as const) {
    c.strokeStyle = c.fillStyle = color;
    c.lineWidth = width;
    c.beginPath();
    c.moveTo(84, MIDDLE);
    c.lineTo(146, MIDDLE);
    c.stroke();
    for (const [x, y] of [[80, 28], [80, 44], [150, 28], [150, 44]]) {
      c.beginPath();
      c.arc(x, y, knob, 0, 7);
      c.fill();
    }
  }
}

function stroke(c: Pen, points: number[][], color: string, width: number): void {
  c.strokeStyle = color;
  c.lineWidth = width;
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.stroke();
}

/** The same above and below the middle. */
const both = (points: number[][]): number[][][] => [points, points.map(([x, y]) => [x, HIGH - y])];

/** Long and light: wood, white feathers and a leaf of steel. */
function woodArrow(c: Pen): void {
  rod(c, 24, 148, 3, "#b98247", "#2a1a0d");
  for (const half of both([[62, 33], [48, 21], [16, 21], [26, 33]])) shape(c, half, "#f6f1e4", "#2a1a0d", 4);
  for (const half of both([[46, 32], [38, 23], [31, 23], [38, 32]])) shape(c, half, "#c8402f");
  shape(c, [[172, MIDDLE], [140, MIDDLE - 12], [147, MIDDLE], [140, MIDDLE + 12]], "#c3ccd8", "#39424f", 5);
  shape(c, [[170, MIDDLE - 0.5], [142, MIDDLE - 10], [148, MIDDLE - 0.5]], "#f7faff");
  rod(c, 138, 145, 4.5, "#8a6a3a", "#2a1a0d");
}

/** A wooden arrow whose head burns, with flames blown back along the shaft. */
function fireArrow(c: Pen, [light, color, edge]: Shades): void {
  rod(c, 24, 120, 3, "#8a5a30", "#2a1a0d");
  for (const half of both([[58, 33], [46, 22], [16, 22], [26, 33]])) shape(c, half, "#3b3029", "#1a100a", 4);
  glow(c, 138, 36, color, 0.9);
  flame(c, [[104, 6], [80, 19], [56, 36], [84, 52], [108, 66]], 174, 20, color, edge);
  flame(c, [[118, 20], [98, 29], [84, 38], [102, 45], [120, 52]], 170, 13, light, color);
  shape(c, [[172, 36], [146, 28], [150, 36], [146, 44]], "#fffbe0");
}

/** Nothing but ice: a clear shaft, splinters for feathers and a jagged crystal in front. */
function iceArrow(c: Pen, [light, color, edge]: Shades): void {
  glow(c, 134, 36, color, 0.55);
  shape(c, [[20, 36], [44, 31], [112, 30], [112, 42], [44, 41]], "#b9e8ff", edge, 5);
  stroke(c, [[46, 34], [108, 33]], "#ffffff", 3);
  for (const half of both([[64, 31], [38, 8], [44, 31]])) shape(c, half, color, edge, 4);
  for (const half of both([[44, 31], [14, 15], [26, 33]])) shape(c, half, light, edge, 4);
  for (const half of both([[126, 28], [98, 10], [108, 30]])) shape(c, half, light, edge, 4);
  shape(c, [[174, 36], [146, 20], [118, 24], [106, 36], [118, 48], [146, 52]], color, edge, 5);
  shape(c, [[170, 35], [146, 23], [120, 26], [110, 35]], light);
  shape(c, [[146, 23], [134, 35], [120, 26]], "#ffffff");
  for (const [x, y] of [[74, 14], [88, 58], [56, 62], [6, 34]]) {
    for (const [dx, dy] of [[5, 0], [0, 5], [4, 4], [4, -4]]) stroke(c, [[x - dx, y - dy], [x + dx, y + dy]], "#ffffff", 2);
  }
}

/** Grown, not made: a twisted vine with thorns, leaves for feathers and a thorn that drips poison. */
function vineArrow(c: Pen, [light, color, edge]: Shades): void {
  glow(c, 146, 28, color, 0.5);
  const vine = (shift: number) => Array.from({ length: 27 }, (_, i) => [24 + i * 4, MIDDLE + Math.sin(i * 0.75 + shift) * 5]);
  for (const [points, brown] of [[vine(Math.PI), "#5b4020"], [vine(0), "#4d8a2c"]] as const) {
    stroke(c, points, "#17300f", 10);
    stroke(c, points, brown, 5);
  }
  for (const half of both([[88, 30], [80, 17], [98, 30]])) shape(c, half, "#d8c48a", "#17300f", 3);
  for (const half of both([[112, 30], [106, 19], [122, 30]])) shape(c, half, "#d8c48a", "#17300f", 3);
  for (const side of [-1, 1]) {
    for (const [root, tip, fill] of [[62, 20, color], [44, 4, light]] as const) {
      c.beginPath();
      c.moveTo(root, MIDDLE + 3 * side);
      c.quadraticCurveTo(root - 6, MIDDLE + 30 * side, tip, MIDDLE + 24 * side);
      c.quadraticCurveTo(tip + 6, MIDDLE + 6 * side, root, MIDDLE + 3 * side);
      c.strokeStyle = edge;
      c.lineWidth = 5;
      c.stroke();
      c.fillStyle = fill;
      c.fill();
      volume(c, side < 0 ? 6 : 38, side < 0 ? 34 : 66);
      stroke(c, [[root - 4, MIDDLE + 7 * side], [tip + 9, MIDDLE + 20 * side]], edge, 2.5);
    }
  }
  c.beginPath();
  c.moveTo(174, MIDDLE);
  c.quadraticCurveTo(146, 24, 122, 20);
  c.quadraticCurveTo(134, 36, 122, 52);
  c.quadraticCurveTo(146, 48, 174, MIDDLE);
  c.strokeStyle = "#17300f";
  c.lineWidth = 6;
  c.stroke();
  c.fillStyle = "#5fae34";
  c.fill();
  volume(c, 20, 52);
  shape(c, [[166, 35], [144, 28], [132, 25], [138, 35]], light);
  for (const [x, y, size] of [[140, 60, 4], [126, 65, 2.5]]) {
    c.fillStyle = "#b6ff4a";
    c.beginPath();
    c.arc(x, y, size, 0, 7);
    c.fill();
  }
}

/** Pure light in the shape of an arrow. */
function lightArrow(c: Pen, shades: Shades): void {
  const [light, color, edge] = shades;
  tail(c, shades, 0.6);
  stroke(c, [[34, MIDDLE], [140, MIDDLE]], edge, 11);
  stroke(c, [[34, MIDDLE], [140, MIDDLE]], light, 5);
  for (const x of [22, 38, 54]) for (const half of both([[x + 16, 34], [x, 20]])) {
    stroke(c, half, edge, 9);
    stroke(c, half, color, 4);
  }
  shape(c, [[174, MIDDLE], [128, 14], [142, MIDDLE], [128, 58]], color, edge, 5);
  shape(c, [[168, MIDDLE], [138, 24], [148, MIDDLE], [138, 48]], light);
}

/** What a crossbow shoots: black wood bound in brass, blades of steel for feathers, and a long square point that goes through armour. */
function quarrel(c: Pen, element: string, shades: Shades): void {
  const plain = element === "PHYSICAL";
  const [light, color, edge] = plain ? ["#f4f8ff", "#8d99ab", "#171c25"] : shades;
  if (plain) {
    // The air it tears apart.
    for (const [y, from, strength] of [[27, 14, 0.5], [36, 0, 0.8], [45, 14, 0.5]]) {
      const fading = c.createLinearGradient(from, 0, 70, 0);
      fading.addColorStop(0, "rgb(255 255 255 / 0)");
      fading.addColorStop(1, `rgb(255 255 255 / ${strength})`);
      c.fillStyle = fading;
      c.fillRect(from, y - 0.8, 70 - from, 1.6);
    }
  } else {
    tail(c, shades, 0.75);
    glow(c, 140, 34, color, 0.6);
  }
  // Blades, swept back.
  for (const half of both([[92, 32], [70, 17], [48, 15], [58, 32]])) {
    shape(c, half, plain ? "#77839a" : color, edge, 5);
    stroke(c, [half[1], half[2]], light, 1.6);
  }
  rod(c, 52, 118, 5.5, "#33262b", "#0d0a0c");
  stroke(c, [[56, 33.4], [114, 33.4]], "rgb(255 235 225 / 0.35)", 1.4);
  for (const x of [56, 92]) rod(c, x, x + 5, 6.6, "#d2a24a", "#3a2508");
  rod(c, 108, 120, 8, plain ? "#616d80" : color, edge);
  // Four faces that meet in the point: two of them can be seen, and the edge between them shines.
  shape(c, [[175, 36], [132, 23], [118, 30], [118, 42], [132, 49]], plain ? "#5d687a" : edge, edge, 6);
  shape(c, [[174, 36], [132, 24.5], [119, 31], [119, 36]], plain ? "#c6d0de" : color);
  shape(c, [[174, 36], [132, 47.5], [119, 41], [119, 36]], plain ? "#667287" : edge);
  shape(c, [[174, 36], [132, 24.5], [136, 30]], light);
  stroke(c, [[121, 36], [171, 36]], light, 1.8);
  if (!plain) for (const [x, y, size] of [[104, 14, 2.6], [90, 60, 2.2], [120, 60, 1.8], [72, 8, 1.6]]) {
    c.fillStyle = light;
    c.beginPath();
    c.arc(x, y, size, 0, 7);
    c.fill();
  }
}
