import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { LogDock } from "@/components/log/LogDock";
import { LogDockProvider } from "@/components/log/LogDockProvider";
import { BottomNav, LOG_SESSION_HREF, LOG_SESSION_LABEL, navHref } from "./BottomNav";

/** The tab bar as the signed-in layout mounts it: inside the dock's provider, with the dock beside it. */
function renderWithDock() {
  return render(
    <LogDockProvider>
      <BottomNav />
      <LogDock />
    </LogDockProvider>,
  );
}

describe("navHref", () => {
  it("keeps ?start= between Trends and Body only, and only when it is a valid date", () => {
    expect(navHref("/body", "/trends", "2026-10-05")).toBe("/body?start=2026-10-05");
    expect(navHref("/trends", "/body", "2026-10-05")).toBe("/trends?start=2026-10-05");
    expect(navHref("/trends", "/trends", "2026-10-05")).toBe("/trends?start=2026-10-05");
    expect(navHref("/today", "/trends", "2026-10-05")).toBe("/today");
    expect(navHref("/history", "/body", "2026-10-05")).toBe("/history");
    expect(navHref("/body", "/today", "2026-10-05")).toBe("/body");
    expect(navHref("/body", "/trends", "not-a-date")).toBe("/body");
    expect(navHref("/body", "/trends", null)).toBe("/body");
  });
});

describe("BottomNav", () => {
  beforeEach(() => resetNavigation());

  it("has five slots on phones (Today, Body, the + button, Trends, History) and Ask Zamor as a link from lg", () => {
    setPathname("/today");
    render(<BottomNav />);

    const nav = screen.getByRole("navigation", { name: "Primary" });
    // 2026-12-04: the + is a button that opens the log dock (it was a link to /today#log); the
    // slots and their order are the same.
    const slots = nav.querySelectorAll("a, button");
    expect([...slots].map((slot) => slot.textContent || slot.getAttribute("aria-label"))).toEqual([
      "Today",
      "Body",
      LOG_SESSION_LABEL,
      "Trends",
      "History",
      "Ask Zamor",
    ]);
    // The sixth link belongs to the desktop top bar: hidden below lg (phones have the Ask Zamor
    // icon button there), and the + is hidden from lg (the top bar's "Log a session" replaces it).
    const ask = screen.getByRole("link", { name: "Ask Zamor" });
    expect(ask).toHaveAttribute("href", "/ask");
    expect(ask.closest("li")).toHaveClass("hidden", "lg:flex");
    expect(screen.getByRole("button", { name: LOG_SESSION_LABEL }).closest("li")).toHaveClass("lg:hidden");
    const plus = screen.getByRole("button", { name: LOG_SESSION_LABEL });
    expect(plus.tagName).toBe("BUTTON");
    expect(plus).toHaveAttribute("aria-haspopup", "dialog");
    expect(plus).toHaveClass("h-14", "w-14");
    expect(screen.queryByRole("link", { name: LOG_SESSION_LABEL })).toBeNull();
    // Old links to the composer keep their address; the dock opens for it.
    expect(LOG_SESSION_HREF).toBe("/today#log");
    expect(plus).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  });

  it("links Trends and Body to the shown week, the other items plainly", () => {
    setPathname("/trends");
    setSearch("start=2026-09-28");
    render(<BottomNav />);

    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("href", "/trends?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("href", "/today");
    expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("href", "/history");
    // The + is no link any more: it opens the dock where the athlete is (next two tests).
    expect(screen.getByRole("button", { name: LOG_SESSION_LABEL })).not.toHaveAttribute("href");
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("aria-current", "page");
  });

  it("links plainly from the other screens", () => {
    setPathname("/today");
    setSearch("start=2026-09-28");
    render(<BottomNav />);
    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body");
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("href", "/trends");
  });

  it("opens the log dock with the composer in focus when + is tapped on Today", () => {
    setPathname("/today");
    renderWithDock();
    const plus = screen.getByTestId("nav-log");
    expect(plus).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("textbox", { name: "What did you do today?" })).toBeNull();
    fireEvent.click(plus);
    expect(screen.getByRole("dialog", { name: LOG_SESSION_LABEL })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "What did you do today?" })).toHaveFocus();
    expect(plus).toHaveAttribute("aria-expanded", "true");
    expect(plus).toHaveAttribute("aria-controls", screen.getByRole("dialog", { name: LOG_SESSION_LABEL }).id);
    expect(navigationMock.useRouter().push).not.toHaveBeenCalled();
  });

  // Before 2026-12-04 the + left focus alone from another screen, because it navigated to Today,
  // which focused the composer on arrival. Now the dock opens on the screen the athlete is on.
  it("opens the log dock from another screen too, without leaving it", () => {
    setPathname("/history");
    renderWithDock();
    fireEvent.click(screen.getByTestId("nav-log"));
    expect(screen.getByRole("dialog", { name: LOG_SESSION_LABEL })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "What did you do today?" })).toHaveFocus();
    expect(navigationMock.useRouter().push).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  });

  it("with the dock open on phones, tapping + again brings focus back to the composer", () => {
    setPathname("/today");
    renderWithDock();
    fireEvent.click(screen.getByTestId("nav-log"));
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.click(screen.getByTestId("nav-log"));
    expect(screen.getByRole("textbox", { name: "What did you do today?" })).toHaveFocus();
  });

  it("has no axe violations", async () => {
    setPathname("/body");
    const { container } = render(<BottomNav />);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
