import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ApiError } from "@/lib/api/client";
import { changeEmail, me, resendVerification, updateProfile } from "@/lib/api/endpoints";
import {
  DISPLAY_NAME_NOT_ALLOWED,
  EMAIL_CONFIRMED,
  EMAIL_NOT_CONFIRMED,
  EMAIL_UNCHANGED,
  NAME_SAVED,
  TOO_MANY_EMAILS,
  WRONG_PASSWORD,
  changeEmailSent,
} from "@/lib/auth/copy";
import { FIXTURE_ACCOUNT_PASSWORD, FIXTURE_EMAIL, resetFixtureState, setFixtureEmailVerified } from "@/test/fixtureEndpoints";
import { AccountSettings } from "./AccountSettings";

function renderSettings() {
  return render(
    <AthleteProvider>
      <main>
        <AccountSettings />
      </main>
    </AthleteProvider>,
  );
}

describe("AccountSettings", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you");
    resetFixtureState();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows the email and that it is confirmed, in words, without a resend button", async () => {
    const { container } = renderSettings();
    expect(await screen.findByTestId("account-email")).toHaveTextContent(FIXTURE_EMAIL);
    expect(screen.getByTestId("account-email-status")).toHaveTextContent(EMAIL_CONFIRMED);
    expect(screen.queryByRole("button", { name: "Resend email" })).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(container.textContent).not.toMatch(/load/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("offers Resend while the email is not confirmed", async () => {
    setFixtureEmailVerified(false);
    const user = userEvent.setup();
    renderSettings();
    expect(await screen.findByTestId("account-email-status")).toHaveTextContent(EMAIL_NOT_CONFIRMED);
    await user.click(within(screen.getByTestId("account-resend")).getByRole("button", { name: "Resend email" }));
    expect(resendVerification).toHaveBeenCalledTimes(1);
  });

  it("changes the email with the password: wrong password, same address, then the link is sent", async () => {
    const user = userEvent.setup();
    const { container } = renderSettings();
    await user.click(await screen.findByRole("button", { name: "Change email" }));
    const form = screen.getByTestId("change-email-form");
    const newEmail = within(form).getByLabelText("New email");
    expect(newEmail).toHaveFocus();
    expect(await runAxe(container)).toHaveNoViolations();

    // The same address is caught before any request.
    await user.type(newEmail, FIXTURE_EMAIL);
    await user.type(within(form).getByLabelText("Current password"), "nope");
    await user.click(within(form).getByRole("button", { name: "Send confirmation link" }));
    expect(newEmail).toHaveAccessibleDescription(EMAIL_UNCHANGED);
    expect(changeEmail).not.toHaveBeenCalled();

    await user.clear(newEmail);
    await user.type(newEmail, "New.Sam@Example.com");
    await user.click(within(form).getByRole("button", { name: "Send confirmation link" }));
    const password = within(form).getByLabelText("Current password");
    expect(password).toHaveAccessibleDescription(expect.stringContaining(WRONG_PASSWORD));
    expect(password).toHaveFocus();

    await user.clear(password);
    await user.type(password, FIXTURE_ACCOUNT_PASSWORD);
    await user.click(within(form).getByRole("button", { name: "Send confirmation link" }));
    expect(changeEmail).toHaveBeenLastCalledWith({ new_email: "new.sam@example.com", password: FIXTURE_ACCOUNT_PASSWORD });
    const sent = await screen.findByTestId("change-email-sent");
    expect(sent).toHaveTextContent(changeEmailSent("new.sam@example.com"));
    expect(sent).toHaveFocus();
    expect(screen.queryByTestId("change-email-form")).not.toBeInTheDocument();
    // Nothing changes until the link is opened.
    expect(screen.getByTestId("account-email")).toHaveTextContent(FIXTURE_EMAIL);
  });

  it("explains too many change requests", async () => {
    vi.mocked(changeEmail).mockRejectedValueOnce(
      new ApiError({ status: 429, code: "rate_limited", message: "Too many emails requested. Please try again later." }),
    );
    const user = userEvent.setup();
    renderSettings();
    await user.click(await screen.findByRole("button", { name: "Change email" }));
    await user.type(screen.getByLabelText("New email"), "other@example.com");
    await user.type(screen.getByLabelText("Current password"), FIXTURE_ACCOUNT_PASSWORD);
    await user.click(screen.getByRole("button", { name: "Send confirmation link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(TOO_MANY_EMAILS);
  });

  it("saves the display name and shows the contact-details message when it is refused", async () => {
    const user = userEvent.setup();
    renderSettings();
    const name = await screen.findByLabelText("Your name");
    expect(name).toHaveValue("Sam");

    await user.clear(name);
    await user.type(name, "Sam @samtennis");
    await user.click(screen.getByRole("button", { name: "Save name" }));
    expect(name).toHaveAccessibleDescription(expect.stringContaining(DISPLAY_NAME_NOT_ALLOWED));
    expect(name).toHaveFocus();

    await user.clear(name);
    await user.type(name, "Sammy");
    // The `GET /auth/me` refresh after saving never answers here, so the field must show the saved
    // name on its own (it used to fall back to the old name until the refresh landed).
    vi.mocked(me).mockImplementationOnce(() => new Promise(() => {}));
    await user.click(screen.getByRole("button", { name: "Save name" }));
    expect(updateProfile).toHaveBeenLastCalledWith({ display_name: "Sammy" });
    expect(await screen.findByRole("status")).toHaveTextContent(NAME_SAVED);
    expect(screen.getByLabelText("Your name")).toHaveValue("Sammy");
  });
});
