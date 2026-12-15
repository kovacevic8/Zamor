import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getSharedMatches, getSharedSessions, getSharedSoreness, getSharedWeeklyLoad, getSharedWellness } from "@/lib/api/endpoints";
import { SHARED_EMPTY_TITLE, SHARED_NOT_FOUND_DESCRIPTION, sharedBanner } from "@/lib/sharing/copy";
import { resetFixtureState, revokeFixtureSharedAthlete, setFixtureAccessLog } from "@/test/fixtureEndpoints";
import { SESSION_DETAIL_FIXTURE } from "@/test/loadFixtures";
import { GUIDANCE_MESSAGE_FIXTURE } from "@/test/phase3Fixtures";
import { SHARING_IDS } from "@/test/sharingFixtures";
import { SHARED_LIST_LABEL, SharedAthletesScreen } from "./SharedAthletesScreen";
import { SharedAthleteScreen } from "./SharedAthleteScreen";

describe("Shared with you", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/shared");
    resetFixtureState();
    setFixtureAccessLog([]);
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("lists the athletes who share with me, with role, categories and end date", async () => {
    const { container } = render(
      <main>
        <SharedAthletesScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: SHARED_LIST_LABEL });
    const [mia, leo] = within(list).getAllByTestId("shared-athlete");
    expect(mia).toHaveTextContent("Mia");
    expect(mia).toHaveTextContent("As their coach · until");
    expect(within(mia!).getByRole("list", { name: "What Mia shares" })).toHaveTextContent("TrainingLoadMatchesWellnessSoreness and pain");
    expect(within(mia!).getByRole("link")).toHaveAttribute("href", `/shared/${SHARING_IDS.mia}`);
    expect(leo).toHaveTextContent("Load");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("has a plain empty state", async () => {
    revokeFixtureSharedAthlete(SHARING_IDS.mia);
    revokeFixtureSharedAthlete(SHARING_IDS.leo);
    const { container } = render(
      <main>
        <SharedAthletesScreen />
      </main>,
    );
    expect(await screen.findByText(SHARED_EMPTY_TITLE)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows one category at a time, read-only, with the banner and no free text", async () => {
    const user = userEvent.setup();
    setPathname(`/shared/${SHARING_IDS.mia}`);
    const { container } = render(
      <main>
        <SharedAthleteScreen athleteId={SHARING_IDS.mia} />
      </main>,
    );
    expect(await screen.findByTestId("shared-banner")).toHaveTextContent(sharedBanner("Mia"));
    expect(sharedBanner("Mia")).toBe("Mia shared this with you. Views are recorded and visible to them.");

    // Training first: sessions without the athlete's own words.
    const sessions = await screen.findAllByTestId("shared-session");
    expect(sessions).toHaveLength(1);
    expect(sessions[0]).toHaveTextContent("Tennis side to side drill · 20 min");
    expect(sessions[0]).toHaveTextContent("Session RPE 7");
    // What the session rests on, in facts, instead of a confidence word (2026-12-02).
    expect(sessions[0]).toHaveTextContent(/(Stated|Logged): duration, effort rating\./);
    expect(sessions[0]).not.toHaveTextContent(/confidence/i);
    // An unknown id reads as unmatched; a unit outside the allowlist arrives as "count".
    expect(sessions[0]).toHaveTextContent("40 (count)");
    expect(sessions[0]).not.toHaveTextContent(/40 count/);
    expect(document.body.textContent).not.toContain(SESSION_DETAIL_FIXTURE.activities[0]!.name_raw);
    expect(document.body.textContent).not.toContain(SESSION_DETAIL_FIXTURE.activities[0]!.assumptions?.[0] ?? "Took");
    expect(document.body.textContent).not.toContain(SESSION_DETAIL_FIXTURE.original_text);
    // Only the open category is fetched (each fetch is a recorded view for the athlete).
    expect(getSharedSessions).toHaveBeenCalledTimes(1);
    expect(getSharedWeeklyLoad).not.toHaveBeenCalled();
    expect(getSharedWellness).not.toHaveBeenCalled();
    expect(await runAxe(container)).toHaveNoViolations();

    const tabs = screen.getByRole("group", { name: "What they share" });
    await user.click(within(tabs).getByRole("button", { name: "Load" }));
    const total = await screen.findByText("Weekly total");
    expect(total.closest("[data-testid=load-stat]")).toHaveTextContent(/AU/);
    // The weekly total shows its source; the confidence the API sends with a week describes the
    // body-region estimates, so it sits on those rows and not beside the total (2026-12-02).
    expect(total.closest("[data-testid=load-stat]")).toHaveTextContent("Reported by you");
    expect(total.closest("[data-testid=load-stat]")).not.toHaveTextContent(/confidence/i);
    expect((await screen.findAllByTestId("shared-region")).length).toBeGreaterThan(3);
    // Region rows: the share of the athlete's reference, never an AU figure (2026-12-02).
    expect(screen.getAllByTestId("compact-load-value")[0]).toHaveTextContent(/about \d+%/);
    expect(screen.getAllByTestId("compact-load-value")[0]).not.toHaveTextContent(/\bAU\b/);
    expect(screen.getAllByTestId("compact-load-value")[0]).not.toHaveTextContent(/confidence/i);
    expect(getSharedWeeklyLoad).toHaveBeenCalledWith(SHARING_IDS.mia, "2026-10-05");
    await user.click(screen.getByRole("button", { name: "Previous week" }));
    await waitFor(() => expect(getSharedWeeklyLoad).toHaveBeenLastCalledWith(SHARING_IDS.mia, "2026-09-28"));
    expect(screen.getByRole("button", { name: "Next week" })).toBeEnabled();

    // Phase 7b: wellness and soreness live on the Health & Recovery tab of the athlete page.
    await user.click(screen.getByRole("tab", { name: "Health & Recovery" }));
    const healthTabs = screen.getByRole("group", { name: "What they share" });
    await user.click(within(healthTabs).getByRole("button", { name: "Wellness" }));
    expect(await screen.findByTestId("wellness-table")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete check-in/ })).toBeNull();

    await user.click(within(screen.getByRole("group", { name: "What they share" })).getByRole("button", { name: "Soreness and pain" }));
    const entries = await screen.findByRole("list", { name: "Soreness and pain, last 14 days" });
    expect(within(entries).queryByRole("button")).toBeNull();
    expect(screen.getAllByTestId("guidance-message")[0]).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    // The grantee reads whose pain the guidance is about first; the guidance text itself is unchanged.
    const guidance = screen.getByTestId("soreness-guidance");
    // The lead-in says whose entries these are and carries no severity of its own.
    expect(within(guidance).getByTestId("guidance-lead-in").textContent).toBe("From their own entries, with the reason for each.");
    expect(within(guidance).getByTestId("guidance-lead-in")).not.toHaveTextContent(/severe|serious|several days/i);
    expect(guidance.firstElementChild).toBe(within(guidance).getByTestId("guidance-lead-in"));
    // One box per body area, each with the API's own reason sentences; never the old client wording.
    const boxes = within(guidance).getAllByTestId("guidance-box");
    expect(boxes.map((box) => box.querySelector("p")?.textContent)).toEqual(["Shoulder", "Knee"]);
    const reasonsOf = (box: HTMLElement) => within(within(box).getByTestId("guidance-reasons")).getAllByRole("listitem").map((item) => item.textContent);
    expect(reasonsOf(boxes[0]!)).toEqual(["You rated it 7 or more."]);
    expect(reasonsOf(boxes[1]!)).toEqual(["Logged on 3 or more days this week."]);
    for (const box of boxes) {
      expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
      expect(box).not.toHaveAttribute("role");
    }
    expect(guidance).not.toHaveTextContent(/Shown because of|severe pain|consecutive days/);
    // Entries are listed by body area; the athlete's notes are never part of a shared view.
    const rows = within(entries).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Sat 10 Oct · Thigh");
    expect(rows[1]).toHaveTextContent("Fri 9 Oct · Shoulder");
    expect(rows[1]).not.toHaveTextContent("During serves");
    expect(getSharedSoreness).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("tab", { name: "Overview" }));
    await user.click(within(screen.getByRole("group", { name: "What they share" })).getByRole("button", { name: "Matches" }));
    const matches = await screen.findAllByTestId("shared-match");
    expect(matches.length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toMatch(/Your rating/);
    expect(getSharedMatches).toHaveBeenCalledTimes(1);

    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the calm not-found state for an athlete who does not share, or stops while viewing", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<SharedAthleteScreen athleteId="a1a10000-0000-4000-8000-00000000ffff" />);
    expect(await screen.findByTestId("shared-not-found")).toHaveTextContent(SHARED_NOT_FOUND_DESCRIPTION);
    unmount();

    render(<SharedAthleteScreen athleteId={SHARING_IDS.mia} />);
    await screen.findAllByTestId("shared-session");
    revokeFixtureSharedAthlete(SHARING_IDS.mia);
    await user.click(within(screen.getByRole("group", { name: "What they share" })).getByRole("button", { name: "Load" }));
    expect(await screen.findByTestId("shared-not-found")).toBeInTheDocument();
    expect(screen.queryByText("Weekly total")).toBeNull();
  });
});
