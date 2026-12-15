/**
 * The AI load estimator's states on the load components (ADR 0003): the explanation panel,
 * the weekly unmatched list, a region's contributors and the note after Recompute.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { explainRegion, explainSession, explainWeekStat } from "@/lib/load/explain";
import { AI_ESTIMATED_NOTE, AI_PENDING_TEXT, describeRecomputeNote, describeUnmappedState } from "@/lib/load/format";
import { rankRegions } from "@/lib/load/regionValues";
import { SOURCE_LABELS } from "@/lib/labels";
import {
  AI_CONTRIBUTOR_NAME,
  AI_ESTIMATED_SESSION_FIXTURE,
  AI_HIDDEN_VALUES,
  AI_PENDING_SESSION_FIXTURE,
  AI_REASON_CODES,
  AI_REGION_FIXTURE,
  AI_WEEKLY_LOAD_FIXTURE,
  aiNotEstimatedSession,
  aiUnmappedItems,
} from "@/test/aiLoadFixtures";
import { runAxe } from "@/test/axe";
import { FIXTURE_SESSION_IDS, RECOMPUTE_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { AI_REGIONS_HEADING, EXPLAIN_TITLE, ExplainPanel } from "./ExplainPanel";
import { RegionDetail, WHAT_BUILT_IT_HEADING, sessionsForContributor } from "./RegionDetail";
import { RECOMPUTE_LABEL, RecomputeNote } from "./StaleNotice";
import { UnmappedList } from "./UnmappedList";
import { CarryingMost, matchedNote } from "@/components/today/CarryingMost";

function activityRow(dialog: HTMLElement, name: string): HTMLElement {
  // The first match is the activity's own row; the name is repeated under "Not included".
  const row = within(dialog).getAllByText(name)[0]?.closest("li");
  if (!row) throw new Error(`no row for ${name}`);
  return row;
}

describe("ExplainPanel: AI estimates", () => {
  beforeEach(() => resetNavigation());

  it("shows an AI-estimated activity with the source badge, the plain label, factors, levels and sample count", async () => {
    const { container } = render(<ExplainPanel open content={explainSession(AI_ESTIMATED_SESSION_FIXTURE)} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    const row = activityRow(dialog, "red-ball footwork");

    const block = within(row).getByTestId("explain-ai-estimate");
    // The same source label as every other badge: "Filled in by AI".
    expect(within(block).getByText(SOURCE_LABELS.ai_estimated)).toBeInTheDocument();
    expect(SOURCE_LABELS.ai_estimated).toBe("Filled in by AI");
    expect(block).toHaveTextContent(AI_ESTIMATED_NOTE);
    expect(block).toHaveTextContent("3 AI answers were compared.");

    for (const line of ["Amount: 15 minutes", "Intensity: Moderate (assumed), x1", "Unit scale for this activity: x1", "Scaled units: 15", "Confidence: 43% (low confidence)"]) {
      expect(within(row).getByText(line)).toBeInTheDocument();
    }
    const levels = within(row).getByRole("list", { name: AI_REGIONS_HEADING });
    expect(within(levels).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Calves, muscular: level 4 of 5, 12 region units, low confidence (45%)",
      "Ankle, impact: level 3 of 5, 9 region units, low confidence (40%)",
    ]);

    // It is not "not matched", and it is not in the "Not included" list.
    expect(row).not.toHaveTextContent(/Not matched/);
    expect(within(dialog).queryByText("Not included")).not.toBeInTheDocument();
    // The engine's formula, with the backend's sentence about AI-estimated activities.
    expect(within(dialog).getByTestId("explain-formula")).toHaveTextContent("AI-estimated activities");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("never shows the model id, the estimator versions or the profile reference", () => {
    render(<ExplainPanel open content={explainSession(AI_ESTIMATED_SESSION_FIXTURE)} onClose={vi.fn()} />);
    const text = document.body.textContent ?? "";
    for (const hidden of AI_HIDDEN_VALUES) expect(text).not.toContain(hidden);
    expect(document.body.innerHTML).not.toContain("ai:");
    expect(text).not.toMatch(BANNED_WORDING);
  });

  it("says a pending estimate is on its way, as text and without a spinner", () => {
    render(<ExplainPanel open content={explainSession(AI_PENDING_SESSION_FIXTURE)} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    const row = activityRow(dialog, "red-ball footwork");
    expect(within(row).getByTestId("explain-ai-state")).toHaveTextContent(AI_PENDING_TEXT);
    expect(row).not.toHaveTextContent(/Not matched/);
    expect(dialog.querySelector("[aria-busy='true'], [role='progressbar'], .animate-spin")).toBeNull();
    // The "Not included" list says the same.
    const notIncluded = within(dialog).getByText("Not included").closest("section")!;
    expect(notIncluded).toHaveTextContent(`red-ball footwork: ${AI_PENDING_TEXT}`);
  });

  it.each(AI_REASON_CODES)("gives one plain sentence for not_estimated / %s", (code) => {
    render(<ExplainPanel open content={explainSession(aiNotEstimatedSession(code))} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    const sentence = describeUnmappedState({ reason_code: "no_match", ai_state: "not_estimated", ai_reason_code: code });
    expect(within(activityRow(dialog, "red-ball footwork")).getByTestId("explain-ai-state")).toHaveTextContent(sentence);
    expect(dialog.textContent).not.toMatch(BANNED_WORDING);
    expect(dialog.textContent).not.toContain("We couldn't match this to an activity we know.");
  });

  it("policy off: the unmatched activity reads exactly as before", () => {
    render(<ExplainPanel open content={explainSession(SESSION_LOAD_EXPLANATION_FIXTURE)} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    const row = activityRow(dialog, "red-ball footwork");
    expect(within(row).getByText("Not matched: We couldn't match this to an activity we know.")).toBeInTheDocument();
    expect(within(dialog).queryByTestId("explain-ai-state")).not.toBeInTheDocument();
    expect(within(dialog).queryByTestId("explain-ai-estimate")).not.toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/AI/);
  });

  it("counts AI-estimated activities per session in the weekly sheet", () => {
    render(<ExplainPanel open content={explainWeekStat(AI_WEEKLY_LOAD_FIXTURE, "total")} onClose={vi.fn()} />);
    const sessions = screen.getByRole("list", { name: "Sessions this week" });
    const rows = within(sessions).getAllByRole("listitem");
    expect(rows[1]).toHaveTextContent("1 estimated by AI");
    expect(rows[0]).not.toHaveTextContent(/AI/);
    expect(screen.getByTestId("explain-facts")).toHaveTextContent("1 activity estimated by AI");
  });

  it("shows an AI contributor of a region under the backend's name with the plain label", () => {
    render(<ExplainPanel open content={explainRegion(AI_WEEKLY_LOAD_FIXTURE, AI_REGION_FIXTURE)} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    const row = activityRow(dialog, AI_CONTRIBUTOR_NAME);
    expect(row).toHaveTextContent(AI_ESTIMATED_NOTE);
    expect(row).not.toHaveTextContent(/Matched to/);
    expect(document.body.innerHTML).not.toContain("ai:");
  });
});

describe("UnmappedList: AI states", () => {
  beforeEach(() => resetNavigation());

  it("says a pending estimate is on its way and offers no Recompute", () => {
    render(<UnmappedList items={aiUnmappedItems("pending")} onPick={vi.fn()} onRecompute={vi.fn()} />);
    expect(screen.getByText(AI_PENDING_TEXT)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: RECOMPUTE_LABEL })).not.toBeInTheDocument();
    expect(document.querySelector("[aria-busy='true'], .animate-spin")).toBeNull();
  });

  it.each(AI_REASON_CODES)("uses the reason's sentence for not_estimated / %s", (code) => {
    render(<UnmappedList items={aiUnmappedItems("not_estimated", code)} onPick={vi.fn()} onRecompute={vi.fn()} />);
    const sentence = describeUnmappedState({ reason_code: "no_match", ai_state: "not_estimated", ai_reason_code: code });
    expect(screen.getByText(sentence)).toBeInTheDocument();
    expect(screen.queryByText("We couldn't match this to an activity we know.")).not.toBeInTheDocument();
    // Recompute sits beside the sentences that name it, and only those.
    const offered = /Recompute/.test(sentence);
    expect(screen.queryAllByRole("button", { name: RECOMPUTE_LABEL })).toHaveLength(offered ? 1 : 0);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("calls onRecompute, and shows its error", async () => {
    const user = userEvent.setup();
    const onRecompute = vi.fn();
    render(<UnmappedList items={aiUnmappedItems("not_estimated", "not_requested")} onPick={vi.fn()} onRecompute={onRecompute} recomputeError="Couldn't refresh the estimates. Please try again." />);
    await user.click(screen.getByRole("button", { name: RECOMPUTE_LABEL }));
    expect(onRecompute).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Couldn't refresh the estimates. Please try again.")).toBeInTheDocument();
  });

  it("policy off: today's wording and no Recompute, even when a handler is passed", () => {
    render(<UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={vi.fn()} onRecompute={vi.fn()} />);
    expect(screen.getByText("We couldn't match this to an activity we know.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: RECOMPUTE_LABEL })).not.toBeInTheDocument();
  });
});

describe("RegionDetail: AI contributor", () => {
  beforeEach(() => resetNavigation());

  it("shows the backend's name with the source badge, links only to sessions and never shows the id", async () => {
    const row = rankRegions(AI_WEEKLY_LOAD_FIXTURE.regions).find((item) => item.id === "calves")!;
    const { container } = render(
      <RegionDetail region={AI_REGION_FIXTURE} row={row} source="ai_estimated" weekStart="2026-10-05" sessions={AI_WEEKLY_LOAD_FIXTURE.sessions} onBack={vi.fn()} onExplain={vi.fn()} />,
    );
    const built = screen.getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    const items = within(within(built).getByRole("list", { name: "Contributing activities" })).getAllByRole("listitem");
    const ai = items.find((item) => item.textContent?.includes(AI_CONTRIBUTOR_NAME))!;
    expect(within(ai).getByText(SOURCE_LABELS.ai_estimated)).toBeInTheDocument();
    // Table contributors carry no AI badge.
    expect(within(built).getAllByText(SOURCE_LABELS.ai_estimated)).toHaveLength(1);
    // The session behind it is linked (by the opaque reference in `canonical_ids`); no knowledge-base link.
    const links = within(within(built).getByRole("list", { name: `Sessions with ${AI_CONTRIBUTOR_NAME}` })).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([`/sessions/${FIXTURE_SESSION_IDS.wednesday}`]);
    for (const link of within(built).queryAllByRole("link")) expect(link.getAttribute("href")).toMatch(/^\/sessions\//);
    expect(container.innerHTML).not.toContain("ai:");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("an ai: reference matches sessions only by exact id", () => {
    expect(sessionsForContributor(AI_WEEKLY_LOAD_FIXTURE.sessions, "ai:other")).toEqual([]);
    expect(sessionsForContributor(WEEKLY_LOAD_FIXTURE.sessions, "ai:0123456789abcdef")).toEqual([]);
  });
});

describe("RecomputeNote", () => {
  it("shows the note as a status line, and nothing without one", () => {
    const { rerender } = render(<RecomputeNote note={describeRecomputeNote({ ai_estimates_scheduled: 2, ai_estimates_deferred: 1 })} />);
    expect(screen.getByRole("status")).toHaveTextContent("2 AI estimates were requested. They will appear after you refresh this page. 1 more waits for tomorrow's limit.");
    rerender(<RecomputeNote note={describeRecomputeNote(RECOMPUTE_FIXTURE)} />);
    expect(screen.queryByTestId("recompute-note")).not.toBeInTheDocument();
  });
});

describe("matchedNote: the week's picture with AI-estimated activities", () => {
  it("names the AI-estimated activities beside the matched count", () => {
    expect(matchedNote(2, 4, 1)).toBe("2 of 4 activities matched, 1 estimated by AI");
    expect(matchedNote(2, 3, 1)).toBe("2 of 3 activities matched, 1 estimated by AI");
    // None estimated by AI: as before.
    expect(matchedNote(1, 6, 0)).toBe("1 of 6 activities matched");
    expect(matchedNote(4, 4, 0)).toBeNull();
    const ranked = rankRegions(AI_WEEKLY_LOAD_FIXTURE.regions);
    render(<CarryingMost ranked={ranked} bodyHref="/body" matched={9} activities={10} aiEstimated={1} />);
    expect(screen.getByTestId("carrying-matched-note")).toHaveTextContent("9 of 10 activities matched, 1 estimated by AI");
  });
});
