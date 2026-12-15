import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";
import { dayMonthShort, dayShort, mondayOf } from "@/lib/load/week";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { resetFixtureState } from "@/test/fixtureEndpoints";
import { getWeeklyLoad } from "@/lib/api/endpoints";
import { EXPLAIN_TITLE } from "./ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NARRATIVE_HEADING } from "./NarrativeCard";
import { STALE_MESSAGE } from "./StaleNotice";
import { FOUR_WEEK_GRID_CAPTION, HEATMAP_HEADING, TrendsScreen, WEEK_GRID_CAPTION } from "./TrendsScreen";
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

  it("puts Simple / Detailed first under the title, above the week selector and the period (owner 2026-12-04)", async () => {
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");
    const title = screen.getByRole("heading", { level: 1, name: "Trends" });
    const toggle = screen.getByRole("tablist", { name: "View" });
    const previous = screen.getByRole("link", { name: "Previous week" });
    const period = screen.getByRole("tablist", { name: "Period" });
    expect(title.compareDocumentPosition(toggle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.compareDocumentPosition(previous) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.compareDocumentPosition(period) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Title and toggle share the screen head; nothing else is between them.
    expect(toggle.closest('[data-testid="screen-head"]')).toBe(title.closest('[data-testid="screen-head"]'));
  });

  it("Simple: the overall load with its change and completeness, and no region changes", async () => {
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);

    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("week-range")).toHaveTextContent("Mon 5 Oct – Sun 11 Oct 2026");
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/trends?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Next week" })).toHaveAttribute("href", "/trends?start=2026-10-12");
    expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    expect(screen.getAllByTestId("load-stat-value")[0]).toHaveTextContent("1,365 AU");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    // The weekly total's source, and last week's from the same response (`previous_week`).
    expect(within(screen.getByRole("region", { name: "Overall load" })).getAllByText("Reported by you")).toHaveLength(2);
    expect(screen.getByTestId("overall-last-week")).toHaveTextContent("Last week · 988 AU · 3 sessions");
    // 2026-12-04 (medical-biomechanics review 4.2): no "Biggest changes" card.
    expect(screen.queryByRole("heading", { name: /biggest changes/i })).not.toBeInTheDocument();
    // The rule-set versions are in "How was this calculated?" only (2026-12-02).
    expect(screen.queryByText(/Engine version/)).not.toBeInTheDocument();
    // The weekly total shows its source and the days logged, not the regions' confidence.
    expect(within(screen.getByRole("region", { name: "Overall load" })).queryByText(/confidence/i)).not.toBeInTheDocument();
    // Detailed-only content is not there yet.
    expect(screen.queryByRole("heading", { name: NARRATIVE_HEADING })).not.toBeInTheDocument();
    expect(screen.queryAllByTestId("day-value")).toHaveLength(0);
    expect(screen.queryByText("Monotony")).not.toBeInTheDocument();
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
  });

  it("shows no region percentage change and no surface note when the week before has data (review 4.2)", async () => {
    setSearch("start=2026-10-12");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");
    expect(screen.queryByRole("heading", { name: /biggest changes/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: /biggest changes/i })).not.toBeInTheDocument();
    // The week's own change and the serve count's stay (not region estimates); nothing else says "vs last week".
    const others = screen.queryAllByText(/vs last week/i).filter((node) => !node.closest("[data-testid='overall-change'], [data-testid='serves-card']"));
    expect(others).toHaveLength(0);
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });

  it("Detailed: the day strip, the sessions list and the former Week content, without a second total", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    // "Your week in words" (Phase 3) sits above the day strip, with chips linking to the cited sessions.
    const narrative = screen.getByRole("region", { name: NARRATIVE_HEADING });
    await within(narrative).findByTestId("narrative-paragraphs");
    expect(within(narrative).getAllByTestId("citation-chip")[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    const headings = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(headings.indexOf(NARRATIVE_HEADING)).toBeLessThan(headings.indexOf("Day by day"));
    expect(screen.getAllByTestId("day-value").map((el) => el.textContent)).toEqual(["360 AU", "–", "630 AU", "–", "–", "375 AU", "–"]);
    expect(screen.getAllByText("Weekly total")).toHaveLength(1);
    expect(screen.getByText("About 40% above your previous week.")).toBeInTheDocument();
    // Monotony and strain are no longer on the screen (2026-12-02); the API still returns them.
    expect(screen.queryByText("Monotony")).not.toBeInTheDocument();
    expect(screen.queryByText("Strain")).not.toBeInTheDocument();
    expect(screen.getByText("Rolling daily average (7 days)")).toBeInTheDocument();
    expect(screen.getByText("Rolling daily average (28 days)")).toBeInTheDocument();
    // Three Reported-by-you badges on the stats (the total and the two rolling averages), one on
    // last week's total (launch final L4), one on the heatmap card, three on the sessions list,
    // and (Phase 4) one on the serves card.
    expect(screen.getAllByText("Reported by you")).toHaveLength(9);
    expect(within(screen.getByTestId("serves-card")).getByText("Reported by you")).toBeInTheDocument();
    const sessions = within(screen.getByRole("list", { name: WEEK_SESSIONS_HEADING })).getAllByRole("link");
    expect(sessions).toHaveLength(3);
    expect(sessions[1]).toHaveTextContent("630 AU");
    expect(window.localStorage.getItem("zamor.view.trends")).toBe("detailed");

    await user.click(screen.getByRole("button", { name: "Wed 7 Oct: 630 AU, 1 session" }));
    expect(screen.getByRole("status")).toHaveTextContent("Wed 7 Oct: 630 AU · 1 session");

    await user.click(screen.getByRole("button", { name: "Thu 8 Oct: not logged" }));
    expect(screen.getByRole("status")).toHaveTextContent("Thu 8 Oct: nothing logged.");
    expect(within(screen.getByRole("status")).getByRole("link", { name: "Log a session" })).toHaveAttribute("href", "/today#log");
  });

  it("Detailed shows the week in plain counts (session types, hard and rest days, strength); Simple does not", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");
    expect(screen.queryByTestId("week-breakdown")).not.toBeInTheDocument();
    expect(screen.queryByText("By session type")).not.toBeInTheDocument();
    expect(screen.queryByText("Strength this week")).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const breakdown = screen.getByTestId("week-breakdown");
    expect(within(breakdown).getByTestId("hard-days")).toHaveTextContent(/^Hard days1/);
    expect(within(breakdown).getByTestId("rest-days")).toHaveTextContent(/^Rest days0/);
    const types = within(breakdown).getByRole("region", { name: "By session type" });
    expect([...types.querySelectorAll<HTMLElement>("[data-session-type]")].map((row) => row.dataset.sessionType)).toEqual(["court", "match", "gym"]);
    expect(types).toHaveTextContent("675 AU · 105 min · 2 sessions");
    const strength = within(breakdown).getByRole("region", { name: "Strength this week" });
    expect(within(strength).getByTestId("strength-volume")).toHaveTextContent("3,040 kg");
    expect(within(strength).getByRole("list", { name: "Lifts this week and last week" })).toHaveTextContent("Back squat");
    expect(screen.getAllByTestId("week-breakdown")).toHaveLength(1);

    await user.click(screen.getByRole("tab", { name: "Simple" }));
    expect(screen.queryByTestId("week-breakdown")).not.toBeInTheDocument();
  });

  it("shows the week heatmap: 21 muscle groups by the week's muscular estimate, Mon-Sun, every cell shaded and named by its level, no numbers", async () => {
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");

    const heatmap = screen.getByRole("region", { name: HEATMAP_HEADING });
    const table = within(heatmap).getByRole("table", { name: WEEK_GRID_CAPTION });
    const rowHeaders = within(table).getAllByRole("rowheader");
    expect(rowHeaders).toHaveLength(21);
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
    expect(HEATMAP_HEADING).toBe("Muscle groups, estimated");
    expect(WEEK_GRID_CAPTION).toBe("Estimated muscle-group involvement by day this week, as a level against your highest group day");
    // The muscle view only (engine 0.8.0): quadriceps 160.39 muscular on Wednesday (the largest
    // cell and the view's reference day -> very high), 75.61 on Saturday (47% -> moderate).
    const wed = within(table).getByRole("cell", { name: "Quadriceps, Wednesday, very high" });
    expect(table.textContent).not.toMatch(/%|\d/);
    expect(table.textContent).not.toMatch(/\bAU\b/);
    expect(wed).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Saturday, moderate" })).toHaveAttribute("data-level", "moderate");
    // Shoulder: 80.64 muscular on Monday, 50% of the reference day -> high. On the all-types
    // totals (joint, tendon and repetition included) it read very high; those are not painted.
    expect(within(table).getByRole("cell", { name: "Shoulder, Monday, high" })).toHaveAttribute("data-level", "high");
    // The knee has joint, tendon and impact exposure and no muscular part: an empty row.
    const knee = within(table).getAllByRole("cell", { name: /^Knee[^,]*, / });
    expect(knee).toHaveLength(7);
    for (const cell of knee) expect(cell).toHaveAttribute("data-level", "rest");
    expect(within(table).getByRole("cell", { name: "Chest, Monday, none" })).toHaveAttribute("data-level", "rest");
    expect(within(table).getAllByRole("cell")).toHaveLength(21 * 7);
    // Under the grid: no unit label (no numbers in the cells) and no legend sentences (2026-12-03).
    expect(within(heatmap).queryByTestId("heatmap-unit")).not.toBeInTheDocument();
    expect(heatmap).not.toHaveTextContent(/Levels are (relative|compared)|Rows are body regions|rounded to the nearest 5/);
    expect(within(heatmap).getByRole("list", { name: "Load levels" })).toHaveTextContent("V. high");
    // What the grid rests on and the week's source sit on the card; no confidence word.
    const indicator = within(heatmap).getByTestId("heatmap-basis");
    expect(indicator).toHaveTextContent("From expert-set weights");
    expect(indicator).not.toHaveTextContent(/confidence/i);
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    // Only the shown week was requested (the deltas come from the engine).
    expect(weekly).toHaveBeenCalledTimes(1);
  });

  it("4 weeks: columns are the four weeks ending with the shown one; a failed week shows as not available", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");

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

    const table = await screen.findByRole("table", { name: FOUR_WEEK_GRID_CAPTION });
    await vi.waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1 of the 4 weeks couldn't be fetched."));
    const weekName = (start: string) => `week of ${dayShort(start)}`;
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Region",
      ...["2026-09-14", "2026-09-21", "2026-09-28", "2026-10-05"].map((start) => `${dayMonthShort(start)}${weekName(start)}`),
    ]);
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-10-05")}, very high` })).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-28")}, none` })).toHaveAttribute("data-level", "rest");
    expect(within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-14")}, very high` })).toBeInTheDocument();
    const missing = within(table).getByRole("cell", { name: `Quadriceps, ${weekName("2026-09-21")}, not available` });
    expect(missing).toHaveAttribute("data-level", "none");
    // 4 weeks keeps what the grid rests on and the shown week's source on the card.
    const indicator = screen.getByTestId("heatmap-basis");
    expect(indicator).toHaveTextContent("From expert-set weights");
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    expect(weekly).toHaveBeenCalledWith("2026-09-28");
    expect(weekly).toHaveBeenCalledWith("2026-09-14");
    expect(weekly).toHaveBeenCalledWith("2026-09-21");

    // Try again fetches the failed week; the grid fills in.
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await within(table).findByRole("cell", { name: `Quadriceps, ${weekName("2026-09-21")}, very high` })).toBeInTheDocument();
    expect(screen.queryByText(/couldn't be fetched/)).not.toBeInTheDocument();

    // Back to Week: the daily grid again, no extra requests.
    const calls = weekly.mock.calls.length;
    await user.click(within(period).getByRole("tab", { name: "Week" }));
    expect(screen.getByRole("table", { name: WEEK_GRID_CAPTION })).toBeInTheDocument();
    expect(weekly.mock.calls.length).toBe(calls);
  });

  it("opens How was this calculated? for the weekly total (AC2.4)", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Weekly total");

    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[0]!);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Weekly total")).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-rule")).toHaveTextContent("Weekly total = every session load in the week, added up.");
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0 · Engine version 0.2.4");
    // Facts as short lines; the method's caveats are on the Science page, one link away.
    expect(within(dialog).getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(dialog).not.toHaveTextContent(/count as 0|The confidence shown is for/);
    expect(within(dialog).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
    expect(within(dialog).getByText("red-ball footwork")).toBeInTheDocument();

    // The sessions behind the number, each linking to its detail screen.
    const sessions = within(dialog).getByRole("list", { name: "Sessions this week" });
    const links = within(sessions).getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveTextContent("Mon 5 Oct · Tennis");
    expect(links[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    expect(within(sessions).getAllByRole("listitem")[1]).toHaveTextContent(
      "630 AU · region estimates: medium confidence · Reported by you · 1 not matched",
    );
  });

  it("leaves the stale notice to Today, for a stale week too", async () => {
    setSearch("start=2026-09-21");
    render(<TrendsScreen />);

    // The notice and Recompute are in one place, on Today (owner 2026-12-04).
    expect(await screen.findByText("Weekly total")).toBeInTheDocument();
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Recompute" })).not.toBeInTheDocument();
  });

  it("prints a day's state, not 0, in the columns of days without a session", async () => {
    const fixture = weekly.getMockImplementation()!;
    const states = ["logged", "not_logged", "rest", "upcoming", "upcoming", "upcoming", "upcoming"] as const;
    weekly.mockImplementation(async (start: string) => {
      const week = await fixture(start);
      return { ...week, days: week.days.map((day, index) => ({ ...day, state: states[index] ?? null })) };
    });
    onTestFinished(() => void weekly.mockImplementation(fixture));
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);

    const grid = await screen.findByRole("table", { name: WEEK_GRID_CAPTION });
    // The last row: the region with the least this week, so nothing on the days without a session.
    const lastRow = within(grid).getAllByRole("row").at(-1)!;
    const cells = within(lastRow).getAllByRole("cell");
    expect(cells.map((cell) => cell.getAttribute("data-day-state"))).toEqual([null, "not_logged", "rest", "upcoming", "upcoming", "upcoming", "upcoming"]);
    // The marks of the day bars, with the state in words for a screen reader; never a "0".
    expect(cells[1]).toHaveTextContent("\u2013");
    expect(cells[1]).toHaveTextContent(/Tuesday, not logged/);
    expect(cells[2]).toHaveTextContent("Rest");
    expect(cells[3]).toHaveTextContent(/Thursday, still to come/);
    // The key of the two marks that need one sits with the level swatches.
    expect(screen.getAllByTestId("heatmap-day-state-key").map((item) => item.textContent)).toEqual(["\u2013Not logged", "\u00b7Still to come"]);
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
    await screen.findByText("Weekly total");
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
    expect(screen.getByText("No previous week yet")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
