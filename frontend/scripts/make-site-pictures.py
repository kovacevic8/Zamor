"""Draws the website's illustrated pictures: the three "How it works" steps and six feature cards.

Run from `frontend/`:  python3 scripts/make-site-pictures.py [output dir, default public/img/site/art]
Needs Pillow and numpy. The pictures are illustrations, not photographs, and carry no text and no
numbers. Steps (1160x1380): a voice wave becoming lines of text, a dial with a soft band around
its reading, one week's bar beside four earlier ones. Cards (1320x1140): a sentence becoming
fields, a figure lit by body part, a weekly line, four rating sliders, a question and its answer,
and one person linked to the people they chose. Same light-on-black look as the black bands.
"""

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 2  # supersampling
W = H = SW = SH = 0
XX = YY = np.zeros((0, 0), dtype=np.float32)


def use(width: int, height: int) -> None:
    """Sets the delivered size (2x of the slot on the page) for the pictures drawn next."""
    global W, H, SW, SH, XX, YY
    W, H, SW, SH = width, height, width * S, height * S
    YY, XX = np.mgrid[0:SH, 0:SW].astype(np.float32)


PURPLE = np.array([0.50, 0.32, 0.98])
VIOLET = np.array([0.70, 0.56, 1.00])
PEACH = np.array([1.00, 0.70, 0.50])
CREAM = np.array([1.00, 0.90, 0.80])

def new_mask() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    mask = Image.new("L", (SW, SH), 0)
    return mask, ImageDraw.Draw(mask)


def blurred(mask: Image.Image, radius: float) -> np.ndarray:
    if radius > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(radius * S))
    return np.asarray(mask, dtype=np.float32) / 255.0


def add(canvas: np.ndarray, mask: Image.Image, colour: np.ndarray, glows: list[tuple[float, float]]) -> None:
    """Adds the shape as light: `glows` is (blur radius in delivered px, strength) pairs.

    `colour` is one RGB triple or a per-pixel field (SH, SW, 3).
    """
    for radius, strength in glows:
        canvas += blurred(mask, radius)[..., None] * colour * strength


def mix(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)[..., None]
    return a * (1 - t) + b * t


def background(cx: float, cy: float, colour: np.ndarray, strength: float) -> np.ndarray:
    canvas = np.zeros((SH, SW, 3), dtype=np.float32) + np.array([0.012, 0.010, 0.018])
    d2 = ((XX - cx * SW) / (0.62 * SW)) ** 2 + ((YY - cy * SH) / (0.50 * SH)) ** 2
    canvas += np.exp(-d2 * 2.2)[..., None] * colour * strength
    return canvas


