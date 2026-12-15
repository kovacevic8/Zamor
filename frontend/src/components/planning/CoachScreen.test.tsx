import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ParseResponse } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const parseSession = vi.fn();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  parseSession: (...args: unknown[]) => parseSession(...args),
}));

import { createGroupPlan, getCoachDigest, getPlanComparison, withdrawGroupPlan } from "@/lib/api/endpoints";
import { DIGEST_NOT_WARNINGS, GROUP_TITLE_HINT, PROPOSAL_TITLES, PROPOSE_NOT_FOUND } from "@/lib/planning/copy";
import { resetFixtureState, setFixtureEmailVerified } from "@/test/fixtureEndpoints";
import { FIXTURE_EMPTY_WEEK_START } from "@/test/loadFixtures";
import { PLANNING_IDS, planFixture } from "@/test/planningFixtures";
import { SHARING_IDS } from "@/test/sharingFixtures";
import { ApiError } from "@/lib/api/client";
import { CoachScreen, eligibleAthletes } from "./CoachScreen";
import { DigestScreen } from "./DigestScreen";

/** Screens here chain several fixture requests; allow for a busy test run. */
const WAIT = { timeout: 5000 };

function parsed(): ParseResponse {
  return { parse_run_id: "run-g", status: "success", draft: planFixture("2026-10-13"), failure: null, attempts: 1, prompt_version: "1.2.1", kb_version: "0.3.0", path: "llm" };
}

