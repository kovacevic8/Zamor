import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { addDays } from "@/lib/load/week";
import { CHECKIN_SCALE_NOTE, NO_BASELINE_YET, SLEEP_HOURS_HINT, SLEEP_HOURS_INVALID } from "@/lib/phase3/copy";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { FIXTURE_TODAY } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWellness, putWellness } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import {
  CHECKIN_HEADING,
  CHECKIN_INCOMPLETE_MESSAGE,
  CheckinCard,
  EDIT_CHECKIN_LABEL,
  SAVE_CHECKIN_LABEL,
  TODAYS_CHECKIN_PREFIX,
} from "./CheckinCard";

const wellnessGet = vi.mocked(getWellness);
const wellnessPut = vi.mocked(putWellness);

function group(name: string) {
  return screen.getByRole("radiogroup", { name });
}

function hoursField() {
  return screen.getByLabelText(/^Hours slept/);
}

/** 16 more check-ins before the seeded ten, all inside the 28 days before `FIXTURE_TODAY`, so the API can compare. */
async function seedEarlierDays() {
  for (let back = 28; back > 12; back -= 1) {
    await putWellness(addDays(FIXTURE_TODAY, -back), { sleep_quality: 5, fatigue: 3, stress: 3, soreness: 3, sleep_hours: 7.5, note: null });
  }
  wellnessPut.mockClear();
}

async function rate(user: ReturnType<typeof userEvent.setup>, values: Record<string, number>) {
  for (const [name, value] of Object.entries(values)) {
    await user.click(within(group(name)).getByRole("radio", { name: String(value) }));
  }
}