def finish(canvas: np.ndarray, path: Path, seed: int) -> None:
    out = 1.0 - np.exp(-canvas * 1.35)  # soft clip, so overlapping light does not burn out
    vignette = 1.0 - 0.45 * np.clip((((XX / SW - 0.5) / 0.75) ** 2 + ((YY / SH - 0.5) / 0.75) ** 2), 0, 1)
    out *= vignette[..., None]
    image = Image.fromarray((np.clip(out, 0, 1) ** (1 / 1.12) * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
    grain = np.random.default_rng(seed).normal(0.0, 3.2, (H, W, 1))
    image = Image.fromarray(np.clip(np.asarray(image, dtype=np.float32) + grain, 0, 255).astype(np.uint8))
    image.save(path, "JPEG", quality=88, optimize=True, progressive=True)
    print(f"wrote {path} ({path.stat().st_size // 1024} kB)")


def pill(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, fill: int = 255) -> None:
    box = [x0 * S, y0 * S, x1 * S, y1 * S]
    draw.rounded_rectangle(box, radius=min(box[2] - box[0], box[3] - box[1]) / 2, fill=fill)


def describe(path: Path) -> None:
    """A spoken sentence (the wave) becoming a written one (the lines)."""
    canvas = background(0.5, 0.36, PURPLE, 0.10)
    rng = np.random.default_rng(7)
    across = mix(PURPLE, PEACH, (XX / SW - 0.12) / 0.76)

    # The voice: bars under a speech-like envelope of three bursts.
    count, left, right, mid = 25, 150.0, W - 150.0, 500.0
    mask, draw = new_mask()
    for i in range(count):
        u = i / (count - 1)
        envelope = 0.95 * math.exp(-(((u - 0.30) / 0.13) ** 2)) + 0.70 * math.exp(-(((u - 0.66) / 0.11) ** 2)) + 0.30 * math.exp(-(((u - 0.92) / 0.05) ** 2))
        half = 14 + 250 * envelope * (0.62 + 0.38 * rng.random())
        x = left + (right - left) * u
        pill(draw, x - 10, mid - half, x + 10, mid + half)
    add(canvas, mask, across, [(0, 0.95), (6, 0.55), (26, 0.50), (80, 0.40)])

    # The text: three lines of word-shaped strokes and a cursor.
    mask, draw = new_mask()
    cursor, cursor_draw = new_mask()
    words = [[150, 96, 210, 70, 132], [112, 188, 84, 160, 120], [176, 92, 140]]
    for row, line in enumerate(words):
        x, y = 170.0, 960.0 + row * 92
        for width in line:
            pill(draw, x, y - 13, x + width, y + 13)
            x += width + 30
        if row == len(words) - 1:
            pill(cursor_draw, x + 4, y - 34, x + 12, y + 34)
    add(canvas, mask, CREAM, [(0, 0.34), (5, 0.16), (30, 0.10)])
    add(canvas, cursor, PEACH, [(0, 1.2), (5, 0.8), (24, 0.7)])
    finish(canvas, path, 3)


def estimate(path: Path) -> None:
    """A dial: the reading, and a soft band around it because it is an estimate."""
    canvas = background(0.5, 0.50, PURPLE, 0.09)
    cx, cy, radius = W / 2, 700.0, 370.0
    start, sweep, reading = 135.0, 270.0, 0.68

    angle = (np.degrees(np.arctan2(YY / S - cy, XX / S - cx)) - start) % 360.0
    angle = np.where(angle > (360.0 + sweep) / 2, 0.0, angle)  # the round start cap sits just before 0
    along = mix(PURPLE, PEACH, (angle / (sweep * reading)) ** 1.6)

    def arc(a: float, b: float, width: float, r: float = radius) -> Image.Image:
        mask, draw = new_mask()
        box = [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S]
        draw.arc(box, start + sweep * a, start + sweep * b, fill=255, width=int(width * S))
        for t in (a, b):  # round ends
            rad = math.radians(start + sweep * t)
            px, py = cx + (r - width / 2) * math.cos(rad), cy + (r - width / 2) * math.sin(rad)
            draw.ellipse([(px - width / 2) * S, (py - width / 2) * S, (px + width / 2) * S, (py + width / 2) * S], fill=255)
        return mask

    add(canvas, arc(0, 1, 10, radius - 14), VIOLET, [(0, 0.22), (8, 0.10)])  # the whole scale
    add(canvas, arc(reading - 0.13, reading + 0.13, 96, radius + 29), PEACH, [(26, 0.34), (70, 0.22)])  # the band
    add(canvas, arc(0, reading, 38), along, [(0, 1.0), (7, 0.55), (30, 0.50), (90, 0.38)])  # the reading

    ticks_dim, dim_draw = new_mask()
    ticks_lit, lit_draw = new_mask()
    for i in range(37):
        t = i / 36
        rad = math.radians(start + sweep * t)
        long = i % 6 == 0
        r0, r1 = radius + 34, radius + (74 if long else 56)
        line = [(cx + r0 * math.cos(rad)) * S, (cy + r0 * math.sin(rad)) * S, (cx + r1 * math.cos(rad)) * S, (cy + r1 * math.sin(rad)) * S]
        (lit_draw if t <= reading else dim_draw).line(line, fill=255, width=(5 if long else 3) * S)
    add(canvas, ticks_dim, VIOLET, [(0, 0.26)])
    add(canvas, ticks_lit, CREAM, [(0, 0.70), (5, 0.25)])

    mask, draw = new_mask()  # the point the reading has reached
    rad = math.radians(start + sweep * reading)
    px, py = cx + (radius - 19) * math.cos(rad), cy + (radius - 19) * math.sin(rad)
    draw.ellipse([(px - 30) * S, (py - 30) * S, (px + 30) * S, (py + 30) * S], fill=255)
    add(canvas, mask, CREAM, [(0, 1.3), (8, 0.8), (36, 0.7)])

    # Inside the dial: the two inputs as two quiet bars (duration, effort).
    mask, draw = new_mask()
    pill(draw, cx - 150, cy - 34, cx + 150, cy - 10)
    pill(draw, cx - 150, cy + 30, cx + 60, cy + 54)
    add(canvas, mask, VIOLET, [(0, 0.34), (6, 0.14), (30, 0.10)])
    finish(canvas, path, 5)


def compare(path: Path) -> None:
    """This week (lit) beside four earlier weeks of your own, and the line of their average."""
    canvas = background(0.62, 0.52, PURPLE, 0.08)
    base, width, gap, left = 1050.0, 136.0, 46.0, 127.0
    heights = [430.0, 560.0, 380.0, 500.0, 700.0]
    average = sum(heights[:4]) / 4
    up = np.clip((base - YY / S) / 700.0, 0, 1)  # brighter towards the top of a bar

    earlier, earlier_draw = new_mask()
    current, current_draw = new_mask()
    for i, height in enumerate(heights):
        x = left + i * (width + gap)
        target = current_draw if i == len(heights) - 1 else earlier_draw
        target.rounded_rectangle([x * S, (base - height) * S, (x + width) * S, base * S], radius=26 * S, fill=255)
    add(canvas, earlier, mix(PURPLE * 0.55, VIOLET, up), [(0, 0.46), (10, 0.16), (50, 0.16)])
    add(canvas, current, mix(PEACH * 0.70, PEACH * 0.55 + CREAM * 0.45, up), [(0, 0.80), (8, 0.35), (36, 0.40), (100, 0.40)])

    mask, draw = new_mask()  # the average of the four earlier weeks, dashed
    x, y = 70.0, base - average
    while x < W - 70:
        pill(draw, x, y - 3, x + 30, y + 3)
        x += 52
    add(canvas, mask, CREAM, [(0, 0.85), (4, 0.30)])

    mask, draw = new_mask()  # the ground line
    pill(draw, 70, base + 26, W - 70, base + 30)
    add(canvas, mask, VIOLET, [(0, 0.30)])
    finish(canvas, path, 9)


def dot(draw: ImageDraw.ImageDraw, x: float, y: float, r: float) -> None:
    draw.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=255)


def stroke(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]], width: float) -> None:
    """A round-capped, round-jointed line through the points."""
    draw.line([(x * S, y * S) for x, y in points], fill=255, width=int(width * S), joint="curve")
    for x, y in (points[0], points[-1]):
        dot(draw, x, y, width / 2)


