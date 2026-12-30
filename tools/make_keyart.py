"""Paints the picture of the login page from the game's own creature models.

    python -m pip install numpy scipy pillow        (in an environment of its own; the game does not need them)
    python tools/make_keyart.py [width]

The creatures are those of nightmares.py, sculpted in detail in keyart_models.py. They stand in
front of a camera, with the moon behind them and lava below.
Writes client/src/ui/keyart.webp.
"""

import math
import random
import sys
from pathlib import Path

import numpy as np
from keyart_models import GLOWING, SCULPTED
from PIL import Image, ImageDraw
from scipy import ndimage as nd

TARGET = Path(__file__).resolve().parents[1] / "client" / "src" / "ui" / "keyart.webp"
W = int(sys.argv[1]) if len(sys.argv) > 1 else 2400
H = W * 9 // 16
U = W / 2400  # everything below is written for a picture this wide
SHARP = 1.5  # creatures are drawn this much larger, and then made smaller, for smooth edges

INK, TEAL, HAZE = np.array([7, 12, 13]) / 255, np.array([16, 38, 40]) / 255, np.array([58, 74, 78]) / 255
GOLD, EMBER, VIOLET = np.array([1.0, 0.76, 0.34]), np.array([1.0, 0.42, 0.12]), np.array([0.62, 0.30, 0.95])


def fbm(shape, size, seed, octaves=5):
    """Soft noise from 0 to 1 whose largest spots are `size` pixels wide."""
    rng, total, sums = np.random.default_rng(seed), np.zeros(shape, np.float32), 0
    for octave in range(octaves):
        cell = max(2.0, size / 2**octave)
        rows, columns = int(shape[0] / cell) + 4, int(shape[1] / cell) + 4
        grid = Image.fromarray(rng.random((rows, columns)).astype(np.float32))
        part = (1, 1, 1 + shape[1] / cell, 1 + shape[0] / cell)
        total += np.asarray(grid.resize((shape[1], shape[0]), Image.BICUBIC, box=part)) / 2**octave
        sums += 1 / 2**octave
    return np.clip(total / sums, 0, 1)


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


