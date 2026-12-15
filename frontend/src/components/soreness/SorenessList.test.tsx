import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { SorenessEntry } from "@/lib/phase3/types";
import { runAxe } from "@/test/axe";
import { BODY_AREAS_FIXTURE, guidanceFor, sorenessRow } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";
import { NO_SORENESS_ENTRIES, SorenessList, deleteEntryLabel, describeAnswers } from "./SorenessList";

function entry(seed: Parameters<typeof sorenessRow>[0]): SorenessEntry {
  return { ...sorenessRow(seed), guidance: guidanceFor([]) };
}

const KNEE_LEFT = entry({ id: "e1", date: "2026-10-09", area: "knee", side: "left", severity: 6, kind: "pain", participation: "reduced", flags: ["swelling", "sudden_onset"], note: "Landing from a jump" });
const BACK = entry({ id: "e2", date: "2026-10-08", area: "lumbosacral", side: "centre", severity: 3, kind: "soreness", participation: "none", note: null });
const OLD_ROW = entry({ id: "e3", date: "2026-10-10", region_id: "quadriceps", severity: 5, kind: "soreness", note: null });
const BOTH = entry({ id: "e4", date: "2026-10-08", area: "ankle", side: "both", severity: 2, kind: "pain", participation: "could_not_train", flags: ["hurts_to_walk"], note: null });
const ITEMS = [BACK, KNEE_LEFT, OLD_ROW, BOTH];
const LABEL = "Soreness and pain, last 14 days";

describe("SorenessList", () => {
  it("lists entries newest first with area and side, the training answer and the ticks in the API's labels", async () => {
    const { container } = render(<SorenessList items={ITEMS} options={BODY_AREAS_FIXTURE} label={LABEL} onDelete={vi.fn()} />);
    const list = screen.getByRole("list", { name: LABEL });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((row) => row.getAttribute("data-area-id"))).toEqual(["thigh", "knee", "ankle", "lumbosacral"]);
    // An old row (a load region only) shows under the area its region maps to, with no side.
    expect(rows[0]).toHaveTextContent("Sat 10 Oct · Thigh");
    expect(rows[0]).toHaveTextContent(/Soreness · 5 of 10Delete$/);
    expect(rows[0]).not.toHaveTextContent("Changed training");
    expect(rows[1]).toHaveTextContent("Fri 9 Oct · Knee, left");
    expect(rows[1]).toHaveTextContent("Pain · 6 of 10 · Changed training: Did less or changed it · Swollen · Started with a specific moment · Landing from a jump");
    // Two entries on one day: the later id first.
    expect(rows[2]).toHaveTextContent("Thu 8 Oct · Ankle, both sides");
    expect(rows[2]).toHaveTextContent("Pain · 2 of 10 · Changed training: Could not train · Hurts to walk on");
    expect(rows[3]).toHaveTextContent("Thu 8 Oct · Lower back, centre");
    expect(rows[3]).toHaveTextContent("Soreness · 3 of 10 · Changed training: No");
    // Two columns from `lg`, one on a phone.
    expect(list.className).toContain("grid-cols-1");
    expect(list.className).toContain("lg:grid-cols-2");
    expect(list.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("takes the answer and tick labels from the options it is given, and leaves both out without options", () => {
    const options = {
      participation: BODY_AREAS_FIXTURE.participation.map((item) => ({ ...item, label: `${item.label} (API)` })),
      flags: BODY_AREAS_FIXTURE.flags.map((item) => ({ ...item, label: `${item.label} (API)` })),
    };
    expect(describeAnswers(KNEE_LEFT, options)).toEqual(["Changed training: Did less or changed it (API)", "Swollen (API)", "Started with a specific moment (API)"]);
    // No answer and no ticks: nothing to say.
    expect(describeAnswers(OLD_ROW, options)).toEqual([]);
    // An id the options do not know is left out, never printed raw.
    expect(describeAnswers({ participation: "reduced", flags: ["swelling"] }, { participation: [], flags: [] })).toEqual([]);
    expect(describeAnswers(KNEE_LEFT, null)).toEqual([]);
    expect(describeAnswers(KNEE_LEFT, undefined)).toEqual([]);

    const { rerender } = render(<SorenessList items={[KNEE_LEFT]} options={options} label={LABEL} />);
    expect(screen.getByRole("listitem")).toHaveTextContent("Pain · 6 of 10 · Changed training: Did less or changed it (API) · Swollen (API) · Started with a specific moment (API) · Landing from a jump");
    rerender(<SorenessList items={[KNEE_LEFT]} label={LABEL} />);
    expect(screen.getByRole("listitem")).toHaveTextContent("Fri 9 Oct · Knee, left");
    expect(screen.getByRole("listitem").textContent).toMatch(/Pain · 6 of 10 · Landing from a jump$/);
    expect(screen.getByRole("listitem")).not.toHaveTextContent(/reduced|swelling|Changed training/);
  });

  it("has no delete buttons when it is read-only", () => {
    render(<SorenessList items={ITEMS} options={BODY_AREAS_FIXTURE} label={LABEL} />);
    expect(within(screen.getByRole("list", { name: LABEL })).getAllByRole("listitem")).toHaveLength(4);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: LABEL })).not.toHaveTextContent("Delete");
  });

  it("names each delete button by kind, area, side and day, and hands back the entry", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    expect(deleteEntryLabel(KNEE_LEFT)).toBe("Delete pain for Knee, left on Fri 9 Oct");
    expect(deleteEntryLabel(OLD_ROW)).toBe("Delete soreness for Thigh on Sat 10 Oct");
    const { rerender } = render(<SorenessList items={ITEMS} options={BODY_AREAS_FIXTURE} label={LABEL} onDelete={onDelete} />);
    expect(screen.getAllByRole("button")).toHaveLength(4);
    await user.click(screen.getByRole("button", { name: "Delete pain for Knee, left on Fri 9 Oct" }));
    expect(onDelete).toHaveBeenCalledTimes(1);
    expect(onDelete).toHaveBeenCalledWith(KNEE_LEFT);
    rerender(<SorenessList items={ITEMS} options={BODY_AREAS_FIXTURE} label={LABEL} onDelete={onDelete} deleting />);
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  });

  it("says so when there is nothing in the range", () => {
    render(<SorenessList items={[]} options={BODY_AREAS_FIXTURE} label={LABEL} onDelete={vi.fn()} />);
    expect(screen.getByText(NO_SORENESS_ENTRIES)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });
});
