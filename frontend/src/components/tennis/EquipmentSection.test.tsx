import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { createEquipment, createEquipmentEvent, deleteEquipment, patchEquipment, updateProfile } from "@/lib/api/endpoints";
import { EQUIPMENT_NOTE, HANDEDNESS_NOTE, NO_START_DATE_MESSAGE } from "@/lib/tennis/copy";
import { resetFixtureState, setFixtureHandedness } from "@/test/fixtureEndpoints";
import { EQUIPMENT_IDS } from "@/test/tennisFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { EquipmentSection } from "./EquipmentSection";
import { HandednessSetting } from "./HandednessSetting";

const TODAY = "2026-10-10";

function usageLines(): string[] {
  return screen.getAllByTestId("equipment-usage").map((line) => line.textContent ?? "");
}

async function renderEquipment() {
  const utils = render(
    <main>
      <EquipmentSection today={TODAY} />
    </main>,
  );
  await screen.findAllByTestId("equipment-row");
  return utils;
}

describe("EquipmentSection (/you)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you");
    resetFixtureState();
  });

  it("groups items by kind with hours-of-tennis lines and no wear or body wording (AC4.4)", async () => {
    const { container } = await renderEquipment();
    expect(screen.getByText(EQUIPMENT_NOTE)).toBeInTheDocument();
    const rackets = screen.getByRole("list", { name: "Rackets" });
    expect(within(rackets).getAllByTestId("equipment-row").map((row) => row.querySelector("p")?.textContent)).toEqual(["Blade 98", "Old racket"]);
    expect(usageLines()).toEqual([
      "Restrung 12 hours of tennis ago",
      "Not in use",
      NO_START_DATE_MESSAGE,
      "Started using it 25 hours of tennis ago",
    ]);
    expect(within(rackets).getByText("Blade 98 v9 · RPM Blast · 24 kg")).toBeInTheDocument();
    // A retired item has no "Add a date" or "Retire".
    expect(screen.queryByRole("button", { name: "Retire Old racket" })).not.toBeInTheDocument();
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(BANNED_WORDING);
    expect(text).not.toMatch(/\bwear|\bworn|injur|replace (it|them) (soon|now)|time to|due for/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("adds an item with a started-using date, so it counts from that date", async () => {
    const user = userEvent.setup();
    await renderEquipment();
    await user.click(screen.getByRole("button", { name: "Add equipment" }));
    await user.click(screen.getByRole("button", { name: "Save equipment" }));
    expect(screen.getByLabelText("Name")).toHaveAccessibleDescription("Enter a name (up to 80 characters).");

    await user.selectOptions(screen.getByLabelText("Kind"), "strings");
    expect(screen.queryByLabelText(/^Model/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Name"), "Poly set");
    await user.type(screen.getByLabelText(/^String\b/), "RPM Blast");
    await user.type(screen.getByLabelText(/^Tension/), "23");
    await user.type(screen.getByLabelText(/Started using on/), "2026-10-09");
    await user.click(screen.getByRole("button", { name: "Save equipment" }));
    await vi.waitFor(() => expect(createEquipmentEvent).toHaveBeenCalled());
    expect(createEquipment).toHaveBeenCalledWith({
      kind: "strings",
      name: "Poly set",
      details: { string_type: "RPM Blast", tension: 23, tension_unit: "kg" },
      active: true,
    });
    expect(createEquipmentEvent).toHaveBeenCalledWith("equipment-0001", { kind: "started_using", date: "2026-10-09", note: null });
    await vi.waitFor(() => expect(screen.getByRole("list", { name: "Strings" })).toHaveTextContent("Poly set"));
    expect(within(screen.getByRole("list", { name: "Strings" })).getAllByTestId("equipment-usage")[1]).toHaveTextContent(
      "Started using it on Fri 9 Oct, no tennis logged since",
    );
  });

  it("records a restring (not in the future), retires and deletes an item", async () => {
    const user = userEvent.setup();
    await renderEquipment();
    await user.click(screen.getByRole("button", { name: "Add a date for Spare set" }));
    await user.selectOptions(screen.getByLabelText("What happened"), "restrung");
    await user.clear(screen.getByLabelText("Date"));
    await user.type(screen.getByLabelText("Date"), "2026-10-11");
    await user.click(screen.getByRole("button", { name: "Save date" }));
    expect(screen.getByLabelText("Date")).toHaveAccessibleDescription("Enter a date that is not in the future.");
    await user.clear(screen.getByLabelText("Date"));
    await user.type(screen.getByLabelText("Date"), "2026-10-10");
    await user.type(screen.getByLabelText(/Note/), "  ");
    await user.click(screen.getByRole("button", { name: "Save date" }));
    await vi.waitFor(() => expect(createEquipmentEvent).toHaveBeenCalledWith(EQUIPMENT_IDS.strings, { kind: "restrung", date: "2026-10-10", note: null }));
    await vi.waitFor(() => expect(usageLines()).toContain("Restrung on Sat 10 Oct, no tennis logged since"));

    await user.click(screen.getByRole("button", { name: "Retire Clay shoes" }));
    await user.click(screen.getByRole("button", { name: "Yes, retire" }));
    await vi.waitFor(() => expect(patchEquipment).toHaveBeenCalledWith(EQUIPMENT_IDS.shoes, { active: false }));
    expect(createEquipmentEvent).toHaveBeenCalledWith(EQUIPMENT_IDS.shoes, { kind: "retired", date: TODAY, note: null });

    await user.click(screen.getByRole("button", { name: "Delete Old racket" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete" }));
    await vi.waitFor(() => expect(deleteEquipment).toHaveBeenCalledWith(EQUIPMENT_IDS.oldRacket));
    await vi.waitFor(() => expect(screen.queryByText("Old racket")).not.toBeInTheDocument());
  });
});

describe("HandednessSetting (/you)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("shows the stored dominant hand and saves a change", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <AthleteProvider>
          <HandednessSetting />
        </AthleteProvider>
      </main>,
    );
    const group = screen.getByRole("radiogroup", { name: "Dominant hand" });
    await vi.waitFor(() => expect(within(group).getByRole("radio", { name: "Right" })).toHaveAttribute("aria-checked", "true"));
    expect(group).toHaveAccessibleDescription(HANDEDNESS_NOTE);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(group).getByRole("radio", { name: "Left" }));
    expect(updateProfile).toHaveBeenCalledWith({ handedness: "left" });
    await vi.waitFor(() => expect(within(group).getByRole("radio", { name: "Left" })).toHaveAttribute("aria-checked", "true"));
  });

  it("shows Not said when the dominant hand is not set", async () => {
    setFixtureHandedness(null);
    render(
      <AthleteProvider>
        <HandednessSetting />
      </AthleteProvider>,
    );
    await vi.waitFor(() => expect(screen.getByRole("radio", { name: "Not said" })).toHaveAttribute("aria-checked", "true"));
  });
});
