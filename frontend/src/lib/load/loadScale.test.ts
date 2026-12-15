/**
 * The app's load scale (`--load-*` in src/app/app.css, docs/DESIGN.md 16.6): a heat map from green
 * (None) to red (Very high), restored by owner decision on 2026-12-15, with readable text on every
 * swatch (WCAG AA) and every step distinguishable from the next. The 3D body's stops and the scale
 * bar use the same colours, and the scale outside the app theme is the same one.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const ROOT = join(__dirname, "..", "..", "..");
const APP_CSS = readFileSync(join(ROOT, "src", "app", "app.css"), "utf8");
/** The scale outside the app theme (light `:root`); the same heat scale since 2026-12-15. */
const GLOBALS_CSS = readFileSync(join(ROOT, "src", "app", "globals.css"), "utf8");
const AVATAR = readFileSync(join(ROOT, "src", "lib", "body3d", "avatar3d.js"), "utf8");
const LEVELS = ["rest", "low", "moderate", "high", "very-high"] as const;
const CANVAS = "#0a0a0b";

function token(name: string, css: string = APP_CSS): string {
  const m = css.match(new RegExp(`--${name}: (#[0-9a-f]{6});`));
  if (!m) throw new Error(`missing --${name}`);
  return m[1]!;
}

function rgb(hex: string): [number, number, number] {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
}

function luminance(hex: string): number {
  const [r, g, b] = rgb(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

/** Hue in degrees (HSL). */
function hue(hex: string): number {
  const [r, g, b] = rgb(hex).map((v) => v / 255) as [number, number, number];
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (d === 0) return 0;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}

/** Chroma (max minus min channel), 0 to 1: how far a colour is from grey. */
function chroma(hex: string): number {
  const channels = rgb(hex).map((v) => v / 255);
  return Math.max(...channels) - Math.min(...channels);
}

const HEAT = ["#1f6b49", "#2fa36b", "#c9cf4a", "#f0b03c", "#e5533d"];

describe("the load scale", () => {
  const colours = LEVELS.map((l) => token(`load-${l}`));

  it("is the green-to-red heat scale", () => {
    expect(colours).toEqual(HEAT);
    // Green (None) down through yellow and amber to red (Very high): the hue falls at every step.
    const hues = colours.map(hue);
    for (let i = 1; i < hues.length; i++) expect(hues[i]!).toBeLessThan(hues[i - 1]!);
    expect(hues[0]!).toBeGreaterThan(120);
    expect(hues.at(-1)!).toBeLessThan(15);
    // Every swatch is a clear colour, not a grey.
    for (const c of colours) expect(chroma(c)).toBeGreaterThan(0.25);
  });

  it("keeps every step distinguishable from the canvas and from its neighbours", () => {
    for (const c of colours) expect(contrast(c, CANVAS), c).toBeGreaterThanOrEqual(3);
    for (let i = 1; i < colours.length; i++) {
      // Neighbours differ in hue by 15 degrees or more, or in lightness by 1.5:1 or more.
      const hueGap = Math.abs(hue(colours[i]!) - hue(colours[i - 1]!));
      const lightGap = contrast(colours[i]!, colours[i - 1]!);
      expect(hueGap >= 15 || lightGap >= 1.5, `${colours[i - 1]} vs ${colours[i]}`).toBe(true);
    }
    expect(contrast(token("load-rest"), token("load-low"))).toBeGreaterThanOrEqual(1.8);
  });

  it("keeps text on every swatch at WCAG AA (4.5:1)", () => {
    for (const l of LEVELS) {
      expect(contrast(token(`load-${l}`), token(`on-load-${l}`)), l).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("is the same on the 3D body and the scale bar", () => {
    const stops = AVATAR.match(/const GLOW_STOPS = (\[.*\]);/)![1]!;
    for (const c of colours) {
      const [r, g, b] = rgb(c).map((v) => `0x${v.toString(16).padStart(2, "0")}`);
      expect(stops).toContain(`[${r}, ${g}, ${b}]`);
    }
    const bar = APP_CSS.match(/\.app-heat-scale \{[^}]*background: ([^;]+);/)![1]!;
    for (const c of colours.slice(1)) expect(bar).toContain(c);
  });
});

describe("the load scale outside the app theme (globals.css)", () => {
  it("is the app's heat scale too, not a second scale", () => {
    expect(LEVELS.map((l) => token(`load-${l}`, GLOBALS_CSS))).toEqual(HEAT);
    expect(GLOBALS_CSS).not.toMatch(/--load-[a-z-]+: #(?:e9edf5|d9e2fb|93a9f2|2b5cf6|0e2a8f|1c2652|2b3c7e|4d6bd9|7d98ff|c9d5ff|cfcbc4|9f9688|7f7567|61594e|433e36|33302b|615a50|958b7c|c8bca9|f2e8d8);/i);
  });

  it("keeps text on every swatch at WCAG AA (4.5:1)", () => {
    for (const l of LEVELS) {
      expect(contrast(token(`load-${l}`, GLOBALS_CSS), token(`on-load-${l}`, GLOBALS_CSS)), l).toBeGreaterThanOrEqual(4.5);
    }
  });
});
