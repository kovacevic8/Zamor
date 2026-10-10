import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { FIXTURE_SESSION_IDS, WEEKLY_SESSIONS_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import {
  FIXTURE_FALLBACK_REPORT_START,
  FIXTURE_UNAVAILABLE_REPORT_START,
  SAFE_FALLBACK_FIXTURE,
  WEEKLY_REPORT_FIXTURE,
} from "@/test/phase3Fixtures";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWeeklyReport, regenerateWeeklyReport } from "@/lib/api/endpoints";
import { REGENERATE_LIMIT_MESSAGE } from "@/lib/phase3/hooks";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import {
  NARRATIVE_FALLBACK_NOTE,
  NARRATIVE_HEADING,
  NARRATIVE_LABEL,
  NARRATIVE_STALE_NOTE,
  NARRATIVE_UNAVAILABLE,
  NarrativeCard,
  REGENERATE_LABEL,
  UNKNOWN_SESSION_CHIP,
  citationLabel,
} from "./NarrativeCard";

const report = vi.mocked(getWeeklyReport);
const regenerate = vi.mocked(regenerateWeeklyReport);

describe("NarrativeCard", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/trends");
    resetFixtureState();
  });

  it("shows the AI label, the paragraphs and citation chips linking to the cited sessions", async () => {
    const { container } = render(<NarrativeCard start="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} />);
    expect(screen.getByRole("heading", { name: NARRATIVE_HEADING })).toBeInTheDocument();
    expect(screen.getByText(NARRATIVE_LABEL)).toBeInTheDocument();

    const paragraphs = await screen.findByTestId("narrative-paragraphs");
    for (const paragraph of WEEKLY_REPORT_FIXTURE.paragraphs) {
      expect(within(paragraphs).getByText(paragraph.text)).toBeInTheDocument();
    }
    const chips = within(paragraphs).getAllByTestId("citation-chip");
    expect(chips).toHaveLength(4);
    expect(chips[0]).toHaveTextContent("Mon 5 Oct · Tennis");
    expect(chips[0]).toHaveAttribute("href", `/sessions/${FIXTURE_SESSION_IDS.monday}`);
    expect(chips[1]).toHaveTextContent("Wed 7 Oct · Tennis");
    expect(chips[2]).toHaveTextContent("Sat 10 Oct · Strength");
    expect(chips[3]).toHaveAttribute("href", `/sessions/${FIXTURE_SESSION_IDS.wednesday}`);
    expect(screen.getByTestId("narrative-generated-at")).toHaveTextContent(/^Written /);
    expect(citationLabel("unknown", WEEKLY_SESSIONS_FIXTURE)).toBe(UNKNOWN_SESSION_CHIP);
    expect(screen.queryByTestId("narrative-stale")).not.toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/risk|injur|danger|diagnos/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the API's fallback text in a muted box with the numbers-are-yours note, and no citations", async () => {
    render(<NarrativeCard start={FIXTURE_FALLBACK_REPORT_START} sessions={WEEKLY_SESSIONS_FIXTURE} />);
    const box = await screen.findByTestId("narrative-fallback");
    expect(box).toHaveTextContent(SAFE_FALLBACK_FIXTURE);
    expect(box).toHaveTextContent(NARRATIVE_FALLBACK_NOTE);
    expect(box.className).toContain("bg-surface-muted");
    expect(screen.queryAllByTestId("citation-chip")).toHaveLength(0);
  });

  it("says plainly when the stored summary is stale, and drops the line once a fresh one arrives", async () => {
    const user = userEvent.setup();
    report.mockResolvedValueOnce({ ...WEEKLY_REPORT_FIXTURE, stale: true });
    const { container } = render(<NarrativeCard start="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} />);
    const note = await screen.findByTestId("narrative-stale");
    expect(note).toHaveTextContent(NARRATIVE_STALE_NOTE);
    expect(note.className).toContain("text-muted");
    expect(note).not.toHaveAttribute("role");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByTestId("narrative-paragraphs")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: REGENERATE_LABEL }));
    await vi.waitFor(() => expect(screen.queryByTestId("narrative-stale")).not.toBeInTheDocument());
  });

  it("says when the narrative is not available", async () => {
    render(<NarrativeCard start={FIXTURE_UNAVAILABLE_REPORT_START} sessions={[]} />);
    expect(await screen.findByTestId("narrative-unavailable")).toHaveTextContent(NARRATIVE_UNAVAILABLE);
    expect(screen.getByTestId("narrative-generated-at")).toHaveTextContent("Not written yet");
  });

  it("regenerates on request and reads 'You can regenerate again tomorrow.' once the daily limit is hit", async () => {
    const user = userEvent.setup();
    render(<NarrativeCard start="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} />);
    await screen.findByTestId("narrative-paragraphs");
    const button = () => screen.getByRole("button", { name: REGENERATE_LABEL });
    for (let i = 0; i < 3; i += 1) {
      await user.click(button());
      await vi.waitFor(() => expect(button()).toBeEnabled());
      expect(screen.queryByTestId("regenerate-notice")).not.toBeInTheDocument();
    }
    expect(regenerate).toHaveBeenCalledTimes(3);
    expect(regenerate).toHaveBeenCalledWith("2026-10-05");
    await user.click(button());
    expect(await screen.findByTestId("regenerate-notice")).toHaveTextContent(REGENERATE_LIMIT_MESSAGE);
    expect(button()).toBeDisabled();
    expect(screen.getByTestId("narrative-paragraphs")).toBeInTheDocument();
  });

  it("shows a retry when the report cannot be fetched", async () => {
    const user = userEvent.setup();
    report.mockRejectedValueOnce(new TypeError("offline"));
    render(<NarrativeCard start="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch this week's summary. Please try again.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("narrative-paragraphs")).toBeInTheDocument();
  });
});
