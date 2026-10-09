import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { KBActivityOut } from "@/lib/api/types";
import { WEEKLY_LOAD_FIXTURE } from "@/lib/load/fixtures";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { PICKER_TITLE, describeActivity, filterActivities } from "./ActivityPicker";
import { ALL_MATCHED_MESSAGE, UnmappedList } from "./UnmappedList";

describe("UnmappedList", () => {
  beforeEach(() => resetNavigation());

  it("lists the fixture item with its date, reason and a link to the session", () => {
    render(<UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={vi.fn()} />);

    expect(screen.getByRole("heading", { name: "Not included yet" })).toBeInTheDocument();
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();
    expect(screen.getByText(/Wed 7 Oct/)).toBeInTheDocument();
    expect(screen.getByText("We couldn't match this to an activity we know.")).toHaveAttribute(
      "title",
      "no confident knowledge-base match",
    );
    expect(screen.getByRole("link", { name: "Open session" })).toHaveAttribute(
      "href",
      `/sessions/${WEEKLY_LOAD_FIXTURE.unmapped[0]!.session_id}`,
    );
    expect(screen.getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
  });

  it("switches the plain-words reason on reason_code, not on the reason text", () => {
    const [item] = WEEKLY_LOAD_FIXTURE.unmapped;
    render(
      <UnmappedList
        items={[
          { ...item!, activity_position: 5, reason: "engine text", reason_code: "missing_quantity" },
          { ...item!, activity_position: 6, reason: "engine text", reason_code: "unknown_id" },
        ]}
        onPick={vi.fn()}
      />,
    );
    expect(screen.getByText("We need a duration, a count or sets and reps to estimate this.")).toBeInTheDocument();
    expect(screen.getByText("The matched activity is not in the current knowledge base.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Open session" })).toHaveLength(2);
  });

  it("says so when everything was matched", () => {
    render(<UnmappedList items={[]} onPick={vi.fn()} />);
    expect(screen.getByText(ALL_MATCHED_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: PICKER_TITLE })).not.toBeInTheDocument();
  });

  it("opens the picker, filters the knowledge base and reports the choice", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={onPick} />);

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    expect(within(dialog).getByText(/red-ball footwork/)).toBeInTheDocument();

    const list = await within(dialog).findByRole("list", { name: "Activities" });
    expect(within(list).getAllByRole("button")).toHaveLength(26);
    // Tennis first for a tennis athlete.
    expect(within(list).getAllByRole("button")[0]).toHaveTextContent("Serve practice");

    await user.type(within(dialog).getByLabelText("Search activities"), "footwork");
    expect(within(list).getAllByRole("button")).toHaveLength(1);
    expect(within(list).getByRole("button", { name: /Tennis footwork drill/ })).toHaveTextContent("Tennis · Drill · by minutes");

    await user.click(within(list).getByRole("button", { name: /Tennis footwork drill/ }));
    expect(onPick).toHaveBeenCalledWith(WEEKLY_LOAD_FIXTURE.unmapped[0], "tennis_footwork_drill");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows an empty result and lets the athlete close without choosing", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={onPick} />);

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog");
    await within(dialog).findByRole("list", { name: "Activities" });
    await user.type(within(dialog).getByLabelText("Search activities"), "zzz");
    expect(within(dialog).getByText("No activities match “zzz”.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onPick).not.toHaveBeenCalled();
  });
});

describe("filterActivities", () => {
  const items: KBActivityOut[] = [
    { id: "tennis_serve_practice", name: "Serve practice", sport: "tennis", kind: "sport_drill", base_unit: "count" },
    { id: "back_squat", name: "Back squat", sport: "strength", kind: "strength", base_unit: "reps" },
  ];

  it("describes an activity without repeating a shared sport and kind label", () => {
    expect(describeActivity(items[0]!)).toBe("Tennis · Drill · by count");
    expect(describeActivity(items[1]!)).toBe("Strength · by reps");
  });

  it("matches name, id words, sport and kind, case-insensitively", () => {
    expect(filterActivities(items, "")).toHaveLength(2);
    expect(filterActivities(items, "SERVE")).toEqual([items[0]]);
    expect(filterActivities(items, "back sq")).toEqual([items[1]]);
    expect(filterActivities(items, "strength")).toEqual([items[1]]);
    expect(filterActivities(items, "nothing")).toEqual([]);
  });
});
