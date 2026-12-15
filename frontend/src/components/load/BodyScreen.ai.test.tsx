/**
 * The Body screen with the AI load estimator on (ADR 0003): the weekly unmatched list words
 * the AI state, offers Recompute where it helps, and the screen says what Recompute requested.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWeeklyLoad, recomputeLoad } from "@/lib/api/endpoints";
import type { WeeklySummary } from "@/lib/api/types";
import { AI_PENDING_TEXT } from "@/lib/load/format";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { RECOMPUTE_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { BodyScreen } from "./BodyScreen";
import { RECOMPUTE_LABEL } from "./StaleNotice";

const weekly = vi.mocked(getWeeklyLoad);
const recompute = vi.mocked(recomputeLoad);
const fixtureWeekly = weekly.getMockImplementation();
if (!fixtureWeekly) throw new Error("fixture: getWeeklyLoad has no implementation");

const WEEK = "2026-10-05";

/** Serves the fixture week with its unmatched activity in the given AI state. */
function serveUnmapped(patch: (item: WeeklySummary["unmapped"][number]) => WeeklySummary["unmapped"][number]) {
  weekly.mockImplementation(async (start: string) => {
    const week = await fixtureWeekly!(start);
    return start === WEEK ? { ...week, unmapped: week.unmapped.map(patch) } : week;
  });
}

async function renderBody() {
  setSearch(`start=${WEEK}`);
  render(
    <main>
      <BodyScreen />
    </main>,
  );
  await screen.findByRole("heading", { name: "Muscle groups, estimated" });
  return screen.getByRole("region", { name: "Not included yet" });
}

describe("BodyScreen: AI estimates", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/body");
    resetFixtureState();
    window.localStorage.clear();
  });

  afterEach(() => {
    weekly.mockImplementation(fixtureWeekly);
  });

  it("requests an estimate with Recompute and says how many were requested", async () => {
    const user = userEvent.setup();
    serveUnmapped((item) => ({ ...item, ai_state: "not_estimated", ai_reason_code: "not_requested" }));
    recompute.mockResolvedValueOnce({ ...RECOMPUTE_FIXTURE, ai_estimates_scheduled: 1, ai_estimates_deferred: 0 });
    const list = await renderBody();

    expect(within(list).getByText("No AI estimate has been requested yet. Recompute to request one.")).toBeInTheDocument();
    expect(screen.queryByTestId("recompute-note")).not.toBeInTheDocument();
    await user.click(within(list).getByRole("button", { name: RECOMPUTE_LABEL }));

    await waitFor(() =>
      expect(screen.getByTestId("recompute-note")).toHaveTextContent("1 AI estimate was requested. It will appear after you refresh this page."),
    );
    expect(recompute).toHaveBeenCalledWith(false);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("says a pending estimate is on its way, with no Recompute and no spinner left running", async () => {
    serveUnmapped((item) => ({ ...item, ai_state: "pending", ai_reason_code: null }));
    const list = await renderBody();
    expect(within(list).getByText(AI_PENDING_TEXT)).toBeInTheDocument();
    expect(within(list).queryByRole("button", { name: RECOMPUTE_LABEL })).not.toBeInTheDocument();
    expect(list.querySelector("[aria-busy='true'], .animate-spin")).toBeNull();
  });

  it("policy off: today's wording, no Recompute in the list and no note", async () => {
    const list = await renderBody();
    expect(within(list).getByText("We couldn't match this to an activity we know.")).toBeInTheDocument();
    expect(within(list).queryByRole("button", { name: RECOMPUTE_LABEL })).not.toBeInTheDocument();
    expect(screen.queryByTestId("recompute-note")).not.toBeInTheDocument();
  });
});
