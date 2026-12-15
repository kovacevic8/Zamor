import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { markRestDay, unmarkRestDay } from "@/lib/api/endpoints";
import type { DailyLoad } from "@/lib/api/types";
import { DAYS_WITHOUT_SESSION_HEADING, REST_DAY_ERROR } from "@/lib/load/coverage";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { runAxe } from "@/test/axe";
import { navigationMock } from "@/test/navigation";
import { RestDayControls } from "./RestDayControls";

vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
vi.mock("next/navigation", () => navigationMock);

function day(date: string, state: DailyLoad["state"]): DailyLoad {
  const logged = state === "logged";
  return { date, session_rpe_load: logged ? 300 : 0, sessions: logged ? 1 : 0, logged, state };
}

const DAYS: DailyLoad[] = [
  day("2026-10-05", "logged"),
  day("2026-10-06", "rest"),
  day("2026-10-07", "logged"),
  day("2026-10-08", "not_logged"),
  day("2026-10-09", "upcoming"),
  day("2026-10-10", "upcoming"),
  day("2026-10-11", "upcoming"),
];

describe("RestDayControls", () => {
  beforeEach(() => {
    resetFixtureState();
  });

  it("lists only the elapsed days without a session, each with its state in words and one control", () => {
    render(<RestDayControls week={{ days: DAYS }} onChanged={vi.fn()} />);
    const section = screen.getByRole("region", { name: DAYS_WITHOUT_SESSION_HEADING });
    expect(within(section).getAllByRole("listitem")).toHaveLength(2);
    expect(within(section).getByText(/Rest day$/)).toBeInTheDocument();
    expect(within(section).getByText(/Not logged$/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove rest day: Tue 6 Oct" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark as rest day: Thu 8 Oct" })).toBeInTheDocument();
    // nothing is offered on a logged day or a day still to come
    expect(screen.queryByRole("button", { name: /Mon 5 Oct|Fri 9 Oct/ })).not.toBeInTheDocument();
    // No hint sentence under the controls (2026-12-03).
    expect(section.querySelector("p")).toBeNull();
    expect(screen.queryByText(/both add 0 AU/)).not.toBeInTheDocument();
  });

  it("marks a day not logged as a rest day and asks the screen to fetch the week again", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<RestDayControls week={{ days: DAYS }} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Mark as rest day: Thu 8 Oct" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(markRestDay).toHaveBeenCalledWith("2026-10-08");
    expect(unmarkRestDay).not.toHaveBeenCalled();
  });

  it("removes a rest-day mark", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<RestDayControls week={{ days: DAYS }} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Remove rest day: Tue 6 Oct" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(unmarkRestDay).toHaveBeenCalledWith("2026-10-06");
  });

  it("says so when saving fails, and does not refetch", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    vi.mocked(markRestDay).mockRejectedValueOnce(new ApiError({ status: 500, code: "server_error", message: "x" }));
    render(<RestDayControls week={{ days: DAYS }} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Mark as rest day: Thu 8 Oct" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(REST_DAY_ERROR);
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("renders nothing when every elapsed day has a session, or when the view carries no day states", () => {
    const full = DAYS.map((entry) => (entry.state === "upcoming" ? entry : day(entry.date, "logged")));
    const { container, rerender } = render(<RestDayControls week={{ days: full }} onChanged={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<RestDayControls week={{ days: DAYS.map((entry) => ({ ...entry, state: null })) }} onChanged={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<RestDayControls week={{ days: DAYS }} onChanged={vi.fn()} />);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