def frame(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, radius: float, width: float) -> None:
    draw.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=radius * S, outline=255, width=int(width * S))


def words(draw: ImageDraw.ImageDraw, x: float, y: float, widths: list[float], height: float = 26, gap: float = 28) -> float:
    """A line of word-shaped strokes; returns where the line ends."""
    for width in widths:
        pill(draw, x, y - height / 2, x + width, y + height / 2)
        x += width + gap
    return x - gap


def card_logging(path: Path) -> None:
    """A typed sentence (top) becoming the fields of a session (the chips below)."""
    canvas = background(0.5, 0.45, PURPLE, 0.09)
    across = mix(PURPLE, PEACH, (XX / SW - 0.10) / 0.80)

    mask, draw = new_mask()
    frame(draw, 170, 150, 1150, 400, 64, 6)
    add(canvas, mask, VIOLET, [(0, 0.55), (6, 0.22), (40, 0.18)])
    mask, draw = new_mask()
    end = words(draw, 240, 275, [150, 96, 210, 80, 130], height=30)
    add(canvas, mask, CREAM, [(0, 0.40), (5, 0.16), (30, 0.10)])
    mask, draw = new_mask()
    pill(draw, end + 22, 235, end + 31, 315)
    add(canvas, mask, PEACH, [(0, 1.2), (5, 0.8), (24, 0.7)])

    mask, draw = new_mask()  # the sentence flows down into the fields
    for i, y in enumerate((462, 508, 554)):
        dot(draw, 660, y, 9 - i)
    add(canvas, mask, VIOLET, [(0, 0.60), (8, 0.30)])

    chips = [(170, 620, 300), (510, 620, 250), (800, 620, 350), (170, 790, 400), (610, 790, 290)]
    outline, outline_draw = new_mask()
    marks, marks_draw = new_mask()
    inside, inside_draw = new_mask()
    for x, y, width in chips:
        frame(outline_draw, x, y, x + width, y + 120, 60, 5)
        dot(marks_draw, x + 58, y + 60, 15)
        pill(inside_draw, x + 96, y + 48, x + width - 50, y + 72)
    add(canvas, outline, across, [(0, 0.80), (6, 0.35), (36, 0.30)])
    add(canvas, marks, across, [(0, 1.0), (8, 0.5)])
    add(canvas, inside, CREAM, [(0, 0.34), (5, 0.12)])
    finish(canvas, path, 13)


