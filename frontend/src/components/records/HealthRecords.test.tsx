/**
 * The athlete's two private record types on `/records` (2026-12-04; review section 4.8,
 * docs/API.md "Health problems", "Measurements"), on the fixture API:
 * - Health problems: the plain-text rows with the days-missed band in words, the one private
 *   line, add / edit / delete, and no field for a cause or a name for it.
 * - Measurements: grouped by kind, oldest to newest, left and right side by side, exactly as
 *   entered; no threshold, band, colour, verdict or side comparison; the kind pre-fills its unit.
 * - Both are shown to every athlete, minors included; the staff-notes timeline stays adults only.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import {
  createHealthProblem,
  createMeasurement,
  deleteHealthProblem,
  deleteMeasurement,
  listRecords,
  listTeams,
  updateHealthProblem,
  updateMeasurement,
} from "@/lib/api/endpoints";
import { PROBLEMS_PRIVATE_NOTE, STAFF_NOTES_ADULTS_ONLY } from "@/lib/records/healthCopy";
import { HEALTH_RECORD_IDS, resetFixtureState, setFixtureHealthProblems, setFixtureMeasurements, setFixtureMinor } from "@/test/fixtureEndpoints";
import { HealthProblemsSection } from "./HealthProblemsSection";
import { MeasurementsSection } from "./MeasurementsSection";
import { MyRecordScreen } from "./MyRecordScreen";

const TODAY = "2026-10-10";
/** No verdict colours and no words that judge a value or compare the two sides. */
const VERDICT_COLOURS = /\b(?:text|bg|border)-(?:red|green|emerald|rose|error|amber|orange|yellow)\b/;
const JUDGEMENT = /\b(?:difference|deficit|asymmetr\w*|normal|abnormal|good|bad|low|high|weak|strong|stronger|weaker|better|worse|target|threshold|typical|%)/i;

function withShell(node: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{node}</main>
    </AthleteProvider>,
  );
}

beforeEach(() => {
  resetNavigation();
  setPathname("/records");
  resetFixtureState();
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  return () => vi.useRealTimers();
});

