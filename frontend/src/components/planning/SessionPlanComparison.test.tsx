/**
 * Planned vs logged on the session detail (AC5.8 UI): a session logged by accepting a plan shows
 * both estimates in AU with confidence, source and an info control (no "Estimated" since Phase 7b), the change in words and
 * the top regions; any other session shows nothing extra.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const sessionId = { current: "" };

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: async () => {
    const { SESSION_DETAIL_FIXTURE } = await import("@/test/loadFixtures");
    return sessionId.current ? { ...SESSION_DETAIL_FIXTURE, id: sessionId.current, session_date: "2026-10-08" } : SESSION_DETAIL_FIXTURE;
  },
  patchSession: vi.fn(),
  deleteSession: vi.fn(),
}));

import { SessionDetailScreen } from "@/components/session/SessionDetailScreen";
import { getPlanComparison, listPlans } from "@/lib/api/endpoints";
import { runAxe } from "@/test/axe";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { SESSION_DETAIL_FIXTURE } from "@/test/loadFixtures";

/** Session, then the plan lookup, then the comparison: three requests before the card settles. */
const WAIT = { timeout: 5000 };
import { PLANNING_IDS } from "@/test/planningFixtures";

describe("SessionDetailScreen: planned vs logged", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    sessionId.current = "";
  });

  it("shows the comparison for a session accepted from a plan", async () => {
    const user = userEvent.setup();
    sessionId.current = PLANNING_IDS.acceptedSession;
    setPathname(`/sessions/${PLANNING_IDS.acceptedSession}`);
    const { container } = render(
      <main>
        <SessionDetailScreen id={PLANNING_IDS.acceptedSession} />
      </main>,
    );
    const card = await screen.findByTestId("pva-card", {}, WAIT);
    expect(within(card).getByRole("heading", { name: "Planned vs logged" })).toBeInTheDocument();
    expect(card).toHaveTextContent("Footwork and movement");
    // The comparison request is made from a passive effect of the panel, which React may run in a
    // later task than the commit that inserted the card (it yields under CPU load). The view only
    // renders once that request has resolved, so the call assertions come after it, never racing it.
    const view = await within(card).findByTestId("planned-vs-actual", {}, WAIT);
    expect(listPlans).toHaveBeenCalledWith("2026-08-24", "2026-11-22");
    expect(getPlanComparison).toHaveBeenCalledWith(PLANNING_IDS.acceptedPlan);
    const stats = within(view).getAllByTestId("load-stat");
    expect(stats[0]).toHaveTextContent("Planned session load");
    expect(stats[0]).toHaveTextContent("270 AU");
    expect(stats[1]).toHaveTextContent("Logged session load");
    expect(stats[1]).toHaveTextContent("324 AU");
    for (const stat of stats) {
      expect(stat).not.toHaveTextContent(/confidence/i);
      expect(stat).toHaveTextContent("Reported");
    }
    expect(within(view).getByTestId("pva-change")).toHaveTextContent("About 20% more than planned");
    const regions = within(view).getByRole("list", { name: "Top regions, planned and logged" });
    const rows = within(regions).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Shoulder");
    // 2026-12-02: regions carry the change in words only; no AU figure for a regional value.
    expect(rows[0]).toHaveTextContent(/more than planned|less than planned|About the same as planned/i);
    expect(regions.textContent).not.toMatch(/\bAU\b/);
    expect(rows[1]).toHaveTextContent("No exposure logged");
    expect(rows[2]).toHaveTextContent("Not in the plan");
    await user.click(within(view).getByRole("button", { name: "Show all regions" }));
    expect(within(regions).getAllByRole("listitem")).toHaveLength(4);
    // Phase 7b (AC7b.13): the unit stays; the API's "Estimated" label is no longer printed.
    expect(view).toHaveTextContent("AU · Knowledge base version");
    expect(view).not.toHaveTextContent(/\bestimated\b/i);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).not.toMatch(/\bmissed\b|\bfailed\b|\bexceed/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows nothing extra for a session that did not come from a plan", async () => {
    setPathname(`/sessions/${SESSION_DETAIL_FIXTURE.id}`);
    render(
      <main>
        <SessionDetailScreen id={SESSION_DETAIL_FIXTURE.id} />
      </main>,
    );
    await screen.findByRole("heading", { name: "Session" }, WAIT);
    await vi.waitFor(() => expect(listPlans).toHaveBeenCalled());
    expect(screen.queryByTestId("pva-card")).toBeNull();
    expect(getPlanComparison).not.toHaveBeenCalled();
  });
});
