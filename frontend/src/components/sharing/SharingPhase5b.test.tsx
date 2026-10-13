/**
 * Phase 5 T4b additions to the sharing screens: the family role, the coach's weekly overview
 * option, redeem limits (429 with Retry-After, the 2-guardian limit), a guardian grant that
 * ended at 18, and the guardian's read-only copy of proposals sent to a linked minor.
 */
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
import { createGrant, listGrants, listGuardianProposals, redeemGuardianCode } from "@/lib/api/endpoints";
import {
  DIGEST_MINOR_NOTE,
  FAMILY_NOT_APPLICABLE_MESSAGE,
  GUARDIAN_LIMIT_MESSAGE,
  SHARE_WITH_SOMEONE_LABEL,
} from "@/lib/sharing/copy";
import { resetFixtureState, setFixtureMinor } from "@/test/fixtureEndpoints";
import { SHARING_IDS, seededGrants } from "@/test/sharingFixtures";
import { GuardianScreen } from "./GuardianScreen";
import { SharingScreen } from "./SharingScreen";
import { SharingSummaryProvider } from "./SharingSummaryProvider";

/** Screens here chain several fixture requests; allow for a busy test run. */
const WAIT = { timeout: 5000 };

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

function renderGuardian() {
  return render(
    <AthleteProvider>
      <main>
        <GuardianScreen />
      </main>
    </AthleteProvider>,
  );
}

async function openForm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: SHARE_WITH_SOMEONE_LABEL }, WAIT));
  return screen.getByTestId("grant-form");
}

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

describe("grant form: family role and the weekly overview", () => {
  it("offers Family member to adults, described, without the overview option", async () => {
    const user = userEvent.setup();
    const { container } = renderSharing();
    const form = await openForm(user);
    const overview = within(form).getByRole("checkbox", { name: "Include me in their weekly overview" });
    // The option applies to adults too (the overview lists only athletes who turned it on).
    expect(overview).toHaveAccessibleDescription(
      "If on, they see a short weekly list of notable changes in your estimated load. It only applies when Load is on. Off by default.",
    );
    expect(overview).not.toBeChecked();
    expect(within(form).getByLabelText("What it's for")).toHaveAccessibleDescription(/A short label just for you, for example “Autumn block”\. It isn't shown to them\./);
    expect(overview).not.toHaveAccessibleDescription(new RegExp(DIGEST_MINOR_NOTE));
    await user.click(within(form).getByRole("radio", { name: "Family member" }));
    expect(within(form).getByTestId("role-description")).toHaveTextContent("A parent or family member");
    expect(within(form).queryByRole("checkbox", { name: "Include me in their weekly overview" })).toBeNull();
    for (const role of ["Coach", "S&C coach", "Physio"]) {
      await user.click(within(form).getByRole("radio", { name: role }));
      expect(within(form).getByRole("checkbox", { name: "Include me in their weekly overview" })).toBeInTheDocument();
    }
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("sends digest only when switched on for a coach", async () => {
    const user = userEvent.setup();
    renderSharing();
    const form = await openForm(user);
    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /^Load/ }));
    await user.click(within(form).getByRole("checkbox", { name: "Include me in their weekly overview" }));
    await user.type(within(form).getByLabelText("What it's for"), "Club");
    await user.click(within(form).getByRole("button", { name: "Send invitation" }));
    await waitFor(() => expect(createGrant).toHaveBeenCalledTimes(1));
    expect(vi.mocked(createGrant).mock.calls[0]![0]).toMatchObject({ role: "coach", digest: true, categories: ["load"] });
    const live = await screen.findByRole("list", { name: "People you share with" }, WAIT);
    expect(await within(live).findByText("Included in the weekly overview", {}, WAIT)).toBeInTheDocument();
  });

  it("shows family_not_applicable in plain words", async () => {
    const user = userEvent.setup();
    vi.mocked(createGrant).mockRejectedValueOnce(new ApiError({ status: 422, code: "family_not_applicable", message: "x" }));
    renderSharing();
    const form = await openForm(user);
    await user.click(within(form).getByRole("radio", { name: "Family member" }));
    await user.type(within(form).getByLabelText("Their account email"), "jo@example.com");
    await user.click(within(form).getByRole("checkbox", { name: /^Training/ }));
    await user.type(within(form).getByLabelText("What it's for"), "Parents");
    await user.click(within(form).getByRole("button", { name: "Send invitation" }));
    expect(await within(form).findByText(FAMILY_NOT_APPLICABLE_MESSAGE, {}, WAIT)).toBeInTheDocument();
  });

  it("under 18: no family role, and the overview says the guardian approves it", async () => {
    setFixtureMinor(true);
    const user = userEvent.setup();
    renderSharing();
    await screen.findByTestId("guardian-link-section", {}, WAIT);
    const form = await openForm(user);
    expect(within(form).queryByRole("radio", { name: "Family member" })).toBeNull();
    expect(within(form).getByRole("checkbox", { name: "Include me in their weekly overview" })).toHaveAccessibleDescription(
      new RegExp(DIGEST_MINOR_NOTE),
    );
  });

  it("says when a guardian grant ended at 18", async () => {
    vi.mocked(listGrants).mockResolvedValueOnce({
      items: [
        ...seededGrants(),
        {
          ...seededGrants()[0]!,
          id: "ended-at-18",
          role: "guardian",
          grantee_display_name: "Alex",
          status: "expired",
          ended_reason: "turned_18",
        },
      ],
    });
    renderSharing();
    const past = await screen.findByRole("list", { name: "Ended sharing" }, WAIT);
    const alex = within(past).getByText("Alex").closest("li")!;
    expect(alex).toHaveTextContent("Ended when you turned 18");
  });
});

