import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { resetFixtureState } from "@/test/fixtureEndpoints";
import { InsightsScreen } from "./InsightsScreen";

const VERDICT_COLOURS = /\b(?:text|bg|border)-(?:red|green|emerald|rose|error|amber|orange)\b/;
/** No causal or predictive wording outside the caveat that denies it (docs/LOAD_MODEL.md 11.3). */
const CAUSAL = /\b(?:leads? to|results? in|because|drives|due to|will)\b/i;

describe("InsightsScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/insights");
    resetFixtureState();
  });

  it("renders the four analyses: shown with sentence, n, caveat, source and confidence; the rest with n of min_n", async () => {
    const { container } = render(
      <main>
        <InsightsScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: "Patterns in your data" });
    const items = within(list).getAllByTestId("association");
    expect(items.map((item) => within(item).getByRole("heading").textContent)).toEqual([
      "Weekly load and next week's soreness",
      "Daily load and the next night's sleep",
      "Daily load and next day's resting heart rate",
      "Weekly load and fatigue in the same week",
    ]);
    const [shown, sleep, resting, fatigue] = items as [HTMLElement, HTMLElement, HTMLElement, HTMLElement];
    expect(within(shown).getByTestId("association-sentence")).toHaveTextContent(
      "In your data, weeks with higher estimated load tended to be followed by weeks with higher soreness ratings (a moderate tendency, 12 weeks).",
    );
    expect(within(shown).getByTestId("association-n")).toHaveTextContent("Based on 12 weeks with both values.");
    expect(within(shown).getByTestId("association-caveat")).toHaveTextContent(
      "This describes your past data only. It does not show that one causes the other.",
    );
    expect(within(shown).getByText("Reported by you")).toBeInTheDocument();
    expect(within(shown).getByText("Confidence 60% (Medium)")).toBeInTheDocument();
    expect(within(shown).getByText("Association")).toBeInTheDocument();

    expect(within(sleep).getByTestId("association-not-enough")).toHaveTextContent("Not enough data yet (3 of 20 days)");
    expect(within(resting).getByTestId("association-not-enough")).toHaveTextContent("Not enough data yet (0 of 20 days)");
    expect(within(sleep).queryByTestId("association-caveat")).toBeNull();
    expect(within(fatigue).getByTestId("association-sentence")).toHaveTextContent("Not shown: one of the two values was the same in all 9 weeks");

    expect(screen.getByText(/Looks at your data from Mon, 6 Oct 2025 to Sat, 10 Oct 2026\./)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    const withoutCaveat = (container.textContent ?? "").split("It does not show that one causes the other.").join(" ");
    expect(withoutCaveat).not.toMatch(CAUSAL);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
