import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { NO_BASELINE_YET, SCALE_HINT } from "@/lib/phase3/copy";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { FIXTURE_TODAY } from "@/test/phase3Fixtures";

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
    for (const name of ["Sleep quality", "Fatigue", "Stress", "Soreness"]) {
      const radios = within(group(name)).getAllByRole("radio");
      expect(radios.map((radio) => radio.textContent)).toEqual(["1", "2", "3", "4", "5", "6", "7"]);
      expect(group(name)).toHaveAccessibleDescription(SCALE_HINT);
      for (const radio of radios) expect(radio.className).toContain("min-h-11");
    }
    expect(screen.getByLabelText(/^Note/)).toHaveAttribute("maxlength", "500");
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

    expect(wellnessPut).toHaveBeenCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: "Slept well" });
    const collapsed = await screen.findByTestId("checkin-collapsed");
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} 5 · 3 · 2 · 4`);
    expect(within(collapsed).getByText("Sleep quality 5, Fatigue 3, Stress 2, Soreness 4")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Saved. Sleep: about your usual · Fatigue: about your usual · Stress: below your usual · Soreness: above your usual",
    );
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    // Edit reopens the form with today's values; Cancel goes back.
    await user.click(screen.getByRole("button", { name: EDIT_CHECKIN_LABEL }));
    expect(within(group("Soreness")).getByRole("radio", { name: "4" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByLabelText(/^Note/)).toHaveValue("Slept well");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByTestId("checkin-collapsed")).toBeInTheDocument();
    expect(screen.getByRole("status")).not.toHaveTextContent("Saved.");
  });

  it("starts collapsed when today was already logged, with the descriptors and no 'Saved'", async () => {
    render(<CheckinCard date="2026-10-09" />);
    const collapsed = await screen.findByTestId("checkin-collapsed");
    expect(collapsed).toHaveTextContent(`${TODAYS_CHECKIN_PREFIX} 4 · 5 · 3 · 4`);
    expect(screen.getByRole("status")).toHaveTextContent("Sleep: below your usual · Fatigue: above your usual");
    expect(screen.getByRole("status")).not.toHaveTextContent("Saved");
  });

  it("asks for a few more days when there is no usual to compare with yet", async () => {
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
