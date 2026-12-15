import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { CorrectionOut, SessionDetail, SessionPatch } from "@/lib/api/types";
import { SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { runAxe } from "@/test/axe";

const getSession = vi.fn<() => Promise<SessionDetail>>();
const patchSession = vi.fn<(id: string, patch: SessionPatch) => Promise<SessionDetail>>();
const getSessionLoad = vi.fn();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
  patchSession: (id: string, patch: SessionPatch) => patchSession(id, patch),
  getSessionLoad: (id: string) => getSessionLoad(id),
  patchActivity: vi.fn(),
  deleteSession: vi.fn(),
}));

import { EXPLAIN_TITLE } from "@/components/load/ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "@/components/load/LoadStat";
import { STALE_MESSAGE } from "@/components/load/StaleNotice";
import { NO_CHANGES_MESSAGE, SessionDetailScreen } from "./SessionDetailScreen";
import { NO_REGIONS_MESSAGE, NO_SESSION_LOAD_HINT, SESSION_LOAD_BASIS, SESSION_LOAD_HEADING } from "./SessionLoadCard";

const ID = SESSION_DETAIL_FIXTURE.id;

function sessionCorrection(field: string, before: unknown, after: unknown): CorrectionOut {
  return {
    id: `c-${field}`,
    session_id: ID,
    activity_id: null,
    activity_position: null,
    field,
    before,
    after,
    created_at: "2026-10-09T09:12:00Z",
  };
}

async function renderDetail() {
  const utils = render(
    <main>
      <SessionDetailScreen id={ID} />
    </main>,
  );
  await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
  return utils;
}

