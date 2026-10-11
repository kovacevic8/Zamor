import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ParseResponse } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const parseSession = vi.fn();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  parseSession: (...args: unknown[]) => parseSession(...args),
}));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ApiError } from "@/lib/api/client";
import { acceptProposal, createOwnPlan, declineProposal } from "@/lib/api/endpoints";
import { INVALID_PLAN_MESSAGE, MINOR_GUARDIAN_SEES_PROPOSALS } from "@/lib/planning/copy";
import { resetFixtureState, setFixtureMinor } from "@/test/fixtureEndpoints";
import { PLANNING_IDS, planFixture } from "@/test/planningFixtures";
import { PlansScreen } from "./PlansScreen";

/** Screens here chain several fixture requests; allow for a busy test run. */
const WAIT = { timeout: 5000 };

function renderPlans() {
  return render(
    <AthleteProvider>
      <main>
        <PlansScreen />
      </main>
    </AthleteProvider>,
  );
}

function parsed(date: string): ParseResponse {
  return {
    parse_run_id: "run-plan",
    status: "success",
    draft: { ...planFixture(date), notes: "keep it light", activities: planFixture(date).activities.map((a) => ({ ...a, assumptions: ["Read 40 as minutes."] })) },
    failure: null,
    attempts: 1,
    prompt_version: "1.2.1",
    kb_version: "0.3.0",
    path: "llm",
  };
}

