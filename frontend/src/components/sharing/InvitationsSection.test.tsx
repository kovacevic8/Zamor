import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { acceptInvitation, declineInvitation, listSharedAthletes } from "@/lib/api/endpoints";
import {
  INVITATION_ACCEPTED_MESSAGE,
  INVITATION_CHANGED_MESSAGE,
  INVITATION_DECLINED_MESSAGE,
  INVITATION_DUPLICATE_MESSAGE,
  INVITATION_GONE_MESSAGE,
  INVITATIONS_HEADING,
} from "@/lib/sharing/copy";
import { ApiError } from "@/lib/api/client";
import {
  changeFixtureInvitation,
  resetFixtureState,
  setFixtureAcceptNeedsGuardian,
  setFixtureEmailVerified,
  setFixtureInvitations,
} from "@/test/fixtureEndpoints";
import { SHARING_IDS, seededInvitations } from "@/test/sharingFixtures";
import { SHARED_LIST_LABEL, SharedAthletesScreen } from "./SharedAthletesScreen";

function renderShared() {
  return render(
    <main>
      <SharedAthletesScreen />
    </main>,
  );
}

/** Words that would tell an adult the athlete is under 18 (docs/SAFETY_AND_LANGUAGE.md "Minors"). */
const MINOR_HINTS = /guardian|under 18|minor|parent/i;

