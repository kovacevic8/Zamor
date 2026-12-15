import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { SessionDetail, SessionPatch } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const patchSession = vi.fn<(id: string, patch: SessionPatch) => Promise<SessionDetail>>();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  patchSession: (id: string, patch: SessionPatch) => patchSession(id, patch),
}));

import { DIFFERENTIAL_HEADING, DIFFERENTIAL_NOTE, DIFFERENTIAL_SAVE_ERROR } from "@/lib/session/context";
import { EFFORT_ANCHOR_LEGEND } from "@/lib/session/effort";
import { DifferentialEffort } from "./DifferentialEffort";

const NONE = { effort_legs: null, effort_upper_body: null, effort_breathing: null };

describe("DifferentialEffort (the athlete's own three ratings)", () => {
  beforeEach(() => {
    resetNavigation();
    patchSession.mockReset().mockResolvedValue({} as SessionDetail);
  });

  it("shows three optional 0 to 10 rows under the heading, with the note and the scale's anchors once", async () => {
    const { container } = render(
      <main>
        <DifferentialEffort sessionId="s-1" session={NONE} onChanged={vi.fn()} />
      </main>,
    );
    const section = screen.getByRole("region", { name: DIFFERENTIAL_HEADING });
    expect(within(section).getByTestId("differential-note")).toHaveTextContent(DIFFERENTIAL_NOTE);
    expect(DIFFERENTIAL_NOTE).toBe("For your own record; not used in any number.");
    const groups = within(section).getAllByRole("radiogroup");
    expect(groups.map((group) => group.getAttribute("aria-labelledby")).every(Boolean)).toBe(true);
    for (const name of ["Legs", "Upper body", "Breathing"]) {
      const group = within(section).getByRole("radiogroup", { name });
      expect(within(group).getAllByRole("radio").map((chip) => chip.textContent)).toEqual(["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]);
      // Nothing is chosen until the athlete chooses; the keyboard stop is the middle, not 0.
      expect(within(group).queryByRole("radio", { checked: true })).not.toBeInTheDocument();
      expect(within(group).getByRole("radio", { name: "5" })).toHaveAttribute("tabindex", "0");
    }
    expect(within(section).getAllByText(EFFORT_ANCHOR_LEGEND)).toHaveLength(1);
    expect(within(section).queryByRole("button", { name: /^Clear/ })).not.toBeInTheDocument();
    expect(section.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("saves one row with one tap through the session patch, then re-fetches", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<DifferentialEffort sessionId="s-1" session={NONE} onChanged={onChanged} />);
    await user.click(within(screen.getByRole("radiogroup", { name: "Legs" })).getByRole("radio", { name: "7" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(patchSession).toHaveBeenCalledTimes(1);
    expect(patchSession).toHaveBeenCalledWith("s-1", { effort_legs: 7 });
  });

  it("shows a stored rating by its chip and in words, and clears it with an explicit null", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<DifferentialEffort sessionId="s-1" session={{ effort_legs: 7, effort_upper_body: 4.5, effort_breathing: null }} onChanged={onChanged} />);
    const legs = screen.getByTestId("differential-effort_legs");
    expect(within(legs).getByRole("radio", { name: "7" })).toBeChecked();
    expect(legs).toHaveTextContent("7 of 10");
    // A half value (entered elsewhere) has no chip; it is still shown in words.
    const upper = screen.getByTestId("differential-effort_upper_body");
    expect(within(upper).queryByRole("radio", { checked: true })).not.toBeInTheDocument();
    expect(upper).toHaveTextContent("4.5 of 10");
    expect(screen.queryByRole("button", { name: "Clear breathing rating" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear upper body rating" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(patchSession).toHaveBeenCalledWith("s-1", { effort_upper_body: null });
  });

  it("sends nothing when the stored value is tapped again", async () => {
    const user = userEvent.setup();
    render(<DifferentialEffort sessionId="s-1" session={{ ...NONE, effort_breathing: 3 }} onChanged={vi.fn()} />);
    await user.click(within(screen.getByRole("radiogroup", { name: "Breathing" })).getByRole("radio", { name: "3" }));
    expect(patchSession).not.toHaveBeenCalled();
  });

  it("keeps the keyboard in the row: arrows move and save, one request after another", async () => {
    const user = userEvent.setup();
    render(<DifferentialEffort sessionId="s-1" session={NONE} onChanged={vi.fn()} />);
    const group = screen.getByRole("radiogroup", { name: "Breathing" });
    within(group).getByRole("radio", { name: "5" }).focus();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(within(group).getByRole("radio", { name: "7" })).toHaveFocus();
    await vi.waitFor(() => expect(patchSession).toHaveBeenCalledTimes(2));
    expect(patchSession.mock.calls.map(([, patch]) => patch)).toEqual([{ effort_breathing: 6 }, { effort_breathing: 7 }]);
  });

  it("says when a save failed and goes back to the stored value", async () => {
    const user = userEvent.setup();
    patchSession.mockRejectedValueOnce(new Error("offline"));
    const onChanged = vi.fn();
    render(<DifferentialEffort sessionId="s-1" session={NONE} onChanged={onChanged} />);
    const group = screen.getByRole("radiogroup", { name: "Legs" });
    await user.click(within(group).getByRole("radio", { name: "9" }));
    expect(await screen.findByText(DIFFERENTIAL_SAVE_ERROR)).toBeInTheDocument();
    await vi.waitFor(() => expect(within(group).queryByRole("radio", { checked: true })).not.toBeInTheDocument());
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("shows the API's own message for a refused save", async () => {
    const user = userEvent.setup();
    patchSession.mockRejectedValueOnce(new ApiError({ status: 422, code: "validation_error", message: "Effort goes from 0 to 10." }));
    render(<DifferentialEffort sessionId="s-1" session={NONE} onChanged={vi.fn()} />);
    await user.click(within(screen.getByRole("radiogroup", { name: "Legs" })).getByRole("radio", { name: "2" }));
    expect(await screen.findByText("Effort goes from 0 to 10.")).toBeInTheDocument();
  });
});
