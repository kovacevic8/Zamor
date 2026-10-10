import { axe } from "vitest-axe";

/**
 * Runs axe-core on a rendered tree. `color-contrast` is off because jsdom does not lay out or
 * paint, so contrast cannot be computed here (Playwright covers it in a real browser).
 */
export function runAxe(container: Element) {
  return axe(container, { rules: { "color-contrast": { enabled: false } } });
}
