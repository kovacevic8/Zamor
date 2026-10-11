import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { GUIDANCE_MESSAGE_FIXTURE, VOCABULARY_FIXTURE } from "@/test/phase3Fixtures";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { deleteSoreness, deleteVocabulary, deleteWellness, listVocabulary, logout } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { NO_PHRASES_MESSAGE, SAVED_PHRASES_LABEL } from "./VocabularyList";
import { MEAN_ROW_LABEL } from "./WellnessTable";
import { PRIVACY_NOTE, SORENESS_LIST_LABEL, YOU_TITLE, YouScreen } from "./YouScreen";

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
    expect(screen.getByText(PRIVACY_NOTE)).toBeInTheDocument();
    expect(PRIVACY_NOTE).toBe(
      "Your check-ins and soreness or pain entries are private unless you share them. You control who sees what on Sharing. Your weekly check-in averages (never your notes) help write “Your week in words”.",
    );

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
    expect(within(means).getAllByRole("cell").slice(0, 4).map((cell) => cell.textContent)).toEqual(["4.9", "3.4", "2.8", "3.2"]);
    expect(screen.getByText(/Means over the 28 days before today, 10 days logged\./)).toBeInTheDocument();

    expect(within(screen.getByRole("list", { name: SORENESS_LIST_LABEL })).getAllByRole("listitem")).toHaveLength(7);
    // The API's guidance per region, verbatim and persistent (not a live region).
    const guidance = screen.getByTestId("soreness-guidance");
    const boxes = within(guidance).getAllByTestId("guidance-box");
    expect(boxes.map((box) => box.querySelector("p")?.textContent)).toEqual(["Knee (incl. patellar tendon)", "Shoulder"]);
    for (const box of boxes) {
      expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
      expect(box).not.toHaveAttribute("role");
    }
    expect(within(boxes[0]!).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");
    expect(within(boxes[1]!).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of severe pain.");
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

    await user.click(screen.getByRole("button", { name: "Delete soreness for Quadriceps on Sat 10 Oct" }));
    expect(deleteSoreness).toHaveBeenCalledWith("c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c07");
    await vi.waitFor(() => expect(within(screen.getByRole("list", { name: SORENESS_LIST_LABEL })).getAllByRole("listitem")).toHaveLength(6));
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
