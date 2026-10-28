/**
 * The scroll reveal hides only blocks that start below the fold, reveals them as they enter,
 * and does nothing at all under prefers-reduced-motion (content is never hidden then).
 */
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RevealOnScroll } from "./RevealOnScroll";

type Callback = (entries: Array<{ isIntersecting: boolean; target: Element }>) => void;
let callback: Callback | null = null;

function setup(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({ matches: reduce && query.includes("reduce"), media: query })),
  );
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(cb: Callback) {
        callback = cb;
      }
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  return render(
    <div>
      <p className="site-reveal" data-testid="above">
        Above
      </p>
      <p className="site-reveal" data-testid="below">
        Below
      </p>
      <RevealOnScroll />
    </div>,
  );
}

function place(element: HTMLElement, top: number) {
  element.getBoundingClientRect = () => ({ top }) as DOMRect;
}

afterEach(() => {
  vi.unstubAllGlobals();
  callback = null;
});

describe("RevealOnScroll", () => {
  it("hides only below-the-fold blocks and reveals them when they intersect", () => {
    // Geometry must exist before the effect runs, so patch the prototype for this render.
    const original = HTMLElement.prototype.getBoundingClientRect;
    HTMLElement.prototype.getBoundingClientRect = function (this: HTMLElement) {
      return { top: this.dataset.testid === "below" ? window.innerHeight + 200 : 10 } as DOMRect;
    };
    const { getByTestId } = setup(false);
    HTMLElement.prototype.getBoundingClientRect = original;

    const above = getByTestId("above");
    const below = getByTestId("below");
    place(below, 0);
    expect(above).not.toHaveClass("site-reveal-pending");
    expect(below).toHaveClass("site-reveal-pending");

    act(() => callback?.([{ isIntersecting: true, target: below }]));
    expect(below).not.toHaveClass("site-reveal-pending");
    expect(below).toHaveClass("site-reveal-in");
  });

  it("does nothing under prefers-reduced-motion", () => {
    const original = HTMLElement.prototype.getBoundingClientRect;
    HTMLElement.prototype.getBoundingClientRect = () => ({ top: 5000 }) as DOMRect;
    const { getByTestId } = setup(true);
    HTMLElement.prototype.getBoundingClientRect = original;
    expect(getByTestId("below")).not.toHaveClass("site-reveal-pending");
    expect(callback).toBeNull();
  });
});