describe("Invitations on Shared with you", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/shared");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows each invitation at the top in calm words, with Accept and Decline", async () => {
    const { container } = renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    const card = within(section).getByTestId("invitation");
    expect(within(card).getByRole("heading", { level: 3 })).toHaveTextContent("Ana");
    expect(within(card).getByTestId("invitation-text")).toHaveTextContent(
      "Ana wants to share some of their data with you as their coach: Training, Load. Until Mon, 1 Mar 2027.",
    );
    expect(within(card).getByRole("button", { name: "Accept Ana's invitation" })).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Decline Ana's invitation" })).toBeInTheDocument();
    // Above the list of athletes who already share.
    const list = await screen.findByRole("list", { name: SHARED_LIST_LABEL });
    expect(section.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("accepts, says so without saying whether a guardian approves first, and fetches the list again", async () => {
    const user = userEvent.setup();
    const { container } = renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    const listCalls = vi.mocked(listSharedAthletes).mock.calls.length;
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    // Accept "as seen": the body repeats what the card showed.
    expect(acceptInvitation).toHaveBeenCalledWith(SHARING_IDS.anaInvitation, {
      role: "coach",
      categories: ["training", "load"],
      digest: false,
      ends_at: "2027-03-01T12:00:00Z",
    });
    expect(await screen.findByTestId("invitation-notice")).toHaveTextContent(INVITATION_ACCEPTED_MESSAGE);
    expect(INVITATION_ACCEPTED_MESSAGE).toBe("Accepted. It will appear here once it's active.");
    expect(INVITATION_ACCEPTED_MESSAGE).not.toMatch(MINOR_HINTS);
    await waitFor(() => expect(vi.mocked(listSharedAthletes).mock.calls.length).toBeGreaterThan(listCalls));
    const list = await screen.findByRole("list", { name: SHARED_LIST_LABEL });
    expect(await within(list).findByText("Ana")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: INVITATIONS_HEADING })).toBeNull();
    expect(document.body.textContent).not.toMatch(MINOR_HINTS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says the same when the sharing is not active yet (a guardian approves it first)", async () => {
    setFixtureAcceptNeedsGuardian(true);
    const user = userEvent.setup();
    renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    expect(await screen.findByTestId("invitation-notice")).toHaveTextContent(INVITATION_ACCEPTED_MESSAGE);
    const list = await screen.findByRole("list", { name: SHARED_LIST_LABEL });
    expect(within(list).queryByText("Ana")).toBeNull();
    expect(document.body.textContent).not.toMatch(MINOR_HINTS);
  });

  it("declines only after a confirmation", async () => {
    const user = userEvent.setup();
    const { container } = renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    await user.click(within(section).getByRole("button", { name: "Decline Ana's invitation" }));
    const confirm = within(section).getByRole("group", { name: "Decline Ana's invitation? Nothing is shared, and they will see that you declined." });
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(confirm).getByRole("button", { name: "Not now" }));
    expect(declineInvitation).not.toHaveBeenCalled();
    expect(within(section).getByRole("button", { name: "Accept Ana's invitation" })).toBeInTheDocument();

    await user.click(within(section).getByRole("button", { name: "Decline Ana's invitation" }));
    await user.click(within(within(section).getByRole("group")).getByRole("button", { name: "Decline" }));
    expect(declineInvitation).toHaveBeenCalledWith(SHARING_IDS.anaInvitation);
    expect(await screen.findByTestId("invitation-notice")).toHaveTextContent(INVITATION_DECLINED_MESSAGE);
    await waitFor(() => expect(screen.queryByRole("region", { name: INVITATIONS_HEADING })).toBeNull());
  });

  it("explains an invitation that is no longer waiting, and a duplicate", async () => {
    const user = userEvent.setup();
    const [ana] = seededInvitations();
    setFixtureInvitations([ana!, { ...ana!, id: "5c1f0000-0000-4000-8000-000000000052", owner_display_name: "Ben" }]);
    vi.mocked(acceptInvitation)
      .mockRejectedValueOnce(new ApiError({ status: 409, code: "grant_exists", message: INVITATION_DUPLICATE_MESSAGE }))
      .mockRejectedValueOnce(new ApiError({ status: 409, code: "invalid_grant_state", message: "This sharing can't be changed in its current state." }));
    renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    const ana2 = within(section).getByText("Ana").closest("li")!;
    expect(await within(ana2).findByRole("alert")).toHaveTextContent(INVITATION_DUPLICATE_MESSAGE);

    await user.click(within(section).getByRole("button", { name: "Accept Ben's invitation" }));
    expect(await screen.findByTestId("invitation-notice")).toHaveTextContent(INVITATION_GONE_MESSAGE);
    await waitFor(() => expect(within(section).queryByText("Ben")).toBeNull());
  });

  it("shows a changed invitation again with the API's words, then accepts the new version", async () => {
    const user = userEvent.setup();
    const { container } = renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    // The athlete adds Wellness after the coach opened the page.
    changeFixtureInvitation(SHARING_IDS.anaInvitation, { categories: ["training", "load", "wellness"] });
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    const card = within(section).getByTestId("invitation");
    expect(await within(card).findByRole("alert")).toHaveTextContent(INVITATION_CHANGED_MESSAGE);
    await waitFor(() => expect(within(card).getByTestId("invitation-text")).toHaveTextContent("Training, Load, Wellness."));
    expect(screen.queryByTestId("invitation-notice")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(card).getByRole("button", { name: "Accept Ana's invitation" }));
    expect(vi.mocked(acceptInvitation).mock.calls[1]?.[1]).toEqual(expect.objectContaining({ categories: ["training", "load", "wellness"] }));
    expect(await screen.findByTestId("invitation-notice")).toHaveTextContent(INVITATION_ACCEPTED_MESSAGE);
  });

  it("also recognises a backend that answers the change as invalid_grant_state with the same words", async () => {
    const user = userEvent.setup();
    vi.mocked(acceptInvitation).mockRejectedValueOnce(new ApiError({ status: 409, code: "invalid_grant_state", message: INVITATION_CHANGED_MESSAGE }));
    renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    const card = within(section).getByTestId("invitation");
    expect(await within(card).findByRole("alert")).toHaveTextContent(INVITATION_CHANGED_MESSAGE);
    expect(screen.queryByTestId("invitation-notice")).toBeNull();
  });

  it("shows the confirm-email notice on the card when accepting needs a confirmed email", async () => {
    const user = userEvent.setup();
    renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    setFixtureEmailVerified(false);
    await user.click(within(section).getByRole("button", { name: "Accept Ana's invitation" }));
    const card = within(section).getByTestId("invitation");
    expect(await within(card).findByTestId("email-gate")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: /Resend/ })).toBeInTheDocument();
    expect(screen.queryByTestId("invitation-notice")).toBeNull();
  });

  it("shows nothing when there are no invitations", async () => {
    setFixtureInvitations([]);
    renderShared();
    await screen.findByRole("list", { name: SHARED_LIST_LABEL });
    expect(screen.queryByRole("region", { name: INVITATIONS_HEADING })).toBeNull();
  });

  it("asks an unconfirmed account to confirm its email first", async () => {
    setFixtureEmailVerified(false);
    const { container } = renderShared();
    const section = await screen.findByRole("region", { name: INVITATIONS_HEADING });
    expect(within(section).getByTestId("email-gate")).toBeInTheDocument();
    expect(within(section).queryByTestId("invitation")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
