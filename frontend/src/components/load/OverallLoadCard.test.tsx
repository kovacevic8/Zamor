import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { NO_EARLIER_WEEKS_MESSAGE } from "@/lib/load/format";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import {
  FIRST_USE_NOTE,
  FourWeekTile,
  NO_PREVIOUS_WEEK_MESSAGE,
  OverallLoadCard,
  PREVIOUS_WEEK_ZERO_MESSAGE,
} from "./OverallLoadCard";

const PREVIOUS = {
  start: "2026-09-28",
  end: "2026-10-04",
  logged: true,
  total_session_rpe_load: 988,
  days_logged: 3,
  sessions: 3,
  regions: [],
  confidence: 0.6,
  source: "reported" as const,
  unit: "AU",
  label: "Estimated",
};

describe("OverallLoadCard: a completed week", () => {
  it("shows the change pill, the total with its source and completeness, and the explain button", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    render(<OverallLoadCard week={WEEKLY_LOAD_FIXTURE} onExplain={onExplain} inProgress={false} />);

    expect(screen.getByRole("region", { name: "Overall load" })).toBeInTheDocument();
    expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    expect(screen.getByTestId("overall-four-week")).toHaveTextContent("About 20% below your average of the last 4 weeks.");
    expect(screen.getByText("Weekly total")).toBeInTheDocument();
    expect(screen.queryByTestId("load-stat-qualifier")).not.toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("1,365 AU");
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    // Completeness once: the words and one bar, no second "P% complete".
    expect(screen.getAllByText("3 of 7 days logged")).toHaveLength(1);
    expect(screen.getAllByRole("progressbar")).toHaveLength(1);
    expect(screen.queryByText(/% complete/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("overall-in-progress")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(onExplain).toHaveBeenCalledTimes(1);
  });

  it("shows no confidence badge beside the total: the week's confidence describes the region estimates (audit A6)", async () => {
    const user = userEvent.setup();
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS }} onExplain={vi.fn()} inProgress={false} />);
    expect(WEEKLY_LOAD_FIXTURE.confidence).not.toBeNull();
    expect(screen.getByRole("region", { name: "Overall load" })).not.toHaveTextContent(/confidence/i);
    // The info control: one sentence, the estimate note, and the link to the Science page.
    await user.click(screen.getByRole("button", { name: /^About Weekly total/ }));
    const panel = screen.getAllByTestId("load-info-panel")[0]!;
    expect(panel).toHaveTextContent("Every session load this week, added up. An estimate, not a medical measurement.");
    expect(panel).not.toHaveTextContent("The minutes and effort ratings you logged");
    expect(within(panel).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
  });

  it("says when there is no previous week", () => {
    render(<OverallLoadCard week={EMPTY_WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.queryByTestId("overall-change")).not.toBeInTheDocument();
    expect(screen.queryByTestId("overall-four-week")).not.toBeInTheDocument();
    expect(screen.getByText(NO_PREVIOUS_WEEK_MESSAGE)).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
  });

  it("shows last week's total from the same response (previous_week), with its source", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS }} onExplain={vi.fn()} inProgress={false} />);
    const line = screen.getByTestId("overall-last-week");
    expect(line).toHaveTextContent("Last week · 988 AU · 3 sessions");
    expect(line).toHaveTextContent("Reported by you");
    expect(line).not.toHaveTextContent(/confidence/i);
  });

  it("leaves last week out when it was not logged, and explains a logged week with no estimated load", () => {
    const { unmount } = render(
      <OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, previous_week: { ...PREVIOUS, logged: false, total_session_rpe_load: 0, sessions: 0, confidence: null, source: null } }} onExplain={vi.fn()} inProgress={false} />,
    );
    expect(screen.queryByTestId("overall-last-week")).not.toBeInTheDocument();
    expect(screen.getByText(NO_PREVIOUS_WEEK_MESSAGE)).toBeInTheDocument();
    unmount();
    render(
      <OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, previous_week: { ...PREVIOUS, total_session_rpe_load: 0, sessions: 1, confidence: null } }} onExplain={vi.fn()} inProgress={false} />,
    );
    expect(screen.getByText(PREVIOUS_WEEK_ZERO_MESSAGE)).toBeInTheDocument();
    expect(screen.getByTestId("overall-last-week")).toHaveTextContent("Last week · 0 AU · 1 session");
  });
});

