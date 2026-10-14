import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, toApiError } from "@/lib/api/client";
import type { ParseResponse, ParsedSession } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import {
  PARSE_DAILY_LIMIT_MESSAGE,
  PARSE_HOURLY_LIMIT_MESSAGE,
  parseDailyLimited,
  parseHourlyLimited,
} from "@/test/rateLimitFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { LOG_MAX_CHARS } from "./LogComposer";

const parseSession = vi.fn();
const createSession = vi.fn();
const listSessions = vi.fn();
const getSession = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  DEFAULT_PAGE_SIZE: 20,
  parseSession: (...args: unknown[]) => parseSession(...args),
  createSession: (...args: unknown[]) => createSession(...args),
  listSessions: (...args: unknown[]) => listSessions(...args),
  getSession: (...args: unknown[]) => getSession(...args),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/today",
  useSearchParams: () => new URLSearchParams(),
}));

import { ADD_TO_BODY_LOAD, DECODE_TITLE, PARSE_PATH_MESSAGES } from "@/components/session/SessionReview";
import { CHECKIN_HEADING } from "./CheckinCard";
import { SAME_AS_LAST_TIME_LABEL, SAME_AS_LAST_TIME_TEXT } from "./ComposerChips";
import { LOG_TEXT_ID } from "./LogComposer";
import {
  CLARIFICATION_TOO_LONG_MESSAGE,
  PARSE_FAILURE_MESSAGE,
  PARSE_PAUSED_NOTE,
  PARSE_RETRY_MESSAGE,
  ParseProblem,
  TODAY_TITLE,
  WEEK_HEADING,
  TodayScreen,
  problemFrom,
} from "./TodayScreen";

const draft: ParsedSession = {
  sport: "tennis",
  session_date: "2026-09-28",
  duration_min: 45,
  session_rpe: null,
  surface: null,
  activities: [
    {
      name_raw: "45 min rallying",
      canonical_id: null,
      kind: "sport_drill",
      duration_min: 45,
      sets: null,
      reps: null,
      load_kg: null,
      count: null,
      count_unit: null,
      intensity: null,
      rpe: null,
      side: null,
      confidence: 0.4,
      source: "reported",
      assumptions: [],
    },
  ],
  clarification: {
    question: "What was this mostly?",
    options: ["Hitting", "Fitness", "Mixed"],
    activity_index: 0,
    reason: "The mix decides which movement patterns apply.",
  },
  overall_confidence: 0.4,
  notes: null,
};

function success(parseRunId = "run-1", path: ParseResponse["path"] = "llm"): ParseResponse {
  return {
    parse_run_id: parseRunId,
    status: "success",
    draft,
    failure: null,
    attempts: 1,
    prompt_version: "1.0.1",
    kb_version: "0.1.0",
    path,
  };
}

const RAW_TEXT = '{"sport": "tennis", "activities": [], "marker_raw_output": 1';

function failure(): ParseResponse {
  return {
    parse_run_id: "run-2",
    status: "failure",
    draft: null,
    failure: { raw_text: RAW_TEXT, errors: ["activities: List should have at least 1 item"] },
    attempts: 2,
    prompt_version: "1.0.1",
    kb_version: "0.1.0",
    path: "llm",
  };
}

const textarea = () => screen.getByLabelText("What did you do today?");

async function typeAndParse(text: string) {
  const user = userEvent.setup();
  fireEvent.change(textarea(), { target: { value: text } });
  await user.click(screen.getByRole("button", { name: "Parse" }));
  return user;
}

