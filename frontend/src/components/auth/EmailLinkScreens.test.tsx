import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, toApiError } from "@/lib/api/client";
import {
  CONFIRM_CHANGE_BUTTON,
  VERIFY_BUTTON,
  CONFIRM_CHANGE_DONE_TITLE,
  CONFIRM_CHANGE_TAKEN,
  FORGOT_SENT_TEXT,
  FORGOT_SENT_TITLE,
  LINK_INVALID_TEXT,
  LINK_INVALID_TITLE,
  TOO_MANY_EMAILS,
  VERIFY_DONE_TITLE,
} from "@/lib/auth/copy";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

const verifyEmail = vi.fn();
const confirmEmailChange = vi.fn();
const confirmPasswordReset = vi.fn();
const requestPasswordReset = vi.fn();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => ({
  verifyEmail: (...args: unknown[]) => verifyEmail(...args) as unknown,
  confirmEmailChange: (...args: unknown[]) => confirmEmailChange(...args) as unknown,
  confirmPasswordReset: (...args: unknown[]) => confirmPasswordReset(...args) as unknown,
  requestPasswordReset: (...args: unknown[]) => requestPasswordReset(...args) as unknown,
}));

import { ConfirmEmailChangeScreen } from "./ConfirmEmailChangeScreen";
import { ForgotPasswordScreen } from "./ForgotPasswordScreen";
import { AFTER_RESET_PATH, ResetPasswordScreen } from "./ResetPasswordScreen";
import { VerifyEmailScreen } from "./VerifyEmailScreen";

const invalidToken = () =>
  toApiError(400, { detail: { code: "invalid_token", message: "This link is invalid or has expired. Please ask for a new one." } });

function openLink(path: string, token: string | null) {
  window.history.replaceState(null, "", token === null ? path : `${path}#token=${token}`);
}

beforeEach(() => {
  resetNavigation();
  for (const fn of [verifyEmail, confirmEmailChange, confirmPasswordReset, requestPasswordReset]) fn.mockReset();
});

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("VerifyEmailScreen", () => {
  it("sends nothing on open; the tap sends the token once, cleared from the address bar", async () => {
    verifyEmail.mockResolvedValue(undefined);
    openLink("/verify-email", "tok-verify");
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <VerifyEmailScreen />
      </main>,
    );

    const button = await screen.findByRole("button", { name: VERIFY_BUTTON });
    // Opening the page (as a mail scanner would) confirms nothing.
    expect(verifyEmail).not.toHaveBeenCalled();
    expect(window.location.hash).toBe("");
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(button);

    const heading = await screen.findByRole("heading", { level: 1, name: VERIFY_DONE_TITLE });
    expect(verifyEmail).toHaveBeenCalledTimes(1);
    expect(verifyEmail).toHaveBeenCalledWith({ token: "tok-verify" });
    expect(window.location.hash).toBe("");
    expect(window.location.href).not.toContain("tok-verify");
    expect(heading).toHaveFocus();
    expect(screen.getByRole("link", { name: "Continue to Zamor" })).toHaveAttribute("href", "/today");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("gives one answer for an unusable link, with the way to ask for a new one", async () => {
    verifyEmail.mockRejectedValue(invalidToken());
    openLink("/verify-email", "used");
    render(<VerifyEmailScreen />);
    await userEvent.setup().click(await screen.findByRole("button", { name: VERIFY_BUTTON }));

    expect(await screen.findByRole("heading", { level: 1, name: LINK_INVALID_TITLE })).toHaveFocus();
    expect(screen.getByRole("alert")).toHaveTextContent(LINK_INVALID_TEXT);
    expect(screen.getByRole("link", { name: /Ask for a new link/ })).toHaveAttribute("href", "/you#account");
  });

  it("treats a link without a token like an unusable one and sends nothing", async () => {
    openLink("/verify-email", null);
    render(<VerifyEmailScreen />);
    expect(await screen.findByRole("heading", { level: 1, name: LINK_INVALID_TITLE })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: VERIFY_BUTTON })).not.toBeInTheDocument();
    expect(verifyEmail).not.toHaveBeenCalled();
  });
});

