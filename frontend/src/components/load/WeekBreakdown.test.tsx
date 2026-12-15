import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { WeeklySummary } from "@/lib/api/types";
import { STRENGTH_CAPTION } from "@/lib/load/weekBreakdown";
import { runAxe } from "@/test/axe";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { withoutFields } from "@/test/muscleGroups";
import { SHARING_IDS } from "@/test/sharingFixtures";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getSharedWeeklyLoad } from "@/lib/api/endpoints";
import { WeekBreakdown } from "./WeekBreakdown";

function renderBreakdown(week: Partial<WeeklySummary> = WEEKLY_LOAD_FIXTURE, idPrefix?: string) {
  return render(
    <main>
      <WeekBreakdown week={week as WeeklySummary} idPrefix={idPrefix} />
    </main>,
  );
}

describe("WeekBreakdown (the week in plain counts)", () => {
  it("counts the hard days and the rest days, each with what it counts", () => {
    renderBreakdown();
    const counts = within(screen.getByTestId("week-breakdown")).getByTestId("day-counts");
    expect(within(counts).getByTestId("hard-days").textContent).toBe("Hard days1Days with a session rated 7 or more");
    expect(within(counts).getByTestId("rest-days").textContent).toBe("Rest days0Days you marked as rest");
    // A definition list: each count is named.
    expect(within(counts).getAllByRole("term").map((term) => term.textContent)).toEqual(["Hard days", "Rest days"]);
  });

  it("lists the load by session type, hiding the types with no session", () => {
    renderBreakdown();
    const types = screen.getByRole("region", { name: "By session type" });
    const rows = [...types.querySelectorAll<HTMLElement>("[data-session-type]")];
    expect(rows.map((row) => row.dataset.sessionType)).toEqual(["court", "match", "gym"]);
    expect(rows.map((row) => row.textContent)).toEqual(["Court675 AU · 105 min · 2 sessions", "Match315 AU · 45 min · 1 session", "Gym375 AU · 75 min · 1 session"]);
    // Conditioning and Other are in the API's list with zero sessions: not drawn.
    expect(WEEKLY_LOAD_FIXTURE.by_session_type?.map((row) => row.type)).toEqual(["court", "match", "gym", "conditioning", "other"]);
    expect(types).not.toHaveTextContent(/Conditioning|Other/);
    expect(within(types).getAllByRole("listitem")).toHaveLength(3);
  });

  it("draws each type's bar as a length against the largest type, hidden from assistive technology and off the load scale", () => {
    renderBreakdown();
    const widths = [...document.querySelectorAll<HTMLElement>("[data-session-type]")].map((row) => {
      const track = row.querySelector<HTMLElement>(".app-structure-track")!;
      expect(track).toHaveAttribute("aria-hidden", "true");
      return (track.firstElementChild as HTMLElement).style.width;
    });
    expect(widths).toEqual(["100%", "47%", "56%"]);
    // Nothing carries a level.
    expect(document.querySelector("[data-level], .app-level-tick")).toBeNull();
    expect(screen.getByTestId("week-breakdown").textContent).not.toMatch(/\b(Very high|High|Moderate|Low)\b/);
  });

  it("totals the strength work with last week beside each total", () => {
    renderBreakdown();
    const strength = screen.getByRole("region", { name: "Strength this week" });
    expect(strength).toHaveAttribute("data-testid", "strength-block");
    expect(within(strength).getByTestId("strength-volume").textContent).toBe("Volume load3,040 kglast week 1,125 kg");
    expect(within(strength).getByTestId("strength-sets").textContent).toBe("Sets10last week 6");
    // Last week was logged with no hard set: a zero, not a gap.
    expect(within(strength).getByTestId("strength-hard-sets").textContent).toBe("Hard sets7last week 0");
    expect(within(strength).getByText(STRENGTH_CAPTION)).toBeInTheDocument();
    expect(STRENGTH_CAPTION).toBe("As you logged it. Volume load is sets × reps × kg; it is not part of the load in AU.");
  });

  it("lists each lift as logged, with last week under it", () => {
    renderBreakdown();
    const lifts = within(screen.getByRole("list", { name: "Lifts this week and last week" })).getAllByRole("listitem");
    expect(lifts.map((lift) => lift.getAttribute("data-lift"))).toEqual(["back_squat", "romanian_deadlift", "nordic_curl"]);
    expect([...lifts[0]!.children].map((line) => line.textContent)).toEqual([
      "Back squat",
      "4 sets · 20 reps · heaviest 80 kg · volume load 1,600 kg · 4 hard sets",
      "last week: 3 sets · 15 reps · heaviest 75 kg · volume load 1,125 kg",
    ]);
    // Not lifted last week, in a logged week: "none".
    expect([...lifts[1]!.children].map((line) => line.textContent)).toEqual(["Romanian deadlift", "3 sets · 24 reps · heaviest 60 kg · volume load 1,440 kg", "last week: none"]);
    // Bodyweight: no weight and no volume load are claimed.
    expect([...lifts[2]!.children].map((line) => line.textContent)).toEqual(["Nordic hamstring curl", "3 sets · 15 reps · 3 hard sets", "last week: 3 sets · 15 reps"]);
  });

  it("leaves last week out when it was not logged, and names a lift done only last week", () => {
    const strength = WEEKLY_LOAD_FIXTURE.strength!;
    const squat = strength.lifts[0]!;
    renderBreakdown({
      ...WEEKLY_LOAD_FIXTURE,
      strength: {
        ...strength,
        previous_week_logged: false,
        previous_week_sets: null,
        previous_week_volume_load_kg: null,
        previous_week_hard_sets: null,
        lifts: [
          { ...squat, previous_week: null },
          { ...squat, canonical_id: null, name: "Hip thrust", sets: 0, reps: 0, heaviest_kg: null, volume_load_kg: 0, hard_sets: 0, entries: 0, previous_week: squat.previous_week },
        ],
      },
    });
    expect(screen.getByTestId("strength-volume").textContent).toBe("Volume load3,040 kg");
    expect(screen.getByTestId("strength-sets").textContent).toBe("Sets10");
    expect(screen.getByTestId("strength-hard-sets").textContent).toBe("Hard sets7");
    const lifts = within(screen.getByRole("list", { name: "Lifts this week and last week" })).getAllByRole("listitem");
    expect([...lifts[0]!.children].map((line) => line.textContent)).toEqual(["Back squat", "4 sets · 20 reps · heaviest 80 kg · volume load 1,600 kg · 4 hard sets"]);
    // A lift without a canonical id is keyed by its name.
    expect(lifts[1]).toHaveAttribute("data-lift", "Hip thrust");
    expect([...lifts[1]!.children].map((line) => line.textContent)).toEqual(["Hip thrust", "Not logged this week", "last week: 3 sets · 15 reps · heaviest 75 kg · volume load 1,125 kg"]);
  });

  it("renders nothing for a shared-view week: the API sends none of the own-view blocks", async () => {
    const shared = await getSharedWeeklyLoad(SHARING_IDS.mia, "2026-10-05");
    expect(shared).toMatchObject({ by_session_type: [], hard_days: null, rest_days: null, strength: null });
    const { container } = render(<WeekBreakdown week={shared} />);
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByTestId("week-breakdown")).not.toBeInTheDocument();
  });

  it("renders nothing for a response without the fields at all (an older backend)", () => {
    const older = withoutFields(WEEKLY_LOAD_FIXTURE, "by_session_type", "hard_days", "rest_days", "strength");
    expect(older).not.toHaveProperty("strength");
    const { container } = render(<WeekBreakdown week={older} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("an empty own week still shows its two counts, as zeros, and no empty section", () => {
    renderBreakdown(EMPTY_WEEKLY_LOAD_FIXTURE);
    const breakdown = screen.getByTestId("week-breakdown");
    expect(within(breakdown).getByTestId("hard-days")).toHaveTextContent(/^Hard days0/);
    expect(within(breakdown).getByTestId("rest-days")).toHaveTextContent(/^Rest days0/);
    expect(within(breakdown).queryByTestId("session-types")).not.toBeInTheDocument();
    expect(within(breakdown).queryByTestId("strength-block")).not.toBeInTheDocument();
    expect(within(breakdown).queryByRole("heading")).not.toBeInTheDocument();
  });

  it("shows each part on its own: session types without counts or strength", () => {
    renderBreakdown({ by_session_type: WEEKLY_LOAD_FIXTURE.by_session_type, hard_days: null, rest_days: null, strength: null });
    const breakdown = screen.getByTestId("week-breakdown");
    expect(within(breakdown).getByTestId("session-types")).toBeInTheDocument();
    expect(within(breakdown).queryByTestId("day-counts")).not.toBeInTheDocument();
    expect(within(breakdown).queryByTestId("strength-block")).not.toBeInTheDocument();
  });

  it("keeps its heading ids unique per page with idPrefix", () => {
    const { container } = render(
      <main>
        <WeekBreakdown week={WEEKLY_LOAD_FIXTURE} idPrefix="today" />
        <WeekBreakdown week={WEEKLY_LOAD_FIXTURE} idPrefix="trends" />
      </main>,
    );
    const ids = [...container.querySelectorAll("h2[id]")].map((heading) => heading.id);
    expect(ids).toEqual(["today-session-types", "today-strength", "trends-session-types", "trends-strength"]);
    expect(screen.getAllByRole("region", { name: "By session type" })).toHaveLength(2);
  });

  it("stays inside the language rules: counts only, no target and no judgement", () => {
    const { container } = renderBreakdown();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(container.textContent).not.toMatch(/too (many|few|much)|should|target|recommended|enough/i);
    expect(container.textContent).not.toMatch(/%/);
    expect(container.querySelector("button, a")).toBeNull();
  });

  it("has no accessibility violations, full and with only the counts", async () => {
    const full = renderBreakdown();
    expect(await runAxe(full.container)).toHaveNoViolations();
    full.unmount();
    const empty = renderBreakdown(EMPTY_WEEKLY_LOAD_FIXTURE);
    expect(await runAxe(empty.container)).toHaveNoViolations();
  });
});
