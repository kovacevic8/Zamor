import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { approveGuardianGrant, redeemGuardianCode, revokeGuardianGrant } from "@/lib/api/endpoints";
import { REDEEM_MINOR_NOTE, REDEEM_NOT_FOUND } from "@/lib/sharing/copy";
import { resetFixtureState, setFixtureMinor } from "@/test/fixtureEndpoints";
import { FIXTURE_GUARDIAN_CODE } from "@/test/sharingFixtures";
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
