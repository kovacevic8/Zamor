import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { RecoveryScreen } from "@/components/recovery/RecoveryScreen";
import { addFixtureWorkouts, resetFixtureState, setFixtureRecoveryMetrics } from "@/test/fixtureEndpoints";
import { rmssdMetric, seededRecoveryMetrics, whoopWorkouts } from "@/test/phase6Fixtures";
import { WorkoutsReviewScreen } from "./WorkoutsReviewScreen";

function cardTitled(title: RegExp): HTMLElement {
  return screen.getAllByTestId("workout-card").find((card) => title.test(within(card).getByRole("heading").textContent ?? ""))!;
}

/** Integrations AC I-5: sources on workouts and recovery values. */
describe("provider sources", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/connections/workouts");
    resetFixtureState();
  });

  it("names the source of every workout: From WHOOP next to From Apple Health", async () => {
    addFixtureWorkouts(whoopWorkouts());
    const { container } = render(
      <main>
        <WorkoutsReviewScreen />
      </main>,
    );
    await screen.findAllByTestId("workout-card");
    expect(within(cardTitled(/^Running · 40 min/)).getByTestId("workout-source")).toHaveTextContent("From WHOOP");
    expect(within(cardTitled(/^Tennis · 90 min/)).getByTestId("workout-source")).toHaveTextContent("From Apple Health");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says when WHOOP no longer has a linked workout, and that the session is unchanged", async () => {
    const user = userEvent.setup();
    addFixtureWorkouts(whoopWorkouts());
    const { container } = render(
      <main>
        <WorkoutsReviewScreen />
      </main>,
    );
    await screen.findAllByTestId("workout-card");
    await user.click(screen.getByRole("tab", { name: "Linked" }));
    const linked = await screen.findAllByTestId("workout-card");
    const deleted = linked.find((card) => within(card).queryByTestId("source-deleted-note"));
    expect(deleted).toBeDefined();
    expect(within(deleted!).getByTestId("source-deleted-note")).toHaveTextContent("WHOOP no longer has this workout. Your session is unchanged.");
    expect(within(deleted!).getByTestId("workout-source")).toHaveTextContent("From WHOOP");
    expect(within(deleted!).getByRole("link", { name: "Open the session" })).toBeInTheDocument();
    // Apple Health workouts that are still there carry no such note.
    expect(linked.filter((card) => within(card).queryByTestId("source-deleted-note"))).toHaveLength(1);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("labels RMSSD and SDNN apart on recovery, each with its source", async () => {
    setPathname("/recovery");
    setFixtureRecoveryMetrics([...seededRecoveryMetrics(), rmssdMetric()]);
    const { container } = render(
      <main>
        <RecoveryScreen />
      </main>,
    );
    const rmssd = await screen.findByRole("region", { name: "Heart rate variability (RMSSD)" });
    expect(within(rmssd).getByText("From WHOOP · also from Garmin")).toBeInTheDocument();
    expect(within(rmssd).getByTestId("recovery-latest")).toHaveTextContent("62 ms");
    expect(within(rmssd).getByTestId("measured-label")).toHaveTextContent("Measured");
    const sdnn = screen.getByRole("region", { name: "Heart rate variability (SDNN)" });
    expect(within(sdnn).getByText("From Apple Health")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
