import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";
import { dayMonthShort, dayShort, mondayOf } from "@/lib/load/week";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { resetFixtureState } from "@/test/fixtureEndpoints";
import { BIGGEST_CHANGES_HEADING, NO_CHANGES_MESSAGE } from "./BiggestChanges";
import { getWeeklyLoad } from "@/lib/api/endpoints";
import { EXPLAIN_TITLE } from "./ExplainPanel";
import { HEATMAP_LEGEND } from "./Heatmap";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NARRATIVE_HEADING } from "./NarrativeCard";
import { STALE_MESSAGE } from "./StaleNotice";
import { HEATMAP_HEADING, TrendsScreen } from "./TrendsScreen";
import { WEEK_SESSIONS_HEADING } from "./WeekSessionsList";

const weekly = vi.mocked(getWeeklyLoad);

describe("TrendsScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/trends");
    resetFixtureState();
    window.localStorage.clear();
  });

  it("replaces the URL with Monday of the current week when ?start= is missing", async () => {
    setSearch("");
    render(<TrendsScreen />);

    expect(screen.getByRole("heading", { level: 1, name: "Trends" })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Fetching this week" })).toBeInTheDocument();
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/trends?start=${mondayOf(new Date())}`));
  });

  it("Simple: the overall load with its change, completeness and the biggest changes", async () => {
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);

    expect(await screen.findByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("week-range")).toHaveTextContent("Mon 5 Oct – Sun 11 Oct 2026");
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/trends?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Next week" })).toHaveAttribute("href", "/trends?start=2026-10-12");
    expect(screen.getByTestId("overall-change")).toHaveTextContent("40% above last week");
    expect(screen.getAllByTestId("load-stat-value")[0]).toHaveTextContent("1,365 AU");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    // The weekly total's source, and last week's from the same response (`previous_week`).
    expect(within(screen.getByRole("region", { name: "Overall load" })).getAllByText("Reported by you")).toHaveLength(2);
    expect(screen.getByTestId("overall-last-week")).toHaveTextContent("Last week: 988 AU estimated, from 3 sessions");
    expect(screen.getByRole("heading", { name: BIGGEST_CHANGES_HEADING })).toBeInTheDocument();
    // The week before the fixture week is empty, so no region has an estimate in both weeks.
    expect(screen.getByText(NO_CHANGES_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("Knowledge base version 0.1.0 · Engine version 0.2.4")).toBeInTheDocument();
    // Detailed-only content is not there yet.
    expect(screen.queryByRole("heading", { name: NARRATIVE_HEADING })).not.toBeInTheDocument();
    expect(screen.queryAllByTestId("day-value")).toHaveLength(0);
    expect(screen.queryByText("Estimated monotony")).not.toBeInTheDocument();
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
  });

  it("compares with the week before and lists no region when no change rounds to 5% or more", async () => {
    setSearch("start=2026-10-12");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    // The fixture serves the same numbers for both weeks, so every change rounds to 0%: nothing
    // is listed and the card says so (only meaningful changes are listed; BiggestChanges.test.tsx
    // covers the rows and their links).
    const card = screen.getByRole("region", { name: BIGGEST_CHANGES_HEADING });
    expect(within(card).queryByRole("list")).not.toBeInTheDocument();
    expect(within(card).getByText(NO_CHANGES_MESSAGE)).toBeInTheDocument();
    expect(card).not.toHaveTextContent("0% vs last week");
  });

  it("Detailed: the day strip, the sessions list and the former Week content, without a second total", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    // "Your week in words" (Phase 3) sits above the day strip, with chips linking to the cited sessions.
    const narrative = screen.getByRole("region", { name: NARRATIVE_HEADING });
    await within(narrative).findByTestId("narrative-paragraphs");
    expect(within(narrative).getAllByTestId("citation-chip")[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    const headings = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(headings.indexOf(NARRATIVE_HEADING)).toBeLessThan(headings.indexOf("Day by day"));
    expect(screen.getAllByTestId("day-value").map((el) => el.textContent)).toEqual(["360", "–", "630", "–", "–", "375", "–"]);
    expect(screen.getAllByText("Estimated weekly total")).toHaveLength(1);
    expect(screen.getByText("About 40% above your previous week.")).toBeInTheDocument();
    expect(screen.getByText("Estimated monotony")).toBeInTheDocument();
    expect(screen.getByText("Estimated strain")).toBeInTheDocument();
    expect(screen.getByText("Estimated rolling daily average (7 days)")).toBeInTheDocument();
    expect(screen.getByText("Estimated rolling daily average (28 days)")).toBeInTheDocument();
    // Five Reported-by-you badges on the stats, one on last week's total (launch final L4), one on
    // the heatmap card, three on the sessions list, and (Phase 4) one on the serves card.
    expect(screen.getAllByText("Reported by you")).toHaveLength(11);
    expect(within(screen.getByTestId("serves-card")).getByText("Reported by you")).toBeInTheDocument();
    const sessions = within(screen.getByRole("list", { name: WEEK_SESSIONS_HEADING })).getAllByRole("link");
    expect(sessions).toHaveLength(3);
    expect(sessions[1]).toHaveTextContent("630 AU estimated");
    expect(window.localStorage.getItem("zamor.view.trends")).toBe("detailed");

    await user.click(screen.getByRole("button", { name: "Wed 7 Oct: 630 AU estimated, 1 session" }));
    expect(screen.getByRole("status")).toHaveTextContent("Wed 7 Oct: 630 AU estimated · 1 session");

    await user.click(screen.getByRole("button", { name: "Thu 8 Oct: not logged" }));
    expect(screen.getByRole("status")).toHaveTextContent("Thu 8 Oct: nothing logged.");
    expect(within(screen.getByRole("status")).getByRole("link", { name: "Log a session" })).toHaveAttribute("href", "/today#log");
  });

  it("shows the week heatmap: 16 regions by weekly total, Mon-Sun, every cell printed and named in AU", async () => {
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");

    const heatmap = screen.getByRole("region", { name: HEATMAP_HEADING });
    const table = within(heatmap).getByRole("table", { name: "Estimated exposure by region and day this week, in AU" });
    const rowHeaders = within(table).getAllByRole("rowheader");
    expect(rowHeaders).toHaveLength(16);
    expect(rowHeaders[0]).toHaveAccessibleName("Quadriceps");
    expect(rowHeaders[0]).toHaveTextContent("Quads");
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Region",
      "MonMonday",
      "TueTuesday",
      "WedWednesday",
      "ThuThursday",
      "FriFriday",
      "SatSaturday",
      "SunSunday",
    ]);
    // Quadriceps: 280 on Wednesday (the largest cell -> very high), 132 on Saturday.
    const wed = within(table).getByRole("cell", { name: "Quadriceps, Wednesday, estimated 280 AU" });
    expect(wed).toHaveTextContent("280");
    expect(wed).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Saturday, estimated 132 AU" })).toHaveAttribute("data-level", "moderate");
    expect(within(table).getByRole("cell", { name: "Shoulder, Monday, estimated 252 AU" })).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: "Chest, Monday, estimated 0 AU" })).toHaveAttribute("data-level", "rest");
    expect(within(table).getAllByRole("cell")).toHaveLength(16 * 7);
    expect(within(heatmap).getByText(new RegExp(HEATMAP_LEGEND))).toBeInTheDocument();
    expect(within(heatmap).getByRole("list", { name: "Load levels" })).toHaveTextContent("V. high");
    // AC2.4: the week's confidence and source sit on the card.
    const indicator = within(heatmap).getByTestId("heatmap-confidence");
    expect(indicator).toHaveTextContent("Confidence and source for this week:");
    expect(within(indicator).getByText("Medium confidence")).toBeInTheDocument();
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    // Only the shown week was requested (the deltas come from the engine).
    expect(weekly).toHaveBeenCalledTimes(1);
  });

  it("4 weeks: columns are the four weeks ending with the shown one; a failed week shows as not available", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");

    const period = screen.getByRole("tablist", { name: "Period" });
    expect(within(period).getByRole("tab", { name: "Week" })).toHaveAttribute("aria-selected", "true");
    // The week three back fails once; the other three weeks render.
    const fixture = weekly.getMockImplementation()!;
    let failed = false;
    weekly.mockImplementation((start: string) => {
      if (start === "2026-09-21" && !failed) {
        failed = true;
        return Promise.reject(new TypeError("offline"));
      }
      return fixture(start);
    });
    onTestFinished(() => {
      weekly.mockImplementation(fixture);
    });
    await user.click(within(period).getByRole("tab", { name: "4 weeks" }));

    const table = await screen.findByRole("table", { name: "Estimated exposure by region over the four weeks ending with this one, in AU" });
    await vi.waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1 of the 4 weeks couldn't be fetched."));
    const weekName = (start: string) => `week of ${dayShort(start)}`;
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Region",
      ...["2026-09-14", "2026-09-21", "2026-09-28", "2026-10-05"].map((start) => `${dayMonthShort(start)}${weekName(start)}`),
    ]);
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-10-05")}, estimated 412 AU` })).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-28")}, estimated 0 AU` })).toHaveAttribute("data-level", "rest");
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-14")}, estimated 412 AU` })).toBeInTheDocument();
    const missing = within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-21")}, not available` });
    expect(missing).toHaveAttribute("data-level", "none");
    // 4 weeks keeps the shown week's confidence and source on the card.
    const indicator = screen.getByTestId("heatmap-confidence");
    expect(within(indicator).getByText("Medium confidence")).toBeInTheDocument();
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    expect(weekly).toHaveBeenCalledWith("2026-09-28");
    expect(weekly).toHaveBeenCalledWith("2026-09-14");
    expect(weekly).toHaveBeenCalledWith("2026-09-21");

    // Try again fetches the failed week; the grid fills in.
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await within(table).findByRole("cell", { name: `Quadriceps, ${weekName("2026-09-21")}, estimated 412 AU` })).toBeInTheDocument();
    expect(screen.queryByText(/couldn't be fetched/)).not.toBeInTheDocument();

    // Back to Week: the daily grid again, no extra requests.
    const calls = weekly.mock.calls.length;
    await user.click(within(period).getByRole("tab", { name: "Week" }));
    expect(screen.getByRole("table", { name: "Estimated exposure by region and day this week, in AU" })).toBeInTheDocument();
    expect(weekly.mock.calls.length).toBe(calls);
  });

  it("opens How was this calculated? for the weekly total (AC2.4)", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");

    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[0]!);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Weekly total")).toBeInTheDocument();
    expect(within(dialog).getByText(/Session load = duration \(minutes\) x session RPE/)).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0 · Engine version 0.2.4");
    expect(within(dialog).getByText("3 of 7 days logged. Days with nothing logged count as 0.")).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "The confidence shown is for the knowledge-base matching of this week's activities. Session loads use the durations and RPEs you logged.",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("red-ball footwork")).toBeInTheDocument();

    // The sessions behind the number, each linking to its detail screen.
    const sessions = within(dialog).getByRole("list", { name: "Sessions this week" });
    const links = within(sessions).getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveTextContent("Mon 5 Oct · Tennis");
    expect(links[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    expect(within(sessions).getAllByRole("listitem")[1]).toHaveTextContent(
      "630 AU estimated · medium confidence · Reported by you · 1 not matched",
    );
  });

  it("shows the stale notice and recomputes", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-09-21");
    render(<TrendsScreen />);

    expect(await screen.findByText(STALE_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recompute" }));
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "Recompute" })).toBeEnabled());
    expect(screen.getByText("Estimated weekly total")).toBeInTheDocument();
  });

  // Four axe runs plus two screen loads: longer than the default budget under a parallel run.
  it("has no axe violations in Simple and Detailed, including the open explanation", { timeout: 30_000 }, async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    const { container } = render(
      <main>
        <TrendsScreen />
      </main>,
    );
    await screen.findByText("Estimated weekly total");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(screen.getByRole("tablist", { name: "Period" })).getByRole("tab", { name: "4 weeks" }));
    await screen.findByRole("table", { name: /four weeks/ });
    await vi.waitFor(() => expect(screen.queryByText(/Fetching the earlier weeks/)).not.toBeInTheDocument());
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(screen.getByRole("tablist", { name: "Period" })).getByRole("tab", { name: "Week" }));

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[1]!);
    await screen.findByRole("dialog");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("has no axe violations for an empty week and says there is no previous week", async () => {
    setSearch("start=2026-09-28");
    const { container } = render(
      <main>
        <TrendsScreen />
      </main>,
    );
    expect(await screen.findByText("0 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByText("No previous week to compare with yet")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
