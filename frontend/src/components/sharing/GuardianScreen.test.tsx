import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ApiError } from "@/lib/api/client";
import { approveGuardianGrant, listGuardianMinors, redeemGuardianCode, revokeGuardianGrant } from "@/lib/api/endpoints";
import { GRANT_CHANGED_MESSAGE, IS_YOU_NOTE, REDEEM_MINOR_NOTE, REDEEM_NOT_FOUND, TRAINING_PROPOSALS_NOTE } from "@/lib/sharing/copy";
import { addFixtureIsYouGrant, changeFixtureGuardianGrant, resetFixtureState, setFixtureEmailVerified, setFixtureMinor } from "@/test/fixtureEndpoints";
import { FIXTURE_GUARDIAN_CODE, SHARING_IDS } from "@/test/sharingFixtures";
import { GuardianScreen } from "./GuardianScreen";

function renderGuardian() {
  return render(
    <AthleteProvider>
      <main>
        <GuardianScreen />
      </main>
    </AthleteProvider>,
  );
}

describe("GuardianScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/guardian");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("lists linked athletes with their link status and explains that a link shows nothing by itself", async () => {
    const { container } = renderGuardian();
    const list = await screen.findByRole("list", { name: "Athletes linked to you" });
    const [nora, theo] = within(list).getAllByTestId("linked-minor");
    expect(nora).toHaveTextContent("Nora");
    expect(nora).toHaveTextContent("Linked");
    expect(theo).toHaveTextContent("Waiting for Theo to accept.");
    expect(within(theo!).queryByTestId("guardian-grant")).toBeNull();
    expect(screen.getByText(/Linking shows you nothing by itself/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("asks an unconfirmed guardian to confirm their email before approving", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    const { container } = renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    const waiting = within(nora).getByRole("region", { name: "Waiting for your approval, Nora" });
    const pending = within(waiting).getByTestId("guardian-grant");
    await user.click(within(pending).getByRole("button", { name: /^Approve/ }));
    const gate = await within(pending).findByTestId("email-gate");
    expect(within(gate).getByRole("button", { name: /Resend/ })).toBeInTheDocument();
    expect(pending).toHaveAttribute("data-status", "pending_guardian");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("approves a waiting grant and stops an active one after a confirmation", async () => {
    const user = userEvent.setup();
    renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    const waiting = within(nora).getByRole("region", { name: "Waiting for your approval, Nora" });
    const pending = within(waiting).getByTestId("guardian-grant");
    expect(pending).toHaveTextContent("Coach Kim, coach");
    expect(within(pending).getByRole("list", { name: "Shared with Coach Kim" })).toHaveTextContent("TrainingLoad");
    await user.click(within(pending).getByRole("button", { name: "Approve: Coach Kim, coach" }));
    expect(approveGuardianGrant).toHaveBeenCalledTimes(1);
    // Content-bound: the request repeats exactly what the card showed.
    expect(approveGuardianGrant).toHaveBeenCalledWith(SHARING_IDS.noraCoachGrant, {
      categories: ["training", "load"],
      digest: false,
      ends_at: "2027-01-09T23:59:00Z",
    });
    await waitFor(() =>
      expect(within(screen.getByRole("region", { name: "Active sharing, Nora" })).getAllByTestId("guardian-grant")).toHaveLength(2),
    );
    const active = screen.getByRole("region", { name: "Active sharing, Nora" });
    expect(screen.getAllByText("Nothing to approve right now.")).toHaveLength(1);

    const physio = within(active).getAllByTestId("guardian-grant").find((row) => row.textContent?.includes("Physio Lee"))!;
    await user.click(within(physio).getByRole("button", { name: "Stop this sharing: Physio Lee, physio" }));
    expect(revokeGuardianGrant).not.toHaveBeenCalled();
    await user.click(within(within(physio).getByRole("group")).getByRole("button", { name: "Stop this sharing" }));
    expect(revokeGuardianGrant).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.getAllByTestId("guardian-grant")).toHaveLength(1));
  });

  it("says approving Training also allows proposals, on a coach's waiting grant only", async () => {
    const { container } = renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    const pending = within(within(nora).getByRole("region", { name: "Waiting for your approval, Nora" })).getByTestId("guardian-grant");
    expect(within(pending).getByTestId("training-proposals-note")).toHaveTextContent(TRAINING_PROPOSALS_NOTE);
    expect(TRAINING_PROPOSALS_NOTE).toBe(
      "Approving Training also lets them propose planned sessions. You can see every proposal under this athlete's plans.",
    );
    // The active physio grant (soreness) carries no such line.
    const active = within(nora).getByRole("region", { name: "Active sharing, Nora" });
    expect(within(active).queryByTestId("training-proposals-note")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("when the minor changed the grant after the list was fetched: shows the API message, fetches again, and approves the new version", async () => {
    const user = userEvent.setup();
    const { container } = renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    const waiting = within(nora).getByRole("region", { name: "Waiting for your approval, Nora" });
    expect(listGuardianMinors).toHaveBeenCalledTimes(1);

    // The minor drops Training and turns the overview on while the guardian is looking.
    changeFixtureGuardianGrant(SHARING_IDS.noraCoachGrant, { categories: ["load"], digest: true });
    await user.click(within(waiting).getByRole("button", { name: "Approve: Coach Kim, coach" }));
    const notice = await within(waiting).findByTestId("grant-changed-notice");
    expect(notice).toHaveTextContent(GRANT_CHANGED_MESSAGE);
    expect(notice).toHaveAttribute("role", "alert");
    await waitFor(() => expect(listGuardianMinors).toHaveBeenCalledTimes(2));

    // Still waiting, now showing what the minor changed; the Training line is gone with Training.
    const row = await within(waiting).findByTestId("guardian-grant");
    await waitFor(() => expect(within(row).getByRole("list", { name: "Shared with Coach Kim" })).toHaveTextContent(/^Load$/));
    expect(row).toHaveAttribute("data-status", "pending_guardian");
    expect(row).toHaveTextContent("Includes the coach's summary of changes");
    expect(within(row).queryByTestId("training-proposals-note")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    // Approving again sends the new version and succeeds; the notice clears.
    await user.click(within(row).getByRole("button", { name: "Approve: Coach Kim, coach" }));
    expect(approveGuardianGrant).toHaveBeenLastCalledWith(SHARING_IDS.noraCoachGrant, { categories: ["load"], digest: true, ends_at: "2027-01-09T23:59:00Z" });
    await waitFor(() => expect(within(screen.getByRole("region", { name: "Active sharing, Nora" })).getAllByTestId("guardian-grant")).toHaveLength(2));
    expect(screen.queryByTestId("grant-changed-notice")).toBeNull();
  });

  it("shows the API's message for any other invalid_grant_state answer", async () => {
    const user = userEvent.setup();
    vi.mocked(approveGuardianGrant).mockRejectedValueOnce(
      new ApiError({ status: 409, code: "invalid_grant_state", message: "This sharing can't be changed in its current state." }),
    );
    renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    await user.click(within(nora).getByRole("button", { name: "Approve: Coach Kim, coach" }));
    expect(await within(nora).findByTestId("grant-changed-notice")).toHaveTextContent("This sharing can't be changed in its current state.");
    await waitFor(() => expect(listGuardianMinors).toHaveBeenCalledTimes(2));
  });

  it("never offers Approve for sharing with the guardian themselves (is_you); Decline stays", async () => {
    addFixtureIsYouGrant();
    const user = userEvent.setup();
    const { container } = renderGuardian();
    const nora = (await screen.findAllByTestId("linked-minor"))[0]!;
    const waiting = within(nora).getByRole("region", { name: "Waiting for your approval, Nora" });
    const mine = within(waiting).getAllByTestId("guardian-grant").find((row) => row.textContent?.includes("Alex, coach"))!;
    expect(within(mine).getByTestId("is-you-note")).toHaveTextContent("You can't approve sharing with yourself. Another guardian needs to approve it.");
    expect(IS_YOU_NOTE).toBe("You can't approve sharing with yourself. Another guardian needs to approve it.");
    expect(within(mine).queryByRole("button", { name: /^Approve/ })).toBeNull();
    expect(within(mine).queryByTestId("training-proposals-note")).toBeNull();
    // The other waiting grant can still be approved.
    expect(within(waiting).getByRole("button", { name: "Approve: Coach Kim, coach" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(mine).getByRole("button", { name: "Decline: Alex, coach" }));
    await user.click(within(within(mine).getByRole("group")).getByRole("button", { name: "Decline" }));
    expect(revokeGuardianGrant).toHaveBeenCalledTimes(1);
    expect(approveGuardianGrant).not.toHaveBeenCalled();
    await waitFor(() => expect(within(waiting).getAllByTestId("guardian-grant")).toHaveLength(1));
  });

  it("redeems a code: a wrong one gets a plain message, the right one adds the athlete", async () => {
    const user = userEvent.setup();
    renderGuardian();
    await screen.findByRole("list", { name: "Athletes linked to you" });
    await user.click(screen.getByRole("button", { name: "Link" }));
    expect(screen.getByText("Enter the code you were given.")).toBeInTheDocument();
    expect(redeemGuardianCode).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Code"), "AAAA-BBBB-CCCC");
    await user.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(REDEEM_NOT_FOUND);

    await user.clear(screen.getByLabelText("Code"));
    await user.type(screen.getByLabelText("Code"), FIXTURE_GUARDIAN_CODE.toLowerCase());
    await user.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText("Waiting for Ivy to accept.")).toBeInTheDocument();
    expect(screen.getByLabelText("Code")).toHaveValue("");
  });

  it("cancels a link after a confirmation", async () => {
    const user = userEvent.setup();
    renderGuardian();
    const theo = (await screen.findAllByTestId("linked-minor"))[1]!;
    await user.click(within(theo).getByRole("button", { name: "Cancel link with Theo" }));
    const confirm = within(theo).getByRole("group", { name: /Cancel your link with Theo\?/ });
    await user.click(within(confirm).getByRole("button", { name: "Cancel link" }));
    await waitFor(() => expect(screen.getAllByTestId("linked-minor")).toHaveLength(1));
  });

  it("does not offer the code form to an athlete under 18", async () => {
    setFixtureMinor(true);
    renderGuardian();
    expect(await screen.findByText(REDEEM_MINOR_NOTE)).toBeInTheDocument();
    expect(screen.queryByLabelText("Code")).toBeNull();
  });
});
