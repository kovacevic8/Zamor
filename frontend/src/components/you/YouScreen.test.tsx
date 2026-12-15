import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { GUIDANCE_MESSAGE_FIXTURE, VOCABULARY_FIXTURE } from "@/test/phase3Fixtures";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { deleteSoreness, deleteVocabulary, deleteWellness, listVocabulary, logout } from "@/lib/api/endpoints";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { resetFixtureState, setFixtureMinor } from "@/test/fixtureEndpoints";
import { NO_PHRASES_MESSAGE, SAVED_PHRASES_LABEL } from "./VocabularyList";
import { MEAN_ROW_LABEL } from "./WellnessTable";
import { HANDEDNESS_HEADING } from "@/lib/tennis/copy";
import { SORENESS_LIST_LABEL, YOU_TITLE, YouScreen } from "./YouScreen";

async function renderYou() {
  const utils = render(
    <main>
      <YouScreen />
    </main>,
  );
  await screen.findByRole("list", { name: SAVED_PHRASES_LABEL });
  await screen.findByTestId("wellness-table");
  await screen.findByRole("list", { name: SORENESS_LIST_LABEL });
  return utils;
}

describe("YouScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("is titled You and lists saved phrases, the last 14 days of check-ins with the 28-day means, and the entries", async () => {
    const { container } = await renderYou();
    expect(screen.getByRole("heading", { level: 1, name: YOU_TITLE })).toBeInTheDocument();
    // Trim of 2026-12-03: no paragraph under the title; the method lives on /science.
    expect(screen.queryByText(/are private unless you share them/)).toBeNull();
    expect(screen.getByRole("link", { name: /How Zamor works/ })).toHaveAttribute("href", "/science");

    // Phase 5: the sharing indicator and links.
    expect(await screen.findByTestId("shared-with-indicator")).toHaveTextContent("Shared with 1 person");
    const sharing = screen.getByRole("navigation", { name: "Sharing" });
    expect(within(sharing).getByRole("link", { name: /Sharing and who can see what/ })).toHaveAttribute("href", "/you/sharing");
    expect(within(sharing).getByRole("link", { name: /Who viewed what/ })).toHaveAttribute("href", "/you/sharing/history");
    expect(within(sharing).getByRole("link", { name: /Athletes who share with you/ })).toHaveAttribute("href", "/shared");
    // Phase 6: export and account deletion.
    expect(screen.getByRole("heading", { level: 2, name: "Your data" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Get a copy of your data or delete your account/ })).toHaveAttribute("href", "/you/data");

    const phrases = within(screen.getByRole("list", { name: SAVED_PHRASES_LABEL })).getAllByRole("listitem");
    expect(phrases).toHaveLength(3);
    // In the API's order: sorted by phrase.
    expect(phrases[0]).toHaveTextContent("“nordics”");
    expect(phrases[1]).toHaveTextContent("“red ball footwork”");
    expect(phrases[1]).toHaveTextContent("Tennis footwork drill");

    const table = screen.getByTestId("wellness-table");
    const rows = within(table).getAllByTestId("wellness-row");
    expect(rows).toHaveLength(10);
    expect(rows[0]).toHaveTextContent("Fri 9 Oct");
    expect(within(rows[0]!).getAllByRole("cell").slice(0, 4).map((cell) => cell.textContent)).toEqual(["4", "5", "3", "4"]);
    const means = within(table).getByTestId("wellness-means");
    expect(means).toHaveTextContent(MEAN_ROW_LABEL);
    // The scale sits beside the mean (review 2.4).
    expect(within(means).getByTestId("wellness-mean-scale")).toHaveTextContent("(1 to 7)");
    expect(within(means).getAllByRole("cell").slice(0, 4).map((cell) => cell.textContent)).toEqual(["4.9", "3.4", "2.8", "3.2"]);
    expect(screen.getByTestId("wellness-days-logged")).toHaveTextContent("10 days logged, last 28 days");
    // The table says what 1 and 7 mean for each item (sleep runs the other way).
    expect(screen.getByTestId("wellness-scale")).toHaveTextContent("Sleep: 1 very poor to 7 very good. Fatigue, stress and soreness: 1 none to 7 extreme.");
    expect(screen.queryByText(/Means over the 28 days before today/)).toBeNull();

    expect(within(screen.getByRole("list", { name: SORENESS_LIST_LABEL })).getAllByRole("listitem")).toHaveLength(7);
    // Entries show under their body area (the seeded ones were logged against a load region).
    const entries = within(screen.getByRole("list", { name: SORENESS_LIST_LABEL })).getAllByRole("listitem");
    expect(entries[0]).toHaveTextContent("Sat 10 Oct · Thigh");
    expect(entries[1]).toHaveTextContent("Fri 9 Oct · Shoulder");
    // No hours slept in the seeded check-ins: no hours column.
    expect(within(table).queryByRole("columnheader", { name: "Hours slept" })).not.toBeInTheDocument();
    // The API's guidance per body area, verbatim and persistent (not a live region), in the API's order.
    const guidance = screen.getByTestId("soreness-guidance");
    const boxes = within(guidance).getAllByTestId("guidance-box");
    expect(boxes.map((box) => box.querySelector("p")?.textContent)).toEqual(["Shoulder", "Knee"]);
    for (const box of boxes) {
      expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
      expect(box).not.toHaveAttribute("role");
    }
    // The reasons are the API's own sentences, one list item each.
    const reasonsOf = (box: HTMLElement) => within(within(box).getByTestId("guidance-reasons")).getAllByRole("listitem").map((item) => item.textContent);
    expect(within(boxes[0]!).getByTestId("guidance-reasons")).toHaveTextContent("Shown because:");
    expect(reasonsOf(boxes[0]!)).toEqual(["You rated it 7 or more."]);
    expect(reasonsOf(boxes[1]!)).toEqual(["Logged on 3 or more days this week."]);
    // No weight, body-composition or alarm wording anywhere on the profile.
    expect(document.body.textContent).not.toMatch(/weight|calorie|body composition|risk|injur|danger|diagnos/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("deletes a phrase, a check-in and an entry, each list refreshing afterwards", async () => {
    const user = userEvent.setup();
    await renderYou();

    await user.click(screen.getByRole("button", { name: "Delete phrase “s2s”" }));
    expect(deleteVocabulary).toHaveBeenCalledWith(VOCABULARY_FIXTURE.items.find((item) => item.phrase_normalized === "s2s")!.id);
    await vi.waitFor(() => expect(within(screen.getByRole("list", { name: SAVED_PHRASES_LABEL })).getAllByRole("listitem")).toHaveLength(2));

    await user.click(screen.getByRole("button", { name: "Delete check-in for Fri 9 Oct" }));
    expect(deleteWellness).toHaveBeenCalledWith("2026-10-09");
    await vi.waitFor(() => expect(within(screen.getByTestId("wellness-table")).getAllByTestId("wellness-row")).toHaveLength(9));

    await user.click(screen.getByRole("button", { name: "Delete soreness for Thigh on Sat 10 Oct" }));
    expect(deleteSoreness).toHaveBeenCalledWith("c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c07");
    await vi.waitFor(() => expect(within(screen.getByRole("list", { name: SORENESS_LIST_LABEL })).getAllByRole("listitem")).toHaveLength(6));
  });

  it("links every athlete to their own record, minors included; teams and the guardian screen stay adults-only", async () => {
    const renderSignedIn = () =>
      render(
        <AthleteProvider>
          <main>
            <YouScreen />
          </main>
        </AthleteProvider>,
      );
    const adult = renderSignedIn();
    let sharing = screen.getByRole("navigation", { name: "Sharing" });
    expect(await within(sharing).findByRole("link", { name: /Your record/ })).toHaveAttribute("href", "/records");
    expect(within(sharing).getByRole("link", { name: /Teams/ })).toHaveAttribute("href", "/teams");
    expect(within(sharing).getByRole("link", { name: /guardian/i })).toHaveAttribute("href", "/guardian");
    adult.unmount();

    // An athlete under 18: health problems and measurements on /records are their own log too.
    setFixtureMinor(true);
    renderSignedIn();
    sharing = screen.getByRole("navigation", { name: "Sharing" });
    expect(await within(sharing).findByRole("link", { name: /Your record/ })).toHaveAttribute("href", "/records");
    expect(within(sharing).queryByRole("link", { name: /Teams/ })).not.toBeInTheDocument();
    expect(within(sharing).queryByRole("link", { name: /guardian/i })).not.toBeInTheDocument();
  });

  it("offers the backhand and the maximum heart rate with the profile settings (DESIGN 16.20)", async () => {
    render(
      <AthleteProvider>
        <main>
          <YouScreen />
        </main>
      </AthleteProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Maximum heart rate" })).toBeInTheDocument();
    expect(screen.getByText("Entered by you. Used only to describe a session's average heart rate.")).toBeInTheDocument();
    // The backhand is a tennis setting, beside the dominant hand.
    expect(await screen.findByRole("heading", { name: HANDEDNESS_HEADING })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Backhand" })).toBeInTheDocument();
  });

  it("shows the empty state for saved phrases and logs out", async () => {
    const user = userEvent.setup();
    vi.mocked(listVocabulary).mockResolvedValueOnce({ kb_version: "0.1.0", items: [] });
    render(<YouScreen />);
    expect(await screen.findByText(NO_PHRASES_MESSAGE)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Log out" }));
    expect(logout).toHaveBeenCalled();
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
  });
});