describe("CoachScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/coach");
    resetFixtureState();
    parseSession.mockReset();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("offers only athletes who share Training as coach or S&C", () => {
    const base = { grant_id: "g", ends_at: "2027-01-01T00:00:00Z", is_minor: null };
    expect(
      eligibleAthletes([
        { ...base, athlete_id: "1", display_name: "A", role: "coach", categories: ["training"] },
        { ...base, athlete_id: "2", display_name: "B", role: "s_and_c", categories: ["training", "load"] },
        { ...base, athlete_id: "3", display_name: "C", role: "physio", categories: ["training"] },
        { ...base, athlete_id: "4", display_name: "D", role: "coach", categories: ["load"] },
        { ...base, athlete_id: "5", display_name: "E", role: "family", categories: ["training"] },
      ]).map((athlete) => athlete.athlete_id),
    ).toEqual(["1", "2"]);
  });

  it("lists groups with each answer; a recipient who stopped sharing reads 'No longer shared'; compares an accepted copy", async () => {
    const user = userEvent.setup();
    const { container } = render(<main><CoachScreen /></main>);
    const groups = await screen.findByRole("list", { name: "Your proposals" }, WAIT);
    const card = within(groups).getByTestId("group-card");
    expect(card).toHaveTextContent("Technique session");
    const recipients = within(card).getAllByTestId("recipient");
    expect(recipients[0]).toHaveTextContent("MiaAccepted");
    expect(recipients[1]).toHaveTextContent("No longer shared");
    expect(within(recipients[1]!).queryByTestId("status-pill")).toBeNull();
    // Nothing open, so nothing to withdraw.
    expect(within(card).queryByRole("button", { name: /Withdraw/ })).toBeNull();

    await user.click(within(recipients[0]!).getByRole("button", { name: "Planned vs logged: Mia" }));
    expect(getPlanComparison).toHaveBeenCalledWith(PLANNING_IDS.miaCopy);
    const comparison = await within(recipients[0]!).findByTestId("planned-vs-actual", {}, WAIT);
    expect(comparison).toHaveTextContent("Planned session load");
    expect(comparison).toHaveTextContent("270 AU");
    expect(comparison).toHaveTextContent("About 20% more than planned");
    // 2026-12-02: the two session loads show their source, not a confidence word.
    expect(comparison).not.toHaveTextContent(/(low|medium|high) confidence/i);
    expect(screen.getByRole("link", { name: /Weekly overview/ })).toHaveAttribute("href", "/coach/digest");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("proposes a group session to chosen athletes, then withdraws it after a confirmation", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValue(parsed());
    const { container } = render(<main><CoachScreen /></main>);
    await user.click(await screen.findByRole("button", { name: "Propose a group session" }, WAIT));
    const picker = await screen.findByTestId("athlete-picker", {}, WAIT);
    // Mia shares training as coach; Leo shares load only, so he is not offered.
    expect(within(picker).getAllByRole("checkbox").map((box) => box.closest("label")?.textContent)).toEqual(["Mia"]);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    const builder = screen.getByTestId("plan-builder");
    await user.click(within(builder).getByRole("radio", { name: "Serve practice" }));
    await user.type(within(builder).getByLabelText("Describe the session"), "serves 30 min then rally");
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    expect(within(picker).getByText("Choose at least one athlete.")).toBeInTheDocument();
    expect(parseSession).not.toHaveBeenCalled();

    await user.click(within(picker).getByRole("checkbox", { name: "Mia" }));
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    await user.click(await screen.findByRole("button", { name: "Propose to 1 athlete" }, WAIT));
    await waitFor(() => expect(createGroupPlan).toHaveBeenCalledTimes(1));
    expect(vi.mocked(createGroupPlan).mock.calls[0]![0]).toMatchObject({ title: "Serve practice", planned_date: "2026-10-10", athlete_ids: [SHARING_IDS.mia] });
    expect(await screen.findByTestId("proposal-notice", {}, WAIT)).toHaveTextContent("Proposed. Each athlete decides whether to accept.");

    const groups = await screen.findByRole("list", { name: "Your proposals" }, WAIT);
    const fresh = within(groups).getAllByTestId("group-card")[0]!;
    expect(within(fresh).getByTestId("recipient")).toHaveTextContent("MiaNot answered yet");
    await user.click(within(fresh).getByRole("button", { name: "Withdraw: Serve practice" }));
    expect(withdrawGroupPlan).not.toHaveBeenCalled();
    await user.click(within(within(fresh).getByRole("group")).getByRole("button", { name: "Withdraw" }));
    expect(withdrawGroupPlan).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(within(within(screen.getByRole("list", { name: "Your proposals" })).getAllByTestId("group-card")[0]!).getByTestId("recipient")).toHaveTextContent("Withdrawn"));
  });

  it("picks the title from the fixed list only: a radio group, no free text, and a plain error when none is chosen", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValue(parsed());
    const { container } = render(<main><CoachScreen /></main>);
    await user.click(await screen.findByRole("button", { name: "Propose a group session" }, WAIT));
    const builder = await screen.findByTestId("plan-builder", {}, WAIT);
    const group = within(builder).getByRole("group", { name: "Title" });
    expect(group).toHaveAccessibleDescription(GROUP_TITLE_HINT);
    expect(within(group).getAllByRole("radio").map((radio) => radio.getAttribute("value"))).toEqual([...PROPOSAL_TITLES]);
    expect(within(group).getAllByRole("radio").every((radio) => !(radio as HTMLInputElement).checked)).toBe(true);
    // The only text box is the description, which feeds the parser and is never stored.
    expect(within(builder).getAllByRole("textbox").map((box) => box.id)).toEqual(["group-plan-text"]);
    expect(within(builder).queryByTestId("title-counter")).toBeNull();

    await user.click(within(builder).getByRole("checkbox", { name: "Mia" }));
    await user.type(within(builder).getByLabelText("Describe the session"), "rally 60 min");
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    expect(within(group).getByText("Choose a title.")).toBeInTheDocument();
    expect(within(group).getAllByRole("radio")[0]).toHaveFocus();
    expect(parseSession).not.toHaveBeenCalled();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(group).getByRole("radio", { name: "Footwork and movement" }));
    expect(within(group).getByRole("radio", { name: "Footwork and movement" })).toBeChecked();
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    expect(await screen.findByRole("heading", { name: "Check the plan" }, WAIT)).toBeInTheDocument();
    expect(screen.getByText(/^Footwork and movement · /)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Propose to 1 athlete" }));
    await waitFor(() => expect(createGroupPlan).toHaveBeenCalledTimes(1));
    expect(vi.mocked(createGroupPlan).mock.calls[0]![0].title).toBe("Footwork and movement");
  });

  it("explains a 404 on propose (an athlete stopped sharing) in plain words", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValue(parsed());
    vi.mocked(createGroupPlan).mockRejectedValueOnce(new ApiError({ status: 404, code: "not_found", message: "Not found." }));
    render(<main><CoachScreen /></main>);
    await user.click(await screen.findByRole("button", { name: "Propose a group session" }, WAIT));
    const picker = await screen.findByTestId("athlete-picker", {}, WAIT);
    await user.click(within(picker).getByRole("checkbox", { name: "Mia" }));
    const builder = screen.getByTestId("plan-builder");
    await user.click(within(builder).getByRole("radio", { name: "Mixed session" }));
    await user.type(within(builder).getByLabelText("Describe the session"), "rally");
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    await user.click(await screen.findByRole("button", { name: "Propose to 1 athlete" }, WAIT));
    expect(await screen.findByText(PROPOSE_NOT_FOUND, {}, WAIT)).toBeInTheDocument();
  });

  it("asks an unconfirmed account to confirm its email before proposing, keeping the plan", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValue(parsed());
    const { container } = render(<main><CoachScreen /></main>);
    await user.click(await screen.findByRole("button", { name: "Propose a group session" }, WAIT));
    const picker = await screen.findByTestId("athlete-picker", {}, WAIT);
    await user.click(within(picker).getByRole("checkbox", { name: "Mia" }));
    const builder = screen.getByTestId("plan-builder");
    await user.click(within(builder).getByRole("radio", { name: "Mixed session" }));
    await user.type(within(builder).getByLabelText("Describe the session"), "rally");
    await user.click(within(builder).getByRole("button", { name: "Build the plan" }));
    setFixtureEmailVerified(false);
    await user.click(await screen.findByRole("button", { name: "Propose to 1 athlete" }, WAIT));
    const gate = await screen.findByTestId("email-gate", {}, WAIT);
    expect(within(gate).getByRole("button", { name: /Resend/ })).toBeInTheDocument();
    // Still on the review, so nothing typed is lost.
    expect(screen.getByRole("button", { name: "Propose to 1 athlete" })).toBeInTheDocument();
    expect(screen.queryByTestId("proposal-notice")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});

