/**
 * "Remember this" on the session detail (AC3.1c): the knowledge-base picker on an unmatched
 * activity opens its edit form with the pick applied and the toggle; "Save changes" PATCHes
 * the match, then saves the phrase.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SESSION_DETAIL_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: async () => (await import("@/test/loadFixtures")).SESSION_DETAIL_FIXTURE,
  patchSession: vi.fn(),
  deleteSession: vi.fn(),
}));

import { PICKER_TITLE } from "@/components/load/ActivityPicker";
import { ApiError } from "@/lib/api/client";
import { createVocabulary, patchActivity } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { NOT_RECOGNISED_YET } from "./KbChips";
import { rememberLabel } from "./RememberPhraseToggle";
import { SessionDetailScreen } from "./SessionDetailScreen";

const remember = vi.mocked(createVocabulary);
const patch = vi.mocked(patchActivity);
const ID = SESSION_DETAIL_FIXTURE.id;

async function renderDetail() {
  render(
    <main>
      <SessionDetailScreen id={ID} />
    </main>,
  );
  return screen.findByRole("listitem", { name: "Activity 3" });
}

async function pickFootwork(user: ReturnType<typeof userEvent.setup>, card: HTMLElement) {
  await user.click(within(card).getByRole("button", { name: PICKER_TITLE }));
  const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
  await user.type(within(dialog).getByLabelText("Search activities"), "footwork");
  await user.click(await within(dialog).findByRole("button", { name: /Tennis footwork drill/ }));
}

describe("SessionDetailScreen: knowledge-base chips and Remember this", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname(`/sessions/${ID}`);
    resetFixtureState();
  });

  it("shows the knowledge-base chips of matched activities and the picker on the unmatched one", async () => {
    const card = await renderDetail();
    const first = screen.getByRole("listitem", { name: "Activity 1" });
    expect(await within(first).findByRole("list", { name: "Side-to-side groundstroke drill: body parts" })).toBeInTheDocument();
    expect(within(card).getByText(NOT_RECOGNISED_YET)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
  });

  it("applies a pick in the edit form with the toggle, PATCHes the match and then remembers the phrase", async () => {
    const user = userEvent.setup();
    const card = await renderDetail();
    await pickFootwork(user, card);

    expect(within(card).getByRole("button", { name: "Cancel edit" })).toBeInTheDocument();
    expect(within(card).getByText(/Matched to/)).toHaveTextContent("Tennis footwork drill");
    const toggle = within(card).getByRole("checkbox", { name: rememberLabel("red-ball footwork", "Tennis footwork drill") });
    expect(toggle).toBeChecked();

    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Changes saved. 0 corrections recorded."));
    expect(patch).toHaveBeenCalledWith(ID, 2, { canonical_id: "tennis_footwork_drill" });
    expect(remember).toHaveBeenCalledWith({ phrase: "red-ball footwork", canonical_id: "tennis_footwork_drill" });
    expect(remember.mock.invocationCallOrder[0]!).toBeGreaterThan(patch.mock.invocationCallOrder[0]!);
    expect(screen.getByRole("status")).not.toHaveTextContent("couldn't be saved");
  });

  it("skips the phrase when the toggle is off, and reports a failed phrase without undoing the correction", async () => {
    const user = userEvent.setup();
    let card = await renderDetail();
    await pickFootwork(user, card);
    await user.click(within(card).getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Changes saved."));
    expect(remember).not.toHaveBeenCalled();

    // Edit again: the fixture session still reports the activity as unmatched, so the picker is back.
    card = screen.getByRole("listitem", { name: "Activity 3" });
    remember.mockRejectedValueOnce(new TypeError("offline"));
    await pickFootwork(user, card);
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("Changes saved. 0 corrections recorded. The phrase “red-ball footwork” couldn't be saved for next time."),
    );
    expect(patch).toHaveBeenCalledTimes(2);
  });

  it("appends the API's message for a reserved phrase to the saved notice", async () => {
    const user = userEvent.setup();
    remember.mockRejectedValueOnce(new ApiError({ status: 422, code: "reserved_phrase", message: "That phrase is used for repeating a session, so it can\'t be saved." }));
    const card = await renderDetail();
    await pickFootwork(user, card);
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(/^Changes saved\. .* “red-ball footwork”: That phrase is used for repeating a session, so it can't be saved\.$/),
    );
    expect(screen.getByRole("status")).not.toHaveTextContent("couldn't be saved for next time");
  });
});
