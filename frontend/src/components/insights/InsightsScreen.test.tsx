import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getAssociations } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { ASSOCIATION_CAVEAT, ASSOCIATIONS_FIXTURE } from "@/test/phase6Fixtures";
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

  it("renders the four analyses: shown with sentence, n, caveat and source, no confidence badge; the rest with n of min_n", async () => {
    const { container } = render(
      <main>
        <InsightsScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: "Patterns in your data" });
    const items = within(list).getAllByTestId("association");
    expect(items.map((item) => within(item).getByRole("heading").textContent)).toEqual([
      "Weekly load and next week's check-in soreness",
      "Daily load and the next night's sleep",
      "Daily load and next day's resting heart rate",
      "Weekly load and check-in fatigue in the same week",
    ]);
    const [shown, sleep, resting, fatigue] = items as [HTMLElement, HTMLElement, HTMLElement, HTMLElement];
    expect(within(shown).getByTestId("association-sentence")).toHaveTextContent(
      "Across 14 weeks in your log, heavier weeks tended to be followed by more soreness on your check-ins (the 1-7 soreness rating).",
    );
    // n is in the engine's sentence ("Across 14 weeks"), so it is not repeated on a line of its own.
    expect(within(shown).queryByTestId("association-n")).toBeNull();
    expect(within(shown).queryByText(/Based on \d+/)).toBeNull();
    expect(within(shown).getByTestId("association-caveat")).toHaveTextContent(ASSOCIATION_CAVEAT);
    expect(ASSOCIATION_CAVEAT).toBe("A pattern in your own log, not proof of cause; it may change.");
    // No strength adjective in the sentence (backend 2026-12-04).
    expect(within(shown).getByTestId("association-sentence")).not.toHaveTextContent(/weak|moderate|stronger|clear tendency/);
    expect(within(shown).getByText("Reported by you")).toBeInTheDocument();
    // The count of pairs replaces the confidence badge (review 2.5).
    expect(within(shown).queryByText(/Confidence/)).toBeNull();
    expect(container.textContent).not.toMatch(/Confidence \d+%/);
    expect(within(shown).getByText("Association")).toBeInTheDocument();

    expect(within(sleep).getByTestId("association-not-enough")).toHaveTextContent("Not enough to tell yet (3 of 30 days)");
    expect(within(resting).getByTestId("association-not-enough")).toHaveTextContent("Not enough to tell yet (0 of 30 days)");
    expect(within(sleep).queryByTestId("association-caveat")).toBeNull();
    // Each analysis names the measure it uses, in the API's words (review 4.7): the 1-7 check-in rating.
    expect(within(shown).getByTestId("association-measure")).toHaveTextContent(
      "Compares estimated weekly session-RPE load (AU) with mean overall soreness rating (1-7) of the following week.",
    );
    expect(within(sleep).getByTestId("association-measure")).toHaveTextContent(
      "Compares estimated daily session-RPE load (AU) with sleep duration (min) dated the next day (the night after).",
    );
    expect(within(fatigue).getByTestId("association-measure")).toHaveTextContent("mean fatigue rating (1-7) of the same week");
    expect(within(fatigue).getByTestId("association-sentence")).toHaveTextContent("Not shown: one of the two values was the same in all 13 weeks");

    expect(screen.getByText("Mon, 6 Oct 2025 to Sat, 10 Oct 2026")).toBeInTheDocument();
    expect(screen.queryByText(/Looks at your data from/)).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    const withoutCaveat = (container.textContent ?? "").split(ASSOCIATION_CAVEAT).join(" ");
    expect(withoutCaveat).not.toMatch(CAUSAL);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("takes the minimum from the API's min_n, never a number of its own", async () => {
    // Whatever minimums the engine sends (here 40 days, 16 weeks), the screen follows without a change.
    vi.mocked(getAssociations).mockResolvedValueOnce({
      ...ASSOCIATIONS_FIXTURE,
      items: ASSOCIATIONS_FIXTURE.items.map((item) =>
        item.status === "not_enough_data" ? { ...item, min_n: 40 } : item.status === "shown" ? { ...item, n: 17, min_n: 16 } : item,
      ),
    });
    render(
      <main>
        <InsightsScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: "Patterns in your data" });
    const [shown, sleep, resting] = within(list).getAllByTestId("association") as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(sleep).getByTestId("association-not-enough")).toHaveTextContent("Not enough to tell yet (3 of 40 days)");
    expect(within(resting).getByTestId("association-not-enough")).toHaveTextContent("Not enough to tell yet (0 of 40 days)");
    expect(within(shown).queryByTestId("association-n")).toBeNull();
    expect(list.textContent).not.toMatch(/\b(20|30) days\b|\b(8|12) weeks\b/);
    expect(within(shown).queryByText(/Confidence/)).toBeNull();
  });

  it("describes a pattern only when the API's sentence does: below the chance threshold it renders the API's 'no clear pattern' sentence, with no strength word", async () => {
    // Engine 2026-12-04: `shown` with `strength: no_clear_pattern` when rho does not clear the threshold for n.
    const noPattern = "In your data, there was no clear pattern between weekly estimated load and the following week's soreness check-ins (14 weeks).";
    vi.mocked(getAssociations).mockResolvedValueOnce({
      ...ASSOCIATIONS_FIXTURE,
      items: ASSOCIATIONS_FIXTURE.items.map((item) =>
        item.analysis_id === "weekly_load_vs_next_week_soreness" ? { ...item, rho: 0.31, strength: "no_clear_pattern" as const, direction: null, sentence: noPattern } : item,
      ),
    });
    const { container } = render(
      <main>
        <InsightsScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: "Patterns in your data" });
    const [first] = within(list).getAllByTestId("association") as [HTMLElement];
    expect(within(first).getByTestId("association-sentence").textContent).toBe(noPattern);
    expect(within(first).getByTestId("association-caveat")).toHaveTextContent(ASSOCIATION_CAVEAT);
    // No strength words, no rho, no percentage anywhere on the screen.
    expect(container.textContent).not.toMatch(/stronger tendency|\b(?:weak|moderate|strong)\b|tended to|0\.31|\d%/);
    expect(container.textContent).not.toMatch(/Confidence/);
  });

  it("whatever strength band the API sends with a shown pattern, the screen prints only the API's sentence", async () => {
    for (const strength of ["weak", "moderate", "clear"] as const) {
      vi.mocked(getAssociations).mockResolvedValueOnce({
        ...ASSOCIATIONS_FIXTURE,
        items: ASSOCIATIONS_FIXTURE.items.map((item) => (item.status === "shown" ? { ...item, strength } : item)),
      });
      const { container, unmount } = render(
        <main>
          <InsightsScreen />
        </main>,
      );
      const list = await screen.findByRole("list", { name: "Patterns in your data" });
      const [first] = within(list).getAllByTestId("association") as [HTMLElement];
      expect(within(first).getByTestId("association-sentence").textContent).toBe(
        "Across 14 weeks in your log, heavier weeks tended to be followed by more soreness on your check-ins (the 1-7 soreness rating).",
      );
      expect(container.textContent).not.toMatch(/stronger tendency|\b(?:weak|moderate|strong|clear tendency)\b/);
      unmount();
    }
  });
});
