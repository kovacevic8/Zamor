/**
 * The log dock (docs/DESIGN.md section 16.17). The composer, the parse errors, the parse pause,
 * the clarification re-parse and the repeated-save handling were tests of the Today screen until
 * 2026-12-04; they moved here with the flow, with the same assertions (the review's title is an
 * `h2` in the panel, since the screen behind keeps its own `h1`).
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

const parseSession = vi.fn();
const createSession = vi.fn();
const listSessions = vi.fn();
const getSession = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };
let pathname = "/today";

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
  usePathname: () => pathname,
  useSearchParams: () => new URLSearchParams(),
}));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ADD_TO_BODY_LOAD, DECODE_TITLE, PARSE_PATH_MESSAGES } from "@/components/session/SessionReview";
import { SAME_AS_LAST_TIME_LABEL, SAME_AS_LAST_TIME_TEXT } from "@/components/today/ComposerChips";
import { LOG_LABEL, LOG_MAX_CHARS, LOG_TEXT_ID } from "@/components/today/LogComposer";
import { CLOSE_LOG_NAME, DRAFT_WAITING_LABEL, LOG_SESSION_LABEL, firstName, logGreeting } from "./copy";
import { LogDock } from "./LogDock";
import { LogDockProvider, useLogDockState, usePageReview } from "./LogDockProvider";
import {
  CLARIFICATION_TOO_LONG_MESSAGE,
  PARSE_FAILURE_MESSAGE,
  PARSE_PAUSED_NOTE,
  PARSE_RETRY_MESSAGE,
  ParseProblem,
  problemFrom,
} from "./useLogFlow";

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
const launcher = () => screen.getByTestId("log-launcher");
const panel = () => screen.getByTestId("log-dock");

/** The shell as the signed-in layout mounts it: a screen, then the dock, inside the provider. */
function Shell({ children }: { children?: React.ReactNode }) {
  return (
    <LogDockProvider>
      <main>{children ?? <h1>Some screen</h1>}</main>
      <LogDock />
    </LogDockProvider>
  );
}

/** Renders the shell and opens the dock from the launcher (unless the screen was opened at #log). */
function renderDock() {
  const utils = render(<Shell />);
  if (!screen.queryByTestId("log-dock")) fireEvent.click(launcher());
  return utils;
}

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

describe("log dock copy", () => {
  it("greets by first name and falls back to the composer's label", () => {
    expect(firstName("Ema Kovac")).toBe("Ema");
    expect(firstName("  ")).toBeNull();
    expect(firstName(null)).toBeNull();
    expect(logGreeting("Ema Kovac")).toBe("What did you do today, Ema?");
    expect(logGreeting(undefined)).toBe(LOG_LABEL);
    expect(LOG_SESSION_LABEL).toBe("Log a session");
    expect(DRAFT_WAITING_LABEL).toBe("Draft waiting");
  });
});

