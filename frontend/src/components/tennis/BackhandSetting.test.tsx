import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { me, updateProfile } from "@/lib/api/endpoints";
import { BACKHAND_HEADING, BACKHAND_NOTE, BACKHAND_SAVE_ERROR } from "@/lib/tennis/copy";
import { resetFixtureState, setFixtureBackhand } from "@/test/fixtureEndpoints";
import { BackhandSetting } from "./BackhandSetting";

async function renderSetting() {
  const utils = render(
    <AthleteProvider>
      <main>
        <BackhandSetting />
      </main>
    </AthleteProvider>,
  );
  await screen.findByRole("heading", { level: 2, name: BACKHAND_HEADING });
  return utils;
}

const group = () => screen.getByRole("radiogroup", { name: BACKHAND_HEADING });

describe("BackhandSetting (/you, 2026-12-04)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    vi.mocked(updateProfile).mockClear();
    vi.mocked(me).mockClear();
  });

  it("offers one-handed, two-handed and not said, with what it is used for", async () => {
    const { container } = await renderSetting();
    expect(within(group()).getAllByRole("radio").map((chip) => chip.textContent)).toEqual(["One-handed", "Two-handed", "Not said"]);
    expect(within(group()).getByRole("radio", { name: "Not said" })).toBeChecked();
    expect(group()).toHaveAccessibleDescription(BACKHAND_NOTE);
    expect(BACKHAND_NOTE).toBe("Saved with your profile; used only to say which arm a stroke is on.");
    expect(screen.getByTestId("backhand-setting").textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("saves a choice through the profile patch and refreshes the profile", async () => {
    const user = userEvent.setup();
    await renderSetting();
    const before = vi.mocked(me).mock.calls.length;
    await user.click(within(group()).getByRole("radio", { name: "Two-handed" }));
    await vi.waitFor(() => expect(updateProfile).toHaveBeenCalledWith({ backhand: "two_handed" }));
    await vi.waitFor(() => expect(vi.mocked(me).mock.calls.length).toBeGreaterThan(before));
    expect(within(group()).getByRole("radio", { name: "Two-handed" })).toBeChecked();
  });

  it("shows the stored backhand and clears it with an explicit null", async () => {
    const user = userEvent.setup();
    setFixtureBackhand("one_handed");
    await renderSetting();
    expect(within(group()).getByRole("radio", { name: "One-handed" })).toBeChecked();
    await user.click(within(group()).getByRole("radio", { name: "Not said" }));
    await vi.waitFor(() => expect(updateProfile).toHaveBeenCalledWith({ backhand: null }));
    await vi.waitFor(() => expect(within(group()).getByRole("radio", { name: "Not said" })).toBeChecked());
  });

  it("undoes the choice and says so when the save fails", async () => {
    const user = userEvent.setup();
    vi.mocked(updateProfile).mockRejectedValueOnce(new Error("offline"));
    await renderSetting();
    await user.click(within(group()).getByRole("radio", { name: "One-handed" }));
    expect(await screen.findByText(BACKHAND_SAVE_ERROR)).toBeInTheDocument();
    expect(within(group()).getByRole("radio", { name: "Not said" })).toBeChecked();
  });

  it("renders nothing outside the signed-in shell", () => {
    const { container } = render(<BackhandSetting />);
    expect(container).toBeEmptyDOMElement();
  });
});