describe("OverallLoadCard: the current, unfinished week (audit B2)", () => {
  const week = { ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS, four_week_baseline_weeks: 4 };

  it("labels the total as so far, shows no percentage, and gives last week's total as plain context", () => {
    render(<OverallLoadCard week={week} onExplain={vi.fn()} inProgress />);
    expect(screen.getByTestId("load-stat")).toHaveTextContent("Weekly total · so far · est.");
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("1,365 AU");
    // The API still sends both changes; neither is shown for a part-week.
    expect(week.change_vs_previous_week_pct).not.toBeNull();
    expect(week.change_vs_4_week_average_pct).not.toBeNull();
    expect(screen.queryByTestId("overall-change")).not.toBeInTheDocument();
    expect(screen.queryByTestId("overall-four-week")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Overall load" })).not.toHaveTextContent(/%|below|above/i);
    // The "so far" label says it: no sentence about the week being in progress (2026-12-03).
    expect(screen.queryByTestId("overall-in-progress")).not.toBeInTheDocument();
    expect(screen.queryByText(/still in progress/)).not.toBeInTheDocument();
    const line = screen.getByTestId("overall-last-week");
    expect(line).toHaveTextContent("Last week · 988 AU · 3 sessions");
    // Shown in Simple too: the line itself is not Detailed-only.
    expect(line).not.toHaveClass("app-detail-only");
  });

  it("uses the device's calendar by default", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      vi.setSystemTime(new Date(2026, 9, 6, 9, 0, 0)); // Tuesday of the fixture week
      const { unmount } = render(<OverallLoadCard week={week} onExplain={vi.fn()} />);
      expect(screen.getByTestId("load-stat-qualifier")).toHaveTextContent("so far");
      expect(screen.queryByTestId("overall-change")).not.toBeInTheDocument();
      unmount();
      vi.setSystemTime(new Date(2026, 9, 12, 9, 0, 0)); // the Monday after: the week is complete
      render(<OverallLoadCard week={week} onExplain={vi.fn()} />);
      expect(screen.queryByTestId("load-stat-qualifier")).not.toBeInTheDocument();
      expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    } finally {
      vi.useRealTimers();
    }
  });

  it("FourWeekTile renders nothing while the week is in progress", () => {
    const { container } = render(<FourWeekTile week={week} inProgress />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("OverallLoadCard: what the 4-week comparison is built from (audit B3)", () => {
  it.each([
    [4, "About 20% below your average of the last 4 weeks."],
    [3, "About 20% below your average of the 3 logged weeks in the last 4."],
    [2, "About 20% below your average of the 2 logged weeks in the last 4."],
    [1, "About 20% below the 1 logged week in the last 4."],
  ])("with %i baseline week(s) reads %s", (weeks, text) => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, four_week_baseline_weeks: weeks }} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.getByTestId("overall-four-week")).toHaveTextContent(text);
  });

  it("says there is nothing to compare with when no earlier week qualifies", () => {
    const week = { ...WEEKLY_LOAD_FIXTURE, change_vs_4_week_average_pct: null, four_week_baseline_weeks: 0 };
    const { unmount } = render(<OverallLoadCard week={week} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.getByTestId("overall-four-week")).toHaveTextContent(NO_EARLIER_WEEKS_MESSAGE);
    unmount();
    render(<FourWeekTile week={week} inProgress={false} />);
    expect(within(screen.getByRole("region", { name: "vs 4-week average" })).getByText(NO_EARLIER_WEEKS_MESSAGE)).toBeInTheDocument();
  });
});

describe("OverallLoadCard: sessions that count as zero (audit B1)", () => {
  const [first, second, third] = WEEKLY_LOAD_FIXTURE.sessions;

  it("says how many sessions are not counted and links to each", () => {
    const week = {
      ...WEEKLY_LOAD_FIXTURE,
      sessions: [first!, { ...second!, session_rpe_load: null }, { ...third!, session_rpe_load: null }],
      sessions_without_load: 2,
    };
    render(<OverallLoadCard week={week} onExplain={vi.fn()} inProgress={false} />);
    const note = screen.getByTestId("not-counted-note");
    // A short label; the reason stays for assistive technology (visually hidden) and as the tooltip.
    expect(note).toHaveTextContent("2 sessions not counted");
    expect(within(note).getByTitle("No effort rating or duration")).toBeInTheDocument();
    const links = within(note).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([`/sessions/${second!.session_id}`, `/sessions/${third!.session_id}`]);
    expect(links[0]).toHaveTextContent("Wed 7 Oct · Tennis");
    // Not Detailed-only: the total is understated in Simple as well.
    expect(note.closest(".app-detail-only")).toBeNull();
  });

  it("uses the singular, and works from the sessions alone when an older API sends no count", () => {
    const week = { ...WEEKLY_LOAD_FIXTURE, sessions: [first!, { ...second!, session_rpe_load: null }, third!] };
    render(<OverallLoadCard week={week} onExplain={vi.fn()} inProgress />);
    expect(screen.getByTestId("not-counted-note")).toHaveTextContent("1 session not counted");
  });

  it("says nothing when every session has a load", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, sessions_without_load: 0 }} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.queryByTestId("not-counted-note")).not.toBeInTheDocument();
  });
});

