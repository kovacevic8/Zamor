import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { SECONDARY_SPORTS_LABEL, SPORTS_CONFLICT_MESSAGE, SPORTS_HEADING, SPORTS_SAVE, SPORTS_SAVED, SPORTS_UNCHANGED } from "@/lib/sport/copy";
import { HANDEDNESS_HEADING } from "@/lib/tennis/copy";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { me, updateProfile } from "@/lib/api/endpoints";
import { resetFixtureState, setFixtureSports } from "@/test/fixtureEndpoints";
import { HandednessSetting } from "@/components/tennis/HandednessSetting";
import { AthleteProvider, useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { SportsSetting } from "./SportsSetting";

/** The sports section next to one capability-gated section, as /you composes them. */
function GatedHandedness() {
  const { asymmetry } = useAthleteCapabilities();
  return asymmetry ? <HandednessSetting /> : null;
}

async function renderSports() {
  const utils = render(
    <AthleteProvider>
      <main>
        <SportsSetting />
        <GatedHandedness />
      </main>
    </AthleteProvider>,
  );
  await screen.findByRole("heading", { level: 2, name: SPORTS_HEADING });
  return utils;
}

const chips = () => within(screen.getByRole("group", { name: SECONDARY_SPORTS_LABEL }));

describe("SportsSetting (/you, Phase 7)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    vi.mocked(updateProfile).mockClear();
    vi.mocked(me).mockClear();
  });

  it("shows the stored sports, saves both fields in one PATCH and refreshes the profile", async () => {
    const user = userEvent.setup();
    setFixtureSports("tennis", ["strength"]);
    const { container } = await renderSports();

    expect(screen.getByLabelText("Main sport")).toHaveValue("tennis");
    expect(chips().getByRole("checkbox", { name: /^Strength/ })).toBeChecked();
    expect(chips().getByRole("checkbox", { name: /^Tennis/ })).toBeDisabled();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(chips().getByRole("checkbox", { name: /^Running/ }));
    await user.click(screen.getByRole("button", { name: SPORTS_SAVE }));

    expect(updateProfile).toHaveBeenCalledTimes(1);
    expect(updateProfile).toHaveBeenCalledWith({ primary_sport: "tennis", secondary_sports: ["strength", "running"] });
    const notice = await screen.findByRole("status");
    expect(notice).toHaveTextContent(SPORTS_SAVED);
    expect(notice).toHaveFocus();
    await vi.waitFor(() => expect(me).toHaveBeenCalledTimes(2));
  });

  it("switching the main sport away from tennis hides the tennis-only sections once the profile refreshes", async () => {
    const user = userEvent.setup();
    await renderSports();
    expect(await screen.findByRole("heading", { name: HANDEDNESS_HEADING })).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Main sport"), "swimming");
    await user.click(screen.getByRole("button", { name: SPORTS_SAVE }));

    expect(updateProfile).toHaveBeenCalledWith({ primary_sport: "swimming", secondary_sports: [] });
    await vi.waitFor(() => expect(screen.queryByRole("heading", { name: HANDEDNESS_HEADING })).not.toBeInTheDocument());
    // The form shows the saved value, and the tennis chip is enabled again as a possible other sport.
    expect(screen.getByLabelText("Main sport")).toHaveValue("swimming");
    expect(chips().getByRole("checkbox", { name: /^Tennis/ })).toBeEnabled();
  });

  it("tennis as an other sport keeps the tennis sections", async () => {
    const user = userEvent.setup();
    setFixtureSports("running");
    await renderSports();
    expect(screen.queryByRole("heading", { name: HANDEDNESS_HEADING })).not.toBeInTheDocument();

    await user.click(chips().getByRole("checkbox", { name: /^Tennis/ }));
    await user.click(screen.getByRole("button", { name: SPORTS_SAVE }));
    expect(updateProfile).toHaveBeenCalledWith({ primary_sport: "running", secondary_sports: ["tennis"] });
    expect(await screen.findByRole("heading", { name: HANDEDNESS_HEADING })).toBeInTheDocument();
  });

  it("says when nothing changed, without a request", async () => {
    const user = userEvent.setup();
    await renderSports();
    await user.click(screen.getByRole("button", { name: SPORTS_SAVE }));
    expect(updateProfile).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent(SPORTS_UNCHANGED);
  });

  it("shows a 422 sports_conflict from the API as the plain sentence on the list, once", async () => {
    const user = userEvent.setup();
    vi.mocked(updateProfile).mockRejectedValueOnce(
      new ApiError({ status: 422, code: "sports_conflict", message: "server words" }),
    );
    await renderSports();

    await user.click(chips().getByRole("checkbox", { name: /^Golf/ }));
    await user.click(screen.getByRole("button", { name: SPORTS_SAVE }));

    expect(await screen.findByText(SPORTS_CONFLICT_MESSAGE)).toBeInTheDocument();
    expect(screen.getAllByText(SPORTS_CONFLICT_MESSAGE)).toHaveLength(1);
    expect(screen.queryByText("server words")).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: SECONDARY_SPORTS_LABEL })).toHaveAccessibleDescription(expect.stringContaining(SPORTS_CONFLICT_MESSAGE));
    // The stored sports are untouched (nothing was saved), and editing clears the message.
    expect(screen.getByLabelText("Main sport")).toHaveValue("tennis");
    await user.click(chips().getByRole("checkbox", { name: /^Golf/ }));
    expect(screen.queryByText(SPORTS_CONFLICT_MESSAGE)).not.toBeInTheDocument();
  });
});