describe("problemFrom", () => {
  it("shows the message of parser_unavailable and validation errors only", () => {
    const unavailable = new ApiError({
      status: 503,
      code: "parser_unavailable",
      message: "The session parser is temporarily unavailable. Your text was not saved; please try again shortly.",
    });
    expect(problemFrom(unavailable).message).toBe(unavailable.message);

    // A 422 list as it arrives from the API: the athlete sees plain wording, never Pydantic's.
    const validation = toApiError(422, {
      detail: [{ loc: ["body", "text"], msg: "String should have at most 4000 characters", type: "string_too_long" }],
    });
    expect(problemFrom(validation).message).toBe("The description can be at most 4000 characters.");
  });

  it("falls back to the retry copy for other API errors, runtime errors and unknown objects", () => {
    const server = new ApiError({ status: 500, code: "http_error", message: "Internal Server Error" });
    expect(problemFrom(server).message).toBe(PARSE_RETRY_MESSAGE);
    expect(problemFrom(new ApiError({ status: 0, code: "network_error", message: "offline" })).message).toBe(
      PARSE_RETRY_MESSAGE,
    );
    expect(problemFrom(new TypeError("Cannot read properties of undefined (reading 'draft')")).message).toBe(
      PARSE_RETRY_MESSAGE,
    );
    expect(problemFrom({ message: "not for the screen" }).message).toBe(PARSE_RETRY_MESSAGE);
    expect(problemFrom("a string").message).toBe(PARSE_RETRY_MESSAGE);
    expect(problemFrom(undefined).message).toBe(PARSE_RETRY_MESSAGE);
  });

  it("shows the parse limit's message and carries its Retry-After", () => {
    const hourly = problemFrom(parseHourlyLimited(720));
    expect(hourly.message).toBe(PARSE_HOURLY_LIMIT_MESSAGE);
    expect(hourly.retryAfter).toBe(720);
    expect(hourly.rateLimited).toBe(true);

    const noHeader = problemFrom(parseDailyLimited(null));
    expect(noHeader.message).toBe(PARSE_DAILY_LIMIT_MESSAGE);
    expect(noHeader.rateLimited).toBe(false);

    expect(problemFrom(new ApiError({ status: 503, code: "parser_unavailable", message: "x", retryAfter: 30 })).rateLimited).toBe(
      false,
    );
  });

  it("passes our own ParseProblem through unchanged", () => {
    const problem = new ParseProblem(PARSE_FAILURE_MESSAGE);
    expect(problemFrom(problem)).toBe(problem);
    expect(problemFrom(problem).message).toBe(PARSE_FAILURE_MESSAGE);
  });
});