describe("LogDock: the launcher and the panel", () => {
  beforeEach(() => {
    parseSession.mockReset();
    createSession.mockReset();
    listSessions.mockReset().mockResolvedValue({ items: [], total: 0, limit: 5, offset: 0 });
    getSession.mockReset();
    router.push.mockReset();
    pathname = "/today";
    window.location.hash = "";
  });

  it("shows a launcher named 'Log a session' that opens the panel on the composer and says so", async () => {
    const user = userEvent.setup();
    const { container } = render(<Shell />);

    // Closed: only the launcher; the panel and its composer are not there yet.
    const button = screen.getByRole("button", { name: LOG_SESSION_LABEL });
    expect(button).toBe(launcher());
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).not.toHaveAccessibleDescription();
    expect(screen.queryByTestId("log-launcher-dot")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByLabelText("What did you do today?")).toBeNull();

    await user.click(button);
    const dialog = screen.getByRole("dialog", { name: LOG_SESSION_LABEL });
    expect(dialog).toBe(panel());
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(button).toHaveAttribute("aria-controls", dialog.id);
    // Phones (jsdom has no `lg` media): a modal sheet with its scrim.
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByTestId("log-dock-scrim")).toBeVisible();
    expect(document.body.style.overflow).toBe("hidden");
    // The composer: the greeting (no name known here), the box in focus, the chips, the date, one primary button.
    expect(within(dialog).getByRole("heading", { level: 2, name: LOG_LABEL })).toBeInTheDocument();
    expect(textarea()).toHaveFocus();
    expect(within(dialog).getByRole("button", { name: SAME_AS_LAST_TIME_LABEL })).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Parse" })).toBeDisabled();
    expect(container.querySelectorAll(`#${LOG_TEXT_ID}`)).toHaveLength(1);
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("greets the athlete by first name when it is known", async () => {
    render(
      <AthleteProvider>
        <Shell />
      </AthleteProvider>,
    );
    fireEvent.click(launcher());
    const greeting = await screen.findByTestId("log-greeting");
    await waitFor(() => expect(greeting.textContent).toMatch(/^What did you do today, \S+\?$/));
    // The text box keeps its own name.
    expect(screen.getByRole("textbox", { name: LOG_LABEL })).toBeInTheDocument();
  });

  it("closes with Escape, the close button, the scrim and the launcher, and gives focus back to the launcher", async () => {
    const user = userEvent.setup();
    render(<Shell />);

    await user.click(launcher());
    expect(textarea()).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(panel()).not.toBeVisible();
    expect(launcher()).toHaveAttribute("aria-expanded", "false");
    expect(launcher()).toHaveFocus();
    expect(document.body.style.overflow).toBe("");

    await user.click(launcher());
    expect(panel()).toBeVisible();
    await user.click(screen.getByRole("button", { name: CLOSE_LOG_NAME }));
    expect(panel()).not.toBeVisible();
    expect(launcher()).toHaveFocus();

    await user.click(launcher());
    fireEvent.click(screen.getByTestId("log-dock-scrim"));
    expect(panel()).not.toBeVisible();

    await user.click(launcher());
    expect(panel()).toBeVisible();
    await user.click(launcher());
    expect(panel()).not.toBeVisible();
  });

  it("keeps Tab inside the sheet on phones", async () => {
    const user = userEvent.setup();
    render(<Shell />);
    await user.click(launcher());

    const close = screen.getByRole("button", { name: CLOSE_LOG_NAME });
    close.focus();
    await user.tab({ shift: true });
    expect(panel().contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(close);
    // Forward from the last control wraps to the first (the close button).
    await user.tab();
    expect(close).toHaveFocus();
  });

  it("keeps typed text and a draft under review across closing, reopening and moving between screens", async () => {
    parseSession.mockResolvedValueOnce(success("run-1"));
    const user = userEvent.setup();
    const { rerender } = render(
      <Shell>
        <h1>Today</h1>
      </Shell>,
    );

    await user.click(launcher());
    fireEvent.change(textarea(), { target: { value: "45 min rallying" } });
    await user.keyboard("{Escape}");
    // Waiting: a dot and the words, never the colour alone.
    expect(screen.getByTestId("log-launcher-dot")).toBeInTheDocument();
    expect(launcher()).toHaveAccessibleName(LOG_SESSION_LABEL);
    expect(launcher()).toHaveAccessibleDescription(DRAFT_WAITING_LABEL);

    // Another screen under the same shell.
    pathname = "/trends";
    rerender(
      <Shell>
        <h1>Trends</h1>
      </Shell>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Trends" })).toBeInTheDocument();
    expect(launcher()).toHaveAccessibleDescription(DRAFT_WAITING_LABEL);
    await user.click(launcher());
    expect(textarea()).toHaveValue("45 min rallying");

    // The draft under review, with an edit, survives the same way.
    await user.click(screen.getByRole("button", { name: "Parse" }));
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    expect(panel()).toHaveAttribute("data-stage", "review");
    expect(panel()).toHaveClass("app-dock-panel-wide");
    fireEvent.change(screen.getByLabelText("Activity name"), { target: { value: "Rallying, edited" } });
    await user.click(screen.getByRole("button", { name: CLOSE_LOG_NAME }));
    expect(panel()).not.toBeVisible();
    expect(launcher()).toHaveAccessibleDescription(DRAFT_WAITING_LABEL);
    pathname = "/history";
    rerender(
      <Shell>
        <h1>History</h1>
      </Shell>,
    );
    await user.click(launcher());
    expect(screen.getByRole("heading", { level: 2, name: DECODE_TITLE })).toBeInTheDocument();
    expect(screen.getByLabelText("Activity name")).toHaveValue("Rallying, edited");
    // The screen behind keeps the page's only h1; the review is not a full-page decode screen.
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(document.querySelector("[data-decode]")).toBeNull();
    expect(parseSession).toHaveBeenCalledTimes(1);
  });

  it("after a save: opens the session, closes the panel and clears the text and the draft", async () => {
    parseSession.mockResolvedValueOnce(success("run-1"));
    createSession.mockResolvedValueOnce({ id: "session-1" });
    renderDock();

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/sessions/session-1"));
    await waitFor(() => expect(panel()).not.toBeVisible());
    expect(launcher()).not.toHaveAccessibleDescription(DRAFT_WAITING_LABEL);
    expect(screen.queryByTestId("log-launcher-dot")).toBeNull();
    expect(launcher()).toHaveFocus();

    await user.click(launcher());
    expect(screen.queryByRole("heading", { level: 2, name: DECODE_TITLE })).toBeNull();
    expect(textarea()).toHaveValue("");
    expect(textarea()).toHaveFocus();
    expect(createSession).toHaveBeenCalledTimes(1);
  });

  it("steps the launcher back while the listening screen is open and on a full-page review", () => {
    function Listening({ on }: { on: boolean }) {
      const { setListening } = useLogDockState();
      return (
        <button type="button" onClick={() => setListening(on)}>
          {on ? "listen" : "stop"}
        </button>
      );
    }
    function PageReview() {
      usePageReview(true);
      return <h1>Review the plan</h1>;
    }
    const { rerender } = render(
      <LogDockProvider>
        <Listening on />
        <Listening on={false} />
        <LogDock />
      </LogDockProvider>,
    );
    expect(launcher()).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "listen" }));
    expect(screen.queryByTestId("log-launcher")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "stop" }));
    expect(launcher()).toBeInTheDocument();

    rerender(
      <LogDockProvider>
        <PageReview />
        <LogDock />
      </LogDockProvider>,
    );
    expect(screen.queryByTestId("log-launcher")).toBeNull();
    rerender(
      <LogDockProvider>
        <h1>Plans</h1>
        <LogDock />
      </LogDockProvider>,
    );
    expect(launcher()).toBeInTheDocument();
  });
});