describe("SessionDetailScreen (Phase 2)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname(`/sessions/${ID}`);
    getSession.mockReset().mockResolvedValue(SESSION_DETAIL_FIXTURE);
    patchSession.mockReset();
    getSessionLoad.mockReset().mockResolvedValue(SESSION_LOAD_EXPLANATION_FIXTURE);
  });

  it("shows the estimated session load with what it rests on, its source and muscle groups (AC2.4)", async () => {
    await renderDetail();

    const card = screen.getByRole("region", { name: SESSION_LOAD_HEADING });
    const stat = within(card).getByTestId("load-stat");
    expect(within(stat).getByText("Session load")).toBeInTheDocument();
    expect(within(stat).getByTestId("load-stat-value")).toHaveTextContent("630 AU");
    // 2026-12-02: what the session load is made of, in place of a confidence word (the parse's
    // 0.85 and the regional 0.66 are in "How was this calculated?").
    expect(within(stat).getByTestId("load-stat-basis")).toHaveTextContent(SESSION_LOAD_BASIS);
    expect(stat).not.toHaveTextContent(/confidence/i);
    expect(within(stat).getByText("Reported by you")).toBeInTheDocument();
    // The rule-set versions are in "How was this calculated?" only (2026-12-02; asserted below).
    expect(within(card).queryByText(/Engine version/)).not.toBeInTheDocument();

    // The muscle groups this session involved (engine 0.8.0: the session's muscle view, the
    // muscular estimate only): shares, largest first (ties by id), 5 then "Show all"; their
    // basis ("N of M activities matched") once for the group; no confidence word.
    expect(within(card).getByRole("heading", { level: 3, name: "Muscle groups, estimated" })).toBeInTheDocument();
    const regions = within(card).getByRole("list", { name: "Muscle groups this session" });
    expect(within(card).queryByRole("list", { name: "Regions this session" })).not.toBeInTheDocument();
    const rows = within(regions).getAllByRole("listitem");
    expect(rows).toHaveLength(5);
    expect(rows.map((row) => row.getAttribute("data-region-id"))).toEqual(["hip_adductors", "hip_glutes", "quadriceps", "calves", "shoulder"]);
    expect(rows[2]).toHaveTextContent("Quadriceps");
    // 2026-12-02: a share of the reference to the nearest 5%, never an AU figure.
    expect(rows.map((row) => row.querySelector("[data-load-number]")?.textContent)).toEqual(["about 100%", "about 100%", "about 100%", "about 90%", "about 60%"]);
    expect(regions.textContent).not.toMatch(/\bAU\b/);
    // Knee and ankle (joint, tendon and impact exposure, no muscular part) are in the all-types
    // estimate and not in the muscle view: never listed here.
    expect(SESSION_LOAD_EXPLANATION_FIXTURE.estimate.regional.exposures.some((item) => item.region_id === "knee")).toBe(true);
    expect(card.querySelector('[data-region-id="knee"], [data-region-id="ankle_foot"]')).toBeNull();
    expect(within(card).getByTestId("session-regions-note")).toHaveTextContent(/^% of this week's highest muscle group$/);
    expect(within(card).getByTestId("muscle-caption")).toHaveTextContent("Which muscle groups your logged activities involved, estimated from expert-set weights. Not a measurement.");
    expect(within(card).queryByText(/Each percentage is a share of/)).toBeNull();
    expect(rows[0]).not.toHaveTextContent(/confidence/i);
    const matched = SESSION_LOAD_EXPLANATION_FIXTURE.activities.filter((activity) => activity.unmapped_reason === null).length;
    const total = SESSION_LOAD_EXPLANATION_FIXTURE.activities.length;
    // What the rows rest on is in the info control, not a line on the screen (trim of 2026-12-03).
    expect(within(card).queryByTestId("session-regions-basis")).toBeNull();
    expect(matched).toBeLessThanOrEqual(total);
    expect(within(card).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
    expect(card).not.toHaveTextContent(/(low|medium|high) confidence/i);
    expect(within(card).getByRole("link", { name: "See this week on the body map" })).toHaveAttribute(
      "href",
      "/body?start=2026-10-05",
    );
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
  });

  it("expands the muscle-group list", async () => {
    const user = userEvent.setup();
    await renderDetail();
    const card = screen.getByRole("region", { name: SESSION_LOAD_HEADING });
    await user.click(within(card).getByRole("button", { name: "Show all 6 muscle groups" }));
    const all = within(within(card).getByRole("list", { name: "Muscle groups this session" })).getAllByRole("listitem");
    expect(all).toHaveLength(6);
    expect(all[5]).toHaveAttribute("data-region-id", "hamstrings");
    expect(all[5]).toHaveTextContent("about 20%");
    // Mapped regions only: no "Whole body (systemic)" row (medical-biomechanics review 4.2).
    expect(within(card).queryByText("Whole body (systemic)")).toBeNull();
    expect(card.querySelector('[data-region-id="whole_body"]')).toBeNull();
    await user.click(within(card).getByRole("button", { name: "Show fewer muscle groups" }));
    expect(within(within(card).getByRole("list", { name: "Muscle groups this session" })).getAllByRole("listitem")).toHaveLength(5);
  });

  it("opens How was this calculated? with the activities, the formula, versions and assumptions", async () => {
    const user = userEvent.setup();
    await renderDetail();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("side to side 20 min hard")).toBeInTheDocument();
    expect(within(dialog).getByText("Amount: 20 minutes")).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-formula")).toHaveTextContent(SESSION_LOAD_EXPLANATION_FIXTURE.formula);
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Engine version 0.2.4");
    // Which sentences the sheet prints is the sheet's own business (components/load, shortened on 2026-12-03).
    expect(within(dialog).getByText("Not matched: We couldn't match this to an activity we know.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows no confidence word for the session load, whatever the stored values are", async () => {
    getSessionLoad.mockResolvedValue({
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, session_rpe_confidence: null, confidence: 0.66 },
    });
    await renderDetail();
    const stat = within(screen.getByRole("region", { name: SESSION_LOAD_HEADING })).getByTestId("load-stat");
    expect(stat).not.toHaveTextContent(/confidence/i);
    expect(within(stat).getByTestId("load-stat-basis")).toHaveTextContent(SESSION_LOAD_BASIS);
  });

  it("says when there is no session load and no region estimate, and flags a stale estimate", async () => {
    getSessionLoad.mockResolvedValue({
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      estimate: {
        ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate,
        session_rpe_load: null,
        session_rpe_confidence: null,
        confidence: null,
        stale: true,
        regional: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate.regional, exposures: [] },
      },
      // No region estimate, so the session's muscle view (what the card lists since engine 0.8.0) is empty too.
      muscle_view: SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view ? { ...SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view, regions: [], reference: null, confidence: null, source: null } : undefined,
    });
    await renderDetail();

    const card = screen.getByRole("region", { name: SESSION_LOAD_HEADING });
    expect(within(card).queryByRole("list", { name: "Muscle groups this session" })).not.toBeInTheDocument();
    expect(within(card).queryByTestId("session-regions-note")).not.toBeInTheDocument();
    expect(within(card).getByTestId("load-stat-value")).toHaveTextContent("Not available");
    // No session load: nothing is claimed about what it rests on.
    expect(within(card).queryByTestId("load-stat-basis")).not.toBeInTheDocument();
    expect(within(card).getByText(NO_SESSION_LOAD_HINT)).toBeInTheDocument();
    expect(within(card).getByText(NO_REGIONS_MESSAGE)).toBeInTheDocument();
    expect(within(card).getByText(STALE_MESSAGE)).toBeInTheDocument();
    // The notice is one line and the action (trim of 2026-12-03): no detail sentence.
    expect(within(card).queryByText(/will be worked out again/)).not.toBeInTheDocument();
    expect(within(card).queryByText("1 session will be worked out again.")).not.toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Recompute" })).toBeInTheDocument();
  });

  it("shows an estimate error with a retry that does not hide the session", async () => {
    const user = userEvent.setup();
    getSessionLoad
      .mockRejectedValueOnce(new ApiError({ status: 0, code: "network_error", message: "Couldn't reach AthleteOS." }))
      .mockResolvedValueOnce(SESSION_LOAD_EXPLANATION_FIXTURE);
    await renderDetail();

    const card = screen.getByRole("region", { name: SESSION_LOAD_HEADING });
    expect(await within(card).findByRole("alert")).toHaveTextContent("Couldn't reach AthleteOS.");
    expect(screen.getByRole("heading", { level: 2, name: "Session" })).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Try again" }));
    expect(await within(card).findByText("Session load")).toBeInTheDocument();
  });

  it("edits the session fields and sends one PATCH with only the changed fields, null when cleared", async () => {
    const user = userEvent.setup();
    const corrected: SessionDetail = {
      ...SESSION_DETAIL_FIXTURE,
      session_rpe: 8,
      surface: null,
      notes: "Felt good",
      corrections: [
        sessionCorrection("session_rpe", 7, 8),
        sessionCorrection("surface", "hard", null),
        sessionCorrection("notes", null, "Felt good"),
      ],
    };
    patchSession.mockResolvedValue(corrected);
    getSession.mockResolvedValueOnce(SESSION_DETAIL_FIXTURE).mockResolvedValueOnce(corrected);
    await renderDetail();
    expect(getSessionLoad).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    // Sport and date are not patchable, so they are not offered.
    expect(screen.queryByLabelText(/^Sport/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Date/)).not.toBeInTheDocument();
    const rpe = screen.getByLabelText(/^Session RPE \(0-10\)/);
    expect(rpe).toHaveValue(7);
    await user.clear(rpe);
    await user.type(rpe, "8");
    await user.selectOptions(screen.getByLabelText(/^Surface/), "");
    await user.type(screen.getByLabelText(/^Notes/), "Felt good ");
    await user.click(screen.getByRole("button", { name: "Save session" }));

    expect(patchSession).toHaveBeenCalledWith(ID, { session_rpe: 8, surface: null, notes: "Felt good" });
    expect(await screen.findByRole("status")).toHaveTextContent("Session saved. 3 corrections recorded.");
    expect(screen.getByTestId("session-rpe")).toHaveTextContent("8");
    // The estimate is re-fetched because the session RPE drives the session load.
    expect(getSessionLoad).toHaveBeenCalledTimes(2);

    const corrections = screen.getByRole("list", { name: "Corrections" });
    expect(within(corrections).getAllByRole("listitem")[0]).toHaveTextContent("Session Session RPE 7 -> 8");
    expect(within(corrections).getAllByRole("listitem")[1]).toHaveTextContent("Session Surface hard -> empty");
  });

  it("does not send anything when nothing changed, and validates before sending", async () => {
    const user = userEvent.setup();
    await renderDetail();

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(patchSession).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent(NO_CHANGES_MESSAGE);

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    const rpe = screen.getByLabelText(/^Session RPE \(0-10\)/);
    await user.clear(rpe);
    await user.type(rpe, "11");
    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(patchSession).not.toHaveBeenCalled();
    expect(screen.getByText("Effort goes from 0 (rest) to 10 (maximal).")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Some fields need a second look before saving.");
  });

  it("reports a failed session save and keeps the form", async () => {
    const user = userEvent.setup();
    patchSession.mockRejectedValueOnce(
      new ApiError({ status: 422, code: "validation_error", message: "Notes are too long." }),
    );
    await renderDetail();

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    const rpe = screen.getByLabelText(/^Session RPE \(0-10\)/);
    await user.clear(rpe);
    await user.type(rpe, "5");
    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Notes are too long.");
    expect(screen.getByLabelText(/^Session RPE \(0-10\)/)).toHaveValue(5);
  });

  it("redirects to /login when the session PATCH returns 401", async () => {
    const user = userEvent.setup();
    patchSession.mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }),
    );
    await renderDetail();
    await user.click(screen.getByRole("button", { name: "Edit session" }));
    const rpe = screen.getByLabelText(/^Session RPE \(0-10\)/);
    await user.clear(rpe);
    await user.type(rpe, "5");
    await user.click(screen.getByRole("button", { name: "Save session" }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/login?next=%2Fsessions%2F${ID}`));
  });

  it("has no axe violations with the load card, the explanation and the edit form", async () => {
    const user = userEvent.setup();
    const { container } = await renderDetail();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    await screen.findByRole("dialog");
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
