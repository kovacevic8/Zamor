/**
 * The AI load estimator's states on the session components (ADR 0003): the activity chips and
 * the session load card with its Recompute note.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { KBActivitiesResponse, SessionLoadExplanation } from "@/lib/api/types";
import type { AsyncState } from "@/lib/load/hooks";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }));
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
}));

import { getSessionLoad, recomputeLoad } from "@/lib/api/endpoints";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { EXPLAIN_TITLE } from "@/components/load/ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "@/components/load/LoadStat";
import { EXPOSURE_HEADING, loadInfoLabel } from "@/lib/load/method";
import { PICKER_TITLE } from "@/components/load/ActivityPicker";
import { RECOMPUTE_LABEL } from "@/components/load/StaleNotice";
import { AI_ESTIMATED_NOTE, AI_PENDING_TEXT } from "@/lib/load/format";
import { AI_ESTIMATED_SESSION_FIXTURE, AI_HIDDEN_VALUES, AI_PENDING_SESSION_FIXTURE, AI_PROFILE_REF, aiNotEstimatedSession } from "@/test/aiLoadFixtures";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { KB_ACTIVITIES_FIXTURE, RECOMPUTE_FIXTURE, SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { KbChips, NOT_RECOGNISED_YET, kbEntry, unmatchedLabel } from "./KbChips";
import { SessionDetailScreen } from "./SessionDetailScreen";
import { REQUEST_ESTIMATE_MESSAGE, SESSION_LOAD_HEADING, SessionLoadCard } from "./SessionLoadCard";

const recomputeEndpoint = vi.mocked(recomputeLoad);

function kbState(): AsyncState<KBActivitiesResponse> {
  return { data: KB_ACTIVITIES_FIXTURE, loading: false, error: null, reload: vi.fn() };
}

function renderCard(data: SessionLoadExplanation, reload: () => void = () => undefined) {
  return render(
    <AthleteProvider>
      <SessionLoadCard state={{ data, loading: false, error: null, reload }} />
    </AthleteProvider>,
  );
}

describe("KbChips: AI states of an unmatched activity", () => {
  beforeEach(() => resetNavigation());

  it("says 'Estimated by AI' or that an estimate is on its way, and still offers the picker", () => {
    const { rerender } = render(<KbChips canonicalId={null} nameRaw="red-ball footwork" kb={kbState()} onPick={vi.fn()} estimateState="ai_estimated" />);
    expect(screen.getByTestId("kb-chips")).toHaveTextContent("Estimated by AI");
    expect(screen.queryByText(NOT_RECOGNISED_YET)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();

    rerender(<KbChips canonicalId={null} nameRaw="red-ball footwork" kb={kbState()} onPick={vi.fn()} estimateState="ai_pending" />);
    expect(screen.getByTestId("kb-chips")).toHaveTextContent("AI estimate on its way");
    expect(screen.getByTestId("kb-chips")).not.toHaveAttribute("aria-busy");
  });

  it("keeps 'Not recognised yet' when there is no AI state (policy off, or the estimate has not loaded)", () => {
    for (const estimateState of [undefined, null, "not_estimated", "table"] as const) {
      const { unmount } = render(<KbChips canonicalId={null} nameRaw="red-ball footwork" kb={kbState()} estimateState={estimateState} />);
      expect(screen.getByText(NOT_RECOGNISED_YET)).toBeInTheDocument();
      unmount();
    }
    expect(unmatchedLabel(undefined)).toBe(NOT_RECOGNISED_YET);
  });

  it("ignores an ai: reference safely: it is never looked up in the knowledge base or shown", () => {
    expect(kbEntry(KB_ACTIVITIES_FIXTURE, AI_PROFILE_REF)).toBeNull();
    // Even if an entry with that id existed, the reference is not resolved against it.
    const poisoned = { ...KB_ACTIVITIES_FIXTURE, items: [{ ...KB_ACTIVITIES_FIXTURE.items[0]!, id: AI_PROFILE_REF, name: "Not a real entry" }] };
    expect(kbEntry(poisoned, AI_PROFILE_REF)).toBeNull();

    const { container } = render(<KbChips canonicalId={AI_PROFILE_REF} nameRaw="red-ball footwork" kb={kbState()} estimateState="ai_estimated" />);
    expect(screen.getByTestId("kb-chips")).toHaveTextContent("Estimated by AI");
    expect(container.innerHTML).not.toContain("ai:");
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });
});

describe("SessionLoadCard: AI estimates", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("counts an AI-estimated activity on its own in the regions' basis and shows the AI source", async () => {
    const user = userEvent.setup();
    renderCard(AI_ESTIMATED_SESSION_FIXTURE);
    // The session's source is the least certain among its inputs: the same badge wording as everywhere.
    expect(screen.getAllByText("Filled in by AI").length).toBeGreaterThan(0);
    // What the regions rest on, in the info control: the three groups, adding up to the total.
    await user.click(screen.getByRole("button", { name: loadInfoLabel(EXPOSURE_HEADING) }));
    expect(screen.getByTestId("load-info-basis")).toHaveTextContent(
      "From expert-set weights and AI estimates · 2 of 3 activities matched from the table, 1 estimated by AI",
    );
    expect(screen.getByTestId("load-info-basis")).not.toHaveTextContent(/not estimated|Not recognised/);
    // Nothing to request: no Recompute row.
    expect(screen.queryByTestId("request-ai-estimate")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByTestId("explain-ai-estimate")).toHaveTextContent(AI_ESTIMATED_NOTE);
    const text = document.body.textContent ?? "";
    for (const hidden of AI_HIDDEN_VALUES) expect(text).not.toContain(hidden);
    expect(text).not.toMatch(BANNED_WORDING);
  });

  it("a pending estimate is plain text in the explanation; the card offers no Recompute for it", async () => {
    const user = userEvent.setup();
    renderCard(AI_PENDING_SESSION_FIXTURE);
    // Pending is neither matched nor estimated yet: the basis counts it in the total only.
    await user.click(screen.getByRole("button", { name: loadInfoLabel(EXPOSURE_HEADING) }));
    expect(screen.getByTestId("load-info-basis")).toHaveTextContent("From expert-set weights · 2 of 3 activities matched");
    expect(screen.getByTestId("load-info-basis")).not.toHaveTextContent(/AI/);
    expect(screen.queryByTestId("request-ai-estimate")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(within(screen.getByRole("dialog", { name: EXPLAIN_TITLE })).getByTestId("explain-ai-state")).toHaveTextContent(AI_PENDING_TEXT);
  });

  it("offers Recompute when an estimate can be requested, then says how many were requested", async () => {
    const user = userEvent.setup();
    const reload = vi.fn();
    recomputeEndpoint.mockResolvedValueOnce({ ...RECOMPUTE_FIXTURE, ai_estimates_scheduled: 1, ai_estimates_deferred: 2 });
    renderCard(aiNotEstimatedSession("not_requested"), reload);

    const row = screen.getByTestId("request-ai-estimate");
    expect(row).toHaveTextContent(REQUEST_ESTIMATE_MESSAGE);
    expect(screen.queryByTestId("recompute-note")).not.toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: RECOMPUTE_LABEL }));

    await waitFor(() =>
      expect(screen.getByTestId("recompute-note")).toHaveTextContent(
        "1 AI estimate was requested. It will appear after you refresh this page. 2 more wait for tomorrow's limit.",
      ),
    );
    expect(recomputeEndpoint).toHaveBeenCalledWith(false);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("does not offer Recompute for reasons it cannot change", () => {
    for (const code of ["missing_quantity", "cannot_estimate"] as const) {
      const card = renderCard(aiNotEstimatedSession(code));
      expect(screen.queryByTestId("request-ai-estimate")).not.toBeInTheDocument();
      card.unmount();
    }
  });

  it("policy off: no note after Recompute, no request row, the basis as before", async () => {
    const user = userEvent.setup();
    const reload = vi.fn();
    renderCard({ ...SESSION_LOAD_EXPLANATION_FIXTURE, estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, stale: true } }, reload);
    expect(screen.queryByTestId("request-ai-estimate")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: RECOMPUTE_LABEL }));
    await waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
    expect(screen.queryByTestId("recompute-note")).not.toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/\bAI\b/);
  });
});

describe("SessionDetailScreen: an activity estimated by AI is not 'not recognised'", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  async function renderDetail(explanation: SessionLoadExplanation) {
    getSession.mockResolvedValue(SESSION_DETAIL_FIXTURE);
    vi.mocked(getSessionLoad).mockResolvedValueOnce(explanation);
    render(
      <main>
        <SessionDetailScreen id={SESSION_DETAIL_FIXTURE.id} />
      </main>,
    );
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    await screen.findByRole("button", { name: EXPLAIN_BUTTON_LABEL });
  }

  it("says 'Estimated by AI' on the activity and in the session's basis line", async () => {
    await renderDetail(AI_ESTIMATED_SESSION_FIXTURE);
    await waitFor(() => expect(screen.getByTestId("session-basis")).toHaveTextContent("Estimated by AI: 1 of 3 activities."));
    expect(screen.getByTestId("session-basis")).not.toHaveTextContent(/Not recognised/);
    expect(screen.queryByText(NOT_RECOGNISED_YET)).not.toBeInTheDocument();
    expect(screen.getAllByTestId("kb-chips").some((chips) => chips.textContent?.includes("Estimated by AI"))).toBe(true);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.innerHTML).not.toContain("ai:");
  });

  it("says an estimate is on its way while pending, and still counts the activity as not recognised", async () => {
    await renderDetail(AI_PENDING_SESSION_FIXTURE);
    await waitFor(() => expect(screen.getAllByTestId("kb-chips").some((chips) => chips.textContent?.includes("AI estimate on its way"))).toBe(true));
    expect(screen.getByTestId("session-basis")).toHaveTextContent("Not recognised: 1 of 3 activities.");
  });

  it("policy off: 'Not recognised yet' and the basis line as before", async () => {
    await renderDetail(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(screen.getByText(NOT_RECOGNISED_YET)).toBeInTheDocument();
    expect(screen.getByTestId("session-basis")).toHaveTextContent("Not recognised: 1 of 3 activities.");
    expect(screen.getByTestId("session-basis")).not.toHaveTextContent(/AI/);
  });
});
