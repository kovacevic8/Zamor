/**
 * The public website's interactive motion pieces: the product carousel's Previous / Next
 * buttons (real buttons with labels, one card per press, disabled at either end, smooth only
 * when motion is allowed), the ticker's pause control and its prefers-reduced-motion behaviour,
 * and the hero's example card (Example, Estimated, AU, confidence and source).
 */
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { LANDING_COPY } from "./copy";
import { HeroDemo } from "./HeroDemo";
import { ProductCarousel } from "./ProductCarousel";
import { Ticker } from "./Ticker";

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: reduce && query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

/** jsdom has no layout: give the rail a scroll geometry and record scrollBy calls. */
function fakeRailGeometry(rail: HTMLElement, { scrollWidth = 3000, clientWidth = 1000 } = {}) {
  Object.defineProperty(rail, "scrollWidth", { configurable: true, value: scrollWidth });
  Object.defineProperty(rail, "clientWidth", { configurable: true, value: clientWidth });
  const first = rail.querySelector("li")!;
  first.getBoundingClientRect = () => ({ width: 360 }) as DOMRect;
  const scrollBy = vi.fn((options: ScrollToOptions) => {
    rail.scrollLeft += options.left ?? 0;
    fireEvent.scroll(rail);
  });
  rail.scrollBy = scrollBy as unknown as HTMLElement["scrollBy"];
  return scrollBy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ProductCarousel", () => {
  beforeEach(() => mockReducedMotion(false));

  it("renders every feature card and labelled Previous / Next buttons, and passes axe", async () => {
    const { container } = render(<ProductCarousel />);
    // A named, focusable scroll region wrapping the list of cards.
    const rail = screen.getByRole("region", { name: LANDING_COPY.product.railLabel });
    expect(rail).toHaveAttribute("tabindex", "0");
    expect(within(rail).getAllByRole("listitem")).toHaveLength(LANDING_COPY.product.cards.length);
    for (const card of LANDING_COPY.product.cards) {
      expect(within(rail).getByRole("heading", { level: 3, name: card.title })).toBeInTheDocument();
    }
    // Photos are decorative.
    for (const image of within(rail).getAllByRole("presentation")) expect(image).toHaveAttribute("alt", "");
    const previous = screen.getByRole("button", { name: "Show previous features" });
    const next = screen.getByRole("button", { name: "Show next features" });
    expect(previous).toHaveAttribute("aria-controls", "product-rail");
    expect(next).toHaveAttribute("aria-controls", "product-rail");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("moves one card per press, smoothly, and marks each button aria-disabled at its end without moving focus", async () => {
    const user = userEvent.setup();
    render(<ProductCarousel />);
    const rail = screen.getByTestId("product-rail");
    const scrollBy = fakeRailGeometry(rail);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    const previous = screen.getByRole("button", { name: "Show previous features" });
    const next = screen.getByRole("button", { name: "Show next features" });
    // Never `disabled` (that would drop keyboard focus); aria-disabled and a no-op instead.
    expect(previous).toBeEnabled();
    expect(previous).toHaveAttribute("aria-disabled", "true");
    expect(next).not.toHaveAttribute("aria-disabled");

    await user.click(previous);
    expect(scrollBy).not.toHaveBeenCalled();

    await user.click(next);
    expect(scrollBy).toHaveBeenLastCalledWith({ left: 360, behavior: "smooth" });
    expect(previous).not.toHaveAttribute("aria-disabled");

    await user.click(previous);
    expect(scrollBy).toHaveBeenLastCalledWith({ left: -360, behavior: "smooth" });
    expect(previous).toHaveAttribute("aria-disabled", "true");
    // Focus stays on the button that reached the end.
    expect(previous).toHaveFocus();

    // Scrolled to the far end: Next is aria-disabled and does nothing.
    act(() => {
      rail.scrollLeft = 2000;
      fireEvent.scroll(rail);
    });
    expect(next).toHaveAttribute("aria-disabled", "true");
    const calls = scrollBy.mock.calls.length;
    await user.click(next);
    expect(scrollBy).toHaveBeenCalledTimes(calls);
    expect(next).toHaveFocus();
  });

  it("is operable from the keyboard", async () => {
    const user = userEvent.setup();
    render(<ProductCarousel />);
    const rail = screen.getByTestId("product-rail");
    const scrollBy = fakeRailGeometry(rail);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    const next = screen.getByRole("button", { name: "Show next features" });
    next.focus();
    await user.keyboard("{Enter}");
    expect(scrollBy).toHaveBeenCalledTimes(1);
    await user.keyboard(" ");
    expect(scrollBy).toHaveBeenCalledTimes(2);
  });

  it("jumps without smooth scrolling under prefers-reduced-motion", async () => {
    mockReducedMotion(true);
    const user = userEvent.setup();
    render(<ProductCarousel />);
    const scrollBy = fakeRailGeometry(screen.getByTestId("product-rail"));
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    await user.click(screen.getByRole("button", { name: "Show next features" }));
    expect(scrollBy).toHaveBeenLastCalledWith({ left: 360, behavior: "auto" });
  });
});

describe("Ticker", () => {
  it("labels the entries as examples, every load as est. … AU, and hides the loop copy", () => {
    mockReducedMotion(false);
    render(<Ticker />);
    const list = screen.getByRole("list", { name: "Example entries" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(LANDING_COPY.ticker.items.length);
    for (const item of items) expect(item).toHaveTextContent(/→ est\. \d+ AU/);
    // Only one copy is exposed to assistive tech.
    expect(screen.getAllByRole("list")).toHaveLength(1);
  });

  it("pauses and plays with a labelled button", async () => {
    mockReducedMotion(false);
    const user = userEvent.setup();
    render(<Ticker />);
    const ticker = screen.getByTestId("ticker");
    expect(ticker).toHaveAttribute("data-paused", "false");
    await user.click(screen.getByRole("button", { name: "Pause the example entries" }));
    expect(ticker).toHaveAttribute("data-paused", "true");
    await user.click(screen.getByRole("button", { name: "Play the example entries" }));
    expect(ticker).toHaveAttribute("data-paused", "false");
  });

  it("shows no pause control under prefers-reduced-motion (nothing moves)", async () => {
    mockReducedMotion(true);
    const { container } = render(<Ticker />);
    expect(screen.queryByTestId("ticker-toggle")).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Example entries" })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});

describe("HeroDemo", () => {
  it("is labelled as an example and shows the estimate with AU, the formula, confidence and source", () => {
    render(<HeroDemo />);
    const card = screen.getByRole("group", { name: "Example: shared record" });
    expect(card).toHaveTextContent("Example · Shared record");
    expect(card).toHaveTextContent("Estimated session load");
    expect(card).toHaveTextContent("90 min × RPE 7");
    expect(within(card).getByTestId("hero-demo-load")).toHaveTextContent("630AU");
    expect(card).toHaveTextContent("Reported by you · High confidence");
    expect(card).toHaveTextContent("“Tennis practice, 90 minutes, RPE 7.”");
  });

  it("shows the example record by role, with the physio's restriction summary labelled as coming", async () => {
    const { container } = render(<HeroDemo />);
    const entries = within(screen.getByRole("group", { name: "Example: shared record" })).getAllByRole("listitem");
    expect(entries.map((entry) => entry.textContent)).toEqual([
      expect.stringContaining("Athlete · Logged tennis practice"),
      expect.stringContaining("Coach · Proposed Thursday's session"),
      expect.stringContaining("Physio · Shared a restriction summary"),
    ]);
    // The athlete's log and the coach's proposal exist today; the restriction summary is Phase 7b.
    expect(entries[0]).not.toHaveAttribute("data-coming");
    expect(entries[1]).not.toHaveAttribute("data-coming");
    expect(entries[2]).toHaveAttribute("data-coming", "true");
    expect(entries[2]).toHaveTextContent("Coming in early access");
    expect(entries[0]).not.toHaveTextContent("Coming in early access");
    // No named people: every entry starts with a role.
    for (const entry of entries) expect(entry.textContent).toMatch(/^(?:Athlete|Coach|Physio) · /);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
