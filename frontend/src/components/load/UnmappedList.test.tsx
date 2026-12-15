import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthResponse, KBActivityOut } from "@/lib/api/types";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation } from "@/test/navigation";

const { me } = vi.hoisted(() => ({ me: vi.fn<() => Promise<AuthResponse>>() }));

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  me: () => me(),
}));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { NO_CAPABILITIES } from "@/lib/sport/capabilities";
import { PICKER_TITLE, describeActivity, filterActivities, pickerRememberLabel } from "./ActivityPicker";
import { UnmappedList } from "./UnmappedList";

const STRENGTH_ATHLETE: AuthResponse = {
  user: { id: "u-1", email: "ana@example.com", created_at: "2026-01-01T00:00:00Z", email_verified: true, primary_use: "athlete" },
  athlete: {
    id: "a-1",
    display_name: "Ana",
    date_of_birth: "1995-05-05",
    is_minor: false,
    primary_sport: "strength",
    secondary_sports: [],
    handedness: "right",
    timezone: "UTC",
    units: "metric",
    capabilities: NO_CAPABILITIES,
  },
};

describe("UnmappedList", () => {
  beforeEach(() => {
    resetNavigation();
    me.mockReset();
  });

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

  it("renders nothing when everything was matched", () => {
    const { container } = render(<UnmappedList items={[]} onPick={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole("button", { name: PICKER_TITLE })).not.toBeInTheDocument();
  });

  it("opens the picker, filters the knowledge base and reports the choice", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={onPick} />);

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    // Named in the question and in "Remember this", which is on by default.
    expect(within(dialog).getAllByText(/red-ball footwork/)).toHaveLength(2);
    expect(within(dialog).getByRole("checkbox", { name: pickerRememberLabel("red-ball footwork") })).toBeChecked();

    const list = await within(dialog).findByRole("list", { name: "Activities" });
    expect(within(list).getAllByRole("button")).toHaveLength(26);
    // Tennis first when no profile is available (the first supported sport).
    expect(within(list).getAllByRole("button")[0]).toHaveTextContent("Serve practice");

    await user.type(within(dialog).getByLabelText("Search activities"), "footwork");
    expect(within(list).getAllByRole("button")).toHaveLength(1);
    expect(within(list).getByRole("button", { name: /Tennis footwork drill/ })).toHaveTextContent("Tennis · Drill · by minutes");

    await user.click(within(list).getByRole("button", { name: /Tennis footwork drill/ }));
    // The parent gets the knowledge-base item (its id to save, its display name to show) and
    // whether to remember the phrase.
    expect(onPick).toHaveBeenCalledWith(
      WEEKLY_LOAD_FIXTURE.unmapped[0],
      expect.objectContaining({ id: "tennis_footwork_drill", name: "Tennis footwork drill" }),
      true,
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("lists the athlete's primary sport first when the profile is available", async () => {
    const user = userEvent.setup();
    me.mockResolvedValue(STRENGTH_ATHLETE);
    render(
      <AthleteProvider>
        <UnmappedList items={WEEKLY_LOAD_FIXTURE.unmapped} onPick={vi.fn()} />
      </AthleteProvider>,
    );

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const list = await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    await waitFor(() => expect(within(list).getAllByRole("button")[0]).toHaveTextContent("Back squat"));
    expect(within(list).getAllByRole("button")).toHaveLength(26);
    expect(within(list).getAllByRole("button")[10]).toHaveTextContent("Serve practice");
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
    { id: "tennis_serve_practice", name: "Serve practice", sport: "tennis", kind: "sport_drill", base_unit: "count", movement_patterns: [], regions: [] },
    { id: "back_squat", name: "Back squat", sport: "strength", kind: "strength", base_unit: "reps", movement_patterns: [], regions: [] },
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