describe("OverallLoadCard: rest days and days not logged (2026-12-02)", () => {
  const COVERAGE = {
    today: "2026-10-20",
    days_elapsed: 7,
    days_logged: 3,
    rest_days: 2,
    days_not_logged: 2,
    days_upcoming: 0,
    completeness: 5 / 7,
    previous_week_days_not_logged: 4,
    four_week_days_not_logged: 11,
    ewma_7_days_not_logged: 2,
    ewma_28_days_not_logged: 13,
  };

  it("names rest days and days not logged beside the days logged, and drops the 'count as 0' sentence", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS, coverage: COVERAGE }} onExplain={vi.fn()} inProgress={false} />);
    // Since 2026-12-03 the line under the number names every day's state, in both views.
    expect(screen.getByTestId("overall-basis")).toHaveTextContent("3 sessions · 2 rest days · 2 days not logged");
    expect(screen.queryByTestId("coverage-parts")).not.toBeInTheDocument();
    // The label already names the days not logged: no sentence repeats it (2026-12-03).
    expect(screen.queryByTestId("not-logged-note")).not.toBeInTheDocument();
    expect(screen.queryByText(/leave out anything done/)).not.toBeInTheDocument();
    expect(screen.queryByText(/count as 0/)).not.toBeInTheDocument();
    // The bar counts logged plus rest days over the days elapsed, and says so in words.
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "5");
    expect(bar).toHaveAttribute("aria-valuemax", "7");
    expect(bar).toHaveAttribute("aria-valuetext", "3 of 7 days logged, 2 rest days, 2 days not logged");
  });

  it("says how many days were not logged in the weeks it compares with", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS, coverage: COVERAGE }} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.getByTestId("previous-week-not-logged")).toHaveTextContent("Last week: 4 days not logged");
    expect(screen.getByText("4 weeks before: 11 days not logged")).toBeInTheDocument();
  });

  it("says nothing extra when every day is accounted for", () => {
    const full = { ...COVERAGE, days_not_logged: 0, rest_days: 4, completeness: 1, previous_week_days_not_logged: 0, four_week_days_not_logged: 0 };
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS, coverage: full }} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.queryByTestId("not-logged-note")).not.toBeInTheDocument();
    expect(screen.queryByTestId("previous-week-not-logged")).not.toBeInTheDocument();
    expect(screen.queryByText(/4 weeks before/)).not.toBeInTheDocument();
    expect(screen.queryByText(/count as 0/)).not.toBeInTheDocument();
  });

  it("prints no 'count as 0' sentence where the API sends no coverage (a shared view): the label names the sessions alone", () => {
    render(<OverallLoadCard week={WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.queryByText(/Days with nothing logged count as 0/)).not.toBeInTheDocument();
    expect(screen.getByTestId("overall-basis")).toHaveTextContent(`${String(WEEKLY_LOAD_FIXTURE.sessions.length)} sessions`);
    expect(screen.getAllByText("3 of 7 days logged")).toHaveLength(1);
    expect(screen.queryByTestId("coverage-parts")).not.toBeInTheDocument();
  });
});

describe("OverallLoadCard: the number never stands alone (2026-12-03)", () => {
  it("says in both views what the total is built from, and the athlete's usual week while the week is in progress", () => {
    const week = { ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS, four_week_baseline_weeks: 4 };
    render(<OverallLoadCard week={week} onExplain={vi.fn()} inProgress />);
    const basis = screen.getByTestId("overall-basis");
    expect(basis).toHaveTextContent(`${String(week.sessions.length)} sessions`);
    expect(basis).not.toHaveTextContent(/^From|\.$/);
    expect(basis).not.toHaveClass("app-detail-only");
    // 1,365 AU at -18.4% against the average: an average of 1,672.8, said to the nearest 10 and never as a percentage.
    const usual = screen.getByTestId("overall-usual");
    expect(usual).toHaveTextContent("4-week average · about 1,670 AU");
    expect(usual).not.toHaveClass("app-detail-only");
  });

  it("keeps the usual-week line for the week in progress: a completed week has its comparison sentence instead", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, four_week_baseline_weeks: 4 }} onExplain={vi.fn()} inProgress={false} />);
    expect(screen.queryByTestId("overall-usual")).not.toBeInTheDocument();
    expect(screen.getByTestId("overall-basis")).toBeInTheDocument();
  });

  it("gives a brand-new account one short line", () => {
    const { unmount } = render(<OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, first_session_date: null }} onExplain={vi.fn()} inProgress />);
    expect(screen.getByTestId("overall-basis")).toHaveTextContent(FIRST_USE_NOTE);
    expect(FIRST_USE_NOTE).toBe("Nothing logged yet. Your first session shows up here.");
    expect(screen.queryByTestId("overall-in-progress")).not.toBeInTheDocument();
    unmount();
    // An empty week of an athlete who has logged before is not a first use.
    render(<OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, first_session_date: "2026-09-01" }} onExplain={vi.fn()} inProgress />);
    expect(screen.getByTestId("overall-basis")).toHaveTextContent("No sessions yet");
    expect(screen.getByTestId("overall-basis")).not.toHaveTextContent(FIRST_USE_NOTE);
  });
});