describe("Health problems", () => {
  it("lists the athlete's records in plain text, newest first, with the band in words and the private line", async () => {
    const { container } = render(
      <main>
        <HealthProblemsSection today={TODAY} />
      </main>,
    );
    const section = screen.getByRole("region", { name: "Health problems" });
    const rows = await within(section).findAllByTestId("health-problem-row");
    expect(rows.map((row) => row.querySelector("p")?.textContent)).toEqual([
      "Knee · left · since 2 Oct 2026 · Still going · started with a specific moment · 5 days missed (1 to 7 days)",
      "Shoulder · right · 3 Aug 2026 to 24 Aug 2026 · no specific moment · 12 days missed (8 to 28 days)",
    ]);
    expect(rows[0]).toHaveTextContent("Felt it on a wide forehand.");
    expect(within(section).getByTestId("health-problems-note")).toHaveTextContent(PROBLEMS_PRIVATE_NOTE);
    expect(PROBLEMS_PRIVATE_NOTE).toBe("Only you see these. Zamor records what you noticed, not what caused it; that belongs in a clinician's own note.");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("adds one: every field of the API and nothing else; no field for a cause or a name for it", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <HealthProblemsSection today={TODAY} />
      </main>,
    );
    await screen.findAllByTestId("health-problem-row");
    await user.click(screen.getByRole("button", { name: "Add a health problem" }));
    const form = screen.getByRole("form", { name: "New health problem" });
    expect(screen.getByRole("heading", { name: "New health problem" })).toHaveFocus();

    // The controls, by their labels: exactly these and no other.
    const labels = [...form.querySelectorAll("label")].map((label) => label.textContent?.replace(/\s*\(optional\)\s*/i, "").trim());
    expect(labels).toEqual(["When it started", "Body area", "Side", "Days of training or competition missed", "When it ended", "Private note"]);
    expect(within(form).getAllByRole("radiogroup")).toHaveLength(1);
    expect(form.textContent).not.toMatch(/cause|condition|what is it|name of/i);

    // The 18 areas and the sides come from the server, by name.
    const area = within(form).getByLabelText("Body area");
    expect(within(area).getAllByRole("option")).toHaveLength(19);
    expect(within(area).getAllByRole("option")[0]).toHaveTextContent("Choose an area");
    expect(within(within(form).getByLabelText("Side")).getAllByRole("option").map((option) => option.textContent)).toEqual(["Not said", "Left", "Right", "Both sides", "Centre"]);
    const moment = within(form).getByRole("radiogroup", { name: "Did it start with a specific moment?" });
    expect(within(moment).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["Yes", "No", "Not said"]);
    expect(within(moment).getByRole("radio", { name: "Not said" })).toBeChecked();
    expect(within(form).getByLabelText("When it started")).toHaveAttribute("max", TODAY);
    expect(await runAxe(container)).toHaveNoViolations();

    // Nothing chosen yet: the area is asked for, nothing is sent.
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByText("Choose a body area.")).toBeInTheDocument();
    expect(area).toHaveFocus();
    expect(createHealthProblem).not.toHaveBeenCalled();

    await user.selectOptions(area, "ankle");
    await user.selectOptions(within(form).getByLabelText("Side"), "right");
    await user.click(within(moment).getByRole("radio", { name: "Yes" }));
    const days = within(form).getByLabelText("Days of training or competition missed");
    await user.clear(days);
    await user.type(days, "30");
    await user.type(within(form).getByLabelText(/Private note/), "Rolled it at the net.");
    await user.click(within(form).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createHealthProblem).toHaveBeenCalledWith({
        onset_date: TODAY,
        area: "ankle",
        side: "right",
        sudden_onset: true,
        days_missed: 30,
        end_date: null,
        note: "Rolled it at the net.",
      }),
    );
    const rows = await screen.findAllByTestId("health-problem-row");
    await waitFor(() => expect(screen.getAllByTestId("health-problem-row")).toHaveLength(3));
    expect(screen.getAllByTestId("health-problem-row")[0]).toHaveTextContent(
      "Ankle · right · since 10 Oct 2026 · Still going · started with a specific moment · 30 days missed (more than 28 days)",
    );
    expect(rows.length).toBeGreaterThan(0);
    expect(screen.getByRole("status")).toHaveTextContent("Saved.");
    expect(screen.queryByRole("form", { name: "New health problem" })).toBeNull();
    expect(screen.getByRole("button", { name: "Add a health problem" })).toHaveFocus();
  });

  it("edits one (adds the end date) and deletes one after asking", async () => {
    const user = userEvent.setup();
    render(
      <main>
        <HealthProblemsSection today={TODAY} />
      </main>,
    );
    await screen.findAllByTestId("health-problem-row");
    await user.click(screen.getByRole("button", { name: "Edit: Knee, 2 Oct 2026" }));
    const form = screen.getByRole("form", { name: "Edit health problem" });
    expect(within(form).getByLabelText("Body area")).toHaveValue("knee");
    expect(within(form).getByLabelText("Side")).toHaveValue("left");
    expect(within(form).getByRole("radio", { name: "Yes" })).toBeChecked();
    expect(within(form).getByLabelText("Days of training or competition missed")).toHaveValue(5);

    // An end date before the start is refused here, before any request.
    const end = within(form).getByLabelText(/When it ended/);
    await user.type(end, "2026-09-30");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByText("The end date can't be before the start.")).toBeInTheDocument();
    expect(updateHealthProblem).not.toHaveBeenCalled();

    await user.clear(end);
    await user.type(end, "2026-10-09");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(updateHealthProblem).toHaveBeenCalledWith(HEALTH_RECORD_IDS.knee, {
        onset_date: "2026-10-02",
        area: "knee",
        side: "left",
        sudden_onset: true,
        days_missed: 5,
        end_date: "2026-10-09",
        note: "Felt it on a wide forehand.",
      }),
    );
    await waitFor(() =>
      expect(screen.getAllByTestId("health-problem-row")[0]).toHaveTextContent("Knee · left · 2 Oct 2026 to 9 Oct 2026 · started with a specific moment · 5 days missed (1 to 7 days)"),
    );

    await user.click(screen.getByRole("button", { name: "Delete: Shoulder, 3 Aug 2026" }));
    expect(deleteHealthProblem).not.toHaveBeenCalled();
    const confirm = screen.getByRole("group", { name: "Delete this record?" });
    await user.click(within(confirm).getByRole("button", { name: "Keep" }));
    expect(screen.queryByRole("group", { name: "Delete this record?" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Delete: Shoulder, 3 Aug 2026" }));
    await user.click(within(screen.getByRole("group", { name: "Delete this record?" })).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(deleteHealthProblem).toHaveBeenCalledWith(HEALTH_RECORD_IDS.shoulder));
    await waitFor(() => expect(screen.getAllByTestId("health-problem-row")).toHaveLength(1));
    expect(screen.getByRole("status")).toHaveTextContent("Deleted.");
  });

  it("says so when nothing is recorded, and shows the API's own message when a save is refused", async () => {
    setFixtureHealthProblems([]);
    const user = userEvent.setup();
    render(
      <main>
        <HealthProblemsSection today={TODAY} />
      </main>,
    );
    expect(await screen.findByText("Nothing recorded.")).toBeInTheDocument();
    vi.mocked(createHealthProblem).mockRejectedValueOnce(new Error("offline"));
    await user.click(await screen.findByRole("button", { name: "Add a health problem" }));
    await user.selectOptions(screen.getByLabelText("Body area"), "knee");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Couldn't save. Please try again.")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "New health problem" })).toBeInTheDocument();
  });
});