def card_load(path: Path) -> None:
    """A figure of simple parts, each lit by its level from low (purple) to high (peach)."""
    canvas = background(0.5, 0.48, PURPLE, 0.10)
    cx = W / 2
    # (level 0..1, shape): circles are (x, y, r); the trunk is a box (x0, y0, x1, y1); limbs are (x0, y0, x1, y1, width); x as offset from the middle.
    parts: list[tuple[float, tuple[float, ...]]] = [
        (0.10, (0, 170, 60)),  # head
        (0.45, (-104, 252, 104, 610)),  # trunk
        (0.20, (-150, 300, -196, 470, 54)), (0.15, (-206, 520, -236, 680, 44)),  # one arm
        (0.95, (150, 300, 196, 470, 54)), (0.80, (206, 520, 236, 680, 44)),  # the other, carrying the most
        (0.70, (-62, 662, -76, 826, 74)), (0.40, (-80, 896, -86, 1056, 52)),  # one leg
        (0.85, (62, 662, 76, 826, 74)), (0.55, (80, 896, 86, 1056, 52)),  # the other
    ]
    for level, shape in parts:
        mask, draw = new_mask()
        if len(shape) == 3:
            dot(draw, cx + shape[0], shape[1], shape[2])
        elif len(shape) == 4:
            draw.rounded_rectangle([(cx + shape[0]) * S, shape[1] * S, (cx + shape[2]) * S, shape[3] * S], radius=52 * S, fill=255)
        else:
            stroke(draw, [(cx + shape[0], shape[1]), (cx + shape[2], shape[3])], shape[4])
        colour = PURPLE * (1 - level) + PEACH * level
        gain = 0.45 + 0.55 * level
        add(canvas, mask, colour, [(0, 0.85 * gain), (10, 0.35 * gain), (50, 0.45 * gain * level + 0.05)])

    mask, draw = new_mask()  # the scale, low to high, as five dots
    for i in range(5):
        dot(draw, 1130, 760 - i * 62, 15)
    add(canvas, mask, mix(PURPLE, PEACH, (760 * S + 15 * S - YY) / (280.0 * S)), [(0, 0.95), (8, 0.40)])
    finish(canvas, path, 14)


def smooth(points: list[tuple[float, float]], steps: int = 24) -> list[tuple[float, float]]:
    """Catmull-Rom through the points."""
    padded = [points[0], *points, points[-1]]
    out: list[tuple[float, float]] = []
    for i in range(1, len(padded) - 2):
        p0, p1, p2, p3 = (np.array(padded[i + k], dtype=float) for k in (-1, 0, 1, 2))
        for step in range(steps):
            t = step / steps
            point = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t**3)
            out.append((float(point[0]), float(point[1])))
    out.append(points[-1])
    return out