class Portrait:
    """Takes the same calls as creatures.Model, and draws them for a camera in front of the creature."""

    def __init__(self, unit, yaw=0.0, pitch=-0.12, near=95.0):
        self.unit, self.near = unit * SHARP, near
        self.turn, self.tilt = (math.cos(yaw), math.sin(yaw)), (math.cos(pitch), math.sin(pitch))
        self.ox = self.oy = 0
        self.parts, self.jobs, self.ramps = 0, [], []

    def new_part(self):
        self.parts += 1
        return self.parts

    def look(self, at):
        """Across, down and towards the camera, and how much larger it is for being close."""
        f, s, z = at
        across, ahead = s * self.turn[0] + f * self.turn[1], f * self.turn[0] - s * self.turn[1]
        up, ahead = z * self.tilt[0] - ahead * self.tilt[1], ahead * self.tilt[0] + z * self.tilt[1]
        close = self.near / (self.near - ahead)
        return across * close, -up * close, ahead, close

    def tone(self, colors):
        if colors not in self.ramps:
            self.ramps.append(colors)
        return self.ramps.index(colors)

    def ball(self, at, radius, colors, part=None, rough=0.5, dim=0.0):
        part = part or self.new_part()
        self.jobs.append(("ball", at, radius, self.tone(list(colors)), dim, part))

    def limb(self, points, colors, part=None, rough=0.5, dim=0.0, rings=None):
        part, count = part or self.new_part(), 0.0
        for a, b in zip(points, points[1:]):
            far = math.dist(a[:3], b[:3])
            steps = max(1, math.ceil(far / max(0.12, 0.09 * min(a[3], b[3]))))
            for i in range(steps + 1):
                t = i / steps
                f, s, z, r = (a[k] + (b[k] - a[k]) * t for k in range(4))
                count += far / steps / 0.9
                self.ball((f, s, z), r, rings[1] if rings and int(count) % rings[0] == 0 else colors, part, rough, dim)
        return part

    def skin(self, corners, colors, part=None, rough=0.4, dim=0.0):
        part = part or self.new_part()
        self.jobs.append(("skin", corners, 0, self.tone(list(colors)), dim, part))
        return part

    def paint(self, seed, moon, moonlight, below, underlight, hide, night, veins):
        """Returns colour, light of its own and coverage, and where its feet are in that picture."""
        spots = [self.look(at) + (r,) for kind, at, r, *_ in self.jobs if kind == "ball"] + [self.look(c) + (0,) for kind, cs, *_ in self.jobs if kind == "skin" for c in cs]
        k, edge = self.unit, 6
        left, right = min(x - r * c for x, _, _, c, r in spots) * k - edge, max(x + r * c for x, _, _, c, r in spots) * k + edge
        top, bottom = min(y - r * c for _, y, _, c, r in spots) * k - edge, max(y + r * c for _, y, _, c, r in spots) * k + edge
        w, h = math.ceil(right - left), math.ceil(bottom - top)
        depth, normal = np.full((h, w), -1e9, np.float32), np.zeros((h, w, 3), np.float32)
        tone, dark, part = np.full((h, w), -1, np.int16), np.zeros((h, w), np.float32), np.zeros((h, w), np.int32)
        thin = np.zeros((h, w), bool)
        for kind, at, radius, ramp, dim, number in self.jobs:
            if kind == "ball":
                x, y, z, close = self.look(at)
                cx, cy, r = x * k - left, y * k - top, max(1.0, radius * close * k)
                x1, x2, y1, y2 = max(0, int(cx - r)), min(w, int(cx + r) + 2), max(0, int(cy - r)), min(h, int(cy + r) + 2)
                dy, dx = np.ogrid[y1:y2, x1:x2]
                dx, dy = (dx + 0.5 - cx) / r, (dy + 0.5 - cy) / r
                rest = 1 - dx * dx - dy * dy
                up = np.sqrt(np.maximum(rest, 0))
                box = (slice(y1, y2), slice(x1, x2))
                hit = (rest > 0) & (z + up * radius > depth[box])
                depth[box][hit] = (z + up * radius)[hit]
                normal[box][hit] = np.stack([np.broadcast_to(dx, rest.shape), np.broadcast_to(dy, rest.shape), up], -1)[hit]
                shade = 0.0
            else:
                a, b, c = ((x * k - left, y * k - top, z) for x, y, z, _ in map(self.look, at))
                size = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                if abs(size) < 1:
                    continue
                x1, x2 = max(0, int(min(a[0], b[0], c[0]))), min(w, int(max(a[0], b[0], c[0])) + 2)
                y1, y2 = max(0, int(min(a[1], b[1], c[1]))), min(h, int(max(a[1], b[1], c[1])) + 2)
                py, px = np.mgrid[y1:y2, x1:x2] + 0.5
                v = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / size
                q = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / size
                box = (slice(y1, y2), slice(x1, x2))
                # The skin hangs a little between the bones, and its lower edge is worn into arcs.
                worn = 1 - 0.16 * np.sin(np.pi * np.clip(q / np.maximum(v + q, 1e-3), 0, 1))
                z = a[2] + v * (b[2] - a[2]) + q * (c[2] - a[2])
                hit = (v >= 0) & (q >= 0) & (v + q <= worn) & (z > depth[box])
                depth[box][hit] = z[hit]
                bend = np.cos(np.pi * np.clip(q / np.maximum(v + q, 1e-3), 0, 1)) * (v + q)
                facing = np.stack([bend * 0.75, 0.35 * (v + q) - 0.1, np.full_like(v, 0.8)], -1)
                normal[box][hit] = (facing / np.linalg.norm(facing, axis=-1, keepdims=True))[hit]
                shade = (v * 0.35)[hit]
            tone[box][hit], dark[box][hit], part[box][hit], thin[box][hit] = ramp, dim + shade, number, kind == "skin"
        there = tone >= 0
        # Hide: scales, and wrinkles over them.
        rng = np.random.default_rng(seed)
        smoothed = [nd.gaussian_filter(normal[..., i], 0.16 * k) for i in range(3)]  # muscles flow into each other
        for i in range(3):
            normal[..., i] = np.where(there, smoothed[i], normal[..., i])
        seeds = np.ones((h, w), bool)
        amount = int(w * h / (k * 1.05) ** 2)
        seeds[rng.integers(0, h, amount), rng.integers(0, w, amount)] = False
        cell = np.minimum(nd.distance_transform_edt(seeds) / (k * 0.62), 1.3).astype(np.float32)
        bumps = -cell * 0.5 + fbm((h, w), k * 3.2, seed + 1) * 2.4
        gy, gx = np.gradient(nd.gaussian_filter(bumps, 0.6 * SHARP))
        push = hide * k * 0.17 * np.where(thin, 0.35, 1)
        normal[..., 0] -= gx * push
        normal[..., 1] -= gy * push
        normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-6)
        # What lies in a hollow is darker.
        cover, solid = there.astype(np.float32), np.where(there, depth, 0)
        hollow = np.zeros((h, w), np.float32)
        for reach, deep in ((0.9, 1.6), (3.2, 5.0)):
            around = nd.gaussian_filter(solid, reach * k) / np.maximum(nd.gaussian_filter(cover, reach * k), 1e-3)
            hollow += np.clip((around - depth) / deep, 0, 1) * 0.5
        step = nd.maximum_filter(np.where(there, depth, -1e3), int(2 * SHARP) | 1) - depth
        line = np.where(step > 1.1, 0.42, 1.0)
        light = lambda way: np.clip(normal @ (np.array(way) / np.linalg.norm(way)).astype(np.float32), 0, 1)  # noqa: E731
        key = light((-0.45, -0.75, 0.62))
        level = key * 0.62 + 0.16 - dark * 0.8 - np.minimum(cell, 1) * 0.10 * hide
        color, own = np.zeros((h, w, 3), np.float32), np.zeros((h, w, 3), np.float32)
        for number, ramp in enumerate(self.ramps):
            spot = tone == number
            shades = np.array(ramp, np.float32) / 255
            glowing = ramp[0] in GLOWING
            at = np.clip(level[spot] * len(ramp) if not glowing else np.clip(normal[spot][:, 2], 0, 1) ** 1.5 * (len(ramp) - 0.01), 0, len(ramp) - 1)
            low = at.astype(int)
            high = np.minimum(low + 1, len(ramp) - 1)
            mixed = shades[low] + (shades[high] - shades[low]) * (at - low)[:, None]
            color[spot] = mixed
            if glowing:
                own[spot] = mixed**1.3
        shaded = night * color * ((1 - 0.78 * np.clip(hollow, 0, 1)) * line)[..., None]
        shaded *= np.array([0.80, 0.92, 1.0])  # the night takes the red away
        away = 1 - normal[..., 2]
        rim = smooth(0.30, 0.86, away) * light(moon) * (1 - 0.5 * hollow)
        shaded += rim[..., None] * np.array(moonlight) * 1.45
        shaded += (light(below) ** 1.4 * (1 - 0.7 * hollow) * smooth(0.25, 1.0, np.linspace(0, 1, h))[:, None])[..., None] * np.array(underlight) * (0.25 + color) * 1.5
        gloss = np.clip(light((-0.3, -0.62, 0.72)), 0, 1) ** 34
        shaded += gloss[..., None] * 0.20 * np.array([0.8, 0.95, 1.0]) * ~thin[..., None]
        shaded += thin[..., None] * np.array(moonlight) * (0.10 + 0.12 * bumps[..., None])  # light shines through a wing
        if veins:  # cracks in the hide with light in them
            tint, much, (vx, vy), reach = veins
            crack = smooth(0.030, 0.0, np.abs(fbm((h, w), k * 9, seed + 5, 5) - 0.5)) * smooth(0.40, 0.62, fbm((h, w), k * 14, seed + 6, 2)) * ~thin * (own.sum(-1) == 0) * there
            gy, gx = np.mgrid[0:h, 0:w]
            crack = crack * much * np.exp(-np.hypot(gx - (vx * k - left), gy - (vy * k - top)) / (reach * k))
            own = own + crack[..., None] * np.array(tint)
        shaded = np.where(own.sum(-1, keepdims=True) > 0.25, own, shaded + own)
        size = (round(w / SHARP), round(h / SHARP))
        fit = lambda layer: np.asarray(Image.fromarray(layer.astype(np.float32)).resize(size, Image.LANCZOS))  # noqa: E731
        alpha = np.clip(fit(cover), 0, 1)
        planes = lambda layer: np.stack([fit(layer[..., i] * cover) for i in range(3)], -1)  # noqa: E731
        return np.clip(planes(shaded), 0, 2), np.clip(planes(own), 0, 2), alpha, (-left / SHARP, -top / SHARP)