describe("Measurements", () => {
  it("groups by kind, oldest to newest, left and right side by side as entered, with no judgement", async () => {
    const { container } = render(
      <main>
        <MeasurementsSection today={TODAY} />
      </main>,
    );
    const section = screen.getByRole("region", { name: "Measurements" });
    const groups = await within(section).findAllByTestId("measurement-group");
    // The server's kind order, only kinds with entries.
    expect(groups.map((group) => within(group).getByRole("heading").textContent)).toEqual(["Shoulder internal rotation range", "Grip strength"]);
    const [rotation, grip] = groups as [HTMLElement, HTMLElement];
    const list = within(rotation).getByRole("list", { name: "Shoulder internal rotation range" });
    expect(within(list).getAllByTestId("measurement-row").map((row) => [...row.querySelectorAll("p")].map((p) => p.textContent))).toEqual([
      ["1 Jul 2026 · Club physio", "Left 60 deg · Right 45 deg"],
      ["20 Aug 2026 · Club physio", "Left 61 deg · Right 47 deg"],
      ["1 Oct 2026 · Club physio", "Left 62 deg · Right 48 deg", "Seated, arm at 90 degrees."],
    ]);
    // One side only: the other reads "not entered", never a zero.
    expect(within(grip).getByTestId("measurement-sides")).toHaveTextContent("Left not entered · Right 41.5 kg");
    expect(within(grip).getByTestId("measurement-row")).toHaveTextContent("12 Aug 2026");

    expect(within(section).getByTestId("measurements-note")).toHaveTextContent("Taken by a professional, shown as you entered them. Only you see these.");
    // No threshold, band, colour, verdict or side comparison anywhere; no chart.
    expect(section.textContent).not.toMatch(JUDGEMENT);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(container.querySelector("svg, canvas, meter, progress")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("adds one: the kind pre-fills its unit, one side is enough, and the values go as entered", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <MeasurementsSection today={TODAY} />
      </main>,
    );
    await screen.findAllByTestId("measurement-group");
    await user.click(screen.getByRole("button", { name: "Add a measurement" }));
    const form = screen.getByRole("form", { name: "New measurement" });
    const kind = within(form).getByLabelText("Kind");
    expect(within(kind).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Shoulder internal rotation range",
      "Shoulder external rotation range",
      "Shoulder external rotation strength",
      "Shoulder internal rotation strength",
      "Hip internal rotation range",
      "Grip strength",
      "Other",
    ]);
    const unit = within(form).getByLabelText("Unit");
    expect(unit).toHaveValue("deg");
    await user.selectOptions(kind, "grip_strength_kg");
    expect(unit).toHaveValue("kg");
    // A kind without a usual unit clears the suggestion, and asks for one.
    await user.selectOptions(kind, "shoulder_er_strength");
    expect(unit).toHaveValue("");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByText("Enter a left or a right value.")).toBeInTheDocument();
    expect(within(form).getByText("Enter the unit, up to 16 characters.")).toBeInTheDocument();
    expect(within(form).getByLabelText("Left")).toHaveFocus();
    expect(createMeasurement).not.toHaveBeenCalled();

    await user.type(within(form).getByLabelText("Left"), "abc");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByText("Enter a number.")).toBeInTheDocument();
    expect(createMeasurement).not.toHaveBeenCalled();

    await user.clear(within(form).getByLabelText("Left"));
    await user.type(within(form).getByLabelText("Right"), "18,5");
    await user.type(unit, "kg");
    await user.type(within(form).getByLabelText(/Measured by/), "  Sam, club physio ");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(createMeasurement).toHaveBeenCalledWith({
        date: TODAY,
        measured_by: "Sam, club physio",
        kind: "shoulder_er_strength",
        left_value: null,
        right_value: 18.5,
        unit: "kg",
        note: null,
      }),
    );
    await waitFor(() => expect(screen.getAllByTestId("measurement-group")).toHaveLength(3));
    const added = screen.getAllByTestId("measurement-group").find((group) => group.dataset.kind === "shoulder_er_strength")!;
    expect(added).toHaveTextContent("10 Oct 2026 · Sam, club physio");
    expect(within(added).getByTestId("measurement-sides")).toHaveTextContent("Left not entered · Right 18.5 kg");
    expect(screen.getByRole("status")).toHaveTextContent("Saved.");
    expect(screen.getByRole("button", { name: "Add a measurement" })).toHaveFocus();
  });

  it("edits one (its own unit is kept) and deletes one after asking", async () => {
    const user = userEvent.setup();
    render(
      <main>
        <MeasurementsSection today={TODAY} />
      </main>,
    );
    await screen.findAllByTestId("measurement-group");
    await user.click(screen.getByRole("button", { name: "Edit: Shoulder internal rotation range, 1 Oct 2026" }));
    const form = screen.getByRole("form", { name: "Edit measurement" });
    expect(within(form).getByLabelText("Kind")).toHaveValue("shoulder_internal_rotation_deg");
    expect(within(form).getByLabelText("Left")).toHaveValue("62");
    expect(within(form).getByLabelText("Right")).toHaveValue("48");
    expect(within(form).getByLabelText("Unit")).toHaveValue("deg");
    const right = within(form).getByLabelText("Right");
    await user.clear(right);
    await user.type(right, "50");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(updateMeasurement).toHaveBeenCalledWith(HEALTH_RECORD_IDS.rotationOctober, {
        date: "2026-10-01",
        measured_by: "Club physio",
        kind: "shoulder_internal_rotation_deg",
        left_value: 62,
        right_value: 50,
        unit: "deg",
        note: "Seated, arm at 90 degrees.",
      }),
    );
    expect(await screen.findByText("Left 62 deg · Right 50 deg")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete: Grip strength, 12 Aug 2026" }));
    expect(deleteMeasurement).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole("group", { name: "Delete this measurement?" })).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(deleteMeasurement).toHaveBeenCalledWith(HEALTH_RECORD_IDS.grip));
    await waitFor(() => expect(screen.getAllByTestId("measurement-group")).toHaveLength(1));
    expect(screen.getByRole("status")).toHaveTextContent("Deleted.");
  });

  it("says so when nothing is recorded", async () => {
    setFixtureMeasurements([]);
    render(
      <main>
        <MeasurementsSection today={TODAY} />
      </main>,
    );
    expect(await screen.findByText("Nothing recorded.")).toBeInTheDocument();
    expect(screen.queryByTestId("measurement-group")).toBeNull();
  });
});

