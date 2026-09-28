import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { ParseResponse, ParsedSession } from "@/lib/api/types";
import { LOG_MAX_CHARS } from "./LogComposer";

const parseSession = vi.fn();
const createSession = vi.fn();
const listSessions = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", () => ({
  DEFAULT_PAGE_SIZE: 20,
  parseSession: (...args: unknown[]) => parseSession(...args),
  createSession: (...args: unknown[]) => createSession(...args),
  listSessions: (...args: unknown[]) => listSessions(...args),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/today",
}));

import {
  CLARIFICATION_TOO_LONG_MESSAGE,
  PARSE_FAILURE_MESSAGE,
  PARSE_RETRY_MESSAGE,
  ParseProblem,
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

function success(parseRunId = "run-1"): ParseResponse {
  return {
    parse_run_id: parseRunId,
    status: "success",
    draft,
    failure: null,
    attempts: 1,
    prompt_version: "1.0.1",
    kb_version: "0.1.0",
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

    const validation = new ApiError({
      status: 422,
      code: "validation_error",
      message: "String should have at most 4000 characters",
    });
    expect(problemFrom(validation).message).toBe("String should have at most 4000 characters");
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

  it("passes our own ParseProblem through with its details", () => {
    const problem = new ParseProblem(PARSE_FAILURE_MESSAGE, ["activities: List should have at least 1 item"]);
    expect(problemFrom(problem)).toBe(problem);
    expect(problemFrom(problem).details).toEqual(["activities: List should have at least 1 item"]);
  });
});

describe("TodayScreen", () => {
  beforeEach(() => {
    parseSession.mockReset();
    createSession.mockReset();
    listSessions.mockReset().mockResolvedValue({ items: [], total: 0, limit: 5, offset: 0 });
    router.push.mockReset();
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

  it("shows the structure message with details for a failure parse and never the raw output", async () => {
    parseSession.mockResolvedValueOnce(failure());
    render(<TodayScreen />);

    await typeAndParse("45 min rallying");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(PARSE_FAILURE_MESSAGE);
    expect(within(alert).getByText("activities: List should have at least 1 item")).toBeInTheDocument();
    expect(document.body.innerHTML).not.toContain("marker_raw_output");
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("re-parses with the clarification line appended when there is room", async () => {
    parseSession.mockResolvedValueOnce(success("run-1")).mockResolvedValueOnce(success("run-2"));
    render(<TodayScreen />);

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 1, name: "Review your session" });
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
    await screen.findByRole("heading", { level: 1, name: "Review your session" });

    const hitting = screen.getByRole("button", { name: "Hitting" });
    await user.click(hitting);

    expect(parseSession).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("alert")).toHaveTextContent(CLARIFICATION_TOO_LONG_MESSAGE);
    expect(hitting).toHaveAttribute("aria-pressed", "false");
    expect(hitting).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Save session" }));

    expect(createSession).toHaveBeenCalledTimes(1);
    expect(createSession.mock.calls[0]![0]).toMatchObject({
      original_text: nearLimit,
      parse_run_id: "run-1",
    });
    expect(router.push).toHaveBeenCalledWith("/sessions/session-1");
  });
});
