import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWeeklyLoad } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_TITLE } from "@/components/load/ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "@/components/load/LoadStat";
import { ALL_REGIONS_HEADING, BodyThisWeek } from "./BodyThisWeek";

/** Phase 7b: each region row is a button plus its own info button (AC7b.13); count the rows. */
const isRegionRow = (button: HTMLElement) => button.hasAttribute("data-region-row");

const weekly = vi.mocked(getWeeklyLoad);

describe("BodyThisWeek", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
  });

  it("Simple: the overall load, the map coloured by level, each fact stated once", async () => {
    const user = userEvent.setup();
    const { container } = render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);

    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
    expect(screen.getByRole("tabpanel", { name: "Simple view" })).toHaveAttribute("id", "panel");
    expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Quadriceps: very high, about 100%" }),
    ).toBeInTheDocument();
    // 2026-12-03: no legend sentence on the screen; the body map still says it to assistive technology.
    expect(screen.queryByText("Levels are relative to your other regions this week.")).not.toBeInTheDocument();
    // The stat cards that repeated "Carrying the most" are gone, and the days logged and the
    // briefing are each on the screen once (2026-12-02, docs/research/app-data-audit.md noise 1-3).
    expect(screen.queryByRole("list", { name: "Regions at a glance" })).not.toBeInTheDocument();
    expect(screen.queryByText("Least loaded")).not.toBeInTheDocument();
    expect(screen.getAllByText("3 of 7 days logged")).toHaveLength(1);
    expect(screen.getAllByRole("progressbar")).toHaveLength(1);
    expect(screen.getAllByTestId("briefing-card")).toHaveLength(1);
    expect(screen.getByTestId("briefing-card").textContent).not.toMatch(/\bdays?\b/);
    // The weekly total shows no confidence badge: the week's confidence is the regions'.
    expect(within(screen.getByRole("region", { name: "Overall load" })).queryByText(/confidence/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: ALL_REGIONS_HEADING })).not.toBeInTheDocument();
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    // No second request for the deltas: the engine sends them on each region.
    expect(weekly).toHaveBeenCalledTimes(1);

    // Tapping a shape opens the region detail on /body.
    await user.click(screen.getByRole("button", { name: /^Shoulder:/ }));
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=shoulder");

    // "How was this calculated?" on the total opens the weekly explanation (AC2.4).
    // The first explain button belongs to the Overall load card (there is no whole-body stat any more).
    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[0]!);
    expect(within(screen.getByRole("dialog", { name: EXPLAIN_TITLE })).getByText("Weekly total")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Done" }));

    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("Simple keeps the rest-day controls: a day off is said in one tap, outside the Detailed-only content (review 2.1)", async () => {
    // A finished week whose days without a session are known (engine `DailyLoad.state`).
    weekly.mockResolvedValueOnce({
      ...WEEKLY_LOAD_FIXTURE,
      days: WEEKLY_LOAD_FIXTURE.days.map((day) => ({ ...day, state: day.logged ? "logged" : "not_logged" })),
    });
    render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);
    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
    const controls = screen.getByTestId("rest-day-controls");
    // Not inside anything that Simple hides (`[data-view="simple"] .app-detail-only`).
    expect(controls.closest(".app-detail-only")).toBeNull();
    expect(within(controls).getAllByRole("button").length).toBeGreaterThan(0);
    // No whole-body stat in Simple either (review 2.2).
    expect(screen.queryByText("Whole body (systemic)")).not.toBeInTheDocument();
  });

  it("Detailed adds the full region list", async () => {
    const { container } = render(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="panel" />);
    expect(await screen.findByRole("heading", { name: ALL_REGIONS_HEADING })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Regions by exposure" })).getAllByRole("button").filter(isRegionRow)).toHaveLength(21);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("paints the muscle view only: the muscular estimate, never the all-types totals", async () => {
    render(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="panel" />);
    await screen.findByRole("heading", { name: ALL_REGIONS_HEADING });
    const rows = within(screen.getByRole("list", { name: "Regions by exposure" })).getAllByRole("button").filter(isRegionRow);
    // Muscular values: quadriceps 236 (the reference), glutes 230, hamstrings 130, adductors 120, shoulder 96, calves 90, trunk 60.
    expect(rows.slice(0, 7).map((row) => row.getAttribute("data-region-row"))).toEqual(["quadriceps", "hip_glutes", "hamstrings", "hip_adductors", "shoulder", "calves", "trunk_obliques"]);
    expect(rows[0]).toHaveTextContent("about 100%");
    expect(rows[4]).toHaveTextContent("about 40%");
    // The knee is the fifth largest region of the all-types totals (240) and has no muscular part.
    const knee = rows.find((row) => row.getAttribute("data-region-row") === "knee")!;
    expect(rows.indexOf(knee)).toBeGreaterThanOrEqual(7);
    expect(knee).toHaveTextContent("0%");
    // On the figure it is a region with no muscle estimate, not a level from its joint and tendon exposure.
    expect(screen.getByRole("button", { name: /^Knee[^:]*: no estimate yet$/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Shoulder: moderate, about 40%" })).toBeInTheDocument();
    // What the picture is, said once (to assistive technology on Today).
    expect(screen.getByTestId("muscle-caption")).toHaveTextContent("Which muscle groups your logged activities involved, estimated from expert-set weights. Not a measurement.");
  });

  it("Detailed shows the week in plain counts (session types, hard and rest days, strength); Simple does not", async () => {
    const simple = render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);
    await screen.findByText("Weekly total");
    expect(screen.queryByTestId("week-breakdown")).not.toBeInTheDocument();
    expect(screen.queryByText("By session type")).not.toBeInTheDocument();
    expect(screen.queryByText("Strength this week")).not.toBeInTheDocument();
    simple.unmount();

    const { container } = render(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="panel" />);
    const breakdown = await screen.findByTestId("week-breakdown");
    expect(within(breakdown).getByTestId("hard-days")).toHaveTextContent(/^Hard days1/);
    expect(within(breakdown).getByTestId("rest-days")).toHaveTextContent(/^Rest days0/);
    const types = within(breakdown).getByRole("region", { name: "By session type" });
    expect([...types.querySelectorAll<HTMLElement>("[data-session-type]")].map((row) => row.dataset.sessionType)).toEqual(["court", "match", "gym"]);
    const strength = within(breakdown).getByRole("region", { name: "Strength this week" });
    expect(within(strength).getByTestId("strength-sets")).toHaveTextContent(/^Sets10last week 6$/);
    expect(within(strength).getByRole("list", { name: "Lifts this week and last week" })).toHaveTextContent("Romanian deadlift");
    expect(screen.getAllByTestId("week-breakdown")).toHaveLength(1);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("Detailed shows no week breakdown when the API sends none of it (an older backend)", async () => {
    weekly.mockResolvedValueOnce({ ...WEEKLY_LOAD_FIXTURE, by_session_type: [], hard_days: null, rest_days: null, strength: null });
    render(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="panel" />);
    await screen.findByRole("heading", { name: ALL_REGIONS_HEADING });
    expect(screen.queryByTestId("week-breakdown")).not.toBeInTheDocument();
  });

  it("waits for the week start, then shows an error with retry when the week fails", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<BodyThisWeek start={null} mode="simple" panelId="panel" />);
    expect(screen.getByRole("status", { name: "Fetching this week" })).toBeInTheDocument();
    expect(weekly).not.toHaveBeenCalled();

    weekly.mockRejectedValueOnce(new TypeError("offline"));
    rerender(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch your estimates. Please try again.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
  });
});