describe("guardian: redeem limits and proposals sent to a linked minor", () => {
  beforeEach(() => setPathname("/guardian"));

  it("explains the rate limit with the wait from Retry-After, and the 2-guardian limit", async () => {
    const user = userEvent.setup();
    vi.mocked(redeemGuardianCode)
      .mockRejectedValueOnce(new ApiError({ status: 429, code: "rate_limited", message: "Too many attempts. Please try again later.", retryAfter: 600 }))
      .mockRejectedValueOnce(new ApiError({ status: 409, code: "guardian_limit", message: GUARDIAN_LIMIT_MESSAGE }));
    renderGuardian();
    await screen.findByRole("list", { name: "Athletes linked to you" }, WAIT);
    await user.type(screen.getByLabelText("Code"), "AAAA-BBBB-CCCC");
    await user.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert", {}, WAIT)).toHaveTextContent("Too many attempts. Please try again in about 10 minutes.");
    await user.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert", {}, WAIT)).toHaveTextContent(GUARDIAN_LIMIT_MESSAGE);
  });

  it("lists proposals sent to an actively linked minor, read-only, and none for a pending link", async () => {
    const { container } = renderGuardian();
    const [nora, theo] = await screen.findAllByTestId("linked-minor");
    const section = await within(nora!).findByRole("region", { name: "Proposals sent to Nora" }, WAIT);
    const proposal = await within(section).findByTestId("guardian-proposal", {}, WAIT);
    expect(proposal).toHaveTextContent("Match preparation");
    expect(proposal).toHaveTextContent("Tue, 13 Oct 2026 · Proposed by Coach Kim");
    expect(proposal).toHaveTextContent("Open");
    expect(proposal).toHaveTextContent("Tennis · 60 min · Session RPE 6 · Hard");
    expect(within(proposal).queryByRole("button")).toBeNull();
    expect(listGuardianProposals).toHaveBeenCalledWith(SHARING_IDS.nora);
    expect(listGuardianProposals).toHaveBeenCalledTimes(1);
    expect(within(theo!).queryByTestId("guardian-proposals")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