describe("DigestScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/coach/digest");
    resetFixtureState();
  });

  it("shows each athlete's observations in AU with source and an info control, and says they are not warnings", async () => {
    setSearch("start=2026-10-05");
    const { container } = render(<main><DigestScreen /></main>);
    const entry = await screen.findByTestId("digest-entry", {}, WAIT);
    expect(getCoachDigest).toHaveBeenCalledWith("2026-10-05");
    expect(entry).toHaveTextContent("Mia");
    // Phase 7b (AC7b.13): the API's "Estimated" label is no longer printed; the unit and the info control are.
    expect(within(entry).getByText("AU")).toBeInTheDocument();
    expect(within(entry).getByRole("button", { name: /^About Mia: how it is worked out, what it rests on and source$/ })).toBeInTheDocument();
    expect(entry).not.toHaveTextContent(/(low|medium|high) confidence/i);
    expect(entry).toHaveTextContent("Reported");
    expect(within(entry).getByRole("list", { name: "Observations for Mia" })).toHaveTextContent(
      "Estimated weekly total about 41% above their average of the last 4 weeks",
    );
    expect(screen.getByTestId("digest-not-warnings")).toHaveTextContent(DIGEST_NOT_WARNINGS);
    // Only athletes who chose to be included and share Load: Mia opted in; Leo shares Load without it.
    // The paragraph under the title is gone (trim of 2026-12-03); one short line says what is listed.
    expect(screen.queryByText(/Changes in estimated load for athletes who chose to be included/)).toBeNull();
    expect(screen.getByText(/against each athlete's own history\. Fixed order, not ranked\./)).toBeInTheDocument();
    expect(screen.getAllByTestId("digest-entry")).toHaveLength(1);
    expect(document.body.textContent).not.toMatch(/Leo/);
    expect(screen.getByText(/Changes over 30%/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("has a calm empty state", async () => {
    setSearch(`start=${FIXTURE_EMPTY_WEEK_START}`);
    const { container } = render(<main><DigestScreen /></main>);
    expect(await screen.findByText("Nothing to list for this week.", {}, WAIT)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
