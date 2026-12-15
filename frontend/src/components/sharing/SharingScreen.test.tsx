import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { createGrant, getSharingSummary, patchGrant, revokeGrant } from "@/lib/api/endpoints";
import {
  FIXTURE_EMAIL,
  acceptFixtureGrant,
  addFixtureUnknownRoleGrant,
  declineFixtureGrant,
  resetFixtureState,
  seedFixtureApprovedByGuardian,
  setFixtureEmailVerified,
  setFixtureGrantRateLimited,
  setFixtureMinor,
} from "@/test/fixtureEndpoints";
import {
  ACCEPT_LINK_LABEL,
  ADD_GUARDIAN_LABEL,
  GRANT_EXISTS_MESSAGE,
  GRANT_RATE_LIMITED_MESSAGE,
  INVITATION_SENT_MESSAGE,
  OWN_EMAIL_MESSAGE,
  SUBMIT_GRANT_LABEL,
  HEALTH_GROUP_HEADING,
  MINOR_APPROVAL_LINE,
  MINOR_GUARDIAN_ROLE_LINE,
  NO_PRESSURE_LINE,
  SHARE_WITH_SOMEONE_LABEL,
  STOP_SHARING_LABEL,
  UNKNOWN_ROLE_LABEL,
  UNKNOWN_ROLE_NOTE,
} from "@/lib/sharing/copy";
import { FIXTURE_INVITE_CODE } from "@/test/sharingFixtures";
import { SharingScreen } from "./SharingScreen";
import { SharingSummaryProvider } from "./SharingSummaryProvider";

function renderSharing() {
  return render(
    <AthleteProvider>
      <SharingSummaryProvider>
        <main>
          <SharingScreen />
        </main>
      </SharingSummaryProvider>
    </AthleteProvider>,
  );
}

async function openForm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: SHARE_WITH_SOMEONE_LABEL }));
  return screen.getByTestId("grant-form");
}