# ---------------------------------------------------------------- the scene

picture, shining = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 3), np.float32)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / U  # in units of the large picture
MOON, SIZE = (1610, 430), 395


def lay(color, alpha):
    picture[:] = picture * (1 - alpha[..., None]) + color * alpha[..., None]


def place(name, x, y, unit, seed, *, yaw=0.0, pitch=-0.12, moonlight=GOLD, underlight=EMBER, fog=0.0, hide=1.0, near=95.0, moon=None, night=0.55, veins=None):
    """Puts a creature with its feet at x, y. `fog` is how much of the haze lies in front of it."""
    model = Portrait(unit * U, yaw, pitch, near)
    SCULPTED[name](model)
    way = moon or (np.sign(MOON[0] - x) * 0.6, -0.75, -0.1)
    color, own, alpha, (left, top) = model.paint(seed, way, moonlight, (0.1, 0.9, 0.35), underlight, hide, night, veins)
    x0, y0 = round(x * U - left), round(y * U - top)
    h, w = alpha.shape
    sx, sy = max(0, -x0), max(0, -y0)
    ex, ey = min(w, W - x0), min(h, H - y0)
    if ex <= sx or ey <= sy:
        return
    box, part = (slice(y0 + sy, y0 + ey), slice(x0 + sx, x0 + ex)), (slice(sy, ey), slice(sx, ex))
    mist = HAZE * np.array([0.75, 0.95, 1.0])
    seen = color[part] * (1 - fog) + mist * fog * alpha[part][..., None]
    picture[box] = picture[box] * (1 - alpha[part][..., None]) + seen
    shining[box] = shining[box] * (1 - alpha[part][..., None]) + own[part] * (1 - fog * 0.5)