describe("TodayScreen", () => {
  beforeEach(() => {
    parseSession.mockReset();
    createSession.mockReset();
    listSessions.mockReset().mockResolvedValue({ items: [], total: 0, limit: 5, offset: 0 });
    getSession.mockReset();
    router.push.mockReset();
    window.location.hash = "";
  });

  it("is titled 'Today' with the date, the composer first, then 'Your body this week' with its Simple / Detailed toggle", async () => {
    render(<TodayScreen />);

    expect(screen.getByRole("heading", { level: 1, name: TODAY_TITLE })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: WEEK_HEADING })).toBeInTheDocument();
    expect(screen.getByRole("tablist", { name: "View" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "What did you do today?" })).toBeInTheDocument();
    expect(textarea()).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parse" })).toBeDisabled();
    // The week's numbers arrive without blocking the composer.
    expect(await screen.findByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Regions at a glance" })).toBeInTheDocument();
    // Logging is the primary action: the composer is the first section, the week and the
    // check-in follow (on small screens the check-in is shown second through CSS order).
    const headings = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(headings[0]).toBe("What did you do today?");
    expect(headings.indexOf("What did you do today?")).toBeLessThan(headings.indexOf(WEEK_HEADING));
    expect(headings).toContain(CHECKIN_HEADING);
    expect(screen.getByTestId("checkin-card").parentElement?.className).toContain("order-2");
  });

  it("offers the quick-log chips: Same as last time sends that text, a phrase chip inserts its words", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValueOnce(success("run-1", "repeat"));
    render(<TodayScreen />);

    // The three most recent saved phrases come from GET /vocabulary.
    const phraseChip = await screen.findByRole("button", { name: "Insert “red ball footwork”" });
    expect(screen.getByRole("button", { name: "Insert “s2s”" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Insert “nordics”" })).toBeInTheDocument();
    await user.click(phraseChip);
    expect(textarea()).toHaveValue("red ball footwork");
    await user.click(screen.getByRole("button", { name: "Insert “s2s”" }));
    expect(textarea()).toHaveValue("red ball footwork s2s");

    await user.click(screen.getByRole("button", { name: SAME_AS_LAST_TIME_LABEL }));
    expect(parseSession).toHaveBeenCalledWith(expect.objectContaining({ text: SAME_AS_LAST_TIME_TEXT }));
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.repeat!);
  });

  it("says when the draft was matched from a saved phrase, and nothing when the model wrote it", async () => {
    parseSession.mockResolvedValueOnce(success("run-1", "vocabulary"));
    const { unmount } = render(<TodayScreen />);
    await typeAndParse("s2s");
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.vocabulary!);
    unmount();

    parseSession.mockResolvedValueOnce(success("run-2", "llm"));
    render(<TodayScreen />);
    await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
    expect(screen.queryByTestId("parse-path")).not.toBeInTheDocument();
  });

  it("focuses the composer when opened at #log (the nav's + button) and on a later hash change", async () => {
    window.location.hash = "#log";
    render(<TodayScreen />);
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();

    (document.activeElement as HTMLElement | null)?.blur();
    window.location.hash = "";
    window.location.hash = "#log";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();
  });

  it("never shows a runtime error's message; the text stays in the box", async () => {
    parseSession.mockRejectedValueOnce(new TypeError("Cannot read properties of undefined (reading 'x')"));
    render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(PARSE_RETRY_MESSAGE);
    expect(alert).not.toHaveTextContent("Cannot read properties");
    expect(textarea()).toHaveValue("45 min rallying");
    expect(screen.getByRole("button", { name: "Parse" })).toBeEnabled();
  });

  it("shows the server's message for parser_unavailable", async () => {
    parseSession.mockRejectedValueOnce(
      new ApiError({ status: 503, code: "parser_unavailable", message: "The session parser is temporarily unavailable." }),
    );
    render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    expect(await screen.findByRole("alert")).toHaveTextContent("The session parser is temporarily unavailable.");
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("on the parse limit: shows the API message calmly, keeps the text and pauses Parse until Retry-After passes", async () => {
    parseSession.mockRejectedValueOnce(parseHourlyLimited(1)).mockResolvedValueOnce(success("run-after-wait"));
    const { container } = render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    const note = await screen.findByText(PARSE_HOURLY_LIMIT_MESSAGE);
    expect(note).toHaveAttribute("role", "status");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(textarea()).toHaveValue("45 min rallying");
    const parse = screen.getByRole("button", { name: "Parse" });
    expect(parse).toBeDisabled();
    expect(parse).toHaveAccessibleDescription(PARSE_PAUSED_NOTE);
    // The text lives in React state only, so the note promises nothing beyond this open page.
    expect(PARSE_PAUSED_NOTE).toBe(
      "Your text stays in this box while this page is open. Parse turns back on by itself once the wait is over.",
    );
    expect(screen.getByRole("button", { name: SAME_AS_LAST_TIME_LABEL })).toBeDisabled();
    // The box stays editable while Parse waits.
    fireEvent.change(textarea(), { target: { value: "45 min rallying, then 20 min serves" } });
    expect(textarea()).toHaveValue("45 min rallying, then 20 min serves");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    await waitFor(() => expect(screen.getByRole("button", { name: "Parse" })).toBeEnabled(), { timeout: 3000 });
    expect(screen.queryByText(PARSE_HOURLY_LIMIT_MESSAGE)).not.toBeInTheDocument();
    expect(screen.queryByText(PARSE_PAUSED_NOTE)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: SAME_AS_LAST_TIME_LABEL })).toBeEnabled();

    await userEvent.setup().click(screen.getByRole("button", { name: "Parse" }));
    expect(await screen.findByRole("heading", { level: 1, name: DECODE_TITLE })).toBeInTheDocument();
    expect(parseSession).toHaveBeenLastCalledWith(
      expect.objectContaining({ text: "45 min rallying, then 20 min serves" }),
    );
  });

  it("on the parse limit without Retry-After: shows the message and leaves Parse on", async () => {
    parseSession.mockRejectedValueOnce(parseDailyLimited(null));
    render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    expect(await screen.findByText(PARSE_DAILY_LIMIT_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByText(PARSE_PAUSED_NOTE)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parse" })).toBeEnabled();
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("a parse limit hit while answering a clarification keeps the draft saveable and pauses Parse", async () => {
    parseSession.mockResolvedValueOnce(success("run-1")).mockRejectedValueOnce(parseHourlyLimited(600));
    render(<TodayScreen />);

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
    await user.click(screen.getByRole("button", { name: "Hitting" }));

    expect(await screen.findByText(PARSE_HOURLY_LIMIT_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: ADD_TO_BODY_LOAD })).toBeEnabled();
  });

  it("shows one plain line for a failure parse and never the parser's errors or raw output", async () => {
    parseSession.mockResolvedValueOnce(failure());
    render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(PARSE_FAILURE_MESSAGE);
    expect(alert).toHaveTextContent("60 min tennis, felt hard");
    expect(screen.queryByText("Details")).not.toBeInTheDocument();
    expect(document.body.innerHTML).not.toContain("List should have at least 1 item");
    expect(document.body.innerHTML).not.toContain("marker_raw_output");
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("re-parses with the clarification line appended when there is room", async () => {
    parseSession.mockResolvedValueOnce(success("run-1")).mockResolvedValueOnce(success("run-2"));
    render(<TodayScreen />);

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
    await user.click(screen.getByRole("button", { name: "Hitting" }));

    expect(parseSession).toHaveBeenCalledTimes(2);
    expect(parseSession).toHaveBeenLastCalledWith(
      expect.objectContaining({ text: "45 min rallying\nClarification - What was this mostly? Hitting" }),
    );
  });

  it("does not re-parse past the length limit; says so and keeps the draft saveable", async () => {
    parseSession.mockResolvedValueOnce(success("run-1"));
    createSession.mockResolvedValueOnce({ id: "session-1" });
    render(<TodayScreen />);

    // Room for fewer characters than the clarification line needs.
    const nearLimit = "a".repeat(LOG_MAX_CHARS - 10);
    const user = await typeAndParse(nearLimit);
    await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });

    const hitting = screen.getByRole("button", { name: "Hitting" });
    await user.click(hitting);

    expect(parseSession).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("alert")).toHaveTextContent(CLARIFICATION_TOO_LONG_MESSAGE);
    expect(hitting).toHaveAttribute("aria-pressed", "false");
    expect(hitting).toBeEnabled();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

    expect(createSession).toHaveBeenCalledTimes(1);
    expect(createSession.mock.calls[0]![0]).toMatchObject({
      original_text: nearLimit,
      parse_run_id: "run-1",
    });
    expect(router.push).toHaveBeenCalledWith("/sessions/session-1");
  });

  describe("a repeated save (409 parse_run_already_used)", () => {
    const alreadyUsed = () =>
      new ApiError({ status: 409, code: "parse_run_already_used", message: "This session has already been saved." });
    const stored = (id: string, created_at: string) => ({
      id,
      session_date: "2026-09-28",
      sport: "tennis",
      duration_min: 45,
      session_rpe: null,
      surface: null,
      activity_count: 1,
      match_count: 0,
      overall_confidence: 0.4,
      source: "reported",
      created_at,
      wearable_linked: false,
    });

    it("says it was already saved and opens the stored session, without saving again", async () => {
      parseSession.mockResolvedValueOnce(success("run-1"));
      createSession.mockRejectedValueOnce(alreadyUsed());
      const sessions = [stored("other", "2026-09-28T12:00:00Z"), stored("saved-before", "2026-09-28T10:00:00Z")];
      // RecentSessions reads the list too; the lookup asks for the draft's day.
      listSessions.mockImplementation((_limit: number, _offset: number, range?: { from?: string }) =>
        Promise.resolve(range?.from ? { items: sessions, total: 2, limit: 20, offset: 0 } : { items: [], total: 0, limit: 5, offset: 0 }),
      );
      getSession.mockImplementation((id: string) => Promise.resolve({ id, parse_run_id: id === "saved-before" ? "run-1" : "run-0" }));
      render(<TodayScreen />);

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      expect(await screen.findByTestId("already-saved")).toHaveTextContent("This session has already been saved.");
      expect(screen.getByTestId("already-saved")).toHaveAttribute("role", "status");
      expect(screen.queryByRole("alert")).toBeNull();
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/sessions/saved-before"));
      expect(listSessions).toHaveBeenCalledWith(20, 0, { from: "2026-09-28", to: "2026-09-28" });
      expect(createSession).toHaveBeenCalledTimes(1);
    });

    it("goes to the history when the stored session can't be found", async () => {
      parseSession.mockResolvedValueOnce(success("run-1"));
      createSession.mockRejectedValueOnce(alreadyUsed());
      render(<TodayScreen />);

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/history"));
      expect(screen.getByTestId("already-saved")).toHaveTextContent("This session has already been saved.");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(createSession).toHaveBeenCalledTimes(1);
      // Still busy: the draft can't be sent a third time while the history opens.
      expect(screen.getByRole("button", { name: new RegExp(ADD_TO_BODY_LOAD) })).toBeDisabled();
    });

    it("shows parse_run_failed as a save error and stays on the draft", async () => {
      parseSession.mockResolvedValueOnce(success("run-1"));
      createSession.mockRejectedValueOnce(
        new ApiError({ status: 422, code: "parse_run_failed", message: "That text couldn't be read into a session, so it can't be saved from it. Please try again." }),
      );
      render(<TodayScreen />);

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 1, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      expect(await screen.findByRole("alert")).toHaveTextContent("That text couldn't be read into a session");
      expect(router.push).not.toHaveBeenCalled();
      expect(screen.queryByTestId("already-saved")).toBeNull();
    });
  });
});
