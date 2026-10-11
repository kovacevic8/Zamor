import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { SIGNUP_RATE_LIMITED_MESSAGE, signupRateLimited } from "@/test/rateLimitFixtures";
import { BANNED_WORDING } from "@/test/wording";

const signup = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", () => ({
  signup: (...args: unknown[]) => signup(...args) as unknown,
}));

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
  fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2000-04-12" } });
  await user.click(screen.getByRole("button", { name: "Create account" }));
  return user;
}

describe("SignupScreen, 429 rate_limited", () => {
  beforeEach(() => {
    signup.mockReset();
    router.replace.mockReset();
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

    signup.mockResolvedValueOnce({});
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