def bank(height, thick, strength, seed, tint=HAZE):
    """Fog that lies at a height."""
    noise = fbm((H, W), 620 * U, seed)
    lay(tint, np.clip(np.exp(-(((yy - height) / thick) ** 2)) * strength * smooth(0.25, 0.85, noise), 0, 1))


def ridge(base, rise, size, seed, color, sharp=1.6):
    """Mountains, with light on the side of the moon."""
    line = fbm((4, W), size * U, seed, 7)[1]
    top = base - rise * line**sharp * 1.8
    inside = smooth(-1.2, 1.2, yy - top[None, :] / 1.0)
    slope = np.gradient(nd.gaussian_filter1d(top, 34 * U)) / U
    toward = np.sign(MOON[0] - np.arange(W) / U)
    lit = np.clip(slope * -toward * 1.1, 0, 1)[None, :] * np.exp(-np.maximum(yy - top[None, :], 0) / 95) * inside
    down = np.maximum(yy - top[None, :], 0)
    rough = fbm((H, W), 130 * U, seed + 9, 6)
    rough = nd.map_coordinates(rough, [yy * U * 0.45, np.clip((xx + down * 0.55 * toward) * U, 0, W - 1)], order=1, mode="nearest")
    lit = lit * smooth(0.40, 0.66, rough)
    lay(color * (0.72 + 0.55 * rough[..., None]) + GOLD * (lit * 0.38)[..., None], inside)