describe("CheckinCard", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
  });

  it("offers four 1-7 rows with plain anchors, a note, and saves the check-in", async () => {
    const user = userEvent.setup();
    const { container } = render(<CheckinCard date={FIXTURE_TODAY} />);
    expect(screen.getByRole("heading", { name: CHECKIN_HEADING })).toBeInTheDocument();

    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    const ends: Record<string, string> = {
      "Sleep quality": "1 very poor · 7 very good",
      Fatigue: "1 none · 7 extreme",
      Stress: "1 none · 7 extreme",
      Soreness: "1 none · 7 extreme",
    };
    for (const [name, hint] of Object.entries(ends)) {
      const radios = within(group(name)).getAllByRole("radio");
      expect(radios.map((radio) => radio.textContent)).toEqual(["1", "2", "3", "4", "5", "6", "7"]);
      expect(group(name)).toHaveAccessibleDescription(hint);
      for (const radio of radios) expect(radio.className).toContain("min-h-11");
    }
    expect(screen.getByLabelText(/^Note/)).toHaveAttribute("maxlength", "500");
    // Hours slept: an optional number, 0 to 16 in half hours, empty until the athlete enters it.
    const hours = hoursField();
    expect(hours).toHaveAttribute("id", "checkin-sleep-hours");
    expect(hours).toHaveAttribute("type", "number");
    expect(hours).toHaveAttribute("min", "0");
    expect(hours).toHaveAttribute("max", "16");
    expect(hours).toHaveAttribute("step", "0.5");
    expect(hours).toHaveValue(null);
    expect(hours).toHaveAccessibleDescription(SLEEP_HOURS_HINT);
    expect(hours).not.toBeRequired();
    expect(await runAxe(container)).toHaveNoViolations();

    // Nothing is sent until all four are rated.
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(screen.getByRole("alert")).toHaveTextContent(CHECKIN_INCOMPLETE_MESSAGE);
    expect(within(group("Sleep quality")).getByRole("radio", { name: "1" })).toHaveFocus();
    expect(wellnessPut).not.toHaveBeenCalled();
    // Focus goes to the first group still missing a rating.
    await rate(user, { "Sleep quality": 5, Fatigue: 3 });
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(within(group("Stress")).getByRole("radio", { name: "1" })).toHaveFocus();
    expect(wellnessPut).not.toHaveBeenCalled();

    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    expect(within(group("Sleep quality")).getByRole("radio", { name: "5" })).toHaveAttribute("aria-checked", "true");
    await user.type(screen.getByLabelText(/^Note/), "Slept well");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));

    // Hours left empty are sent as null, never as 0.
    expect(wellnessPut).toHaveBeenCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours: null, note: "Slept well" });
    const collapsed = await screen.findByTestId("checkin-collapsed");
    // Every saved value is labelled; the bare "5 · 3 · 2 · 4" is gone.
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4`);
    expect(collapsed).not.toHaveTextContent(/5 · 3 · 2 · 4/);
    expect(within(collapsed).getByText("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7")).toBeInTheDocument();
    expect(within(collapsed).getByTestId("checkin-scale")).toHaveTextContent(CHECKIN_SCALE_NOTE);
    // Ten earlier days are logged: the API cannot compare yet, and the card says how many it has.
    expect(screen.getByRole("status").textContent).toBe("Saved. Not enough days yet to compare with your usual (10 of 14 days logged)");
    // No hours entered: no "Slept" on the line and no hours summary.
    expect(collapsed).not.toHaveTextContent(/Slept|Hours slept/);
    expect(screen.queryByTestId("checkin-sleep")).not.toBeInTheDocument();
    expect(collapsed.textContent).not.toMatch(BANNED_WORDING);
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    // Edit reopens the form with today's values; Cancel goes back.
    await user.click(screen.getByRole("button", { name: EDIT_CHECKIN_LABEL }));
    expect(within(group("Soreness")).getByRole("radio", { name: "4" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByLabelText(/^Note/)).toHaveValue("Slept well");
    expect(hoursField()).toHaveValue(null);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByTestId("checkin-collapsed")).toBeInTheDocument();
    expect(screen.getByRole("status")).not.toHaveTextContent("Saved.");
  });

  it("starts collapsed when today was already logged, with the days counted so far and no 'Saved'", async () => {
    render(<CheckinCard date="2026-10-09" />);
    const collapsed = await screen.findByTestId("checkin-collapsed");
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} Sleep 4 · Fatigue 5 · Stress 3 · Soreness 4`);
    // Nine check-ins before 9 Oct: under the 14 a comparison needs, so no "above" or "below" is claimed.
    expect(screen.getByRole("status").textContent).toBe("Not enough days yet to compare with your usual (9 of 14 days logged)");
    expect(screen.getByRole("status")).not.toHaveTextContent(/above|below|about your usual/);
    expect(screen.getByRole("status")).not.toHaveTextContent("Saved");
  });

  it("says how today compares in the API's own words once there are enough days: above, about and below", async () => {
    const user = userEvent.setup();
    await seedEarlierDays();
    const { container } = render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 5, Stress: 1, Soreness: 3 });
    await user.type(hoursField(), "6");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));

    expect(wellnessPut).toHaveBeenCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 5, stress: 1, soreness: 3, sleep_hours: 6, note: null });
    const saved = await wellnessPut.mock.results[0]!.value;
    const collapsed = await screen.findByTestId("checkin-collapsed");
    // Each item with the label the API sent for it, hours slept included.
    expect(screen.getByRole("status").textContent).toBe(
      "Saved. Sleep: about your usual · Fatigue: above your usual · Stress: below your usual · Soreness: about your usual · Hours slept: below your usual",
    );
    expect(screen.getByRole("status").textContent).toBe(
      `Saved. Sleep: ${saved.comparison.sleep_quality.label} · Fatigue: ${saved.comparison.fatigue.label} · Stress: ${saved.comparison.stress.label} · Soreness: ${saved.comparison.soreness.label} · Hours slept: ${saved.comparison.sleep_hours.label}`,
    );
    expect(screen.getByRole("status")).not.toHaveTextContent(/Not enough days/);
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} Sleep 5 · Fatigue 5 · Stress 1 · Soreness 3 · Slept 6 h`);
    expect(screen.getByTestId("checkin-sleep").textContent).toBe("Hours slept, 7-day average: 6 h (from 1 day) · your last 28 days: 7.5 h");
    // Words only: no colour or verdict on a comparison.
    expect(screen.getByRole("status").className).not.toMatch(/error|red|success|green|warning/);
    expect(collapsed.textContent).not.toMatch(BANNED_WORDING);
    // No verdict and no target on the comparison or the hours (the scale note's "very poor / very good" are the item's end labels).
    for (const line of [screen.getByRole("status"), screen.getByTestId("checkin-sleep")]) {
      expect(line.textContent).not.toMatch(/\b(good|bad|poor|too (little|much)|enough sleep|recommended|aim|target)\b/i);
    }
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the label the API sends for a comparison, whatever it is, and leaves out an item it could not compare", async () => {
    const user = userEvent.setup();
    const usual = (status: "above" | "below" | "about", label: string) => ({ status, label: label as never, days_used: 20, mean_28d: 4, sd_28d: 1 });
    wellnessPut.mockResolvedValueOnce({
      date: FIXTURE_TODAY,
      sleep_quality: 5,
      fatigue: 3,
      stress: 2,
      soreness: 4,
      sleep_hours: 8,
      note: null,
      // Deliberately at odds with `comparison`: the card reads `comparison`, not the older field.
      vs_usual: { sleep_quality: "below your usual", fatigue: "below your usual", stress: "above your usual", soreness: "above your usual" },
      comparison: {
        sleep_quality: usual("above", "above your usual"),
        fatigue: usual("about", "about your usual"),
        stress: usual("below", "a label from a later server"),
        soreness: usual("about", "about your usual"),
        sleep_hours: { status: "not_enough_days", label: "not enough days yet", days_used: 4, mean_28d: null, sd_28d: null },
      },
      sleep: { mean_7d: 7.75, days_7d: 4, mean_28d: null, sd_28d: null, days_logged: 0 },
      baselines: [],
    });
    render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Saved. Sleep: above your usual · Fatigue: about your usual · Stress: a label from a later server · Soreness: about your usual",
    );
    // The 7-day average to one decimal, with the days it is from; no 28-day part when the API has none.
    expect(screen.getByTestId("checkin-sleep").textContent).toBe("Hours slept, 7-day average: 7.8 h (from 4 days)");
  });

  it("saves hours slept with the check-in, shows them, and sends null again once the field is emptied", async () => {
    const user = userEvent.setup();
    render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    await user.type(hoursField(), "7.5");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(wellnessPut).toHaveBeenCalledTimes(1);
    expect(wellnessPut).toHaveBeenCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours: 7.5, note: null });

    const collapsed = await screen.findByTestId("checkin-collapsed");
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4 · Slept 7.5 h`);
    expect(within(collapsed).getByText("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7, Hours slept 7.5 h")).toBeInTheDocument();
    // The athlete's own number: the summary line counts the days it is from and sets no target.
    const line = screen.getByTestId("checkin-sleep");
    expect(line.textContent).toBe("Hours slept, 7-day average: 7.5 h (from 1 day)");
    // The comparison line stays the only live region.
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(line).not.toHaveAttribute("role");

    // Edit shows the saved hours; a whole number of hours is fine; 0 is an answer.
    await user.click(screen.getByRole("button", { name: EDIT_CHECKIN_LABEL }));
    expect(hoursField()).toHaveValue(7.5);
    await user.clear(hoursField());
    await user.type(hoursField(), "0");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(wellnessPut).toHaveBeenLastCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours: 0, note: null });
    expect(await screen.findByTestId("checkin-collapsed")).toHaveTextContent("Soreness 4 · Slept 0 h");

    // Emptied again: null, and the hours leave the card.
    await user.click(screen.getByRole("button", { name: EDIT_CHECKIN_LABEL }));
    expect(hoursField()).toHaveValue(0);
    await user.clear(hoursField());
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(wellnessPut).toHaveBeenLastCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours: null, note: null });
    await vi.waitFor(() => expect(screen.getByTestId("checkin-collapsed")).not.toHaveTextContent(/Slept/));
    expect(screen.queryByTestId("checkin-sleep")).not.toBeInTheDocument();
    expect(wellnessPut).toHaveBeenCalledTimes(3);
  });

  it("does not save hours outside 0 to 16 or off the half hour: it says so and moves focus to the field", async () => {
    const user = userEvent.setup();
    const { container } = render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    expect(SLEEP_HOURS_INVALID).toBe("Enter hours from 0 to 16, in half hours.");
    expect(screen.queryByText(SLEEP_HOURS_INVALID)).not.toBeInTheDocument();

    for (const invalid of ["17", "7.3", "16.5", "-1"]) {
      await user.clear(hoursField());
      await user.type(hoursField(), invalid);
      // Typing takes an earlier message away; it comes back only on the next attempt.
      expect(screen.queryByText(SLEEP_HOURS_INVALID)).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
      expect(screen.getByText(SLEEP_HOURS_INVALID)).toBeInTheDocument();
      expect(hoursField()).toHaveFocus();
      expect(hoursField()).toHaveAttribute("aria-invalid", "true");
      expect(hoursField()).toHaveAccessibleDescription(expect.stringContaining(SLEEP_HOURS_INVALID));
      expect(screen.getByRole("radiogroup", { name: "Sleep quality" })).toBeInTheDocument();
    }
    expect(wellnessPut).not.toHaveBeenCalled();
    // The message is about the hours only: the "rate all four" message is not shown for it.
    expect(screen.queryByText(CHECKIN_INCOMPLETE_MESSAGE)).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.clear(hoursField());
    await user.type(hoursField(), "16");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(wellnessPut).toHaveBeenCalledTimes(1);
    expect(wellnessPut).toHaveBeenCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours: 16, note: null });
    expect(await screen.findByTestId("checkin-collapsed")).toHaveTextContent("Slept 16 h");
  });

  it("asks for the missing ratings before it looks at the hours", async () => {
    const user = userEvent.setup();
    render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5 });
    await user.type(hoursField(), "17");
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(screen.getByRole("alert")).toHaveTextContent(CHECKIN_INCOMPLETE_MESSAGE);
    expect(within(group("Fatigue")).getByRole("radio", { name: "1" })).toHaveFocus();
    expect(screen.queryByText(SLEEP_HOURS_INVALID)).not.toBeInTheDocument();
    expect(wellnessPut).not.toHaveBeenCalled();
  });

  it("falls back to the plain line for a response without comparisons", async () => {
    const user = userEvent.setup();
    wellnessPut.mockResolvedValueOnce({
      date: FIXTURE_TODAY,
      sleep_quality: 5,
      fatigue: 3,
      stress: 2,
      soreness: 4,
      note: null,
      vs_usual: { sleep_quality: null, fatigue: null, stress: null, soreness: null },
      baselines: [
        { metric: "sleep_quality", mean_28d: null, days_logged: 0 },
        { metric: "fatigue", mean_28d: null, days_logged: 0 },
        { metric: "stress", mean_28d: null, days_logged: 0 },
        { metric: "soreness", mean_28d: null, days_logged: 0 },
      ],
    });
    render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(await screen.findByRole("status")).toHaveTextContent(`Saved. ${NO_BASELINE_YET}`);
  });

  it("keeps the form usable when today's check-in cannot be fetched, and reports a failed save", async () => {
    const user = userEvent.setup();
    wellnessGet.mockRejectedValueOnce(new TypeError("offline"));
    wellnessPut.mockRejectedValueOnce(new ApiError({ status: 422, code: "validation_error", message: "note is too long" }));
    render(<CheckinCard date={FIXTURE_TODAY} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch your check-ins. Please try again.");
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    expect(await screen.findByText("note is too long")).toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: "Sleep quality" })).toBeInTheDocument();
  });

  it("waits for the date, then redirects to /login when the save returns 401", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<CheckinCard date={null} />);
    expect(wellnessGet).not.toHaveBeenCalled();
    rerender(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    wellnessPut.mockRejectedValueOnce(new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }));
    await rate(user, { "Sleep quality": 5, Fatigue: 3, Stress: 2, Soreness: 4 });
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Ftoday"));
  });
});