def card_trends(path: Path) -> None:
    """Week after week as one line, the latest point lit."""
    canvas = background(0.58, 0.50, PURPLE, 0.09)
    base, top, left, right = 900.0, 240.0, 170.0, 1150.0
    values = [0.30, 0.46, 0.38, 0.58, 0.50, 0.72, 0.62, 0.86]
    points = [(left + (right - left) * i / (len(values) - 1), base - (base - top) * v) for i, v in enumerate(values)]
    curve = smooth(points)
    across = mix(PURPLE, PEACH, (XX / SW - 0.12) / 0.76)

    mask, draw = new_mask()  # one faint upright per week, and the ground line
    for x, _ in points:
        pill(draw, x - 1.5, top - 60, x + 1.5, base + 28)
    pill(draw, 110, base + 28, W - 110, base + 32)
    add(canvas, mask, VIOLET, [(0, 0.22)])

    mask, draw = new_mask()  # the light under the line
    draw.polygon([(x * S, y * S) for x, y in [*curve, (right, base + 28), (left, base + 28)]], fill=255)
    fade = np.clip(1 - (YY / S - top) / (base + 28 - top), 0, 1) ** 1.5
    add(canvas, mask, across * fade[..., None], [(0, 0.26), (20, 0.10)])

    mask, draw = new_mask()
    stroke(draw, curve, 12)
    add(canvas, mask, across, [(0, 1.0), (6, 0.5), (28, 0.5), (80, 0.35)])

    mask, draw = new_mask()
    for x, y in points[:-1]:
        dot(draw, x, y, 13)
    add(canvas, mask, CREAM, [(0, 0.9), (6, 0.3)])
    mask, draw = new_mask()
    dot(draw, points[-1][0], points[-1][1], 27)
    add(canvas, mask, CREAM, [(0, 1.3), (8, 0.8), (36, 0.7)])
    finish(canvas, path, 15)


def card_checkins(path: Path) -> None:
    """Four daily ratings as four sliders."""
    canvas = background(0.5, 0.50, PURPLE, 0.09)
    left, right = 300.0, 1130.0
    across = mix(PURPLE, PEACH, (XX / S - left) / (right - left))
    track, track_draw = new_mask()
    lit, lit_draw = new_mask()
    knobs, knobs_draw = new_mask()
    marks, marks_draw = new_mask()
    for row, level in enumerate([0.74, 0.46, 0.88, 0.30]):
        y = 255.0 + row * 210
        x = left + (right - left) * level
        pill(track_draw, left, y - 9, right, y + 9)
        pill(lit_draw, left, y - 15, x, y + 15)
        dot(knobs_draw, x, y, 36)
        dot(marks_draw, 200, y, 24)
    add(canvas, track, VIOLET, [(0, 0.24), (8, 0.08)])
    add(canvas, lit, across, [(0, 1.0), (6, 0.5), (28, 0.5), (80, 0.35)])
    add(canvas, knobs, CREAM, [(0, 1.25), (8, 0.7), (34, 0.55)])
    add(canvas, marks, VIOLET, [(0, 0.50), (8, 0.20)])
    finish(canvas, path, 16)


def card_ask(path: Path) -> None:
    """A short question (right, peach) and a longer answer (left, purple)."""
    canvas = background(0.45, 0.55, PURPLE, 0.09)

    mask, draw = new_mask()
    frame(draw, 600, 130, 1170, 370, 76, 6)
    add(canvas, mask, PEACH, [(0, 0.85), (6, 0.40), (40, 0.35)])
    mask, draw = new_mask()
    words(draw, 670, 222, [150, 100, 150])
    words(draw, 670, 282, [110, 170])
    add(canvas, mask, CREAM, [(0, 0.42), (5, 0.16)])

    mask, draw = new_mask()
    frame(draw, 150, 470, 960, 990, 80, 6)
    add(canvas, mask, VIOLET, [(0, 0.80), (6, 0.36), (40, 0.32)])
    mask, draw = new_mask()
    rows = [[170, 110, 200, 90], [120, 220, 150], [190, 90, 130, 110], [150, 180]]
    for row, line in enumerate(rows):
        words(draw, 230, 590 + row * 76, line)
    add(canvas, mask, VIOLET, [(0, 0.60), (5, 0.20), (30, 0.12)])

    mask, draw = new_mask()  # the spark beside the answer
    cx, cy = 1080.0, 730.0
    for angle in range(0, 180, 45):
        rad = math.radians(angle)
        reach = 58 if angle % 90 == 0 else 30
        stroke(draw, [(cx - reach * math.cos(rad), cy - reach * math.sin(rad)), (cx + reach * math.cos(rad), cy + reach * math.sin(rad))], 9)
    add(canvas, mask, PEACH, [(0, 1.0), (6, 0.6), (30, 0.6)])
    finish(canvas, path, 18)


