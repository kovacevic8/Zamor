import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING, withoutApprovedApiText } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { ApiError } from "@/lib/api/client";
import { askCoach, setCoachQAOptIn } from "@/lib/api/endpoints";
import { NOT_ENABLED_ERROR, OPT_IN_MINOR_LINE, OPT_IN_TEXT, UNAVAILABLE_ERROR } from "@/lib/ask/copy";
import { resetFixtureState, setFixtureCoachStatus } from "@/test/fixtureEndpoints";
import { ASK_TRIGGERS, COACH_FIXED_TEXTS, PHASE6_IDS } from "@/test/phase6Fixtures";
import { AskScreen, askErrorMessage } from "./AskScreen";
import { citationHref } from "./CitationChip";

function renderScreen() {
  return render(
    <main>
      <AskScreen />
    </main>,
  );
}

async function ask(user: ReturnType<typeof userEvent.setup>, question: string) {
  await user.clear(screen.getByLabelText("Your question"));
  await user.type(screen.getByLabelText("Your question"), question);
  await user.click(screen.getByRole("button", { name: "Ask" }));
  return screen.findByTestId("answer");
}

describe("AskScreen", () => {
  const setItem = vi.spyOn(Storage.prototype, "setItem");

  beforeEach(() => {
    resetNavigation();
    setPathname("/ask");
    resetFixtureState();
    setItem.mockClear();
  });

  afterEach(() => {
    // Questions and answers stay in the screen's state only: nothing reaches local or session storage.
    expect(setItem).not.toHaveBeenCalled();
  });

  it("starts with the opt-in: the disclosure, the line for under-18s and an off switch; no question box", async () => {
    const { container } = renderScreen();
    const optIn = await screen.findByTestId("ask-opt-in");
    expect(within(optIn).getByRole("heading", { name: "Turn on Ask Zamor" })).toBeInTheDocument();
    expect(within(optIn).getByText(OPT_IN_TEXT)).toBeInTheDocument();
    expect(within(optIn).getByTestId("ask-minor-line")).toHaveTextContent(OPT_IN_MINOR_LINE);
    // The scope paragraph is no longer on the screen (trim of 2026-12-03).
    expect(screen.queryByTestId("ask-scope")).toBeNull();
    expect(optIn.textContent).not.toMatch(/last 12 weeks/);
    const toggle = within(optIn).getByRole("switch", { name: "Ask Zamor" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    expect(toggle).toHaveTextContent("Off");
    expect(screen.queryByLabelText("Your question")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("turns on, asks a question and shows the answer with source chips linking to the session and the week", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.click(await screen.findByRole("switch", { name: "Ask Zamor" }));
    expect(setCoachQAOptIn).toHaveBeenCalledWith(true);
    const box = await screen.findByLabelText("Your question");
    expect(box).toHaveAttribute("maxlength", "300");
    expect(box).toHaveAttribute("autocomplete", "off");
    expect(screen.getByTestId("remaining-today")).toHaveTextContent("20 of 20 left today");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.type(box, "How was my week?");
    expect(screen.getByTestId("question-counter")).toHaveTextContent("16/300");
    const answer = await ask(user, "How was my week?");
    expect(answer).toHaveAttribute("data-status", "answered");
    expect(within(answer).getByRole("heading", { name: "Zamor's answer" })).toHaveFocus();
    expect(answer).toHaveTextContent("You askedHow was my week?");
    expect(answer).toHaveTextContent("Your weekly estimated load for the week of 5 Oct was 1,240 AU.");
    const chips = within(answer).getAllByTestId("citation-chip");
    expect(chips.map((chip) => chip.textContent)).toEqual([
      "Weekly estimated load (session RPE x minutes, AU) · week of Mon, 5 Oct 2026 ›",
      "Tennis session · Thu, 8 Oct 2026 ›",
      "Resting heart rate · Sat, 10 Oct 2026",
    ]);
    expect(chips[0]).toHaveAttribute("href", "/trends?start=2026-10-05");
    expect(chips[1]).toHaveAttribute("href", `/sessions/${PHASE6_IDS.citedSession}`);
    expect(chips[2]!.tagName).toBe("SPAN");
    expect(answer).toHaveTextContent("Written by AI from your log.");
    expect(screen.getByTestId("remaining-today")).toHaveTextContent("19 of 20 left today");
    expect(screen.getByLabelText("Your question")).toHaveValue("");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the crisis text prominently in calm colours, without chips", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    const { container } = renderScreen();
    await screen.findByLabelText("Your question");
    const answer = await ask(user, ASK_TRIGGERS.crisis);
    expect(answer).toHaveAttribute("data-redirect", "crisis");
    const crisis = within(answer).getByTestId("crisis-text");
    expect(crisis).toHaveTextContent(COACH_FIXED_TEXTS.crisis);
    expect(crisis.className).toMatch(/bg-primary-soft/);
    expect(crisis.className).not.toMatch(/error|red/);
    expect(within(answer).queryByTestId("citation-chip")).toBeNull();
    expect(within(answer).queryByText(/Written by AI/)).toBeNull();
    // Redirects are not counted.
    expect(screen.getByTestId("remaining-today")).toHaveTextContent("20 of 20 left today");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("makes the helpline numbers in the crisis text tappable, without changing the text", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    const { container } = renderScreen();
    await screen.findByLabelText("Your question");
    const crisis = within(await ask(user, ASK_TRIGGERS.crisis)).getByTestId("crisis-text");
    expect(crisis.textContent).toBe(COACH_FIXED_TEXTS.crisis);
    expect(within(crisis).getByRole("link", { name: "Call 988" })).toHaveAttribute("href", "tel:988");
    expect(within(crisis).getByRole("link", { name: "Text 988" })).toHaveAttribute("href", "sms:988");
    expect(within(crisis).getByRole("link", { name: "Call Samaritans on 116 123" })).toHaveAttribute("href", "tel:116123");
    expect(within(crisis).getAllByRole("link")).toHaveLength(3);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the wellbeing text like the crisis text: calm, prominent, verbatim, no chips, not counted", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    const { container } = renderScreen();
    await screen.findByLabelText("Your question");
    const answer = await ask(user, ASK_TRIGGERS.wellbeing);
    expect(answer).toHaveAttribute("data-status", "redirected");
    expect(answer).toHaveAttribute("data-redirect", "wellbeing");
    const wellbeing = within(answer).getByTestId("wellbeing-text");
    expect(wellbeing.textContent).toBe(COACH_FIXED_TEXTS.wellbeing);
    expect(wellbeing.className).toMatch(/bg-primary-soft/);
    expect(wellbeing.className).not.toMatch(/error|red/);
    expect(within(answer).queryByTestId("citation-chip")).toBeNull();
    expect(within(answer).queryByRole("link")).toBeNull();
    expect(within(answer).queryByText(/Written by AI/)).toBeNull();
    expect(screen.getByTestId("remaining-today")).toHaveTextContent("20 of 20 left today");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it.each([
    ["health", ASK_TRIGGERS.health, COACH_FIXED_TEXTS.health, "redirected"],
    ["injury prediction", ASK_TRIGGERS.injuryPrediction, COACH_FIXED_TEXTS.injury_prediction, "redirected"],
    ["not in data", ASK_TRIGGERS.notInData, COACH_FIXED_TEXTS.not_in_data, "not_in_data"],
    ["fallback", ASK_TRIGGERS.fallback, COACH_FIXED_TEXTS.fallback, "fallback"],
  ])("renders the %s text verbatim without chips", async (_name, question, text, status) => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    const { container } = renderScreen();
    await screen.findByLabelText("Your question");
    const answer = await ask(user, question);
    expect(answer).toHaveAttribute("data-status", status);
    expect(within(answer).getByTestId("answer-body")).toHaveTextContent(text);
    expect(within(answer).queryByTestId("citation-chip")).toBeNull();
    // The health redirect is the one exempt API string ("pain, injury or health questions"); the
    // athlete's own question (echoed under "You asked") is their words, not app copy.
    const shown = (container.textContent ?? "").split(question).join(" ");
    expect(withoutApprovedApiText(shown)).not.toMatch(BANNED_WORDING);
  });

  it("explains the daily limit, an unavailable provider and a question that is off", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true, remaining_today: 0, used_today: 20 });
    renderScreen();
    await screen.findByLabelText("Your question");
    expect(screen.getByTestId("remaining-today")).toHaveTextContent("No questions left today.");
    await user.type(screen.getByLabelText("Your question"), "How was my week?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You can ask Zamor 20 questions a day. You can ask again in about an hour.");

    // A crisis question is still answered past the limit.
    const answer = await ask(user, ASK_TRIGGERS.crisis);
    expect(within(answer).getByTestId("crisis-text")).toBeInTheDocument();
  });

  it("shows the unavailable message from a 503", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    renderScreen();
    await screen.findByLabelText("Your question");
    await user.type(screen.getByLabelText("Your question"), ASK_TRIGGERS.unavailable);
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(UNAVAILABLE_ERROR);
  });

  it("goes back to the opt-in when the API says Ask Zamor is off (409)", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    renderScreen();
    await screen.findByLabelText("Your question");
    vi.mocked(askCoach).mockRejectedValueOnce(new ApiError({ status: 409, code: "coach_qa_not_enabled", message: "Ask Zamor is off." }));
    await user.type(screen.getByLabelText("Your question"), "How was my week?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    const optIn = await screen.findByTestId("ask-opt-in");
    expect(within(optIn).getByRole("alert")).toHaveTextContent(NOT_ENABLED_ERROR);
  });

  it("asks for a question before sending, and can be turned off again", async () => {
    const user = userEvent.setup();
    setFixtureCoachStatus({ enabled: true });
    renderScreen();
    await screen.findByLabelText("Your question");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(screen.getByText("Write a question first.")).toBeInTheDocument();
    expect(askCoach).not.toHaveBeenCalled();

    const toggle = screen.getByRole("switch", { name: "Ask Zamor" });
    expect(toggle).toHaveAttribute("aria-checked", "true");
    await user.click(toggle);
    expect(setCoachQAOptIn).toHaveBeenCalledWith(false);
    expect(await screen.findByTestId("ask-opt-in")).toHaveTextContent("Ask Zamor is off. Nothing is sent to our AI provider.");
    expect(screen.queryByLabelText("Your question")).toBeNull();
  });

  it("maps errors and citation links", () => {
    expect(askErrorMessage(new Error("x"), 20)).toBe("Couldn't get an answer. Please try again.");
    expect(askErrorMessage(new ApiError({ status: 422, code: "validation_error", message: "x" }), 20)).toBe("Write a question of up to 300 characters.");
    expect(citationHref({ kind: "match", label: "Match", date: "2026-10-08", week_start: null, ref: PHASE6_IDS.citedSession })).toBe(
      `/sessions/${PHASE6_IDS.citedSession}`,
    );
    expect(citationHref({ kind: "wellness_week", label: "Check-ins", date: null, week_start: "2026-10-05", ref: "2026-10-05" })).toBe("/trends?start=2026-10-05");
    expect(citationHref({ kind: "session", label: "Session", date: null, week_start: null, ref: "../../evil" })).toBeNull();
    expect(citationHref({ kind: "week_summary", label: "Week", date: null, week_start: null, ref: "javascript:alert(1)" })).toBeNull();
    expect(citationHref({ kind: "analysis", label: "Pattern", date: null, week_start: null, ref: null })).toBeNull();
  });
});

describe("AskScreen and the network", () => {
  it("waits for the status before showing anything", async () => {
    resetFixtureState();
    renderScreen();
    expect(screen.getByRole("status", { name: "Checking Ask Zamor" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("ask-opt-in")).toBeInTheDocument());
  });
});
