import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listSessions = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  DEFAULT_PAGE_SIZE: 20,
  listSessions: (...args: unknown[]) => listSessions(...args),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/today",
  useSearchParams: () => new URLSearchParams(),
}));

import { LogDock } from "@/components/log/LogDock";
import { LogDockProvider } from "@/components/log/LogDockProvider";
import { CHECKIN_HEADING } from "./CheckinCard";
import { LOG_LABEL, LOG_TEXT_ID } from "./LogComposer";
import { TODAY_TITLE, TodayScreen } from "./TodayScreen";

/**
 * The composer, the parse errors, the parse pause, the clarification re-parse and the
 * repeated-save handling were tested here until 2026-12-04. They moved, assertion for assertion,
 * to `components/log/LogDock.test.tsx` with the flow (docs/DESIGN.md section 16.17).
 */
describe("TodayScreen", () => {
  beforeEach(() => {
    listSessions.mockReset().mockResolvedValue({ items: [], total: 0, limit: 5, offset: 0 });
    router.push.mockReset();
    window.location.hash = "";
  });

  it("is titled 'Your body this week' with the date, the Simple / Detailed toggle, the week and the check-in, and no composer of its own", async () => {
    const { container } = render(<TodayScreen />);

    expect(screen.getByRole("heading", { level: 1, name: TODAY_TITLE })).toBeInTheDocument();
    expect(screen.getByRole("tablist", { name: "View" })).toBeInTheDocument();
    // The week's numbers arrive as before.
    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
    expect(screen.getByText("Carrying the most")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Regions at a glance" })).not.toBeInTheDocument();
    // The check-in stays on Today (Phase 3).
    const headings = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(headings).toContain(CHECKIN_HEADING);
    // One composer only, in the log dock: Today has no heading, box, Parse button or #log section of its own.
    expect(headings).not.toContain(LOG_LABEL);
    expect(screen.queryByLabelText(LOG_LABEL)).toBeNull();
    expect(screen.queryByRole("button", { name: "Parse" })).toBeNull();
    expect(container.querySelector(`#${LOG_TEXT_ID}`)).toBeNull();
    expect(container.querySelector("#log")).toBeNull();
  });

  it("puts Simple / Detailed first under the title, above the week's body and numbers (owner 2026-12-04)", async () => {
    render(<TodayScreen />);
    await screen.findByText("Weekly total");
    const title = screen.getByRole("heading", { level: 1, name: TODAY_TITLE });
    const toggle = screen.getByRole("tablist", { name: "View" });
    const panel = screen.getByRole("tabpanel");
    expect(title.compareDocumentPosition(toggle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.compareDocumentPosition(panel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.closest('[data-testid="screen-head"]')).toBe(title.closest('[data-testid="screen-head"]'));
  });

  it("with the dock mounted and opened at #log there is exactly one composer on the page", async () => {
    window.location.hash = "#log";
    render(
      <LogDockProvider>
        <main>
          <TodayScreen />
        </main>
        <LogDock />
      </LogDockProvider>,
    );
    expect(screen.getByRole("heading", { level: 1, name: TODAY_TITLE })).toBeInTheDocument();
    expect(screen.getAllByLabelText(LOG_LABEL)).toHaveLength(1);
    expect(document.querySelectorAll(`#${LOG_TEXT_ID}`)).toHaveLength(1);
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();
    // The first heading of the dock is the greeting; the check-in heading is still Today's.
    expect(screen.getAllByRole("heading", { level: 2, name: LOG_LABEL })).toHaveLength(1);
    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
  });
});