describe("SharingScreen (adult)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/sharing");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows the count, the live grants with status in words, and the ended ones apart", async () => {
    const { container } = renderSharing();
    expect(await screen.findByTestId("sharing-count")).toHaveTextContent("Shared with 1 person");
    const live = await screen.findByRole("list", { name: "People you share with" });
    const kim = within(live).getByTestId("grant-card");
    expect(kim).toHaveTextContent("Coach Kim");
    expect(kim).toHaveTextContent("As your coach");
    expect(kim).toHaveTextContent("Active");
    expect(within(kim).getByRole("list", { name: "Shared with Coach Kim" })).toHaveTextContent("TrainingLoad");
    expect(kim).toHaveTextContent("What it's for: Autumn block");
    expect(kim).toHaveTextContent("Until Sat, 9 Jan 2027");
    const past = screen.getByRole("list", { name: "Ended sharing" });
    expect(past).toHaveTextContent("Physio Lee");
    expect(past).toHaveTextContent("Revoked");
    expect(within(past).queryByRole("button")).toBeNull();
    expect(screen.getByText(NO_PRESSURE_LINE)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Who viewed what/ })).toHaveAttribute("href", "/you/sharing/history");
    expect(screen.getByRole("link", { name: /Guardian/ })).toHaveAttribute("href", "/guardian");
    expect(screen.queryByRole("button", { name: ADD_GUARDIAN_LABEL })).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("creates a grant with separate opt-ins, a 3-month default end, and refreshes the count", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    const form = await openForm(user);
    // Said once on the screen, not repeated inside the form (trim of 2026-12-03).
    expect(screen.getAllByText(NO_PRESSURE_LINE)).toHaveLength(1);
    expect(within(form).queryByText(NO_PRESSURE_LINE)).toBeNull();
    expect(within(form).getByLabelText("Ends on")).toHaveValue("2027-01-10");
    // Every category starts off; the health-related ones sit in their own group.
    // Five categories, (Phase 7b, adults) restriction summaries in their own staff-notes group,
    // plus the coach's weekly overview (coach role), all off.
    const boxes = within(form).getAllByRole("checkbox");
    expect(boxes.filter((box) => box.hasAttribute("data-category"))).toHaveLength(6);
    expect(boxes).toHaveLength(7);
    for (const box of boxes) expect(box).not.toBeChecked();
    expect(within(form).getByRole("checkbox", { name: "Include me in their weekly overview" })).not.toBeChecked();
    const health = within(form).getByRole("group", { name: HEALTH_GROUP_HEADING });
    expect(within(health).getAllByRole("checkbox").map((box) => box.getAttribute("data-category"))).toEqual(["wellness", "soreness"]);
    expect(within(health).getByRole("checkbox", { name: /Wellness/ })).toHaveAccessibleDescription("Check-in ratings for sleep, fatigue, stress and soreness. Never your notes.");
    // An adult can't pick the guardian role.
    expect(within(form).queryByRole("radio", { name: "Guardian" })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    // Validation first.
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    expect(within(form).getByText("Enter the email of their account.")).toBeInTheDocument();
    expect(within(form).getByText("Turn on at least one thing to share.")).toBeInTheDocument();
    expect(createGrant).not.toHaveBeenCalled();

    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("radio", { name: "Physio" }));
    await user.click(within(form).getByRole("checkbox", { name: /Load/ }));
    await user.click(within(form).getByRole("checkbox", { name: /Soreness and pain/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Shoulder rehab");
    const summaryCalls = vi.mocked(getSharingSummary).mock.calls.length;
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));

    expect(createGrant).toHaveBeenCalledWith(
      expect.objectContaining({ grantee_email: "jo@example.com", role: "physio", categories: ["load", "soreness"], purpose: "Shoulder rehab", digest: false }),
    );
    // An invitation: the masked email (never a name before they accept), not counted as shared.
    expect(await screen.findByRole("status")).toHaveTextContent(INVITATION_SENT_MESSAGE);
    const live = await screen.findByRole("list", { name: "People you share with" });
    const jo = (await within(live).findByText("j***@example.com")).closest("li")!;
    expect(jo).toHaveAttribute("data-status", "pending_acceptance");
    expect(jo).toHaveTextContent("Waiting for them to accept");
    expect(jo).toHaveTextContent("Nothing is shared until they accept.");
    expect(within(live).queryByText("Jo")).toBeNull();
    expect(await screen.findByTestId("sharing-waiting-count")).toHaveTextContent("1 waiting to accept");
    expect(screen.getByTestId("sharing-count")).toHaveTextContent("Shared with 1 person");
    expect(vi.mocked(getSharingSummary).mock.calls.length).toBeGreaterThan(summaryCalls);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the name and counts the person only once they accept", async () => {
    const user = userEvent.setup();
    const first = renderSharing();
    const form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Block");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    await screen.findByText("j***@example.com");
    const created = await vi.mocked(createGrant).mock.results[0]!.value;
    first.unmount();

    acceptFixtureGrant(created.id);
    renderSharing();
    const live = await screen.findByRole("list", { name: "People you share with" });
    const jo = (await within(live).findByText("Jo")).closest("li")!;
    expect(jo).toHaveAttribute("data-status", "active");
    expect(jo).toHaveTextContent("Active");
    expect(await screen.findByTestId("sharing-count")).toHaveTextContent("Shared with 2 people");
    expect(screen.queryByTestId("sharing-waiting-count")).toBeNull();
  });

  it("answers any email the same way; only the athlete's own email is refused", async () => {
    const user = userEvent.setup();
    renderSharing();
    const form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), FIXTURE_EMAIL);
    await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Block");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(OWN_EMAIL_MESSAGE);

    // An address with no account: the same "invitation sent" as any other.
    const email = within(form).getByLabelText("Their account email");
    await user.clear(email);
    await user.type(email, "nobody@example.com");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    expect(await screen.findByTestId("invitation-sent")).toHaveTextContent(INVITATION_SENT_MESSAGE);
    expect(await screen.findByText("n***@example.com")).toBeInTheDocument();
  });

  it("says when an invitation already waits for that person, and when too many were sent today", async () => {
    const user = userEvent.setup();
    renderSharing();
    let form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "kim@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Block");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(GRANT_EXISTS_MESSAGE);
    await user.click(within(form).getByRole("button", { name: "Cancel" }));

    setFixtureGrantRateLimited(true);
    form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "lee@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Block");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(GRANT_RATE_LIMITED_MESSAGE);
    expect(screen.queryByTestId("invitation-sent")).toBeNull();
  });

  it("withdraws an invitation after a confirmation, and lists a declined one as ended", async () => {
    const user = userEvent.setup();
    const first = renderSharing();
    for (const email of ["jo@example.com", "lee@example.com"]) {
      const form = await openForm(user);
      await user.type(within(form).getByLabelText("Their account email"), email);
      await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
      await user.type(within(form).getByLabelText("What it's for"), "Block");
      await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
      await screen.findByText(`${email.slice(0, 1)}***@example.com`);
    }
    const [jo, lee] = await Promise.all(vi.mocked(createGrant).mock.results.map((result) => result.value as Promise<{ id: string }>));
    first.unmount();
    declineFixtureGrant(lee!.id);

    const { container } = renderSharing();
    const past = await screen.findByRole("list", { name: "Ended sharing" });
    const declined = (await within(past).findByText("l***@example.com")).closest("li")!;
    expect(declined).toHaveAttribute("data-status", "declined");
    expect(declined).toHaveTextContent("Declined");
    expect(declined).toHaveTextContent("Nothing was shared. You can invite them again.");
    expect(within(declined).queryByRole("button")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    const live = screen.getByRole("list", { name: "People you share with" });
    const card = within(live).getByText("j***@example.com").closest("li")!;
    expect(within(card).queryByRole("button", { name: /Stop sharing/ })).toBeNull();
    await user.click(within(card).getByRole("button", { name: "Withdraw invitation to j***@example.com" }));
    const confirm = within(card).getByRole("group", { name: "Withdraw the invitation to j***@example.com? Nothing has been shared." });
    await user.click(within(confirm).getByRole("button", { name: "Keep invitation" }));
    expect(revokeGrant).not.toHaveBeenCalled();
    await user.click(within(card).getByRole("button", { name: "Withdraw invitation to j***@example.com" }));
    await user.click(within(within(card).getByRole("group")).getByRole("button", { name: "Withdraw" }));
    expect(revokeGrant).toHaveBeenCalledWith(jo!.id);
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Ended sharing" })).getByText("j***@example.com")).toBeInTheDocument());
  });

  it("edits categories and stops sharing only after a confirmation", async () => {
    const user = userEvent.setup();
    renderSharing();
    const live = await screen.findByRole("list", { name: "People you share with" });
    await user.click(within(live).getByRole("button", { name: "Edit sharing with Coach Kim" }));
    await user.click(within(live).getByRole("checkbox", { name: /Training/ }));
    await user.click(within(live).getByRole("button", { name: "Save changes" }));
    expect(patchGrant).toHaveBeenCalledWith(expect.any(String), { categories: ["load"] });
    await waitFor(() => expect(within(live).getByRole("list", { name: "Shared with Coach Kim" })).toHaveTextContent(/^Load$/));

    await user.click(within(live).getByRole("button", { name: "Stop sharing with Coach Kim" }));
    const confirm = within(live).getByRole("group", { name: /Stop sharing with Coach Kim\?/ });
    expect(revokeGrant).not.toHaveBeenCalled();
    await user.click(within(confirm).getByRole("button", { name: "Keep sharing" }));
    expect(within(live).queryByRole("group", { name: /Stop sharing/ })).toBeNull();

    await user.click(within(live).getByRole("button", { name: "Stop sharing with Coach Kim" }));
    await user.click(within(within(live).getByRole("group", { name: /Stop sharing/ })).getByRole("button", { name: STOP_SHARING_LABEL }));
    expect(revokeGrant).toHaveBeenCalledTimes(1);
    expect(await screen.findByTestId("not-sharing")).toHaveTextContent("You're not sharing with anyone.");
    expect(screen.queryByTestId("sharing-count")).toBeNull();
    expect(within(screen.getByRole("list", { name: "Ended sharing" })).getAllByTestId("grant-card")).toHaveLength(2);
  });

  it("asks an unconfirmed account to confirm its email before widening a grant; narrowing still works", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    const { container } = renderSharing();
    const live = await screen.findByRole("list", { name: "People you share with" });
    await user.click(within(live).getByRole("button", { name: "Edit sharing with Coach Kim" }));
    await user.click(within(live).getByRole("checkbox", { name: /Wellness/ }));
    await user.click(within(live).getByRole("button", { name: "Save changes" }));
    const gate = await within(live).findByTestId("email-gate");
    expect(within(gate).getByRole("button", { name: /Resend/ })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    // Taking Wellness and Training away again is a narrowing: no email needed.
    await user.click(within(live).getByRole("checkbox", { name: /Wellness/ }));
    await user.click(within(live).getByRole("checkbox", { name: /Training/ }));
    await user.click(within(live).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(within(live).getByRole("list", { name: "Shared with Coach Kim" })).toHaveTextContent(/^Load$/));
    expect(within(live).queryByTestId("email-gate")).toBeNull();
  });

  it("shows a grant with an unknown stored role as Unknown role, offering only Stop sharing", async () => {
    const id = addFixtureUnknownRoleGrant();
    const user = userEvent.setup();
    const { container } = renderSharing();
    const past = await screen.findByRole("list", { name: "Ended sharing" });
    const jo = within(past).getByText("Jo").closest("li")!;
    expect(jo).toHaveTextContent(UNKNOWN_ROLE_LABEL);
    expect(jo).not.toHaveTextContent("As your");
    expect(jo).toHaveTextContent("Revoked");
    expect(jo).toHaveTextContent(UNKNOWN_ROLE_NOTE);
    expect(within(jo).queryByRole("button", { name: /Edit/ })).toBeNull();
    expect(within(jo).queryByRole("button", { name: /Keep as is/ })).toBeNull();
    expect(within(jo).getAllByRole("button")).toHaveLength(1);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(jo).getByRole("button", { name: "Stop sharing with Jo" }));
    await user.click(within(within(jo).getByRole("group", { name: /Stop sharing with Jo\?/ })).getByRole("button", { name: STOP_SHARING_LABEL }));
    expect(revokeGrant).toHaveBeenCalledWith(id);
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Ended sharing" })).getByText("Jo").closest("li")!).toHaveTextContent("Ended"));
    const after = within(screen.getByRole("list", { name: "Ended sharing" })).getByText("Jo").closest("li")!;
    expect(within(after).queryByRole("button")).toBeNull();
  });
});