describe("LogDock: the logging flow (moved from the Today screen)", () => {
  beforeEach(() => {
    parseSession.mockReset();
    createSession.mockReset();
    listSessions.mockReset().mockResolvedValue({ items: [], total: 0, limit: 5, offset: 0 });
    getSession.mockReset();
    router.push.mockReset();
    pathname = "/today";
    window.location.hash = "";
  });

  it("offers the quick-log chips: Same as last time sends that text, a phrase chip inserts its words", async () => {
    const user = userEvent.setup();
    parseSession.mockResolvedValueOnce(success("run-1", "repeat"));
    renderDock();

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
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.repeat!);
  });

  it("says when the draft was matched from a saved phrase, and nothing when the model wrote it", async () => {
    parseSession.mockResolvedValueOnce(success("run-1", "vocabulary"));
    const { unmount } = renderDock();
    await typeAndParse("s2s");
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.vocabulary!);
    unmount();

    parseSession.mockResolvedValueOnce(success("run-2", "llm"));
    renderDock();
    await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    expect(screen.queryByTestId("parse-path")).not.toBeInTheDocument();
  });

  it("opens the dock and focuses the composer when a screen is opened at #log, and on a later hash change", async () => {
    window.location.hash = "#log";
    renderDock();
    expect(screen.getByTestId("log-dock")).toBeVisible();
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();

    (document.activeElement as HTMLElement | null)?.blur();
    window.location.hash = "";
    window.location.hash = "#log";
    act(() => {
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();

    // Closed, a later arrival at #log opens it again.
    await userEvent.setup().keyboard("{Escape}");
    expect(screen.getByTestId("log-dock")).not.toBeVisible();
    act(() => {
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(screen.getByTestId("log-dock")).toBeVisible();
    expect(document.getElementById(LOG_TEXT_ID)).toHaveFocus();
  });

  it("never shows a runtime error's message; the text stays in the box", async () => {
    parseSession.mockRejectedValueOnce(new TypeError("Cannot read properties of undefined (reading 'x')"));
    renderDock();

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
    renderDock();

    await typeAndParse("45 min rallying");

    expect(await screen.findByRole("alert")).toHaveTextContent("The session parser is temporarily unavailable.");
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("on the parse limit: shows the API message calmly, keeps the text and pauses Parse until Retry-After passes", async () => {
    parseSession.mockRejectedValueOnce(parseHourlyLimited(1)).mockResolvedValueOnce(success("run-after-wait"));
    const { container } = renderDock();

    await typeAndParse("45 min rallying");

    const note = await screen.findByText(PARSE_HOURLY_LIMIT_MESSAGE);
    expect(note).toHaveAttribute("role", "status");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(textarea()).toHaveValue("45 min rallying");
    const parse = screen.getByRole("button", { name: "Parse" });
    expect(parse).toBeDisabled();
    expect(parse).toHaveAccessibleDescription(PARSE_PAUSED_NOTE);
    // The text lives in React state only, so the note promises nothing beyond this open page.
    expect(PARSE_PAUSED_NOTE).toBe("Your text stays here. Parse turns back on by itself.");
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
    expect(await screen.findByRole("heading", { level: 2, name: DECODE_TITLE })).toBeInTheDocument();
    expect(parseSession).toHaveBeenLastCalledWith(
      expect.objectContaining({ text: "45 min rallying, then 20 min serves" }),
    );
  });

  it("on the parse limit without Retry-After: shows the message and leaves Parse on", async () => {
    parseSession.mockRejectedValueOnce(parseDailyLimited(null));
    renderDock();

    await typeAndParse("45 min rallying");

    expect(await screen.findByText(PARSE_DAILY_LIMIT_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByText(PARSE_PAUSED_NOTE)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parse" })).toBeEnabled();
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("a parse limit hit while answering a clarification keeps the draft saveable and pauses Parse", async () => {
    parseSession.mockResolvedValueOnce(success("run-1")).mockRejectedValueOnce(parseHourlyLimited(600));
    renderDock();

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    await user.click(screen.getByRole("button", { name: "Hitting" }));

    expect(await screen.findByText(PARSE_HOURLY_LIMIT_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: ADD_TO_BODY_LOAD })).toBeEnabled();
  });

  it("shows one plain line for a failure parse and never the parser's errors or raw output", async () => {
    parseSession.mockResolvedValueOnce(failure());
    renderDock();

    await typeAndParse("45 min rallying");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(PARSE_FAILURE_MESSAGE);
    // Phase 7: without a profile the example is the strength fallback, never a tennis line.
    expect(alert).toHaveTextContent("Full body strength, 60 min, moderate");
    expect(alert).not.toHaveTextContent("tennis");
    expect(screen.queryByText("Details")).not.toBeInTheDocument();
    expect(document.body.innerHTML).not.toContain("List should have at least 1 item");
    expect(document.body.innerHTML).not.toContain("marker_raw_output");
    expect(textarea()).toHaveValue("45 min rallying");
  });

  it("re-parses with the clarification line appended when there is room", async () => {
    parseSession.mockResolvedValueOnce(success("run-1")).mockResolvedValueOnce(success("run-2"));
    renderDock();

    const user = await typeAndParse("45 min rallying");
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
    await user.click(screen.getByRole("button", { name: "Hitting" }));

    expect(parseSession).toHaveBeenCalledTimes(2);
    expect(parseSession).toHaveBeenLastCalledWith(
      expect.objectContaining({ text: "45 min rallying\nClarification - What was this mostly? Hitting" }),
    );
  });

  it("does not re-parse past the length limit; says so and keeps the draft saveable", async () => {
    parseSession.mockResolvedValueOnce(success("run-1"));
    createSession.mockResolvedValueOnce({ id: "session-1" });
    renderDock();

    // Room for fewer characters than the clarification line needs.
    const nearLimit = "a".repeat(LOG_MAX_CHARS - 10);
    const user = await typeAndParse(nearLimit);
    await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });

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
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/sessions/session-1"));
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
      let releaseDetail: () => void = () => undefined;
      const held = new Promise<void>((resolve) => (releaseDetail = resolve));
      getSession.mockImplementation((id: string) => held.then(() => ({ id, parse_run_id: id === "saved-before" ? "run-1" : "run-0" })));
      renderDock();

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      expect(await screen.findByTestId("already-saved")).toHaveTextContent("This session has already been saved.");
      expect(screen.getByTestId("already-saved")).toHaveAttribute("role", "status");
      expect(screen.queryByRole("alert")).toBeNull();
      releaseDetail();
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/sessions/saved-before"));
      // Opening the stored session closes the dock and clears it, like a save.
      await waitFor(() => expect(screen.getByTestId("log-dock")).not.toBeVisible());
      expect(textarea()).toHaveValue("");
      expect(listSessions).toHaveBeenCalledWith(20, 0, { from: "2026-09-28", to: "2026-09-28" });
      expect(createSession).toHaveBeenCalledTimes(1);
    });

    it("goes to the history when the stored session can't be found", async () => {
      parseSession.mockResolvedValueOnce(success("run-1"));
      createSession.mockRejectedValueOnce(alreadyUsed());
      let releaseLookup: (page: unknown) => void = () => undefined;
      listSessions.mockImplementation((_limit: number, _offset: number, range?: { from?: string }) =>
        range?.from ? new Promise((resolve) => (releaseLookup = resolve)) : Promise.resolve({ items: [], total: 0, limit: 5, offset: 0 }),
      );
      renderDock();

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      // The message shows while the stored session is looked for (the lookup is held open here).
      expect(await screen.findByTestId("already-saved")).toHaveTextContent("This session has already been saved.");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(screen.getByRole("button", { name: new RegExp(ADD_TO_BODY_LOAD) })).toBeDisabled();
      releaseLookup({ items: [], total: 0, limit: 20, offset: 0 });
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/history"));
      expect(createSession).toHaveBeenCalledTimes(1);
      // The draft can't be sent a third time: the dock closes with the history opening and the
      // draft is gone from it (before 2026-12-04 the page was left with its button still busy).
      await waitFor(() => expect(screen.getByTestId("log-dock")).not.toBeVisible());
      expect(screen.queryByRole("button", { name: new RegExp(ADD_TO_BODY_LOAD) })).toBeNull();
      expect(screen.getByTestId("log-launcher")).not.toHaveAccessibleDescription(DRAFT_WAITING_LABEL);
      expect(textarea()).toHaveValue("");
    });

    it("shows parse_run_failed as a save error and stays on the draft", async () => {
      parseSession.mockResolvedValueOnce(success("run-1"));
      createSession.mockRejectedValueOnce(
        new ApiError({ status: 422, code: "parse_run_failed", message: "That text couldn't be read into a session, so it can't be saved from it. Please try again." }),
      );
      renderDock();

      const user = await typeAndParse("45 min rallying");
      await screen.findByRole("heading", { level: 2, name: DECODE_TITLE });
      await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

      expect(await screen.findByRole("alert")).toHaveTextContent("That text couldn't be read into a session");
      expect(router.push).not.toHaveBeenCalled();
      expect(screen.queryByTestId("already-saved")).toBeNull();
    });
  });
});
