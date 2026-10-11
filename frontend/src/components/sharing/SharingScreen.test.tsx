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
import { addFixtureUnknownRoleGrant, resetFixtureState, seedFixtureApprovedByGuardian, setFixtureMinor } from "@/test/fixtureEndpoints";
import {
  ACCEPT_LINK_LABEL,
  ADD_GUARDIAN_LABEL,
  GRANTEE_NOT_ELIGIBLE_MESSAGE,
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
    expect(within(form).getByText(NO_PRESSURE_LINE)).toBeInTheDocument();
    expect(within(form).getByLabelText("Ends on")).toHaveValue("2027-01-10");
    // Every category starts off; the health-related ones sit in their own group.
    // Five categories plus the coach's weekly overview (coach role), all off.
    const boxes = within(form).getAllByRole("checkbox");
    expect(boxes.filter((box) => box.hasAttribute("data-category"))).toHaveLength(5);
    expect(boxes).toHaveLength(6);
    for (const box of boxes) expect(box).not.toBeChecked();
    expect(within(form).getByRole("checkbox", { name: "Include me in their weekly overview" })).not.toBeChecked();
    const health = within(form).getByRole("group", { name: HEALTH_GROUP_HEADING });
    expect(within(health).getAllByRole("checkbox").map((box) => box.getAttribute("data-category"))).toEqual(["wellness", "soreness"]);
    expect(within(health).getByRole("checkbox", { name: /Wellness/ })).toHaveAccessibleDescription("Your daily check-in numbers. Never your notes.");
    // An adult can't pick the guardian role.
    expect(within(form).queryByRole("radio", { name: "Guardian" })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    // Validation first.
    await user.click(within(form).getByRole("button", { name: "Share" }));
    expect(within(form).getByText("Enter the email of their account.")).toBeInTheDocument();
    expect(within(form).getByText("Turn on at least one thing to share.")).toBeInTheDocument();
    expect(createGrant).not.toHaveBeenCalled();

    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("radio", { name: "Physio" }));
    await user.click(within(form).getByRole("checkbox", { name: /Load/ }));
    await user.click(within(form).getByRole("checkbox", { name: /Soreness and pain/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Shoulder rehab");
    const summaryCalls = vi.mocked(getSharingSummary).mock.calls.length;
    await user.click(within(form).getByRole("button", { name: "Share" }));

    expect(createGrant).toHaveBeenCalledWith(
      expect.objectContaining({ grantee_email: "jo@example.com", role: "physio", categories: ["load", "soreness"], purpose: "Shoulder rehab", digest: false }),
    );
    const live = await screen.findByRole("list", { name: "People you share with" });
    expect(await within(live).findByText("Jo")).toBeInTheDocument();
    expect(await screen.findByTestId("sharing-count")).toHaveTextContent("Shared with 2 people");
    expect(vi.mocked(getSharingSummary).mock.calls.length).toBeGreaterThan(summaryCalls);
  });

  it("shows the generic message for an account that can't receive a grant", async () => {
    const user = userEvent.setup();
    renderSharing();
    const form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "nobody@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Block");
    await user.click(within(form).getByRole("button", { name: "Share" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(GRANTEE_NOT_ELIGIBLE_MESSAGE);
    expect(GRANTEE_NOT_ELIGIBLE_MESSAGE).toContain("Zamor account");
    expect(GRANTEE_NOT_ELIGIBLE_MESSAGE).toContain(NO_PRESSURE_LINE);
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
    await user.click(within(form).getByRole("button", { name: "Share" }));
    const live = await screen.findByRole("list", { name: "People you share with" });
    const jo = (await within(live).findByText("Jo")).closest("li")!;
    expect(jo).toHaveTextContent("Waiting for guardian approval");
    expect(jo).toHaveTextContent("Nothing is shared until your guardian approves it.");
    expect(screen.queryByRole("link", { name: /^Guardian/ })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("makes a one-time guardian code, explains it, and accepts a redeemed link into the waiting period", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    const section = await screen.findByTestId("guardian-link-section");
    expect(section).toHaveTextContent("A guardian sees nothing about you unless you share something with them here.");
    await user.click(within(section).getByRole("button", { name: ADD_GUARDIAN_LABEL }));
    const code = await within(section).findByTestId("guardian-code");
    expect(within(code).getByTestId("guardian-code-value")).toHaveTextContent(FIXTURE_INVITE_CODE);
    expect(code).toHaveTextContent("Valid until 17 Oct 2026");
    expect(code).toHaveTextContent("shown only once");
    expect(code).toHaveTextContent("48 hours after you accept");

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
