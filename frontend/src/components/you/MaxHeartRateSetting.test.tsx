import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { me, updateProfile } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import {
  MAX_HEART_RATE_CLEARED,
  MAX_HEART_RATE_ERROR,
  MAX_HEART_RATE_HEADING,
  MAX_HEART_RATE_NOTE,
  MAX_HEART_RATE_SAVED,
  MAX_HEART_RATE_SAVE_ERROR,
  MaxHeartRateSetting,
  parseMaxHeartRate,
} from "./MaxHeartRateSetting";

async function renderSetting() {
  const utils = render(
    <AthleteProvider>
      <main>
        <MaxHeartRateSetting />
      </main>
    </AthleteProvider>,
  );
  await screen.findByRole("heading", { level: 2, name: MAX_HEART_RATE_HEADING });
  return utils;
}

const field = () => screen.getByLabelText(/^Beats per minute/);

describe("parseMaxHeartRate", () => {
  it("takes whole beats per minute from 100 to 230 only", () => {
    expect(parseMaxHeartRate("100")).toBe(100);
    expect(parseMaxHeartRate(" 192 ")).toBe(192);
    expect(parseMaxHeartRate("230")).toBe(230);
    for (const raw of ["", "99", "231", "190.5", "1e2", "fast", "-190"]) expect(parseMaxHeartRate(raw)).toBeNull();
  });
});

describe("MaxHeartRateSetting (/you, 2026-12-04)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    vi.mocked(updateProfile).mockClear();
    vi.mocked(me).mockClear();
  });

  it("is an optional, empty field with the one line on what it is used for", async () => {
    const { container } = await renderSetting();
    expect(field()).toHaveValue(null);
    expect(field()).not.toBeRequired();
    expect(field()).toHaveAccessibleDescription(MAX_HEART_RATE_NOTE);
    expect(MAX_HEART_RATE_NOTE).toBe("Entered by you. Used only to describe a session's average heart rate.");
    expect(screen.queryByRole("button", { name: "Clear" })).not.toBeInTheDocument();
    const section = screen.getByTestId("max-heart-rate-setting");
    // No zone, formula or suggested value.
    expect(section.textContent).not.toMatch(/zone|220|\bage\b|recommended|typical/i);
    expect(section.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("saves a value through the profile patch, refreshes the profile, then offers Clear", async () => {
    const user = userEvent.setup();
    await renderSetting();
    const before = vi.mocked(me).mock.calls.length;
    await user.type(field(), "192");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(updateProfile).toHaveBeenCalledWith({ max_heart_rate: 192 }));
    expect(await screen.findByRole("status")).toHaveTextContent(MAX_HEART_RATE_SAVED);
    await vi.waitFor(() => expect(vi.mocked(me).mock.calls.length).toBeGreaterThan(before));
    expect(field()).toHaveValue(192);

    await user.click(await screen.findByRole("button", { name: "Clear" }));
    await vi.waitFor(() => expect(updateProfile).toHaveBeenLastCalledWith({ max_heart_rate: null }));
    expect(await screen.findByText(MAX_HEART_RATE_CLEARED)).toBeInTheDocument();
    await vi.waitFor(() => expect(field()).toHaveValue(null));
  });

  it("clears the stored value when the field is emptied and saved", async () => {
    const user = userEvent.setup();
    await renderSetting();
    await user.type(field(), "185{Enter}");
    await vi.waitFor(() => expect(updateProfile).toHaveBeenCalledWith({ max_heart_rate: 185 }));
    await screen.findByRole("button", { name: "Clear" });
    await user.clear(field());
    await user.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(updateProfile).toHaveBeenLastCalledWith({ max_heart_rate: null }));
  });

  it.each(["99", "231", "190.5"])("does not send %s and ties the message to the field", async (raw) => {
    const user = userEvent.setup();
    await renderSetting();
    await user.type(field(), raw);
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(field()).toHaveAccessibleDescription(`${MAX_HEART_RATE_NOTE} ${MAX_HEART_RATE_ERROR}`);
    expect(field()).toBeInvalid();
    expect(updateProfile).not.toHaveBeenCalled();
  });

  it("sends nothing when an empty field is saved with nothing stored", async () => {
    const user = userEvent.setup();
    await renderSetting();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(updateProfile).not.toHaveBeenCalled();
  });

  it("says when the save failed and keeps what was typed", async () => {
    const user = userEvent.setup();
    vi.mocked(updateProfile).mockRejectedValueOnce(new Error("offline"));
    await renderSetting();
    await user.type(field(), "190");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(MAX_HEART_RATE_SAVE_ERROR)).toBeInTheDocument();
    expect(field()).toHaveValue(190);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("renders nothing outside the signed-in shell", () => {
    const { container } = render(<MaxHeartRateSetting />);
    expect(container).toBeEmptyDOMElement();
  });
});
