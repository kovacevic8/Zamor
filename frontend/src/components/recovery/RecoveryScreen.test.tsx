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
import { rmssdMetric, seededRecoveryMetrics } from "@/test/phase6Fixtures";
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

  it("shows the three metrics with the engine's sentence, the usual range, Measured, source and confidence", async () => {
    const { container } = renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    expect(within(resting).getByTestId("measured-label")).toHaveTextContent("Measured");
    expect(within(resting).getByText("From Apple Health")).toBeInTheDocument();
    expect(within(resting).getByText("Confidence 90% (High)")).toBeInTheDocument();
    expect(within(resting).getByTestId("recovery-latest")).toHaveTextContent("52 bpm");
    expect(within(resting).getByTestId("recovery-sentence")).toHaveTextContent(
      "Your resting heart rate on 11 Oct 2026 was 52 bpm, within your usual range of 50 to 53 over the last 28 days.",
    );
    expect(within(resting).getByTestId("recovery-range")).toHaveTextContent("Your usual range: 50 to 53 bpm");
    expect(within(resting).getByTestId("sparkline")).toHaveAttribute("aria-hidden", "true");
    expect(within(resting).getByTestId("sparkline-band")).toBeInTheDocument();

    const hrv = screen.getByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(within(hrv).getByTestId("recovery-not-enough")).toHaveTextContent("Not enough data yet (3 of 7 values)");
    expect(within(hrv).getByText("Confidence 39% (Low)")).toBeInTheDocument();
    expect(within(hrv).queryByTestId("sparkline-band")).toBeNull();

    const sleep = screen.getByRole("region", { name: "Sleep time" });
    expect(within(sleep).getByTestId("recovery-sentence")).toHaveTextContent("No sleep duration values have been imported yet.");
    expect(within(sleep).queryByTestId("sparkline")).toBeNull();
    expect(within(sleep).queryByTestId("measured-label")).toBeNull();

    expect(screen.getByText("Engine version 0.4.0")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    // The intro denies a score ("They aren't a score or a judgement."); nothing else may use the words.
    expect((container.textContent ?? "").replace("They aren't a score or a judgement.", "")).not.toMatch(VERDICT_WORDS);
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
      "Apple Health and your connected apps measure heart rate variability in different ways, so each has its own card. Don't compare the numbers.",
    );
    // RMSSD from WHOOP, also stored from Garmin.
    expect(screen.getByRole("region", { name: "Heart rate variability (RMSSD)" })).toHaveTextContent("From WHOOP · also from Garmin");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(screen.getByTestId("hrv-two-cards-note").textContent).not.toMatch(VERDICT_WORDS);
    expect(await runAxe(container)).toHaveNoViolations();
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