describe("PlansScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/plans");
    resetFixtureState();
    parseSession.mockReset();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("lists open proposals with the coach, title, date and plan, and the athlete's own plans", async () => {
    const { container } = renderPlans();
    const proposals = await screen.findByRole("list", { name: "Proposed to you" }, WAIT);
    const [serve] = within(proposals).getAllByTestId("plan-card");
    expect(serve).toHaveTextContent("Serve practice");
    expect(serve).toHaveTextContent("Mon, 12 Oct 2026 · Proposed by Coach Kim");
    expect(serve).toHaveTextContent("Tennis · 60 min · Session RPE 6 · Hard");
    expect(within(serve!).getByRole("list", { name: "Activities in Serve practice" })).toHaveTextContent("Groundstroke rally40 min · Moderate");
    expect(serve).toHaveTextContent("Open");

    const own = await screen.findByRole("list", { name: "Your plans" }, WAIT);
    const cards = within(own).getAllByTestId("plan-card");
    expect(cards.map((card) => card.getAttribute("data-status"))).toEqual(["accepted", "proposed"]);
    expect(cards[0]).toHaveTextContent("Accepted");
    expect(within(cards[0]!).getByRole("link", { name: "Open the logged session" })).toHaveAttribute("href", `/sessions/${PLANNING_IDS.acceptedSession}`);
    expect(cards[1]).toHaveTextContent("Your own plan");
    expect(within(cards[1]!).getByRole("button", { name: "Log as planned: Easy hit" })).toBeInTheDocument();

    // Adults don't get the guardian line.
    expect(screen.queryByText(MINOR_GUARDIAN_SEES_PROPOSALS)).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("accepts as planned: the session is logged and the card moves to Your plans", async () => {
    const user = userEvent.setup();
    renderPlans();
    const proposals = await screen.findByRole("list", { name: "Proposed to you" }, WAIT);
    await user.click(within(proposals).getByRole("button", { name: "Accept as planned: Serve practice" }));
    expect(acceptProposal).toHaveBeenCalledWith(PLANNING_IDS.kimProposal, {});
    const notice = await screen.findByTestId("logged-notice", {}, WAIT);
    expect(notice).toHaveTextContent("Logged. It's in your history with its estimated load.");
    expect(within(notice).getByRole("link", { name: "Open the logged session" })).toHaveAttribute("href", expect.stringMatching(/^\/sessions\//));
    expect(await screen.findByText("No open proposals.", {}, WAIT)).toBeInTheDocument();
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Your plans" })).getAllByTestId("plan-card")).toHaveLength(3));
  });

  it("declines only after a confirmation", async () => {
    const user = userEvent.setup();
    renderPlans();
    const proposals = await screen.findByRole("list", { name: "Proposed to you" }, WAIT);
    await user.click(within(proposals).getByRole("button", { name: "Decline: Serve practice" }));
    expect(declineProposal).not.toHaveBeenCalled();
    const confirm = within(proposals).getByRole("group", { name: "Decline this proposal? It stays listed as declined." });
    await user.click(within(confirm).getByRole("button", { name: "Decline" }));
    expect(declineProposal).toHaveBeenCalledWith(PLANNING_IDS.kimProposal);
    expect(await screen.findByText("No open proposals.", {}, WAIT)).toBeInTheDocument();
    const own = await screen.findByRole("list", { name: "Your plans" }, WAIT);
    await waitFor(() => expect(within(own).getByText("Declined")).toBeInTheDocument());
  });

  it("Accept opens the review pre-filled with the plan; an adjustment is sent with the acceptance", async () => {
    const user = userEvent.setup();
    const { container } = renderPlans();
    const proposals = await screen.findByRole("list", { name: "Proposed to you" }, WAIT);
    await user.click(within(proposals).getByRole("button", { name: "Accept: Serve practice" }));
    expect(screen.getByRole("heading", { level: 1, name: "Accept this plan" })).toBeInTheDocument();
    const duration = screen.getByLabelText(/Total duration/);
    expect(duration).toHaveValue(60);
    // A plan carries no parse-only parts.
    expect(screen.queryByText("Add to my body load")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Conditions" })).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.clear(duration);
    await user.type(duration, "75");
    await user.click(screen.getByRole("button", { name: "Accept and log" }));
    await waitFor(() => expect(acceptProposal).toHaveBeenCalledTimes(1));
    const [id, body] = vi.mocked(acceptProposal).mock.calls[0]!;
    expect(id).toBe(PLANNING_IDS.kimProposal);
    expect(body?.adjustments?.duration_min).toBe(75);
    expect(body?.session_date).toBe("2026-10-12");
    await waitFor(() => expect(router.push).toHaveBeenCalledWith(expect.stringMatching(/^\/sessions\//)));
  });

  it("shows an already-answered proposal in plain words", async () => {
    const user = userEvent.setup();
    vi.mocked(acceptProposal).mockRejectedValueOnce(
      new ApiError({ status: 409, code: "invalid_plan_state", message: "This planned session has already been answered or withdrawn." }),
    );
    renderPlans();
    const proposals = await screen.findByRole("list", { name: "Proposed to you" }, WAIT);
    await user.click(within(proposals).getByRole("button", { name: "Accept as planned: Serve practice" }));
    expect(await within(proposals).findByText("This planned session has already been answered or withdrawn.", {}, WAIT)).toBeInTheDocument();
  });

  it("plans a session: title with a counter, a description, then the plan review without notes or date", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValue(parsed("2026-10-16"));
    const { container } = renderPlans();
    await user.click(await screen.findByRole("button", { name: "Plan a session" }, WAIT));
    const builder = screen.getByTestId("plan-builder");
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    expect(within(builder).getByText("Add a title (up to 60 characters).")).toBeInTheDocument();
    expect(parseSession).not.toHaveBeenCalled();

    await user.type(within(builder).getByLabelText("Title"), "Serve and volley");
    expect(within(builder).getByTestId("title-counter")).toHaveTextContent("16/60");
    const date = within(builder).getByLabelText("Planned date");
    await user.clear(date);
    await user.type(date, "2026-10-16");
    await user.type(within(builder).getByLabelText("Describe the session"), "40 min rally, 20 min serves");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    expect(parseSession).toHaveBeenCalledWith({ text: "40 min rally, 20 min serves", session_date: "2026-10-16" });

    expect(await screen.findByRole("heading", { level: 2, name: "Check the plan" }, WAIT)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Notes/)).toBeNull();
    expect(screen.queryByLabelText("Date")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
    // The title is checked by the API too: its refusal is shown in plain words.
    vi.mocked(createOwnPlan).mockRejectedValueOnce(new ApiError({ status: 422, code: "invalid_plan", message: "Plan title not allowed." }));
    await user.click(screen.getByRole("button", { name: "Save plan" }));
    expect(await screen.findByText(INVALID_PLAN_MESSAGE, {}, WAIT)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save plan" }));
    await waitFor(() => expect(createOwnPlan).toHaveBeenCalledTimes(2));
    const body = vi.mocked(createOwnPlan).mock.calls[1]![0];
    expect(body.title).toBe("Serve and volley");
    expect(body.planned_date).toBe("2026-10-16");
    expect(body.plan.notes).toBeNull();
    expect(await screen.findByText("Plan saved.", {}, WAIT)).toBeInTheDocument();
    const own = await screen.findByRole("list", { name: "Your plans" }, WAIT);
    expect(within(own).getByText("Serve and volley")).toBeInTheDocument();
  });

  it("tells an athlete under 18 that their guardian can see proposals", async () => {
    setFixtureMinor(true);
    renderPlans();
    expect(await screen.findByTestId("guardian-sees-proposals", {}, WAIT)).toHaveTextContent(MINOR_GUARDIAN_SEES_PROPOSALS);
  });
});