describe("ConfirmEmailChangeScreen", () => {
  it("confirms the change only on the tap", async () => {
    confirmEmailChange.mockResolvedValue(undefined);
    openLink("/confirm-email-change", "tok-change");
    render(<ConfirmEmailChangeScreen />);
    const button = await screen.findByRole("button", { name: CONFIRM_CHANGE_BUTTON });
    expect(confirmEmailChange).not.toHaveBeenCalled();
    await userEvent.setup().click(button);
    expect(await screen.findByRole("heading", { level: 1, name: CONFIRM_CHANGE_DONE_TITLE })).toHaveFocus();
    expect(confirmEmailChange).toHaveBeenCalledWith({ token: "tok-change" });
    expect(window.location.hash).toBe("");
  });

  it("says plainly when the new address was taken meanwhile (409 email_taken)", async () => {
    confirmEmailChange.mockRejectedValue(
      toApiError(409, { detail: { code: "email_taken", message: "That email address can't be used. Please choose a different one." } }),
    );
    openLink("/confirm-email-change", "tok");
    render(<ConfirmEmailChangeScreen />);
    await userEvent.setup().click(await screen.findByRole("button", { name: CONFIRM_CHANGE_BUTTON }));
    expect(await screen.findByRole("alert")).toHaveTextContent(CONFIRM_CHANGE_TAKEN);
  });

  it("gives the invalid-link answer for 400 invalid_token", async () => {
    confirmEmailChange.mockRejectedValue(invalidToken());
    openLink("/confirm-email-change", "old");
    render(<ConfirmEmailChangeScreen />);
    await userEvent.setup().click(await screen.findByRole("button", { name: CONFIRM_CHANGE_BUTTON }));
    expect(await screen.findByRole("heading", { level: 1, name: LINK_INVALID_TITLE })).toBeInTheDocument();
  });
});

describe("ResetPasswordScreen", () => {
  it("sets the new password with the link's token and goes to log in with a note", async () => {
    confirmPasswordReset.mockResolvedValue(undefined);
    openLink("/reset-password", "tok-reset");
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <ResetPasswordScreen />
      </main>,
    );

    const input = await screen.findByLabelText("New password");
    expect(window.location.hash).toBe("");
    expect(await runAxe(container)).toHaveNoViolations();
    await user.type(input, "short");
    await user.click(screen.getByRole("button", { name: "Save new password" }));
    expect(confirmPasswordReset).not.toHaveBeenCalled();
    expect(input).toHaveFocus();

    await user.clear(input);
    await user.type(input, "a brand new password");
    await user.click(screen.getByRole("button", { name: "Save new password" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(AFTER_RESET_PATH));
    expect(confirmPasswordReset).toHaveBeenCalledWith({ token: "tok-reset", new_password: "a brand new password" });
    expect(AFTER_RESET_PATH).toBe("/login?reset=1");
  });

  it("shows the invalid-link answer with a way to ask again when the token is refused", async () => {
    confirmPasswordReset.mockRejectedValue(invalidToken());
    openLink("/reset-password", "expired");
    const user = userEvent.setup();
    render(<ResetPasswordScreen />);
    await user.type(await screen.findByLabelText("New password"), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Save new password" }));

    expect(await screen.findByRole("heading", { level: 1, name: LINK_INVALID_TITLE })).toHaveFocus();
    expect(screen.getByRole("link", { name: "Ask for a new link" })).toHaveAttribute("href", "/forgot-password");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("shows the invalid-link answer straight away without a token", async () => {
    openLink("/reset-password", null);
    render(<ResetPasswordScreen />);
    expect(await screen.findByRole("heading", { level: 1, name: LINK_INVALID_TITLE })).toBeInTheDocument();
    expect(screen.queryByLabelText("New password")).not.toBeInTheDocument();
  });
});

describe("ForgotPasswordScreen", () => {
  it("always gives the same answer and never says whether the account exists", async () => {
    requestPasswordReset.mockResolvedValue({ status: "accepted" });
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <ForgotPasswordScreen />
      </main>,
    );
    expect(await runAxe(container)).toHaveNoViolations();
    await user.type(screen.getByLabelText("Email"), " Ana@Example.com ");
    await user.click(screen.getByRole("button", { name: "Send link" }));

    expect(await screen.findByRole("heading", { level: 1, name: FORGOT_SENT_TITLE })).toHaveFocus();
    expect(screen.getByText(FORGOT_SENT_TEXT)).toBeInTheDocument();
    expect(requestPasswordReset).toHaveBeenCalledWith({ email: "ana@example.com" });
  });

  it("checks the address first and explains a 429", async () => {
    requestPasswordReset.mockRejectedValue(
      new ApiError({ status: 429, code: "rate_limited", message: "Too many emails requested. Please try again later." }),
    );
    const user = userEvent.setup();
    render(<ForgotPasswordScreen />);
    await user.click(screen.getByRole("button", { name: "Send link" }));
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(requestPasswordReset).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Email"), "ana@example.com");
    await user.click(screen.getByRole("button", { name: "Send link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(TOO_MANY_EMAILS);
  });
});
