/**
 * Policy `always` (ADR 0003): the AI answers are also compared with an activity the table
 * knows. "How was this calculated?" says whether they agreed or which levels moved by one;
 * the activity stays matched from the table.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { SessionLoadCard } from "@/components/session/SessionLoadCard";
import { SOURCE_LABELS } from "@/lib/labels";
import { describeRegionBasis } from "@/lib/load/basis";
import { countAiAdjusted, explainAiAdjustment, explainSession } from "@/lib/load/explain";
import { AI_ADJUSTED_NOTE, describeAiAdjustedCell, describeAiConfirmed, formatAiAdjustedCount } from "@/lib/load/format";
import { EXPOSURE_HEADING, loadInfoLabel } from "@/lib/load/method";
import { AI_ADJUSTMENT_CHANGED, AI_ADJUSTMENT_CONFIRMED, AI_ESTIMATED_SESSION_FIXTURE, AI_HIDDEN_VALUES, aiAdjustedSession } from "@/test/aiLoadFixtures";
import { runAxe } from "@/test/axe";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { AI_CHANGED_LEVELS_LABEL, EXPLAIN_TITLE, ExplainPanel } from "./ExplainPanel";

const CHANGED_LINES = [
  "Quadriceps, muscular: level 4 in the table, level 5 used",
  "Calves, tendon: level 1 in the table, left out of this estimate",
  "Ankle, impact: not in the table, level 1 used",
];
const CONFIRMED = "3 AI answers were compared with the table and agreed with it. No number changed.";

function firstRow(): HTMLElement {
  const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
  const row = within(dialog).getByText("side to side 20 min hard").closest("li");
  if (!row) throw new Error("no row");
  return row;
}

describe("copy and builders", () => {
  it("words a confirmed table activity in one line", () => {
    expect(describeAiConfirmed(3)).toBe(CONFIRMED);
    expect(describeAiConfirmed(1)).toBe("1 AI answer was compared with the table and agreed with it. No number changed.");
    expect(explainAiAdjustment(AI_ADJUSTMENT_CONFIRMED)).toEqual({ note: CONFIRMED, changedLines: [], source: null, samples: null });
  });

  it("lists each changed level with region, load type, table level and used level; 0 used is 'left out'", () => {
    expect(AI_ADJUSTED_NOTE).toBe("The description gave a reason to move some levels by one.");
    expect(describeAiAdjustedCell("Quadriceps", "Muscular", 4, 5)).toBe("Quadriceps, muscular: level 4 in the table, level 5 used");
    expect(describeAiAdjustedCell("Calves", "Tendon", 1, 0)).toBe("Calves, tendon: level 1 in the table, left out of this estimate");
    expect(explainAiAdjustment(AI_ADJUSTMENT_CHANGED)).toEqual({
      note: AI_ADJUSTED_NOTE,
      changedLines: CHANGED_LINES,
      source: "ai_estimated",
      samples: "3 AI answers were compared.",
    });
  });

  it("keeps the activity matched from the table and out of the 'estimated by AI' count", () => {
    const changed = aiAdjustedSession(AI_ADJUSTMENT_CHANGED);
    expect(changed.activities[0]?.estimate_state).toBe("table");
    const content = explainSession(changed);
    expect(content.activities[0]?.ai ?? null).toBeNull();
    expect(content.activities[0]?.mappedName).toBe("Side-to-side groundstroke drill");
    // The table's factor lines are untouched.
    expect(content.activities[0]?.factorLines).toEqual(explainSession(SESSION_LOAD_EXPLANATION_FIXTURE).activities[0]?.factorLines);
    expect(content.facts).toContain("1 of 3 activities adjusted by AI");
    expect(content.facts.join(" ")).not.toMatch(/estimated by AI/);
    expect(countAiAdjusted(changed.activities)).toBe(1);

    // Confirmed: nothing is counted, no fact is added.
    const confirmed = aiAdjustedSession(AI_ADJUSTMENT_CONFIRMED);
    expect(countAiAdjusted(confirmed.activities)).toBe(0);
    expect(explainSession(confirmed).facts).toEqual([]);
    // An activity estimated by AI (not in the table) is never "adjusted".
    expect(countAiAdjusted(AI_ESTIMATED_SESSION_FIXTURE.activities)).toBe(0);
  });

  it("adds 'N adjusted by AI' to the regions' basis only when there are any", () => {
    expect(formatAiAdjustedCount(2)).toBe("2 adjusted by AI");
    expect(describeRegionBasis(2, 3, 0, 1)).toBe("From expert-set weights · 2 of 3 activities matched · 1 adjusted by AI");
    expect(describeRegionBasis(2, 4, 1, 1)).toBe(
      "From expert-set weights and AI estimates · 2 of 4 activities matched from the table, 1 estimated by AI, 1 not estimated · 1 adjusted by AI",
    );
    expect(describeRegionBasis(2, 3, 0, 0)).toBe("From expert-set weights · 2 of 3 activities matched");
    expect(describeRegionBasis(2, 3, 0, null)).toBe(describeRegionBasis(2, 3));
  });

  it("null: the content is exactly what it was", () => {
    const base = explainSession(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(base.activities.every((activity) => !("aiAdjustment" in activity))).toBe(true);
    const first = SESSION_LOAD_EXPLANATION_FIXTURE.activities[0]!;
    const withNull = { ...SESSION_LOAD_EXPLANATION_FIXTURE, activities: [{ ...first, factors: { ...first.factors!, ai_adjustment: null } }, ...SESSION_LOAD_EXPLANATION_FIXTURE.activities.slice(1)] };
    expect(explainSession(withNull)).toEqual(base);
  });

  it("uses plain words: no banned wording, no forecast, no dashes", () => {
    for (const text of [AI_ADJUSTED_NOTE, CONFIRMED, describeAiConfirmed(1), formatAiAdjustedCount(1), ...CHANGED_LINES, describeRegionBasis(2, 3, 0, 1)]) {
      expect(text, text).not.toMatch(BANNED_WORDING);
      expect(text, text).not.toMatch(/predict|forecast|accurate|precise/i);
      expect(text, text).not.toMatch(/[–—]/);
    }
  });
});

describe("ExplainPanel: a table activity compared with AI answers", () => {
  beforeEach(() => resetNavigation());

  it("confirmed: one plain line, no badge, no list", async () => {
    const { container } = render(<ExplainPanel open content={explainSession(aiAdjustedSession(AI_ADJUSTMENT_CONFIRMED))} onClose={vi.fn()} />);
    const row = firstRow();
    const block = within(row).getByTestId("explain-ai-adjustment");
    expect(block).toHaveTextContent(CONFIRMED);
    expect(within(block).queryByText(SOURCE_LABELS.ai_estimated)).not.toBeInTheDocument();
    expect(within(block).queryByRole("list")).not.toBeInTheDocument();
    expect(within(row).getByText("Matched to Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(screen.getAllByTestId("explain-ai-adjustment")).toHaveLength(1);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("changed: the reason, the changed levels, the source badge and the sample count", async () => {
    const { container } = render(<ExplainPanel open content={explainSession(aiAdjustedSession(AI_ADJUSTMENT_CHANGED))} onClose={vi.fn()} />);
    const row = firstRow();
    const block = within(row).getByTestId("explain-ai-adjustment");
    expect(within(block).getByText(SOURCE_LABELS.ai_estimated)).toBeInTheDocument();
    expect(block).toHaveTextContent(`${AI_ADJUSTED_NOTE} 3 AI answers were compared.`);
    const list = within(block).getByRole("list", { name: AI_CHANGED_LEVELS_LABEL });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual(CHANGED_LINES);
    // Still a table activity: matched name and the table's factors, no "estimated by AI" block.
    expect(within(row).getByText("Matched to Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(within(row).getByText("Amount: 20 minutes")).toBeInTheDocument();
    expect(screen.queryByTestId("explain-ai-estimate")).not.toBeInTheDocument();
    expect(screen.getByTestId("explain-facts")).toHaveTextContent("1 of 3 activities adjusted by AI");
    expect(screen.getByTestId("explain-formula")).toHaveTextContent("a table activity checked by AI");

    const text = document.body.textContent ?? "";
    for (const hidden of AI_HIDDEN_VALUES) expect(text).not.toContain(hidden);
    expect(document.body.innerHTML).not.toContain("ai:");
    expect(text).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("null: nothing is added to the row", () => {
    render(<ExplainPanel open content={explainSession(SESSION_LOAD_EXPLANATION_FIXTURE)} onClose={vi.fn()} />);
    expect(screen.queryByTestId("explain-ai-adjustment")).not.toBeInTheDocument();
    expect(firstRow().textContent).not.toMatch(/AI/);
  });
});

describe("SessionLoadCard: adjusted table activities in the regions' basis", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  async function basisOf(data: Parameters<typeof aiAdjustedSession>[0] | null): Promise<HTMLElement> {
    const user = userEvent.setup();
    render(
      <AthleteProvider>
        <SessionLoadCard state={{ data: data ? aiAdjustedSession(data) : SESSION_LOAD_EXPLANATION_FIXTURE, loading: false, error: null, reload: () => undefined }} />
      </AthleteProvider>,
    );
    await user.click(screen.getByRole("button", { name: loadInfoLabel(EXPOSURE_HEADING) }));
    return screen.getByTestId("load-info-basis");
  }

  it("changed: still 2 of 3 matched, plus '1 adjusted by AI'", async () => {
    expect(await basisOf(AI_ADJUSTMENT_CHANGED)).toHaveTextContent("From expert-set weights · 2 of 3 activities matched · 1 adjusted by AI");
    expect(screen.getAllByText(SOURCE_LABELS.ai_estimated).length).toBeGreaterThan(0);
  });

  it("confirmed: the basis as before", async () => {
    expect((await basisOf(AI_ADJUSTMENT_CONFIRMED)).textContent).toBe("From expert-set weights · 2 of 3 activities matched");
  });

  it("null: the basis as before", async () => {
    expect((await basisOf(null)).textContent).toBe("From expert-set weights · 2 of 3 activities matched");
  });
});
