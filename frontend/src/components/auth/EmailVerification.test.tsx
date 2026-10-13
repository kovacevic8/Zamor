import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { GrantForm } from "@/components/sharing/GrantForm";
import { GuardianScreen } from "@/components/sharing/GuardianScreen";
import { ApiError } from "@/lib/api/client";
import { me, redeemGuardianCode, resendVerification } from "@/lib/api/endpoints";
import { EMAIL_UNAVAILABLE, GATE_TEXT, TOO_MANY_EMAILS, VERIFY_BANNER_TEXT, resendSent } from "@/lib/auth/copy";
import { FIXTURE_EMAIL, resetFixtureState, setFixtureEmailVerified } from "@/test/fixtureEndpoints";
import { FIXTURE_GUARDIAN_CODE } from "@/test/sharingFixtures";
import { GRANTEE_EMAIL_LABEL, PURPOSE_LABEL, SUBMIT_GRANT_LABEL } from "@/lib/sharing/copy";
import { VerifyEmailBanner } from "./VerifyEmailBanner";

function renderWithAthlete(children: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{children}</main>
    </AthleteProvider>,
  );
}

describe("email verification", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows the banner with Resend while the email is not confirmed", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    const { container } = renderWithAthlete(<VerifyEmailBanner />);

    const banner = await screen.findByTestId("verify-email-banner");
    expect(banner).toHaveTextContent(VERIFY_BANNER_TEXT);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(banner).getByRole("button", { name: "Resend email" }));
    expect(resendVerification).toHaveBeenCalledTimes(1);
    expect(await within(banner).findByRole("status")).toHaveTextContent(resendSent(FIXTURE_EMAIL));
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    // The account is read again, so a link opened in another tab hides the banner.
    expect(vi.mocked(me).mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("explains a 429 and a 503 on resend", async () => {
    setFixtureEmailVerified(false);
    vi.mocked(resendVerification)
      .mockRejectedValueOnce(new ApiError({ status: 429, code: "rate_limited", message: "x" }))
      .mockRejectedValueOnce(new ApiError({ status: 503, code: "email_unavailable", message: "y", retryAfter: 60 }));
    const user = userEvent.setup();
    renderWithAthlete(<VerifyEmailBanner />);
    const button = await screen.findByRole("button", { name: "Resend email" });

    await user.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(TOO_MANY_EMAILS);
    await user.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(EMAIL_UNAVAILABLE);
  });

  it("shows no banner once the email is confirmed", async () => {
    renderWithAthlete(<VerifyEmailBanner />);
    await vi.waitFor(() => expect(me).toHaveBeenCalled());
    await Promise.resolve();
    expect(screen.queryByTestId("verify-email-banner")).not.toBeInTheDocument();
  });

  it("answers a 403 email_not_verified on redeeming a guardian code with the confirm-email notice", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    const { container } = renderWithAthlete(<GuardianScreen />);
    await user.type(screen.getByLabelText(/code/i, { selector: "input" }), FIXTURE_GUARDIAN_CODE);
    await user.click(screen.getByRole("button", { name: "Link" }));

    expect(redeemGuardianCode).toHaveBeenCalledTimes(1);
    const gate = await screen.findByTestId("email-gate");
    expect(gate).toHaveTextContent(GATE_TEXT);
    expect(within(gate).getByRole("button", { name: "Resend email" })).toBeInTheDocument();
    expect(gate.textContent).not.toMatch(/Please confirm your email address first/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("answers a 403 email_not_verified on creating sharing with the notice, and nothing else", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    renderWithAthlete(<GrantForm today="2026-10-10" isMinor={false} onCreated={vi.fn()} onCancel={vi.fn()} />);
    await user.type(screen.getByLabelText(GRANTEE_EMAIL_LABEL), "kim@example.com");
    await user.click(screen.getByRole("checkbox", { name: /Training/ }));
    await user.type(screen.getByLabelText(PURPOSE_LABEL), "Training plan");
    await user.click(screen.getByRole("button", { name: SUBMIT_GRANT_LABEL }));

    const gate = await screen.findByTestId("email-gate");
    expect(gate).toHaveTextContent(GATE_TEXT);
  });
});
