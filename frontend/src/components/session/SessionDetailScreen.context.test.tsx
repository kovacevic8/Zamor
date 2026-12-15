import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityPatch, SessionDetail, SessionPatch } from "@/lib/api/types";
import { SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const getSession = vi.fn<() => Promise<SessionDetail>>();
const patchSession = vi.fn<(id: string, patch: SessionPatch) => Promise<SessionDetail>>();
const patchActivity = vi.fn<(id: string, position: number, patch: ActivityPatch) => Promise<SessionDetail>>();
const getSessionLoad = vi.fn();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
  patchSession: (id: string, patch: SessionPatch) => patchSession(id, patch),
  patchActivity: (id: string, position: number, patch: ActivityPatch) => patchActivity(id, position, patch),
  getSessionLoad: (id: string) => getSessionLoad(id),
  deleteSession: vi.fn(),
}));

import { DIFFERENTIAL_HEADING, SESSION_CONTEXT_LABEL } from "@/lib/session/context";
import { SessionDetailScreen } from "./SessionDetailScreen";
import { SESSION_LOAD_HEADING } from "./SessionLoadCard";

const ID = SESSION_DETAIL_FIXTURE.id;

/** A hot outdoor morning session, rated late, with a linked workout and a run with a distance. */
const WITH_CONTEXT: SessionDetail = {
  ...SESSION_DETAIL_FIXTURE,
  start_time: "07:15:00",
  rpe_rated_at: "2026-10-08T15:15:00Z",
  effort_legs: 7,
  effort_upper_body: null,
  effort_breathing: null,
  hours_since_previous_session: 18.2,
  rating_delay_hours: 30.4,
  rating_recalled: true,
  avg_hr_pct_of_max: 78,
  temperature_band: "hot",
  humidity_band: "high",
  indoor: false,
  activities: SESSION_DETAIL_FIXTURE.activities.map((activity, index) =>
    index === 2 ? { ...activity, name_raw: "cool-down jog", kind: "conditioning" as const, duration_min: 20, reported_distance_m: 5200 } : activity,
  ),
};

