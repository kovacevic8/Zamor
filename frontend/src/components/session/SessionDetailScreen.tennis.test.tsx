import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionDetail, SessionPatch } from "@/lib/api/types";
import { SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { runAxe } from "@/test/axe";
import { SEPTEMBER_MATCHES } from "@/test/tennisFixtures";

const getSession = vi.fn<() => Promise<SessionDetail>>();
const patchSession = vi.fn<(id: string, patch: SessionPatch) => Promise<SessionDetail>>();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
  patchSession: (id: string, patch: SessionPatch) => patchSession(id, patch),
  getSessionLoad: () => Promise.resolve(SESSION_LOAD_EXPLANATION_FIXTURE),
  patchActivity: vi.fn(),
  deleteSession: vi.fn(),
}));

import { createMatch } from "@/lib/api/endpoints";
import { CONDITIONS_HEADING, MATCHES_HEADING } from "@/lib/tennis/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { SESSION_LOAD_HEADING } from "./SessionLoadCard";
import { SessionDetailScreen } from "./SessionDetailScreen";

const ID = SESSION_DETAIL_FIXTURE.id;

const withMatch: SessionDetail = {
  ...SESSION_DETAIL_FIXTURE,
  match_count: 1,
  matches: [{ ...SEPTEMBER_MATCHES[0]!, session_id: ID, session_date: "2026-10-07", tournament_id: null }],
  temperature_band: "hot",
  humidity_band: null,
  indoor: false,
  corrections: [
    { id: "c-1", session_id: ID, activity_id: null, activity_position: null, field: "indoor", before: null, after: false, created_at: "2026-10-09T09:12:00Z" },
    { id: "c-2", session_id: ID, activity_id: null, activity_position: null, field: "temperature_band", before: "warm", after: "hot", created_at: "2026-10-09T09:12:00Z" },
  ],
};

describe("SessionDetailScreen (Phase 4: matches and conditions)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname(`/sessions/${ID}`);
    getSession.mockReset().mockResolvedValue(withMatch);
    patchSession.mockReset().mockResolvedValue(withMatch);
  });

  it("shows the matches, the conditions and readable weather corrections", async () => {
    const { container } = render(
      <main>
        <SessionDetailScreen id={ID} />
      </main>,
    );
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    expect(screen.getByText(/3 activities · 1 match/)).toBeInTheDocument();
    const matches = screen.getByRole("region", { name: MATCHES_HEADING });
    expect(within(matches).getByTestId("match-summary")).toHaveTextContent("Won · 6-4 7-6(5) · vs 4.5 · Hard · Your rating 7/10");
    const conditions = screen.getByRole("region", { name: CONDITIONS_HEADING });
    expect(within(within(conditions).getByRole("list")).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Hot", "Outdoor"]);
    const corrections = within(screen.getByRole("list", { name: "Corrections" })).getAllByRole("listitem");
    expect(corrections[0]).toHaveTextContent("Session Indoor or outdoor empty -> Outdoor");
    expect(corrections[1]).toHaveTextContent("Session Temperature Warm -> Hot");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("adds a match and re-fetches the session", async () => {
    const user = userEvent.setup();
    render(<SessionDetailScreen id={ID} />);
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    await user.type(screen.getByLabelText(/^Score/), "6-1 6-1");
    await user.click(screen.getByRole("radio", { name: "Won" }));
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(getSession).toHaveBeenCalledTimes(2));
    expect(createMatch).toHaveBeenCalledWith(ID, expect.objectContaining({ score: "6-1 6-1", result: "won" }));
  });

  it("saves the conditions through PATCH /sessions/{id}", async () => {
    const user = userEvent.setup();
    render(<SessionDetailScreen id={ID} />);
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    await user.click(screen.getByRole("button", { name: "Edit conditions" }));
    await user.click(within(screen.getByRole("radiogroup", { name: "Temperature" })).getByRole("radio", { name: "Mild" }));
    await user.click(screen.getByRole("button", { name: "Save conditions" }));
    await vi.waitFor(() => expect(patchSession).toHaveBeenCalledWith(ID, { temperature_band: "mild" }));
  });
});