def sky():
    deep = smooth(0, 1050, yy)[..., None]
    picture[:] = (INK * 0.9) * (1 - deep) + TEAL * deep * 1.35
    far = np.hypot(xx - MOON[0], yy - MOON[1])
    stars = np.random.default_rng(5).random((H, W))
    picture[:] += (nd.gaussian_filter((stars > 0.99965).astype(np.float32), 0.7 * max(U, 0.6)) * 3.2 * smooth(900, 100, yy))[..., None] * np.array([0.8, 0.95, 1.0])
    picture[:] += np.exp(-far / 520)[..., None] * GOLD * 0.42 + np.exp(-far / 1100)[..., None] * VIOLET * 0.16
    face = fbm((H, W), 170 * U, 21, 6)
    ball = np.sqrt(np.clip(1 - (far / SIZE) ** 2, 0, 1))
    disc = smooth(SIZE + 1.5, SIZE - 1.5, far)
    lay((np.array([1.0, 0.83, 0.50]) * (0.60 + 0.40 * ball + 0.0)[..., None]) * (0.80 + 0.55 * smooth(0.25, 0.75, face))[..., None], disc)
    # Clouds, torn along the wind, brighter around the moon.
    warp = fbm((H, W), 420 * U, 31) * 260 * U
    grid = [np.clip(np.mgrid[0:H, 0:W][0] + warp * 0.5, 0, H - 1), np.clip(np.mgrid[0:H, 0:W][1] * 0.42 + warp, 0, W - 1)]
    cloud = nd.map_coordinates(fbm((H, W), 300 * U, 41, 7), grid, order=1)
    thick = smooth(0.46, 0.78, cloud) * smooth(1000, 250, yy) * 0.85 * (1 - 0.72 * disc)
    edge = np.clip(smooth(0.42, 0.55, cloud) - smooth(0.55, 0.72, cloud), 0, 1)
    glow = np.exp(-far / 480)[..., None]
    lay(TEAL * 0.85 + GOLD * glow * (0.22 + 0.62 * edge[..., None]) + VIOLET * 0.05, thick)


