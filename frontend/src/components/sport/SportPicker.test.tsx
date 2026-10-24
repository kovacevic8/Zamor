import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { Sport } from "@/lib/api/types";
import { SPORT_OPTIONS } from "@/lib/labels";
import { MAX_SECONDARY_SPORTS, PRIMARY_SPORT_PLACEHOLDER, SECONDARY_SPORTS_LABEL, SPORTS_CONFLICT_MESSAGE } from "@/lib/sport/copy";
import { runAxe } from "@/test/axe";
import { SportPicker } from "./SportPicker";

/** The picker as a form uses it: controlled, reporting every change. */
function Harness({ initialPrimary = "", initialSecondary = [], errors, onChange }: { initialPrimary?: Sport | ""; initialSecondary?: Sport[]; errors?: { primary_sport?: string; secondary_sports?: string }; onChange?: (primary: Sport | "", secondary: Sport[]) => void }) {
  const [primary, setPrimary] = useState<Sport | "">(initialPrimary);
  const [secondary, setSecondary] = useState<Sport[]>(initialSecondary);
  return (
    <SportPicker
      idPrefix="test"
      primary={primary}
      secondary={secondary}
      onPrimaryChange={(next) => {
        setPrimary(next);
        onChange?.(next, secondary);
      }}
      onSecondaryChange={(next) => {
        setSecondary(next);
        onChange?.(primary, next);
      }}
      errors={errors}
    />
  );
}

const chips = () => within(screen.getByRole("group", { name: SECONDARY_SPORTS_LABEL }));

describe("SportPicker", () => {
  it("starts with no main sport chosen, lists every sport with a friendly label and passes axe", async () => {
    const { container } = render(<Harness />);
    const select = screen.getByLabelText("Main sport");
    expect(select).toHaveValue("");
    expect(select).toBeRequired();
    expect(within(select).getByRole("option", { name: PRIMARY_SPORT_PLACEHOLDER })).toBeInTheDocument();
    for (const option of SPORT_OPTIONS) {
      expect(within(select).getByRole("option", { name: option.label })).toHaveValue(option.value);
      expect(chips().getByRole("checkbox", { name: new RegExp(`^${option.label.replace("&", "&")}`) })).toBeInTheDocument();
    }
    expect(chips().getByRole("checkbox", { name: /^Track & field/ })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("the main sport cannot also be an other sport: its chip is disabled and a change drops it from the list", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    await user.click(chips().getByRole("checkbox", { name: /^Running/ }));
    await user.click(chips().getByRole("checkbox", { name: /^Strength/ }));
    expect(onChange).toHaveBeenLastCalledWith("", ["running", "strength"]);

    await user.selectOptions(screen.getByLabelText("Main sport"), "running");
    expect(onChange).toHaveBeenCalledWith("running", expect.anything());
    expect(onChange).toHaveBeenLastCalledWith(expect.anything(), ["strength"]);
    expect(screen.getByLabelText("Main sport")).toHaveValue("running");
    const running = chips().getByRole("checkbox", { name: /^Running/ });
    expect(running).toBeDisabled();
    expect(running).not.toBeChecked();
    expect(running).toHaveAccessibleName(/^Running\s*\(your main sport\)$/);
    expect(chips().getByRole("checkbox", { name: /^Strength/ })).toBeChecked();
  });

  it(`allows at most ${String(MAX_SECONDARY_SPORTS)} other sports: the rest are disabled until one is unticked`, async () => {
    const user = userEvent.setup();
    render(<Harness initialPrimary="tennis" />);
    const picks = ["Running", "Strength", "Soccer", "Basketball", "Swimming"];
    for (const label of picks) await user.click(chips().getByRole("checkbox", { name: new RegExp(`^${label}`) }));

    expect(chips().getAllByRole("checkbox", { checked: true })).toHaveLength(MAX_SECONDARY_SPORTS);
    const golf = chips().getByRole("checkbox", { name: /^Golf/ });
    expect(golf).toBeDisabled();
    for (const label of picks) expect(chips().getByRole("checkbox", { name: new RegExp(`^${label}`) })).toBeEnabled();

    await user.click(chips().getByRole("checkbox", { name: /^Soccer/ }));
    expect(golf).toBeEnabled();
  });

  it("works from the keyboard: space toggles a chip, the select is a native select", async () => {
    const user = userEvent.setup();
    render(<Harness initialPrimary="golf" />);
    const cycling = chips().getByRole("checkbox", { name: /^Cycling/ });
    cycling.focus();
    await user.keyboard(" ");
    expect(cycling).toBeChecked();
    await user.keyboard(" ");
    expect(cycling).not.toBeChecked();
    expect(screen.getByLabelText("Main sport").tagName).toBe("SELECT");
  });

  it("shows the errors with the fields and describes the list by them", () => {
    render(<Harness errors={{ primary_sport: "Choose your main sport.", secondary_sports: SPORTS_CONFLICT_MESSAGE }} />);
    expect(screen.getByLabelText("Main sport")).toHaveAccessibleDescription("Choose your main sport.");
    expect(screen.getByText(SPORTS_CONFLICT_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("group", { name: SECONDARY_SPORTS_LABEL })).toHaveAccessibleDescription(expect.stringContaining(SPORTS_CONFLICT_MESSAGE));
  });
});
