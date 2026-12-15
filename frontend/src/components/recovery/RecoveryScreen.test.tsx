import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { ApiError } from "@/lib/api/client";
import { getRecovery } from "@/lib/api/endpoints";
import { resetFixtureState, setFixtureRecoveryEmpty, setFixtureRecoveryMetrics } from "@/test/fixtureEndpoints";
import { emptyMetric, rmssdMetric, seededRecoveryMetrics } from "@/test/phase6Fixtures";
import { RecoveryScreen } from "./RecoveryScreen";

/** Colour classes that would read as good / bad (docs/SAFETY_AND_LANGUAGE.md: no alarm framing). */
const VERDICT_COLOURS = /\b(?:text|bg|border|fill|stroke)-(?:red|green|emerald|rose|error|amber|orange)\b/;
/** Verdict words the recovery copy must never use. */
const VERDICT_WORDS = /\b(?:good|bad|poor|great|recovered|ready|readiness|score|warning|normal)\b/i;

function renderScreen() {
  return render(
    <main>
      <RecoveryScreen />
    </main>,
  );
}

describe("RecoveryScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/recovery");
    resetFixtureState();
  });

  // Changed 2026-12-04 (impl spec E6): the headline is the 7-day average, the band is the 10th to
  // 90th percentile ("the range most of your last 28 days fell in", no longer "the middle half"),
  // and the counts read "nights" (days for SDNN).
  it("shows the three metrics with the 7-day average, the engine's sentence, the range, Measured, source and the night count", async () => {
    const { container } = renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    expect(within(resting).getByTestId("measured-label")).toHaveTextContent("Measured");
    expect(within(resting).getByText("From Apple Health")).toBeInTheDocument();
    // The count the comparison rests on replaces the confidence badge (review 2.5).
    expect(within(resting).getByTestId("recovery-days")).toHaveTextContent("From 14 nights");
    expect(within(resting).queryByText(/Confidence/)).toBeNull();
    // Headline: the API's week_mean 51.67, shown whole, with how many nights it averages.
    expect(within(resting).getByTestId("recovery-headline")).toHaveTextContent("52 bpm");
    expect(within(resting).getByTestId("recovery-week")).toHaveTextContent("7-day average · from 6 nights");
    expect(within(resting).queryByTestId("recovery-not-enough-nights")).toBeNull();
    expect(within(resting).getByTestId("recovery-latest")).toHaveTextContent("Latest: 52 bpm · Sun, 11 Oct 2026");
    expect(within(resting).getByTestId("recovery-sentence")).toHaveTextContent(
      "Over the 7 days to 11 Oct 2026 your resting heart rate averaged 52 bpm (from 6 nights), within the range most of your last 28 days fell in (50 bpm to 53 bpm).",
    );
    // usual_low 50, usual_high 52.6 -> "50 to 53 bpm", under the API's own label.
    expect(within(resting).getByTestId("recovery-range")).toHaveTextContent("The range most of your last 28 days fell in: 50 to 53 bpm");
    // The band is labelled as what it is: never "your usual range", and not "the middle half".
    expect(within(resting).getByTestId("recovery-range").textContent).not.toMatch(/usual|middle half/i);
    expect(within(resting).queryByTestId("recovery-precision")).toBeNull();
    expect(within(resting).getByTestId("sparkline")).toHaveAttribute("aria-hidden", "true");
    expect(within(resting).getByTestId("sparkline-band")).toBeInTheDocument();

    const hrv = screen.getByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(within(hrv).getByTestId("recovery-not-enough")).toHaveTextContent("Not enough data yet (3 of 7 values)");
    // A 7-day average without a range yet: (60 + 58 + 61 + 55) / 4 = 58.5 -> 59 ms; SDNN is counted in days.
    expect(within(hrv).getByTestId("recovery-headline")).toHaveTextContent("59 ms");
    expect(within(hrv).getByTestId("recovery-week")).toHaveTextContent("7-day average · from 4 days");
    // The count pill belongs to the range, so it is absent until there is one (the line above carries "3 of 7").
    expect(within(hrv).queryByTestId("recovery-days")).toBeNull();
    expect(within(hrv).queryByText(/Confidence/)).toBeNull();
    expect(within(hrv).queryByTestId("sparkline-band")).toBeNull();

    const sleep = screen.getByRole("region", { name: "Sleep time" });
    expect(within(sleep).getByTestId("recovery-sentence")).toHaveTextContent("No sleep duration values have been imported yet.");
    expect(within(sleep).queryByTestId("sparkline")).toBeNull();
    expect(within(sleep).queryByTestId("measured-label")).toBeNull();
    expect(within(sleep).queryByTestId("recovery-days")).toBeNull();
    expect(within(sleep).queryByTestId("recovery-headline")).toBeNull();
    expect(within(sleep).queryByTestId("recovery-not-enough-nights")).toBeNull();

    expect(screen.getByText("Engine version 0.4.0")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    // One short line under the title (trim of 2026-12-03); no verdict word anywhere, the intro included.
    expect(screen.getByText("7-day averages of measured values, compared with your own last 28 days.")).toBeInTheDocument();
    expect(container.textContent ?? "").not.toMatch(VERDICT_WORDS);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("gives the sparkline a text alternative: a summary and the list of values", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    expect(within(resting).getByText("Resting heart rate, last 28 days: 15 values. The list of values follows.")).toHaveClass("sr-only");
    await user.click(within(resting).getByText("Show the values"));
    const list = within(resting).getByRole("list", { name: "Resting heart rate, last 28 days" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(15);
    expect(rows.at(-1)).toHaveTextContent("Sun, 11 Oct 202652 bpm");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says once that the two heart rate variability cards aren't comparable when both show", async () => {
    setFixtureRecoveryMetrics([...seededRecoveryMetrics(), rmssdMetric()]);
    const { container } = renderScreen();
    await screen.findByRole("region", { name: "Heart rate variability (RMSSD)" });
    expect(screen.getByRole("region", { name: "Heart rate variability (SDNN)" })).toBeInTheDocument();
    expect(screen.getAllByTestId("hrv-two-cards-note")).toHaveLength(1);
    expect(screen.getByTestId("hrv-two-cards-note")).toHaveTextContent(
      "Two ways of measuring heart rate variability. Don't compare the numbers.",
    );
    // RMSSD from WHOOP, also stored from Garmin.
    expect(screen.getByRole("region", { name: "Heart rate variability (RMSSD)" })).toHaveTextContent("From WHOOP · also from Garmin");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(screen.getByTestId("hrv-two-cards-note").textContent).not.toMatch(VERDICT_WORDS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows sleep times to the nearest 15 minutes: the 7-day average, latest, the range and every listed value", async () => {
    const user = userEvent.setup();
    const base = emptyMetric("sleep_min");
    const sleep = {
      ...base,
      summary: {
        ...base.summary,
        week_n: 5,
        week_mean: 428,
        latest_date: "2026-10-11",
        latest_value: 442,
        baseline_start: "2026-09-07",
        baseline_end: "2026-10-04",
        n: 9,
        usual_low: 401,
        usual_high: 458.5,
        baseline_median: 431,
        descriptor: "within_usual" as const,
        sentence: "Sleep sentence from the engine.",
        source: "wearable" as const,
        confidence: 0.6,
      },
      series: [
        { date: "2026-10-10", value: 433, source_app: "apple_health" as const },
        { date: "2026-10-11", value: 442, source_app: "apple_health" as const },
      ],
      source_app: "apple_health" as const,
    };
    setFixtureRecoveryMetrics([...seededRecoveryMetrics().filter((metric) => metric.metric !== "sleep_min"), sleep]);
    renderScreen();
    const card = await screen.findByRole("region", { name: "Sleep time" });
    // week_mean 428 / 15 = 28.53 -> 29 x 15 = 435 (7 h 15 min); latest 442 -> 435 as well.
    expect(within(card).getByTestId("recovery-headline")).toHaveTextContent("7 h 15 min");
    expect(within(card).getByTestId("recovery-week")).toHaveTextContent("7-day average · from 5 nights");
    expect(within(card).getByTestId("recovery-latest")).toHaveTextContent("Latest: 7 h 15 min");
    expect(within(card).getByTestId("recovery-range")).toHaveTextContent("The range most of your last 28 days fell in: 6 h 45 min to 7 h 45 min");
    expect(within(card).getByTestId("recovery-days")).toHaveTextContent("From 9 nights");
    await user.click(within(card).getByText("Show the values"));
    const rows = within(within(card).getByRole("list")).getAllByRole("listitem");
    expect(rows.map((row) => row.lastChild?.textContent)).toEqual(["7 h 15 min", "7 h 15 min"]);
    // No minute count that is not a multiple of 15 anywhere on the card, apart from the engine's sentence.
    const text = (card.textContent ?? "").replace("Sleep sentence from the engine.", "");
    for (const [, minutes] of text.matchAll(/(\d+) min/g)) expect(Number(minutes) % 15).toBe(0);
  });

  it("labels a metric \"Less precise; trend only\" only when the API marks it precision: lower", async () => {
    // The API marks HRV recorded as SDNN `precision: "lower"` (impl spec E6, sent since 2026-12-04):
    // that card alone carries the label.
    setFixtureRecoveryMetrics([...seededRecoveryMetrics(), rmssdMetric()]);
    const first = renderScreen();
    const hrv = await screen.findByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(within(hrv).getByTestId("recovery-precision")).toHaveTextContent("Less precise; trend only");
    expect(screen.getAllByTestId("recovery-precision")).toHaveLength(1);
    expect(within(screen.getByRole("region", { name: "Heart rate variability (RMSSD)" })).queryByTestId("recovery-precision")).toBeNull();
    expect(first.container.textContent ?? "").not.toMatch(VERDICT_WORDS);
    expect(first.container.textContent).not.toMatch(BANNED_WORDING);
    first.unmount();

    // The label follows the API field, never the metric's name: marked standard, nothing shows.
    const seeded = seededRecoveryMetrics();
    setFixtureRecoveryMetrics(seeded.map((metric) => (metric.metric === "hrv_sdnn" ? { ...metric, summary: { ...metric.summary, precision: "standard" as const } } : metric)));
    renderScreen();
    await screen.findByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(screen.queryByTestId("recovery-precision")).toBeNull();
  });

  it("says \"Not enough nights this week\" in place of the average, and still shows the latest value and the range", async () => {
    const seeded = seededRecoveryMetrics();
    const sentence = "Not enough nights this week for a 7-day average of your resting heart rate: 2 of the 7 days to 11 Oct 2026 have a value; it needs at least 3.";
    setFixtureRecoveryMetrics(
      seeded.map((metric) =>
        metric.metric === "resting_hr"
          ? { ...metric, summary: { ...metric.summary, week_n: 2, week_mean: null, difference: null, difference_pct: null, descriptor: "not_enough_nights" as const, sentence } }
          : metric,
      ),
    );
    const { container } = renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    expect(within(resting).getByTestId("recovery-not-enough-nights")).toHaveTextContent("Not enough nights this week (2 of 3)");
    expect(within(resting).queryByTestId("recovery-headline")).toBeNull();
    expect(within(resting).queryByTestId("recovery-week")).toBeNull();
    expect(within(resting).getByTestId("recovery-latest")).toHaveTextContent("Latest: 52 bpm");
    expect(within(resting).getByTestId("recovery-sentence")).toHaveTextContent(sentence);
    // The range itself does not depend on this week, so it stays, with its count and its band.
    expect(within(resting).getByTestId("recovery-range")).toHaveTextContent("The range most of your last 28 days fell in: 50 to 53 bpm");
    expect(within(resting).getByTestId("recovery-days")).toHaveTextContent("From 14 nights");
    expect(within(resting).queryByTestId("recovery-not-enough")).toBeNull();
    expect(within(resting).getByTestId("sparkline-band")).toBeInTheDocument();
    expect(container.textContent ?? "").not.toMatch(VERDICT_WORDS);
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("counts SDNN in days when too few of them have a value this week", async () => {
    const seeded = seededRecoveryMetrics();
    setFixtureRecoveryMetrics(
      seeded.map((metric) =>
        metric.metric === "hrv_sdnn" ? { ...metric, summary: { ...metric.summary, week_n: 1, week_mean: null, descriptor: "not_enough_nights" as const } } : metric,
      ),
    );
    renderScreen();
    const hrv = await screen.findByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(within(hrv).getByTestId("recovery-not-enough-nights")).toHaveTextContent("Not enough days this week (1 of 3)");
    // Neither a range nor an average: only the one "not enough" line, never two.
    expect(within(hrv).queryByTestId("recovery-not-enough")).toBeNull();
  });

  it("draws the range band only over the days it was computed from, from the unrounded bounds", async () => {
    renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    const band = within(resting).getByTestId("sparkline-band");
    // 28 days ending 11 Oct start on 14 Sep; the range's last day, 4 Oct, is index 20 of 27:
    // x = 4 + 20 / 27 x 272 = 205.48, so the band is 201.48 wide and stops before the last 7 days.
    expect(Number(band.getAttribute("width"))).toBeCloseTo(201.48, 1);
    // Vertical scale 50 .. 53 (values and bounds): the band spans 50 to 52.6 = 2.6 / 3 of 48 px.
    expect(Number(band.getAttribute("height"))).toBeCloseTo(41.6, 1);
  });

  it("shows no comparison note with only one heart rate variability card", async () => {
    renderScreen();
    await screen.findByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(screen.queryByTestId("hrv-two-cards-note")).toBeNull();
  });

  it("shows an empty state with the way to import when nothing is imported", async () => {
    setFixtureRecoveryEmpty();
    const { container } = renderScreen();
    expect(await screen.findByText("Nothing imported yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Connect data" })).toHaveAttribute("href", "/you/connections");
    expect(screen.queryByRole("region", { name: "Resting heart rate" })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows an error with a retry", async () => {
    const user = userEvent.setup();
    vi.mocked(getRecovery).mockRejectedValueOnce(new ApiError({ status: 500, code: "http_error", message: "Couldn't fetch your recovery values. Please try again." }));
    renderScreen();
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch your recovery values");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Resting heart rate" })).toBeInTheDocument();
  });
});
