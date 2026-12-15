import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { SIGNUP_RATE_LIMITED_MESSAGE, signupRateLimited } from "@/test/rateLimitFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { toApiError } from "@/lib/api/client";
import { LEGAL_CHANGED_ERROR, LEGAL_UNAVAILABLE_ERROR } from "@/lib/auth/copy";

const signup = vi.fn();
/** A successful `POST /auth/signup` (only the field the screen reads matters here). */
const SIGNED_UP = { user: { primary_use: "athlete" } };
const getLegalVersions = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", () => ({
  signup: (...args: unknown[]) => signup(...args) as unknown,
  getLegalVersions: () => getLegalVersions() as unknown,
}));

const LEGAL_V1 = { terms_version: "3f9c1a0b7d2e", privacy_version: "8b41c0de92aa", is_template: false };
const LEGAL_V2 = { terms_version: "aaaaaaaaaaaa", privacy_version: "8b41c0de92aa", is_template: false };

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/signup",
  useSearchParams: () => new URLSearchParams(),
}));

import { SignupScreen } from "./SignupScreen";

async function fillAndSubmit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Name"), "Ana");
  await user.type(screen.getByLabelText("Email"), "ana@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse battery");
  await user.selectOptions(screen.getByLabelText("Main sport"), "tennis");
  fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2000-04-12" } });
  await user.click(screen.getByRole("checkbox", { name: /I agree/ }));
  await user.click(screen.getByRole("button", { name: "Create account" }));
  return user;
}

describe("SignupScreen, 429 rate_limited", () => {
  beforeEach(() => {
    signup.mockReset();
    router.replace.mockReset();
    getLegalVersions.mockReset();
    getLegalVersions.mockResolvedValue(LEGAL_V1);
  });

  it("shows the API's message with the wait, keeps everything typed and lets the athlete retry", async () => {
    signup.mockRejectedValueOnce(signupRateLimited(3600));
    const { container } = render(<SignupScreen />);

    const user = await fillAndSubmit();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(`${SIGNUP_RATE_LIMITED_MESSAGE} You can try again in about 60 minutes.`);
    expect(router.replace).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Name")).toHaveValue("Ana");
    expect(screen.getByLabelText("Email")).toHaveValue("ana@example.com");
    expect(screen.getByLabelText("Password")).toHaveValue("correct horse battery");
    expect(screen.getByLabelText("Date of birth")).toHaveValue("2000-04-12");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();

    signup.mockResolvedValueOnce(SIGNED_UP);
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(signup).toHaveBeenCalledTimes(2);
    expect(router.replace).toHaveBeenCalledTimes(1);
  });

  it("shows just the API's message when Retry-After is missing", async () => {
    signup.mockRejectedValueOnce(signupRateLimited(null));
    render(<SignupScreen />);

    await fillAndSubmit();

    expect(await screen.findByRole("alert")).toHaveTextContent(new RegExp(`^${SIGNUP_RATE_LIMITED_MESSAGE.replace(/\./g, "\\.")}$`));
  });
});

describe("SignupScreen, legal acceptance", () => {
  beforeEach(() => {
    signup.mockReset();
    router.replace.mockReset();
    getLegalVersions.mockReset();
  });

  it("sends the versions that were current when the form opened", async () => {
    getLegalVersions.mockResolvedValue(LEGAL_V1);
    signup.mockResolvedValueOnce(SIGNED_UP);
    render(<SignupScreen />);
    await fillAndSubmit();

    expect(signup).toHaveBeenCalledWith(
      expect.objectContaining({ accepted_terms_version: "3f9c1a0b7d2e", accepted_privacy_version: "8b41c0de92aa" }),
    );
    expect(router.replace).toHaveBeenCalledWith("/today");
  });

  it("on 422 legal_not_accepted fetches the new versions, asks again and sends those", async () => {
    getLegalVersions.mockResolvedValueOnce(LEGAL_V1).mockResolvedValue(LEGAL_V2);
    signup.mockRejectedValueOnce(
      toApiError(422, { detail: { code: "legal_not_accepted", message: "Please read and accept the current terms and privacy notice to create an account." } }),
    );
    render(<SignupScreen />);
    const user = await fillAndSubmit();

    expect(await screen.findByRole("alert")).toHaveTextContent(LEGAL_CHANGED_ERROR);
    const box = screen.getByRole("checkbox", { name: /I agree/ });
    expect(box).not.toBeChecked();

    // Ticking again is required; the next signup carries the new versions.
    signup.mockResolvedValueOnce(SIGNED_UP);
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(signup).toHaveBeenCalledTimes(1);
    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(signup).toHaveBeenCalledTimes(2);
    expect(signup).toHaveBeenLastCalledWith(expect.objectContaining({ accepted_terms_version: "aaaaaaaaaaaa" }));
  });

  it("says so, and sends nothing, when the current versions can't be read", async () => {
    getLegalVersions.mockRejectedValue(new Error("offline"));
    render(<SignupScreen />);
    await fillAndSubmit();

    expect(await screen.findByRole("alert")).toHaveTextContent(LEGAL_UNAVAILABLE_ERROR);
    expect(signup).not.toHaveBeenCalled();
  });
});
