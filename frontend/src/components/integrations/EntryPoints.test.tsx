import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { ignoreWorkout, listWorkouts } from "@/lib/api/endpoints";
import { AskZamorLink } from "@/components/ask/AskZamorLink";
import { MoreFromYourData } from "@/components/insights/MoreFromYourData";
import { YouScreen } from "@/components/you/YouScreen";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { PHASE6_IDS } from "@/test/phase6Fixtures";
import { WorkoutsToReviewLink } from "./WorkoutsToReviewLink";

/** Phase 6 entry points (docs/DESIGN.md: neutral 44px rows, no badge colour, no new nav tab). */
describe("Phase 6 entry points", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
  });

  it("Today: 'N workouts to review' only while imported workouts wait", async () => {
    const { container } = render(
      <main>
        <WorkoutsToReviewLink />
      </main>,
    );
    const row = await screen.findByTestId("workouts-to-review");
    expect(row).toHaveAttribute("href", "/you/connections/workouts");
    expect(row).toHaveTextContent("2 workouts to review");
    // The row is its label only (trim of 2026-12-03); the rule is said once on the review screen.
    expect(row).not.toHaveTextContent("They don't count until you confirm them.");
    expect(vi.mocked(listWorkouts)).toHaveBeenCalledWith("unreviewed", 1, 0);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("Today: no row when nothing waits", async () => {
    await ignoreWorkout(PHASE6_IDS.tennisWorkout);
    await ignoreWorkout(PHASE6_IDS.strengthWorkout);
    render(<WorkoutsToReviewLink />);
    await waitFor(() => expect(listWorkouts).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 5));
    expect(screen.queryByTestId("workouts-to-review")).toBeNull();
  });

  it("Today and You: the Ask Zamor row; Trends: Recovery and Patterns", async () => {
    const { container } = render(
      <main>
        <AskZamorLink />
        <MoreFromYourData />
      </main>,
    );
    expect(screen.getByRole("link", { name: /Ask Zamor about your training/ })).toHaveAttribute("href", "/ask");
    const more = screen.getByRole("region", { name: "More from your data" });
    expect(within(more).getByRole("link", { name: /^Recovery/ })).toHaveAttribute("href", "/recovery");
    expect(within(more).getByRole("link", { name: /^Patterns in your data/ })).toHaveAttribute("href", "/insights");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("You: Connected data links to the import and Ask Zamor", async () => {
    setPathname("/you");
    render(
      <main>
        <YouScreen />
      </main>,
    );
    const section = await screen.findByRole("region", { name: "Connected data" });
    expect(within(section).getByRole("link", { name: /Connect WHOOP or Garmin, or import from Apple Health/ })).toHaveAttribute("href", "/you/connections");
    expect(within(section).getByRole("link", { name: /Ask Zamor about your training/ })).toHaveAttribute("href", "/ask");
  });
});