describe("SharingScreen (under 18)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/sharing");
    resetFixtureState();
    setFixtureMinor(true);
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("says a guardian approves first, and a coach grant waits for that approval", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    await screen.findByTestId("guardian-link-section");
    const form = await openForm(user);
    expect(within(form).getByTestId("minor-approval-line")).toHaveTextContent(MINOR_APPROVAL_LINE);
    await user.click(within(form).getByRole("radio", { name: "Guardian" }));
    expect(within(form).getByTestId("minor-approval-line")).toHaveTextContent(MINOR_GUARDIAN_ROLE_LINE);
    await user.click(within(form).getByRole("radio", { name: "Coach" }));
    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Load/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Club");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    const live = await screen.findByRole("list", { name: "People you share with" });
    const invited = (await within(live).findByText("j***@example.com")).closest("li")!;
    expect(invited).toHaveTextContent("Waiting for them to accept");
    // Before they accept, a minor's edit needs no second approval (it is approved as it is once accepted).
    await user.click(within(invited).getByRole("button", { name: "Edit sharing with j***@example.com" }));
    await user.click(within(invited).getByRole("checkbox", { name: /Training/ }));
    expect(within(invited).queryByText(/needs your guardian's approval again/)).toBeNull();
    await user.click(within(invited).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("link", { name: /^Guardian/ })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("once a coach accepts a minor's invitation, it waits for the guardian", async () => {
    const user = userEvent.setup();
    const first = renderSharing();
    const form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Load/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Club");
    await user.click(within(form).getByRole("button", { name: SUBMIT_GRANT_LABEL }));
    await screen.findByText("j***@example.com");
    const created = await vi.mocked(createGrant).mock.results[0]!.value;
    first.unmount();
    acceptFixtureGrant(created.id);

    renderSharing();
    const live = await screen.findByRole("list", { name: "People you share with" });
    const jo = (await within(live).findByText("Jo")).closest("li")!;
    expect(jo).toHaveTextContent("Waiting for guardian approval");
    expect(jo).toHaveTextContent("Nothing is shared until your guardian approves it.");
  });

  it("asks an unconfirmed minor to confirm their email before accepting a guardian link", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    const section = await screen.findByTestId("guardian-link-section");
    const link = await within(section).findByTestId("guardian-link");
    setFixtureEmailVerified(false);
    await user.click(within(link).getByRole("button", { name: `${ACCEPT_LINK_LABEL} Alex as your guardian` }));
    const gate = await within(link).findByTestId("email-gate");
    expect(within(gate).getByRole("button", { name: /Resend/ })).toBeInTheDocument();
    expect(link).toHaveAttribute("data-status", "pending_acceptance");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("makes a one-time guardian code, explains it, and accepts a redeemed link into the waiting period", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    const section = await screen.findByTestId("guardian-link-section");
    expect(section).toHaveTextContent("A guardian approves your sharing. They see only what you share with them.");
    await user.click(within(section).getByRole("button", { name: ADD_GUARDIAN_LABEL }));
    const code = await within(section).findByTestId("guardian-code");
    expect(within(code).getByTestId("guardian-code-value")).toHaveTextContent(FIXTURE_INVITE_CODE);
    expect(code).toHaveTextContent("Valid until 17 Oct 2026");
    expect(code).toHaveTextContent("shown only once");
    expect(code).toHaveTextContent("48 hours after you accept");
    // Three numbered steps in place of a paragraph (trim of 2026-12-03).
    expect(within(within(code).getByTestId("guardian-code-steps")).getAllByRole("listitem")).toHaveLength(3);

    const link = await within(section).findByTestId("guardian-link");
    expect(link).toHaveTextContent("Alex entered your code. Accept if this is your guardian.");
    await user.click(within(link).getByRole("button", { name: `${ACCEPT_LINK_LABEL} Alex as your guardian` }));
    const status = await within(section).findByTestId("cooling-off-status");
    expect(status).toHaveTextContent(/^Active from 12 Oct 2026/);
    expect(status).toHaveTextContent("Either of you can cancel before then.");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(section).getByRole("button", { name: "Cancel link with Alex" }));
    const confirm = within(section).getByRole("group", { name: /Cancel the link with Alex\?/ });
    await user.click(within(confirm).getByRole("button", { name: "Cancel link" }));
    expect(await within(section).findByText("Cancelled by you")).toBeInTheDocument();
    expect(within(section).getByText("No guardian linked yet.")).toBeInTheDocument();
  });
  it("after the guardian link is cancelled, a grant that guardian approved waits for approval again", async () => {
    seedFixtureApprovedByGuardian();
    const user = userEvent.setup();
    const { container } = renderSharing();
    const live = await screen.findByRole("list", { name: "People you share with" });
    const kimBefore = within(live).getByText("Coach Kim").closest("li")!;
    expect(kimBefore).toHaveAttribute("data-status", "active");

    const section = screen.getByTestId("guardian-link-section");
    await user.click(await within(section).findByRole("button", { name: "Cancel link with Alex" }));
    const question = within(section).getByRole("group", { name: /Cancel the link with Alex\?/ });
    // The minor is told, before confirming, that guardian-approved sharing pauses.
    expect(question).toHaveTextContent(
      "Cancel the link with Alex? Anything you share with them stops too. Sharing they approved with a coach, S&C coach or physio pauses until a guardian approves it again.",
    );
    expect(question.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(question).getByRole("button", { name: "Cancel link" }));
    expect(await within(section).findByText("Cancelled by you")).toBeInTheDocument();

    await waitFor(() => expect(within(screen.getByRole("list", { name: "People you share with" })).getByText("Coach Kim").closest("li")!).toHaveAttribute("data-status", "pending_guardian"));
    const kim = within(screen.getByRole("list", { name: "People you share with" })).getByText("Coach Kim").closest("li")!;
    expect(kim).toHaveTextContent("Waiting for guardian approval");
    expect(kim).toHaveTextContent("Nothing is shared until your guardian approves it.");
    const past = screen.getByRole("list", { name: "Ended sharing" });
    expect(within(past).getByText("Alex").closest("li")!).toHaveTextContent("Revoked");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