def card_sharing(path: Path) -> None:
    """You in the middle, linked to the people you chose; one link stays off."""
    canvas = background(0.5, 0.50, PURPLE, 0.09)
    cx, cy = W / 2, H / 2
    chosen = [(270.0, 280.0), (1060.0, 300.0), (1010.0, 880.0)]
    not_chosen = (300.0, 860.0)

    def link(to: tuple[float, float], start: float, end: float) -> list[tuple[float, float]]:
        length = math.hypot(to[0] - cx, to[1] - cy)
        ux, uy = (to[0] - cx) / length, (to[1] - cy) / length
        return [(cx + ux * start, cy + uy * start), (cx + ux * (length - end), cy + uy * (length - end))]

    mask, draw = new_mask()
    for node in chosen:
        stroke(draw, link(node, 150, 84), 7)
    toward = mix(PEACH, VIOLET, np.hypot(XX / S - cx, YY / S - cy) / 420.0)
    add(canvas, mask, toward, [(0, 0.85), (6, 0.35), (30, 0.30)])

    mask, draw = new_mask()  # the link that is off: short dashes, dim
    (x0, y0), (x1, y1) = link(not_chosen, 150, 84)
    for i in range(0, 9, 2):
        stroke(draw, [(x0 + (x1 - x0) * i / 9, y0 + (y1 - y0) * i / 9), (x0 + (x1 - x0) * (i + 1) / 9, y0 + (y1 - y0) * (i + 1) / 9)], 6)
    add(canvas, mask, VIOLET, [(0, 0.28)])

    mask, draw = new_mask()
    for x, y in chosen:
        dot(draw, x, y, 62)
    add(canvas, mask, VIOLET, [(0, 0.62), (8, 0.28), (44, 0.30)])
    mask, draw = new_mask()
    draw.ellipse([(not_chosen[0] - 62) * S, (not_chosen[1] - 62) * S, (not_chosen[0] + 62) * S, (not_chosen[1] + 62) * S], outline=255, width=5 * S)
    add(canvas, mask, VIOLET, [(0, 0.34)])

    mask, draw = new_mask()
    draw.ellipse([(cx - 128) * S, (cy - 128) * S, (cx + 128) * S, (cy + 128) * S], outline=255, width=4 * S)
    add(canvas, mask, PEACH, [(0, 0.45), (8, 0.20)])
    mask, draw = new_mask()
    dot(draw, cx, cy, 84)
    add(canvas, mask, PEACH * 0.6 + CREAM * 0.4, [(0, 0.95), (8, 0.45), (40, 0.45), (110, 0.35)])
    finish(canvas, path, 19)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "public/img/site/art")
    out.mkdir(parents=True, exist_ok=True)
    use(1160, 1380)
    describe(out / "03-how-describe.jpg")
    estimate(out / "05-how-estimate.jpg")
    compare(out / "06-how-compare.jpg")
    use(1320, 1140)
    card_logging(out / "13-card-logging.jpg")
    card_load(out / "14-card-load.jpg")
    card_trends(out / "15-card-trends.jpg")
    card_checkins(out / "16-card-checkins.jpg")
    card_ask(out / "18-card-ask.jpg")
    card_sharing(out / "19-card-sharing.jpg")