describe("'Your record' with the two private record types", () => {
  it("an adult sees the staff-notes timeline and both sections", async () => {
    const { container } = withShell(<MyRecordScreen />);
    expect(await screen.findAllByTestId("record-row")).not.toHaveLength(0);
    expect(await screen.findAllByTestId("health-problem-row")).toHaveLength(2);
    expect(await screen.findAllByTestId("measurement-group")).toHaveLength(2);
    expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual(["Timeline", "Health problems", "Measurements"]);
    expect(screen.queryByTestId("staff-notes-adults-only")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("an athlete under 18 gets both sections too; only the staff-notes part stays adults only", async () => {
    setFixtureMinor(true);
    const user = userEvent.setup();
    const { container } = withShell(<MyRecordScreen />);
    expect(await screen.findAllByTestId("health-problem-row")).toHaveLength(2);
    expect(await screen.findAllByTestId("measurement-group")).toHaveLength(2);
    expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual(["Health problems", "Measurements"]);
    // The Phase 7b part is not offered and not fetched.
    expect(screen.getByTestId("staff-notes-adults-only")).toHaveTextContent(STAFF_NOTES_ADULTS_ONLY);
    expect(STAFF_NOTES_ADULTS_ONLY).toBe("Notes written by coaches and staff are for people aged 18 or over.");
    expect(screen.queryByRole("button", { name: "Write a note" })).toBeNull();
    expect(screen.queryByRole("search")).toBeNull();
    expect(listRecords).not.toHaveBeenCalled();
    expect(listTeams).not.toHaveBeenCalled();
    // A minor can add to their own log.
    await user.click(screen.getByRole("button", { name: "Add a measurement" }));
    await user.type(screen.getByLabelText("Left"), "55");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(createMeasurement).toHaveBeenCalledWith(expect.objectContaining({ kind: "shoulder_internal_rotation_deg", left_value: 55, right_value: null, unit: "deg" })));
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