/** The activity cards (each `li` is named by its "Activity N" label), in order. */
function activityCards(): HTMLElement[] {
  return [1, 2, 3].map((n) => screen.getByRole("listitem", { name: `Activity ${String(n)}` }));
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

describe("SessionDetailScreen: timing, conditions, own ratings, distance (2026-12-04)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname(`/sessions/${ID}`);
    getSession.mockReset().mockResolvedValue(WITH_CONTEXT);
    patchSession.mockReset().mockResolvedValue(WITH_CONTEXT);
    patchActivity.mockReset().mockResolvedValue(WITH_CONTEXT);
    getSessionLoad.mockReset().mockResolvedValue(SESSION_LOAD_EXPLANATION_FIXTURE);
  });

  it("shows the start time, the late rating beside the effort, and the context lines right after the load", async () => {
    await renderDetail();
    expect(screen.getByTestId("session-start-time")).toHaveTextContent(/^07:15$/);
    expect(screen.getByTestId("session-rpe")).toHaveTextContent("7 · Rated 30 hours after");
    const context = screen.getByRole("list", { name: SESSION_CONTEXT_LABEL });
    expect(within(context).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Hot · humid · outdoors",
      "18 h after your previous session",
      "Average heart rate: 78% of your entered maximum",
    ]);
    // Beside effort and load: directly after the load card, before the Session block.
    const load = screen.getByRole("region", { name: SESSION_LOAD_HEADING });
    expect(load.compareDocumentPosition(context) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(context.compareDocumentPosition(screen.getByRole("region", { name: "Session" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("shows none of it on a session that carries none", async () => {
    getSession.mockResolvedValue(SESSION_DETAIL_FIXTURE);
    await renderDetail();
    expect(screen.queryByTestId("session-start-time")).not.toBeInTheDocument();
    expect(screen.queryByTestId("session-context")).not.toBeInTheDocument();
    expect(screen.getByTestId("session-rpe")).toHaveTextContent(/^7$/);
    expect(document.body).not.toHaveTextContent(/Rated .* after/);
  });

  it("does not call a rating late when the API does not say so", async () => {
    getSession.mockResolvedValue({ ...WITH_CONTEXT, rating_delay_hours: 0.8, rating_recalled: false });
    await renderDetail();
    expect(screen.getByTestId("session-rpe")).toHaveTextContent(/^7$/);
  });

  it("treats a rating whose timing is not known (null) as not known: no late-rating line", async () => {
    // `rating_recalled` is true | false | null. Null is "not known", and reads like false on screen:
    // nothing is said, even when a delay figure is present.
    getSession.mockResolvedValue({ ...WITH_CONTEXT, rating_delay_hours: 30, rating_recalled: null });
    await renderDetail();
    expect(screen.getByTestId("session-rpe")).toHaveTextContent(/^7$/);
    expect(document.body).not.toHaveTextContent(/Rated .* after/);
    expect(document.body).not.toHaveTextContent(/rated (?:right|straight) after|rated on time/i);
  });

  it("edits the start time through the session patch", async () => {
    const user = userEvent.setup();
    await renderDetail();
    await user.click(screen.getByRole("button", { name: "Edit session" }));
    const field = screen.getByLabelText(/^Start time/);
    expect(field).toHaveAttribute("type", "time");
    expect(field).toHaveValue("07:15");
    await user.clear(field);
    await user.type(field, "18:30");
    await user.click(screen.getByRole("button", { name: "Save session" }));
    await vi.waitFor(() => expect(patchSession).toHaveBeenCalledWith(ID, { start_time: "18:30" }));
  });

  it("clears the start time with an explicit null", async () => {
    const user = userEvent.setup();
    await renderDetail();
    await user.click(screen.getByRole("button", { name: "Edit session" }));
    await user.clear(screen.getByLabelText(/^Start time/));
    await user.click(screen.getByRole("button", { name: "Save session" }));
    await vi.waitFor(() => expect(patchSession).toHaveBeenCalledWith(ID, { start_time: null }));
  });

  it("offers the three own ratings on the saved session and saves a tap through the session patch", async () => {
    const user = userEvent.setup();
    await renderDetail();
    const section = screen.getByRole("region", { name: DIFFERENTIAL_HEADING });
    expect(section).toHaveTextContent("For your own record; not used in any number.");
    expect(within(within(section).getByRole("radiogroup", { name: "Legs" })).getByRole("radio", { name: "7" })).toBeChecked();
    await user.click(within(within(section).getByRole("radiogroup", { name: "Breathing" })).getByRole("radio", { name: "4" }));
    await vi.waitFor(() => expect(patchSession).toHaveBeenCalledWith(ID, { effort_breathing: 4 }));
    // The session is fetched again, so the corrections list is current.
    await vi.waitFor(() => expect(getSession).toHaveBeenCalledTimes(2));
  });

  it("shows an activity's distance in km and edits it through the activity patch, in metres", async () => {
    const user = userEvent.setup();
    await renderDetail();
    const cards = activityCards();
    const jog = cards[2]!;
    expect(within(jog).getByText("Distance")).toBeInTheDocument();
    expect(within(jog).getByText("5.2 km")).toBeInTheDocument();
    expect(within(cards[0]!).queryByText("Distance")).not.toBeInTheDocument();

    await user.click(within(jog).getByRole("button", { name: "Edit" }));
    const field = within(jog).getByLabelText(/^Distance \(km\)/);
    expect(field).toHaveValue(5.2);
    await user.clear(field);
    await user.type(field, "6.4");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() => expect(patchActivity).toHaveBeenCalledWith(ID, 2, { reported_distance_m: 6400 }));
  });

  it("clears a distance with an explicit null, and offers none on a strength activity without one", async () => {
    const user = userEvent.setup();
    getSession.mockResolvedValue({
      ...WITH_CONTEXT,
      activities: WITH_CONTEXT.activities.map((activity, index) => (index === 0 ? { ...activity, kind: "strength" as const } : activity)),
    });
    await renderDetail();
    const cards = activityCards();
    await user.click(within(cards[0]!).getByRole("button", { name: "Edit" }));
    expect(within(cards[0]!).queryByLabelText(/^Distance \(km\)/)).not.toBeInTheDocument();
    await user.click(within(cards[0]!).getByRole("button", { name: "Cancel edit" }));

    await user.click(within(cards[2]!).getByRole("button", { name: "Edit" }));
    await user.clear(within(cards[2]!).getByLabelText(/^Distance \(km\)/));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() => expect(patchActivity).toHaveBeenCalledWith(ID, 2, { reported_distance_m: null }));
  });
});
