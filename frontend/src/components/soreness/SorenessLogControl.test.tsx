import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { SorenessCreateResponse, SorenessEntry } from "@/lib/phase3/types";
import { runAxe } from "@/test/axe";
import { GUIDANCE_MESSAGE_FIXTURE, guidanceFor, sorenessRow } from "@/test/phase3Fixtures";
import { LOG_SORENESS_LABEL, SorenessLogControl, describeLogged, entryPlace, guidanceNow } from "./SorenessLogControl";

const NONE = guidanceFor([]);
const SEVERAL_DAYS = guidanceFor(["several_days"]);

const ENTRY: SorenessEntry = {
  ...sorenessRow({ id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c99", date: "2026-10-05", area: "knee", side: "left", severity: 2, kind: "pain", note: null }),
  guidance: NONE,
};

describe("SorenessLogControl", () => {
  it("is one button that opens the sheet; there is no log mode to switch on or off", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    const { container, rerender } = render(<SorenessLogControl onOpen={onOpen} lastLogged={null} />);
    const control = screen.getByTestId("soreness-log-control");
    expect(within(control).getAllByRole("button")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    // The button keeps its name after opening: nothing turns into "Cancel", and no "tap a region" hint.
    expect(screen.getByRole("button", { name: LOG_SORENESS_LABEL })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /cancel/i })).not.toBeInTheDocument();
    expect(control).not.toHaveTextContent(/tap/i);
    expect(screen.queryByTestId("soreness-logged")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    rerender(<SorenessLogControl onOpen={onOpen} lastLogged={null} disabled />);
    expect(screen.getByRole("button", { name: LOG_SORENESS_LABEL })).toBeDisabled();
  });

  it("confirms the entry by its body area and side", () => {
    expect(entryPlace(ENTRY)).toBe("Knee, left");
    expect(describeLogged(ENTRY)).toBe("Logged pain 2 of 10 for Knee, left.");
    expect(describeLogged({ ...ENTRY, side: "both", kind: "soreness", severity: 6 })).toBe("Logged soreness 6 of 10 for Knee, both sides.");
    expect(describeLogged({ ...ENTRY, side: null })).toBe("Logged pain 2 of 10 for Knee.");
    // An older row without an area falls back to its region's name.
    expect(entryPlace({ area_name: null, region_name: "Quadriceps", side: null })).toBe("Quadriceps");
    // The API's area name wins over the region name when both are there.
    expect(entryPlace({ area_name: "Thigh", region_name: "Quadriceps", side: "right" })).toBe("Thigh, right");

    render(<SorenessLogControl onOpen={vi.fn()} lastLogged={ENTRY} />);
    const logged = screen.getByTestId("soreness-logged");
    expect(logged).toHaveAttribute("role", "status");
    expect(logged.textContent).toBe("Logged pain 2 of 10 for Knee, left.");
  });

  it("prefers guidance_today, so a back-filled entry shows the guidance that applies now", () => {
    const created: SorenessCreateResponse = { ...ENTRY, guidance_today: SEVERAL_DAYS };
    expect(guidanceNow(created)).toBe(SEVERAL_DAYS);
    render(<SorenessLogControl onOpen={vi.fn()} lastLogged={created} />);
    const box = screen.getByTestId("guidance-box");
    expect(box).toHaveAttribute("role", "status");
    // The box is titled with the area and side the entry is about.
    expect(box.querySelector("p")?.textContent).toBe("Knee, left");
    expect(screen.getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(screen.getByTestId("guidance-reasons")).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Logged on 3 or more days this week."]);
  });

  it("falls back to the entry's own guidance when guidance_today is absent", () => {
    const shown = { ...ENTRY, guidance: SEVERAL_DAYS };
    expect(guidanceNow(shown)).toBe(SEVERAL_DAYS);
    const { rerender } = render(<SorenessLogControl onOpen={vi.fn()} lastLogged={shown} />);
    expect(screen.getByTestId("guidance-box")).toBeInTheDocument();
    rerender(<SorenessLogControl onOpen={vi.fn()} lastLogged={ENTRY} />);
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
  });

  it("shows no guidance when today's says no, even if the entry's date had it", () => {
    const created: SorenessCreateResponse = { ...ENTRY, guidance: SEVERAL_DAYS, guidance_today: NONE };
    render(<SorenessLogControl onOpen={vi.fn()} lastLogged={created} />);
    expect(screen.getByTestId("soreness-logged")).toHaveTextContent("Logged pain 2 of 10 for Knee, left.");
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
  });
});