def town():
    """Rivermeet on its hill: walls, towers and gables, with light in the windows."""
    rng = random.Random(4)
    k = 2
    ink, lamps = Image.new("L", (W * k, H * k)), Image.new("L", (W * k, H * k))
    solid, light = ImageDraw.Draw(ink), ImageDraw.Draw(lamps)
    q = U * k
    hill = lambda x: 965 - 74 * math.exp(-(((x - 330) / 360) ** 2)) + 8 * math.sin(x / 47)  # noqa: E731
    solid.polygon([(x * q, hill(x) * q) for x in range(-20, 1300, 6)] + [(1300 * q, H * k), (-20 * q, H * k)], fill=255)

    def windows(x1, y1, x2, y2, chance):
        for y in range(int(y1), int(y2), 17):
            for x in range(int(x1), int(x2), 14):
                if rng.random() < chance:
                    light.rectangle([x * q, y * q, (x + 5) * q, (y + 8) * q], fill=255)

    def house(x, wide, high):
        y = hill(x + wide / 2) + 8
        solid.rectangle([x * q, (y - high) * q, (x + wide) * q, y * q], fill=255)
        tip = wide * rng.uniform(0.5, 0.72)
        solid.polygon([((x - 6) * q, (y - high) * q), ((x + wide + 6) * q, (y - high) * q), ((x + wide / 2) * q, (y - high - tip) * q)], fill=255)
        if rng.random() < 0.6:
            solid.rectangle([(x + wide * 0.68) * q, (y - high - tip * 0.75) * q, (x + wide * 0.68 + 7) * q, (y - high) * q], fill=255)
        windows(x + 7, y - high + 6, x + wide - 9, y - 16, 0.42)

    def tower(x, wide, high, spire):
        y = hill(x) + 14
        solid.rectangle([(x - wide / 2) * q, (y - high) * q, (x + wide / 2) * q, y * q], fill=255)
        if spire:
            solid.polygon([((x - wide / 2 - 8) * q, (y - high) * q), ((x + wide / 2 + 8) * q, (y - high) * q), (x * q, (y - high - spire) * q)], fill=255)
        else:
            solid.rectangle([(x - wide / 2 - 6) * q, (y - high - 10) * q, (x + wide / 2 + 6) * q, (y - high) * q], fill=255)
            for n in range(4):
                left = x - wide / 2 - 6 + n * (wide + 12) / 3.5
                solid.rectangle([left * q, (y - high - 20) * q, (left + (wide + 12) / 7) * q, (y - high) * q], fill=255)
        windows(x - 5, y - high + 14, x + 5, y - 40, 0.5)

    for n in range(22):
        house(20 + n * 31 + rng.uniform(-8, 8), rng.uniform(34, 54), rng.uniform(40, 86) * (1.25 - abs(n - 10) / 16))
    for x, wide, high, spire in ((332, 46, 236, 118), (268, 30, 176, 70), (402, 32, 188, 82), (150, 34, 150, 0), (520, 36, 156, 0), (640, 34, 128, 0), (40, 36, 132, 0)):
        tower(x, wide, high, spire)
    for x in range(-10, 700, 4):  # the town wall
        y = hill(x) + 6
        solid.rectangle([x * q, (y - 44 - (8 if x // 12 % 2 else 0)) * q, (x + 4) * q, (y + 20) * q], fill=255)
    fit = lambda layer: np.asarray(layer.resize((W, H), Image.LANCZOS), np.float32) / 255  # noqa: E731
    shape, lit = fit(ink), fit(lamps)
    side = np.clip(shape - nd.shift(shape, (1.5 * U, -2.5 * U), order=1), 0, 1)  # edges towards the moon
    lay(np.array([0.030, 0.055, 0.058]) + 0.05 * np.clip((yy - 700) / 500, 0, 1)[..., None] * HAZE, shape)
    picture[:] += side[..., None] * GOLD * 0.55
    picture[:] = np.where(lit[..., None] > 0.02, picture * (1 - lit[..., None]) + np.array([1.0, 0.72, 0.30]) * lit[..., None], picture)
    shining[:] = shining * (1 - shape[..., None]) + lit[..., None] * np.array([1.0, 0.55, 0.16]) * 0.8


def heroes():
    """Who has come to end it: four small people on a rock, with the moon in front of them."""
    k = 3
    layer = Image.new("L", (W * k, H * k))
    draw, q = ImageDraw.Draw(layer), U * k

    def person(x, y, s, weapon, cape):
        at = lambda px, py: ((x + px * s) * q, (y - py * s) * q)  # noqa: E731
        draw.polygon([at(-7, 0), at(-9, 22), at(-7, 40), at(7, 40), at(8, 22), at(6, 0), at(2, 0), at(0, 18), at(-3, 0)], fill=255)
        draw.polygon([at(-8, 44), at(8, 44), at(cape, 4), at(cape - 14, 2), at(-9, 20)], fill=255)
        draw.ellipse([*at(-5.5, 56), *at(5.5, 43)], fill=255)
        draw.line([at(6, 40), at(15, 28)], fill=255, width=max(1, round(4.5 * s * q)))
        if weapon == "sword":
            draw.line([at(13, 30), at(33, 62)], fill=255, width=max(1, round(2.8 * s * q)))
            draw.line([at(12, 37), at(20, 31)], fill=255, width=max(1, round(2.4 * s * q)))
        elif weapon == "staff":
            draw.line([at(15, -2), at(16, 66)], fill=255, width=max(1, round(2.2 * s * q)))
            draw.ellipse([*at(12, 74), *at(20, 65)], fill=255)
            draw.polygon([at(-9, 52), at(9, 52), at(-2, 72)], fill=255)
        elif weapon == "bow":
            draw.arc([*at(4, 58), *at(26, 6)], 270, 90, fill=255, width=max(1, round(2.6 * s * q)))
        else:
            draw.ellipse([*at(8, 40), *at(25, 16)], fill=255)

    for x, y, s, weapon, cape in ((1000, 1104, 1.12, "sword", -22), (946, 1110, 1.02, "shield", -19), (1052, 1112, 1.0, "bow", -17), (894, 1116, 1.04, "staff", -20)):
        person(x, y, s, weapon, cape)
    shape = np.asarray(layer.resize((W, H), Image.LANCZOS), np.float32) / 255
    side = np.clip(shape - nd.shift(shape, (1.2 * U, -2.2 * U), order=1), 0, 1)
    lay(np.array([0.018, 0.026, 0.028]), shape)
    picture[:] += side[..., None] * GOLD * 0.95
    shining[:] *= (1 - shape)[..., None]
    orb = np.exp(-(((xx - 910.6) ** 2 + (yy - 1043.7) ** 2) / 60))
    picture[:] += orb[..., None] * np.array([0.5, 1.0, 0.9])
    shining[:] += orb[..., None] * np.array([0.3, 0.9, 0.8]) * 1.3


def dragon(x, y, size, way):
    """One in the sky, far away: only its shape."""
    k = 3
    layer = Image.new("L", (W * k, H * k))
    draw = ImageDraw.Draw(layer)
    at = lambda *spots: [((x + px * way * size) * U * k, (y - py * size) * U * k) for px, py in spots]  # noqa: E731
    draw.polygon(at((62, 14), (54, 20), (44, 21), (36, 13), (22, 8), (4, 9), (-14, 5), (-34, 5), (-58, 13), (-78, 9), (-86, 14), (-80, 3), (-58, 5), (-34, -4), (-14, -8), (4, -7), (18, -4), (32, 1), (42, 11), (52, 10)), fill=255)
    draw.polygon(at((44, 20), (36, 28), (40, 19)), fill=255)
    draw.polygon(at((16, 6), (24, 34), (10, 72), (2, 60), (-16, 58), (-14, 46), (-34, 40), (-28, 30), (-42, 18), (-20, 14), (-10, 4)), fill=255)
    draw.polygon(at((12, 4), (34, 24), (54, 52), (40, 48), (30, 50), (26, 38), (12, 34), (8, 20), (-2, 8)), fill=255)
    shape = np.asarray(layer.resize((W, H), Image.LANCZOS), np.float32) / 255
    side = np.clip(shape - nd.shift(shape, (1.2 * U, -1.6 * U * way), order=1), 0, 1)
    lay(np.array([0.030, 0.050, 0.055]), shape * 0.94)
    picture[:] += side[..., None] * GOLD * 0.5


def rock(points, seed, warm=0.0):
    """Ground in front, with cracks, lit from the moon's side and from below."""
    xs = np.interp(np.arange(W) / U, *zip(*points)) - 26 * (fbm((4, W), 90 * U, seed, 6)[1] - 0.5) * 2
    inside = smooth(-1.0, 1.0, yy - xs[None, :])
    rough = fbm((H, W), 120 * U, seed + 1, 7)
    gy, gx = np.gradient(nd.gaussian_filter(rough, 1.2 * U))
    lit = np.clip(0.30 - gy * 26 * U + gx * 14 * U * np.sign(xx - MOON[0]) * -1, 0, 1)
    near = np.exp(-(yy - xs[None, :]).clip(0) / 34)
    cracks = smooth(0.035, 0.0, np.abs(fbm((H, W), 230 * U, seed + 2, 5) - 0.5)) * smooth(0.45, 0.70, fbm((H, W), 420 * U, seed + 3, 2)) * inside * warm
    lay(np.array([0.035, 0.047, 0.050]) * (0.5 + 1.8 * lit[..., None]) + GOLD * (near * lit * 0.34)[..., None], inside)
    picture[:] = picture * (1 - cracks[..., None]) + np.array([1.0, 0.45, 0.10]) * cracks[..., None]
    shining[:] = shining * (1 - inside[..., None]) + cracks[..., None] * EMBER * 0.9


sky()
dragon(640, 235, 1.25, 1)
dragon(905, 140, 0.6, 1)
ridge(870, 330, 430, 51, np.array([0.105, 0.155, 0.165]))
bank(800, 120, 0.55, 61)
ridge(960, 260, 300, 52, np.array([0.062, 0.098, 0.105]))
bank(900, 100, 0.5, 62)
town()
bank(985, 80, 0.55, 63, HAZE * 0.85)
place("lord", 1610, 1275, 12.4, 7, pitch=-0.16, moonlight=GOLD * 1.15 + VIOLET * 0.10, underlight=EMBER * 0.7 + VIOLET * 0.4, near=120, moon=(0.0, -0.8, -0.22), night=0.50, hide=0.8, veins=(VIOLET * 1.5 + 0.12, 1.0, (0, -52), 9))
bank(1090, 150, 0.95, 64, HAZE * 0.8 + VIOLET * 0.05)
place("abyssal", 1290, 1215, 6.0, 9, yaw=0.35, fog=0.10, moon=(0.7, -0.7, -0.1), veins=(np.array([0.1, 0.9, 0.8]), 0.5, (0, -30), 14), underlight=EMBER * 0.6)
bank(1190, 60, 0.45, 65, HAZE * 0.75)
rock([(-50, 1200), (500, 1168), (760, 1128), (860, 1104), (1090, 1104), (1180, 1168), (1500, 1236), (1900, 1244), (2450, 1196)], 71, 1.0)
heroes()
place("infernal", 2085, 1322, 9.6, 10, yaw=-0.38, pitch=-0.05, underlight=EMBER * 1.3, moon=(-0.75, -0.6, -0.1), near=110, night=0.62, veins=(EMBER * 1.5, 1.0, (0, -28), 26))
rock([(-50, 1330), (700, 1338), (1300, 1352), (1750, 1352), (1960, 1322), (2450, 1300)], 81, 0.4)

# Embers rise, close ones large and soft.
rng = np.random.default_rng(12)
sparks = np.zeros((H, W), np.float32)
for _ in range(330):
    x, y, r = rng.normal(1650, 560), 1350 - rng.exponential(330), rng.choice([0.9, 1.3, 2.0, 3.4], p=[0.5, 0.3, 0.15, 0.05]) * max(U, 0.5)
    if 0 <= x * U < W - 1 and 0 <= y * U < H - 1:
        x0, x1, y0, y1 = int(max(0, x * U - 4 * r)), int(x * U + 4 * r) + 1, int(max(0, y * U - 4 * r)), int(y * U + 4 * r) + 1
        spot = sparks[y0:y1, x0:x1]
        gy, gx = np.mgrid[y0 : y0 + spot.shape[0], x0 : x0 + spot.shape[1]]
        spot += np.exp(-((gx - x * U) ** 2 + (gy - y * U) ** 2) / (r * r)) * rng.uniform(0.5, 1.0)
picture += sparks[..., None] * np.array([1.0, 0.58, 0.20])
shining += sparks[..., None] * EMBER * 0.7

# What shines spreads its light, and the whole is graded towards the colours of the game.
blur = lambda layer, reach: np.stack([nd.gaussian_filter(layer[..., i], reach * U) for i in range(3)], -1)  # noqa: E731
picture += blur(shining, 5) * 0.9 + blur(shining, 18) * 0.9 + blur(shining, 70) * 0.8
picture += blur(np.clip(picture - 0.62, 0, 1), 26) * 0.45
picture *= (1 - 0.55 * smooth(0.55, 1.15, np.hypot((xx - 1500) / 1700, (yy - 640) / 1000)))[..., None]
picture = picture / (1 + 0.20 * picture) * 1.16
picture = np.clip(picture, 0, 1) ** 0.94
picture += (np.random.default_rng(3).random((H, W, 1)) - 0.5) * 0.012
Image.fromarray((np.clip(picture, 0, 1) * 255).astype(np.uint8)).save(TARGET, quality=84, method=6)
print(TARGET.name, W, H, TARGET.stat().st_size // 1024, "KB")
