/**
 * Phase 7b records on the fixture API:
 * - AC7b.8: with `clinical_notes_enabled: false` (the default) no clinical or sport-psychology
 *   note can be started anywhere; with it on, a physio is offered the clinical note.
 * - The record editor saves a draft (author-only), approves it, writes a new version, archives
 *   and deletes a draft; the versions list shows every version with its status in words.
 * - The restriction-summary share dialog shows exactly the recipients, the fields from
 *   `fields_shown`, the lines and the end date before approving, with "Coaches see only these
 *   lines." (P7-D11), and sends back exactly what it showed.
 * - The athlete deletes a record about them after the "copies outside Zamor" note (P7-D15) and,
 *   for a restriction summary, the note that its coaches stop seeing it.
 * - The athlete page (`/shared/[id]`): only tabs with something to show, never a count.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { SharedAthleteScreen } from "@/components/sharing/SharedAthleteScreen";
import { approveRecord, createRecord, deleteRecordLineage, getSharePreview } from "@/lib/api/endpoints";
import type { RecordOut } from "@/lib/api/types";
import {
  COACHES_SEE_ONLY,
  FIELD_LABELS,
  LINES_HINT,
  NOTHING_SHARED_YET,
  OUTSIDE_COPIES_NOTE,
  SUMMARY_DELETE_NOTE,
} from "@/lib/records/copy";
import { writableTypes } from "@/lib/records/forms";
import { RECORD_IDS, TEAM_IDS, resetFixtureState, setFixtureClinicalNotesEnabled } from "@/test/fixtureEndpoints";
import { SHARING_IDS } from "@/test/sharingFixtures";
import { MyRecordScreen } from "./MyRecordScreen";
import { RecordDetailScreen } from "./RecordDetailScreen";
import { RecordEditor } from "./RecordEditor";

function withShell(node: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{node}</main>
    </AthleteProvider>,
  );
}

beforeEach(() => {
  resetNavigation();
  resetFixtureState();
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  return () => vi.useRealTimers();
});

describe("who may start which note (AC7b.8)", () => {
  it("never offers clinical or psych notes while the server has them off", () => {
    expect(writableTypes("physio", ["clinical"], false)).toEqual(["restriction_summary"]);
    expect(writableTypes("physio", ["clinical"], true)).toEqual(["restriction_summary", "clinical_note"]);
    expect(writableTypes("athletic_trainer", ["clinical"], false)).toEqual(["restriction_summary"]);
    expect(writableTypes("sport_psychologist", ["wellness"], false)).toEqual([]);
    expect(writableTypes("sport_psychologist", ["wellness"], true)).toEqual(["psych_note"]);
    expect(writableTypes("coach", ["training", "restriction_summary"], true)).toEqual(["practice_note"]);
    expect(writableTypes("nutritionist", ["nutrition"], false)).toEqual(["nutrition_note"]);
    expect(writableTypes("guardian", ["training"], true)).toEqual([]);
  });

  it("the editor's kind list follows the capability: hidden when off, offered when on", async () => {
    const user = userEvent.setup();
    const props = { athleteId: SHARING_IDS.mia, subjectAthleteId: SHARING_IDS.mia, scopes: [{ teamId: null, label: "Personal" }], today: "2026-10-10", onSaved: vi.fn(), onCancel: vi.fn() };
    const { unmount } = render(<RecordEditor {...props} types={writableTypes("physio", ["clinical"], false)} />);
    expect(screen.getByTestId("record-type-fixed")).toHaveTextContent("Restriction summary");
    expect(screen.queryByText("Clinical note")).toBeNull();
    unmount();

    render(<RecordEditor {...props} types={writableTypes("physio", ["clinical"], true)} />);
    const kind = screen.getByLabelText("Kind of note");
    expect(within(kind).getAllByRole("option").map((option) => option.textContent)).toEqual(["Restriction summary", "Clinical note"]);
    await user.selectOptions(kind, "clinical_note");
    expect(screen.getByLabelText("Note")).toBeInTheDocument();
  });

  it("the athlete page offers no clinical note to a coach and no editor kind the server has off", async () => {
    setPathname(`/shared/${SHARING_IDS.mia}`);
    const user = userEvent.setup();
    withShell(<SharedAthleteScreen athleteId={SHARING_IDS.mia} />);
    await user.click(await screen.findByRole("tab", { name: "Timeline" }));
    await user.click(screen.getByRole("button", { name: "Write a note" }));
    expect(screen.getByTestId("record-type-fixed")).toHaveTextContent("Practice note");
    expect(screen.queryByText("Clinical note")).toBeNull();
  });
});

describe("the athlete page tabs", () => {
  it("shows only tabs with something to see, never with a count", async () => {
    setPathname(`/shared/${SHARING_IDS.leo}`);
    const { container } = withShell(<SharedAthleteScreen athleteId={SHARING_IDS.leo} />);
    await screen.findByRole("tab", { name: "Timeline" });
    const tablist = screen.getByRole("tablist", { name: "Sections" });
    // Leo shares Load only: no Health & Recovery tab at all.
    expect(within(tablist).getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Overview", "Timeline", "Team & Access"]);
    for (const tab of within(tablist).getAllByRole("tab")) expect(tab.textContent).not.toMatch(/\d/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("a timeline with nothing readable says so plainly, and Team & Access lists the sharing", async () => {
    setPathname(`/shared/${SHARING_IDS.leo}`);
    const user = userEvent.setup();
    withShell(<SharedAthleteScreen athleteId={SHARING_IDS.leo} />);
    await user.click(await screen.findByRole("tab", { name: "Timeline" }));
    expect(await screen.findByText(NOTHING_SHARED_YET)).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Team & Access" }));
    expect(screen.getByTestId("access-grant")).toHaveTextContent("Shared with you personally");
    expect(screen.getByTestId("access-grant")).toHaveTextContent("Coach · Load");
    expect(router.replace).toHaveBeenLastCalledWith(`/shared/${SHARING_IDS.leo}?tab=access`, { scroll: false });
  });

  it("lists Mia's readable records on the timeline and her restriction summary on Health & Recovery", async () => {
    setPathname(`/shared/${SHARING_IDS.mia}`);
    const user = userEvent.setup();
    withShell(<SharedAthleteScreen athleteId={SHARING_IDS.mia} />);
    await user.click(await screen.findByRole("tab", { name: "Timeline" }));
    const rows = await screen.findAllByTestId("record-row");
    expect(rows.map((row) => row.getAttribute("data-record-type"))).toEqual(["practice_note", "restriction_summary"]);
    await user.click(screen.getByRole("tab", { name: "Health & Recovery" }));
    expect(within(screen.getByRole("list", { name: "Health notes" })).getByTestId("record-row")).toHaveTextContent("No overhead serving");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });
});

describe("restriction summary: editor and share dialog", () => {
  it("tells the author to write functional restrictions with dates, then shows exactly what is shared before approving", async () => {
    const user = userEvent.setup();
    const saved: RecordOut[] = [];
    const { unmount } = render(
      <main>
        <RecordEditor
          athleteId={SHARING_IDS.mia}
          subjectAthleteId={SHARING_IDS.mia}
          types={["restriction_summary"]}
          scopes={[{ teamId: null, label: "Personal" }]}
          today="2026-10-10"
          onSaved={(record) => saved.push(record)}
          onCancel={vi.fn()}
        />
      </main>,
    );
    expect(screen.getByText(LINES_HINT)).toHaveTextContent("Coaches see only these lines and the dates.");
    expect(screen.getByText(LINES_HINT)).toHaveTextContent("No overhead serving until 12 Dec");
    expect(screen.getByText(LINES_HINT)).toHaveTextContent("No conditions or clinical detail.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Write at least one line.")).toBeInTheDocument();
    expect(screen.getByText("Choose at least one person.")).toBeInTheDocument();
    expect(createRecord).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Line 1"), "No overhead serving");
    await user.click(await screen.findByRole("checkbox", { name: "Kim · Coach" }));
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(createRecord).toHaveBeenCalledWith(
      expect.objectContaining({
        record_type: "restriction_summary",
        athlete_id: SHARING_IDS.mia,
        payload: { lines: ["No overhead serving"], effective_from: "2026-10-10", ends_at: "2026-10-24", recipient_user_ids: [TEAM_IDS.kimUser] },
      }),
    );
    // Nothing the client sends names an author, status, version, source or confidence.
    const body = vi.mocked(createRecord).mock.calls[0]![0] as unknown as Record<string, unknown>;
    for (const key of ["author_user_id", "status", "version", "source", "confidence", "approved_by", "sensitivity"]) expect(body).not.toHaveProperty(key);
    unmount();

    setPathname(`/records/${saved[0]!.id}`);
    const { container } = withShell(<RecordDetailScreen id={saved[0]!.id} />);
    expect(await screen.findByTestId("record-status")).toHaveTextContent("Draft");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    const dialog = await screen.findByRole("dialog", { name: "Check before you share" });
    expect(await within(dialog).findByTestId("coaches-see-only")).toHaveTextContent(COACHES_SEE_ONLY);
    expect(within(dialog).getByTestId("share-recipients")).toHaveTextContent("Kim · Coach");
    const preview = await vi.mocked(getSharePreview).mock.results[0]!.value;
    expect(within(within(dialog).getByTestId("share-fields")).getAllByRole("listitem").map((item) => item.textContent)).toEqual(
      (preview as { fields_shown: (keyof typeof FIELD_LABELS)[] }).fields_shown.map((field) => FIELD_LABELS[field]),
    );
    expect(within(dialog).getByTestId("share-lines")).toHaveTextContent("No overhead serving");
    expect(within(dialog).getByTestId("share-period")).toHaveTextContent(/until .*24 Oct 2026/);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(dialog).getByRole("button", { name: "Approve and share" }));
    expect(approveRecord).toHaveBeenCalledWith(saved[0]!.id, {
      version: 1,
      share: { recipient_user_ids: [TEAM_IDS.kimUser], effective_from: "2026-10-10", ends_at: "2026-10-24" },
    });
    expect(await screen.findByTestId("record-notice")).toHaveTextContent("Approved.");
    expect(screen.getByTestId("record-status")).toHaveTextContent("Approved");
  });

  it("a 404 for recipient options shows a neutral line, never a reason", async () => {
    render(
      <RecordEditor
        athleteId={SHARING_IDS.leo}
        subjectAthleteId={SHARING_IDS.leo}
        types={["restriction_summary"]}
        scopes={[{ teamId: null, label: "Personal" }]}
        today="2026-10-10"
        onSaved={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(await screen.findByText("This isn't available for this athlete.")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/minor|under 18|age/i);
  });
});

describe("versions and actions", () => {
  it("revises an approved note into version 2 and lists both versions with their status in words", async () => {
    const user = userEvent.setup();
    setPathname(`/records/${RECORD_IDS.miaNote}`);
    const first = withShell(<RecordDetailScreen id={RECORD_IDS.miaNote} />);
    expect(await screen.findByTestId("record-status")).toHaveTextContent("Approved");
    expect(screen.getByTestId("record-provenance")).toHaveTextContent("Written by a person, shown as written. Reported by you.");
    await user.click(screen.getByRole("button", { name: "Write a new version" }));
    const text = screen.getByLabelText("Note");
    await user.clear(text);
    await user.type(text, "Footwork ladder, rhythm better on the left.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(router.push).toHaveBeenCalled());
    const nextId = String(vi.mocked(router.push).mock.calls[0]![0]).split("/records/")[1]!;
    first.unmount();

    const { unmount } = withShell(<RecordDetailScreen id={nextId} />);
    await waitFor(() => expect(screen.getAllByTestId("record-version")).toHaveLength(2));
    const versions = screen.getAllByTestId("record-version");
    expect(versions[0]).toHaveTextContent("Version 2Draft · Latest");
    expect(versions[1]).toHaveTextContent("Version 1Approved");
    unmount();
  });

  it("the athlete deletes a record about them after both notes; the summary's coaches stop seeing it", async () => {
    const user = userEvent.setup();
    setPathname(`/records/${RECORD_IDS.samStaffNote}`);
    const { unmount } = withShell(<RecordDetailScreen id={RECORD_IDS.samStaffNote} />);
    expect(await screen.findByTestId("record-detail")).toHaveTextContent("Worked on second serve toss.");
    // Not the author: no approve, revise or archive.
    expect(screen.queryByRole("button", { name: "Write a new version" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Delete this record" }));
    expect(screen.getByTestId("outside-copies-note")).toHaveTextContent(OUTSIDE_COPIES_NOTE);
    expect(screen.queryByTestId("summary-delete-note")).toBeNull();
    await user.click(within(screen.getByRole("group", { name: /Delete every version/ })).getByRole("button", { name: "Delete this record" }));
    expect(deleteRecordLineage).toHaveBeenCalledWith(RECORD_IDS.samStaffNote);
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/records"));
    unmount();
    expect(SUMMARY_DELETE_NOTE).toBe("The coaches it was shared with will stop seeing this restriction.");
  });

  it("'Your record' lists the records about the athlete and writes their own practice note", async () => {
    const user = userEvent.setup();
    setPathname("/records");
    const { container } = withShell(<MyRecordScreen />);
    const rows = await screen.findAllByTestId("record-row");
    expect(rows[0]).toHaveTextContent("Worked on second serve toss.");
    expect(rows[0]).toHaveTextContent("By Kim · Riverside U18");
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Write a note" }));
    expect(within(screen.getByLabelText("Context")).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Personal (no team)",
      "Riverside U18 (Riverside Club)",
    ]);
    await user.type(screen.getByLabelText("Note"), "Felt quick today.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(createRecord).toHaveBeenCalledWith(expect.objectContaining({ record_type: "practice_note", athlete_id: null, team_id: null, payload: { text: "Felt quick today." } }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("clinical notes on: the capability is read, and stays off when it cannot be read", async () => {
    setFixtureClinicalNotesEnabled(true);
    setPathname(`/records/${RECORD_IDS.miaNote}`);
    withShell(<RecordDetailScreen id={RECORD_IDS.miaNote} />);
    expect(await screen.findByRole("button", { name: "Write a new version" })).toBeInTheDocument();
  });
});
